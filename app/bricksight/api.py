"""FastAPI app: API routes and the built front end (spec section 7)."""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from databricks.sdk.errors import PermissionDenied
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, alerts, mock, mock_fail, uc_detail
from .config import get_settings
from .identity import current_email
from .progress import SECTIONS
from .runner import get_manager
from .safe import NO_CONSENT, databricks_text, reason_for, scope_hint

MAX_NAME = 800


class SendAlert(BaseModel):
    """A "Send alert" request from the page. Bricksight takes the check text from its own list, not from here."""

    check: str | None = Field(default=None, max_length=10)
    rule: str | None = Field(default=None, max_length=10)
    mode: str = Field(default="once", max_length=10)
    value: str = Field(default="", max_length=60)
    result: str | None = Field(default=None, max_length=10)
    users: list[str] = Field(default_factory=list, max_length=alerts.MAX_RECIPIENTS + 1)
    destinations: list[str] = Field(default_factory=list, max_length=alerts.MAX_RECIPIENTS + 1)


STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


def _workspace_name() -> str:
    settings = get_settings()
    if settings.use_mock_data:
        return mock.load()["workspace_name"]
    if settings.workspace_label:
        return settings.workspace_label
    from .client import get_client

    host = get_client().config.host or ""
    name = urlparse(host).hostname if host else None
    return name.split(".")[0] if name else "workspace"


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
            raise HTTPException(status_code=403, detail=NO_CONSENT)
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

    def _known_users(request: Request) -> list[str]:
        """Active users of this workspace, from the last Identity read."""
        identity = get_manager().get_section("identity", current_email(request))
        if not identity["available"] or not identity["data"]:
            raise HTTPException(
                status_code=409,
                detail="Bricksight checks each recipient against the user list of the Identity tab, and that list is not read. "
                "Refresh the data. If the Identity tab shows no data, it gives the reason",
            )
        return sorted(u["user_name"] for u in identity["data"]["users"] if u.get("active") and u.get("user_name"))

    def _destinations(client: Callable[[], Any]) -> list[dict]:
        """Notification destinations, read as the app. In sample data mode: the sample list."""
        settings = get_settings()
        if settings.use_mock_data:
            fail = dict(settings.mock_fail).get("destinations")
            if fail:
                raise mock_fail.error_for("destinations", fail)
            return mock.load()["destinations"]
        return alerts.destinations(client())

    def _alert_refused(err: Exception) -> None:
        """Databricks did not make the alert. Raise the reason with the access to ask for."""
        if isinstance(err, PermissionDenied):
            hint = scope_hint(str(err)) or (
                "Databricks did not let you make the alert. You need CAN USE on the SQL warehouse of Bricksight. "
                f"Databricks says: {databricks_text(err)}"
            )
            raise HTTPException(status_code=403, detail=hint) from err
        raise HTTPException(status_code=502, detail=f"Databricks did not make the alert: {reason_for(err)}") from err

    @app.get("/api/alerts/recipients")
    def alert_recipients(request: Request) -> dict:
        """Who can get an alert: active users and notification destinations of this workspace."""
        users = _known_users(request)
        settings = get_settings()
        if settings.use_mock_data and not dict(settings.mock_fail).get("destinations"):
            return {"users": users, "destinations": mock.load()["destinations"], "notes": {}}
        from .client import get_client

        try:
            found, note = _destinations(get_client), {}
        except Exception as err:  # noqa: BLE001 - users can still be picked
            found, note = [], {"destinations": reason_for(err)}
        return {"users": users, "destinations": found, "notes": note}

    @app.post("/api/alerts/send")
    def send_alert(body: SendAlert, request: Request) -> dict:
        """Make one Databricks SQL alert, as the logged-in user. Databricks sends the email."""
        settings = get_settings()
        try:
            t = alerts.target(body.check, body.rule)
            value = alerts.clean_value(body.value)
            alerts.check_mode(t, body.mode)
            known = {u.lower() for u in _known_users(request)}
            from .client import get_client

            dest_ids = {d["id"] for d in _destinations(get_client)} if body.destinations else set()
            alerts.check_recipients(body.users, body.destinations, known, dest_ids)
        except alerts.AlertError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        except HTTPException:
            raise
        except Exception as err:  # noqa: BLE001 - the destinations were not read
            raise HTTPException(
                status_code=502, detail=f"The notification destinations were not read: {reason_for(err)}. Pick users only"
            ) from err
        if settings.use_mock_data:
            fail = dict(settings.mock_fail).get("send")
            if fail:
                _alert_refused(mock_fail.error_for("send", fail))
            name = f"{t['watch']} sample alert" if body.mode == "watch" else f"Bricksight {t['id']} {t['label']} (once)"
            return {"id": "sample", "name": name, "mode": body.mode, "sample": True}

        from .client import get_client, user_client

        token = request.headers.get("x-forwarded-access-token")
        if token:
            u = user_client(token)
        elif request.headers.get("x-forwarded-email"):
            raise HTTPException(status_code=403, detail=NO_CONSENT)
        else:
            u = get_client()  # Laptop only: the CLI profile is the user.
        w = get_client()
        try:
            if body.mode == "watch" and t["watch"]:
                found = alerts.existing_watch(w, t["watch"])
                if found:
                    raise HTTPException(
                        status_code=409,
                        detail=f"An alert for {t['watch']} exists: {found}. To change who gets it, open Alerts in the workspace",
                    )
            alert = alerts.build_alert(
                t,
                body.mode,
                value,
                body.result,
                body.users,
                body.destinations,
                _workspace_name(),
                str(w.get_workspace_id()),
                current_email(request),
            )
            made = u.alerts_v2.create_alert(alert)
        except alerts.AlertError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        except HTTPException:
            raise
        except Exception as err:  # noqa: BLE001 - the page shows the reason from Databricks
            _alert_refused(err)
        return {"id": made.id, "name": made.display_name, "mode": body.mode, "sample": False}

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
