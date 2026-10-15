"""App settings from environment variables (spec section 6)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache


def _flag(name: str, default: str = "false") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    use_mock_data: bool
    cache_seconds: int
    brand_label: str
    serverless_interactive_id: str
    serverless_automated_id: str
    # Local runs only: the email when there is no X-Forwarded-Email header.
    dev_user_email: str
    # Mock mode only: delay between mock sections so that the progress is visible.
    mock_delay_seconds: float
    # IANA time zone for all times on the page, for example Asia/Singapore or UTC.
    display_time_zone: str
    # Links to the Bricksight app in other workspaces: [{"name": ..., "url": ...}].
    workspace_links: tuple[dict[str, str], ...]
    # Workspace name on the page. The workspace API gives no name, so the bundle sets it.
    workspace_label: str
    # Workspace ID to name for Unity Catalog bindings. The bindings API gives IDs only.
    workspace_names: tuple[tuple[str, str], ...]
    # SQL warehouse for Unity Catalog reads that the API cannot do for apps. Empty: off.
    uc_sql_warehouse_id: str = ""


def _optional(name: str) -> str:
    """The bundle sends "none" for an empty value, because an app variable must not be empty."""
    value = os.environ.get(name, "").strip()
    return "" if value.lower() == "none" else value


def _links(raw: str) -> tuple[dict[str, str], ...]:
    """Read WORKSPACE_LINKS. A bad value gives no links, not an app failure."""
    try:
        items = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return ()
    out = []
    for item in items if isinstance(items, list) else []:
        name, url = str(item.get("name", "")).strip(), str(item.get("url", "")).strip()
        if name and url.startswith("https://"):
            out.append({"name": name, "url": url})
    return tuple(out)


def _names(raw: str) -> tuple[tuple[str, str], ...]:
    """Read WORKSPACE_NAMES: {"<workspace id>": "<name>"}. A bad value gives no names."""
    try:
        items = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return ()
    if not isinstance(items, dict):
        return ()
    return tuple((str(k).strip(), str(v).strip()) for k, v in items.items() if str(k).strip().isdigit() and str(v).strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        use_mock_data=_flag("USE_MOCK_DATA"),
        cache_seconds=int(os.environ.get("CACHE_SECONDS", "60")),
        brand_label=os.environ.get("BRAND_LABEL", "Kyndryl accelerator for Databricks"),
        serverless_interactive_id=_optional("SERVERLESS_INTERACTIVE_ID"),
        serverless_automated_id=_optional("SERVERLESS_AUTOMATED_ID"),
        dev_user_email=os.environ.get("DEV_USER_EMAIL", "").strip(),
        mock_delay_seconds=float(os.environ.get("MOCK_DELAY_SECONDS", "0.6")),
        display_time_zone=os.environ.get("DISPLAY_TIME_ZONE", "UTC").strip() or "UTC",
        workspace_links=_links(os.environ.get("WORKSPACE_LINKS", "")),
        workspace_label=_optional("WORKSPACE_LABEL"),
        workspace_names=_names(os.environ.get("WORKSPACE_NAMES", "")),
        uc_sql_warehouse_id=_optional("UC_SQL_WAREHOUSE_ID"),
    )
