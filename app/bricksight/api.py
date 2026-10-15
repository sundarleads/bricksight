"""FastAPI app: API routes and the built front end (spec section 7)."""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, mock, uc_detail
from .config import get_settings
from .identity import current_email
from .progress import SECTIONS
from .runner import get_manager
from .safe import reason_for

MAX_NAME = 800

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


def _workspace_name() -> str:
    settings = get_settings()
    if settings.use_mock_data:
        return mock.load()["workspace_name"]
    if settings.workspace_label:
        return settings.workspace_label
    from .client import get_client

    host = get_client().config.host or ""
    return urlparse(host).hostname.split(".")[0] if host else "workspace"


def _links() -> list[dict]:
    """Other workspaces for the Workspace menu. Mock mode shows sample names with no link."""
    settings = get_settings()
    if settings.use_mock_data:
        return [{"name": name, "url": ""} for name in mock.load().get("other_workspaces", [])]
    return [dict(item) for item in settings.workspace_links]


def _workspace_url() -> str:
    """Workspace URL, for links to Catalog Explorer. Mock mode has no link."""
    if get_settings().use_mock_data:
        return ""
    from .client import get_client

    return (get_client().config.host or "").rstrip("/")


def _workspace_names() -> dict[str, str]:
    settings = get_settings()
    if settings.use_mock_data:
        return dict(mock.load().get("workspace_ids", {}))
    return dict(settings.workspace_names)


def create_app() -> FastAPI:
    app = FastAPI(title="Bricksight", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Callable[[Request], Any]) -> Any:
        """Standard security headers. API answers are never cached."""
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health() -> dict:
        settings = get_settings()
        try:
            workspace, workspace_url = _workspace_name(), _workspace_url()
        except Exception:  # noqa: BLE001 - health must answer even without a client
            workspace, workspace_url = None, ""
        return {
            "status": "ok",
            "version": __version__,
            "sdk_version": version("databricks-sdk"),
            "mock": settings.use_mock_data,
            "brand_label": settings.brand_label,
            "workspace_name": workspace,
            "cache_seconds": settings.cache_seconds,
            "display_time_zone": settings.display_time_zone,
            "workspace_links": _links(),
            "workspace_names": _workspace_names(),
            "workspace_url": workspace_url,
            "sections": list(SECTIONS),
        }

    @app.post("/api/refresh")
    def start_refresh(request: Request, force: bool = False, section: str | None = None) -> dict:
        if section is not None and section not in SECTIONS:
            raise HTTPException(status_code=404, detail="Unknown section")
        run = get_manager().start(
            current_email(request),
            force=force,
            section=section,
            # Databricks Apps sends this user token only when the app has user scopes.
            user_token=request.headers.get("x-forwarded-access-token") or None,
        )
        return run.to_dict()

    @app.get("/api/refresh/{refresh_id}")
    def refresh_status(refresh_id: str) -> dict:
        run = get_manager().get_run(refresh_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Unknown refresh")
        return run.to_dict()

    def _uc(request: Request, read: Callable[[Any], dict]) -> dict:
        """Run a Unity Catalog detail read as the logged-in user."""
        if get_settings().use_mock_data:
            return read(None)
        from .client import get_client, user_client

        token = request.headers.get("x-forwarded-access-token")
        if token:
            client = user_client(token)
        elif request.headers.get("x-forwarded-email"):
            raise HTTPException(
                status_code=403, detail="The app did not get your user token. Open the app again to give consent."
            )
        else:
            client = get_client()  # Laptop only: the CLI profile is the user.
        try:
            return read(client)
        except Exception as err:  # noqa: BLE001 - the page shows the reason
            raise HTTPException(status_code=502, detail=reason_for(err)) from err

    def _name(value: str) -> str:
        if not value or len(value) > MAX_NAME or any(c in value for c in "/\\ \n"):
            raise HTTPException(status_code=400, detail="Bad name")
        return value

    @app.get("/api/uc/catalog/{name}")
    def uc_catalog(name: str, request: Request) -> dict:
        name = _name(name)
        return _uc(request, lambda c: mock.uc_catalog(name) if c is None else uc_detail.catalog_assets(c, name))

    @app.get("/api/uc/asset")
    def uc_asset(kind: str, name: str, request: Request) -> dict:
        if kind not in uc_detail.DETAIL:
            raise HTTPException(status_code=404, detail="Unknown kind")
        name = _name(name)
        return _uc(request, lambda c: mock.uc_asset(kind, name) if c is None else uc_detail.asset_detail(c, kind, name))

    @app.get("/api/uc/versions")
    def uc_versions(names: str, request: Request) -> dict:
        items = [_name(n) for n in names.split(",") if n][: uc_detail.MAX_MODELS]
        return _uc(request, lambda c: mock.uc_versions(items) if c is None else uc_detail.model_versions(c, items))

    @app.get("/api/data/{section}")
    def section_data(section: str, request: Request) -> dict:
        if section not in SECTIONS:
            raise HTTPException(status_code=404, detail="Unknown section")
        return get_manager().get_section(section, current_email(request))

    # Built front end: npm run build writes it to app/static.
    if (STATIC_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def index(path: str):
        if path.startswith("api/"):
            raise HTTPException(status_code=404)
        target = STATIC_DIR / path
        if path and target.is_file() and STATIC_DIR in target.resolve().parents:
            return FileResponse(target)
        index_file = STATIC_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(index_file, headers={"Cache-Control": "no-cache"})
        return JSONResponse({"message": "The front end is not built. Run scripts/build_frontend.sh."}, status_code=503)

    return app
