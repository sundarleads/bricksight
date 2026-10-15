"""Settings section: workspace settings, Git folders, apps, metastore, IP access lists, init scripts (spec FR-12).

Each setting is read alone, so one failure shows "Not available" for that setting only. Unset settings show the default.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from databricks.sdk.errors import NotFound

from ..client import get_client
from ..progress import ReadContext
from ..safe import as_text, try_part

# Workspace-conf keys. Each is read alone: one unknown key makes the API reject the whole request.
CONF_KEYS = [
    "maxTokenLifetimeDays",
    "enableIpAccessLists",
    "enableTokensConfig",
    "enableWebTerminal",
    "enableUploadDataUis",
    "mlflowRunArtifactDownloadEnabled",
    "enableProjectsAllowList",
    "projectsAllowList",
    "projectsAllowListPermissions",
]

# Settings API v2 names (GET /api/2.1/settings/{name}).
V2_KEYS = [
    "reposIpynbResultsExportPermissions",
    "enforceGitAppDeployments",
    "allowedAppsUserApiScopes",
    "customerApprovedWSLoginExpirationTime",
]

GIT_PERMISSIONS = {
    "ALLOWLISTED_CLONE_COMMIT_PUSH": "Clone, commit and push to allowed URLs only",
    "ALLOWLISTED_COMMIT_PUSH": "Commit and push to allowed URLs only",
}

DEFAULT = object()


def _item(area: str, key: str, label: str, value: str, level: str, meaning: str) -> dict[str, str]:
    return {"area": area, "key": key, "label": label, "value": value, "level": level, "meaning": meaning}


def _or_default(fn: Callable[[], Any]) -> Callable[[], Any]:
    """Map NotFound to DEFAULT: an admin never changed the setting, so the default applies."""

    def run() -> Any:
        try:
            return fn()
        except NotFound:
            return DEFAULT

    return run


def _true(text: Any) -> bool:
    return str(text).strip().lower() == "true"


def read_settings(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    s = w.settings
    v2 = w.workspace_settings_v2
    reads: dict[str, Callable[[], Any]] = {
        "restrict": lambda: as_text(ctx.call(s.restrict_workspace_admins.get).restrict_workspace_admins.status),
        "csp": lambda: ctx.call(s.compliance_security_profile.get).compliance_security_profile_workspace.is_enabled,
        "esm": lambda: ctx.call(s.enhanced_security_monitoring.get).enhanced_security_monitoring_workspace.is_enabled,
        "acu": lambda: ctx.call(s.automatic_cluster_update.get).automatic_cluster_update_workspace.enabled,
        "dbfs": lambda: ctx.call(s.disable_legacy_dbfs.get).disable_legacy_dbfs.value,
        "legacy": lambda: ctx.call(s.disable_legacy_access.get).disable_legacy_access.value,
        "sql_dl": _or_default(lambda: ctx.call(s.sql_results_download.get).boolean_val.value),
        "nb_dl": _or_default(lambda: ctx.call(s.enable_results_downloading.get_enable_results_downloading).boolean_val.value),
        "export": _or_default(lambda: ctx.call(s.enable_export_notebook.get_enable_export_notebook).boolean_val.value),
        "clipboard": _or_default(
            lambda: ctx.call(s.enable_notebook_table_clipboard.get_enable_notebook_table_clipboard).boolean_val.value
        ),
        "summary": lambda: ctx.call(w.metastores.summary),
        "current": lambda: ctx.call(w.metastores.current),
        "ip": lambda: list(ctx.call(w.ip_access_lists.list)),
        "scripts": lambda: list(ctx.call(w.global_init_scripts.list)),
    }
    for key in CONF_KEYS:
        reads[key] = lambda key=key: ctx.call(w.workspace_conf.get_status, keys=key).get(key)
    for key in V2_KEYS:
        reads[key] = lambda key=key: ctx.call(v2.get_public_workspace_setting, key)
    ctx.plan(len(reads))
    results = dict(zip(reads, ctx.map(lambda fn: try_part(fn, None), reads.values()), strict=True))
    val = {k: v for k, (v, _r) in results.items()}
    why = {k: r for k, (_v, r) in results.items()}

    def show(
        key: str,
        true_text: str,
        false_text: str,
        good_when: bool | None,
        area: str,
        label: str,
        meaning: str,
        setting: str,
        default: bool | None = None,
    ):
        v = val[key]
        if v is DEFAULT or (v is None and default is not None and why[key] is None):
            # Not changed by an admin: show the Databricks default.
            if default is None:
                return _item(area, setting, label, "Default", "neutral", meaning)
            v = default
            suffix = " (default)"
        else:
            suffix = ""
        if v is None:
            return _item(area, setting, label, "Not available", "na", why[key] or meaning)
        on = _true(v) if isinstance(v, str) else bool(v)
        level = "neutral" if good_when is None else ("good" if on == good_when else "warn")
        return _item(area, setting, label, (true_text if on else false_text) + suffix, level, meaning)

    def na(area: str, setting: str, label: str, reason: str):
        return _item(area, setting, label, "Not available", "na", reason)

    restrict_on = None if val["restrict"] is None else val["restrict"] != "ALLOW_ALL"
    val["restrict_on"] = restrict_on
    why["restrict_on"] = why["restrict"]
    ip_enabled = None if why["enableIpAccessLists"] else _true(val["enableIpAccessLists"])
    val["ip_on"] = ip_enabled
    why["ip_on"] = why["enableIpAccessLists"]
    ip_lists = val["ip"] or []
    summary, current = val["summary"], val["current"]

    # Git folders
    git_on = val["enableProjectsAllowList"]
    urls = [u.strip() for u in str(val["projectsAllowList"] or "").split(",") if u.strip()]
    perm = val["projectsAllowListPermissions"]
    git_items = [
        show(
            "enableProjectsAllowList",
            "On",
            "Off",
            True,
            "Git folders",
            "Git URL allow list",
            "Users can use only the allowed Git URLs",
            "git_url_allow_list",
            default=False,
        ),
        _item(
            "Git folders",
            "git_allowed_urls",
            "Allowed Git URLs",
            ", ".join(urls) if urls else "None",
            "neutral",
            "URL prefixes in the allow list",
        )
        if not why["projectsAllowList"]
        else na("Git folders", "git_allowed_urls", "Allowed Git URLs", why["projectsAllowList"]),
        _item(
            "Git folders",
            "git_allow_list_permission",
            "Allow list permission",
            GIT_PERMISSIONS.get(str(perm), str(perm).replace("_", " ").capitalize()) if perm else "Default",
            "good" if perm and _true(git_on) else "neutral",
            "What the allow list controls",
        )
        if not why["projectsAllowListPermissions"]
        else na("Git folders", "git_allow_list_permission", "Allow list permission", why["projectsAllowListPermissions"]),
    ]
    ipynb = val["reposIpynbResultsExportPermissions"]
    ipynb_value = (ipynb.effective_string_val.value if ipynb and ipynb.effective_string_val else None) if ipynb else None
    git_items.append(
        _item(
            "Git folders",
            "repos_ipynb_output",
            "IPYNB output in commits",
            {"ALLOW": "Allowed", "DENY": "Blocked"}.get(str(ipynb_value), str(ipynb_value).capitalize()),
            "warn" if ipynb_value == "ALLOW" else "neutral",
            "Users can commit notebook output (.ipynb) to Git",
        )
        if ipynb_value
        else na(
            "Git folders",
            "repos_ipynb_output",
            "IPYNB output in commits",
            why["reposIpynbResultsExportPermissions"] or "No value",
        )
    )

    # Apps
    enforce = val["enforceGitAppDeployments"]
    enforce_on = enforce.effective_boolean_val.value if enforce and enforce.effective_boolean_val else None
    scopes = val["allowedAppsUserApiScopes"]
    allowed = (
        scopes.effective_allowed_apps_user_api_scopes.allowed_scopes
        if scopes and scopes.effective_allowed_apps_user_api_scopes
        else None
    )
    app_items = [
        _item(
            "Apps",
            "enforce_git_app_deployments",
            "Only allow app deployments from Git",
            "On" if enforce_on else "Off",
            "neutral",
            "On: apps deploy from Git only",
        )
        if enforce_on is not None
        else na(
            "Apps",
            "enforce_git_app_deployments",
            "Only allow app deployments from Git",
            why["enforceGitAppDeployments"] or "No value",
        ),
        _item(
            "Apps",
            "apps_user_api_scopes",
            "OAuth scopes for apps",
            "All APIs" if allowed == ["*"] else (", ".join(allowed) if allowed else "None (no on-behalf-of-user access)"),
            "warn" if allowed == ["*"] else "good",
            "Scopes that apps can ask for when they act for a user",
        )
        if allowed is not None
        else na("Apps", "apps_user_api_scopes", "OAuth scopes for apps", why["allowedAppsUserApiScopes"] or "No value"),
    ]

    # Databricks personnel access: allowed until the time in the setting.
    login = val["customerApprovedWSLoginExpirationTime"]
    until = login.effective_string_val.value if login and login.effective_string_val else None
    personnel = na(
        "Security",
        "databricks_personnel_access",
        "Databricks personnel access",
        why["customerApprovedWSLoginExpirationTime"] or "No value",
    )
    if until:
        try:
            end = datetime.fromisoformat(until.replace("Z", "+00:00"))
            if end > datetime.now(UTC):
                personnel = _item(
                    "Security",
                    "databricks_personnel_access",
                    "Databricks personnel access",
                    f"Allowed until {end:%d %b %Y}",
                    "warn",
                    "Databricks staff can sign in to this workspace for support",
                )
            else:
                personnel = _item(
                    "Security",
                    "databricks_personnel_access",
                    "Databricks personnel access",
                    "Off",
                    "good",
                    "Databricks staff cannot sign in to this workspace",
                )
        except ValueError:
            pass

    items = [
        show(
            "restrict_on",
            "On",
            "Off",
            True,
            "Security",
            "Restrict workspace admins",
            "Off: admins can make tokens for any service principal and change job owner and run as",
            "restrict_workspace_admins",
        ),
        show(
            "csp",
            "On",
            "Off",
            None,
            "Security",
            "Compliance security profile",
            "Extra controls for regulated data",
            "compliance_security_profile",
        ),
        show(
            "esm",
            "On",
            "Off",
            None,
            "Security",
            "Enhanced security monitoring",
            "Extra host monitoring on compute",
            "enhanced_security_monitoring",
        ),
        show(
            "acu",
            "On",
            "Off",
            True,
            "Security",
            "Automatic cluster update",
            "Clusters get updates on a schedule",
            "automatic_cluster_update",
        ),
        show(
            "enableTokensConfig",
            "On",
            "Off",
            None,
            "Security",
            "Personal access tokens",
            "Users can make personal access tokens",
            "tokens_enabled",
        ),
        show(
            "enableWebTerminal",
            "On",
            "Off",
            None,
            "Security",
            "Web terminal",
            "Users can open a shell on a cluster",
            "web_terminal",
        ),
        personnel,
        show("dbfs", "Disabled", "Enabled", True, "Legacy", "Legacy DBFS access", "DBFS root and mounts", "disable_legacy_dbfs"),
        show(
            "legacy",
            "Disabled",
            "Enabled",
            True,
            "Legacy",
            "Legacy features access",
            "Hive metastore and no-isolation clusters",
            "disable_legacy_access",
        ),
        show(
            "sql_dl",
            "Allowed",
            "Blocked",
            False,
            "Data out",
            "SQL results download",
            "Download from the SQL editor and dashboards",
            "sql_results_download",
            default=True,
        ),
        show(
            "nb_dl",
            "Allowed",
            "Blocked",
            False,
            "Data out",
            "Notebook results download",
            "Download of notebook results",
            "enable_results_downloading",
            default=True,
        ),
        show(
            "export",
            "Allowed",
            "Blocked",
            None,
            "Data out",
            "Notebook and file export",
            "Export of notebooks and files",
            "enable_export_notebook",
            default=True,
        ),
        show(
            "clipboard",
            "Allowed",
            "Blocked",
            None,
            "Data out",
            "Results table clipboard",
            "Copy of table results to the clipboard",
            "enable_notebook_table_clipboard",
            default=True,
        ),
        show(
            "mlflowRunArtifactDownloadEnabled",
            "Allowed",
            "Blocked",
            None,
            "Data out",
            "MLflow run artifacts download",
            "Download of MLflow run artifacts in the UI",
            "mlflow_artifact_download",
            default=True,
        ),
        show(
            "enableUploadDataUis",
            "Allowed",
            "Blocked",
            None,
            "Data in",
            "Upload data using the UI",
            "Upload of files to tables and volumes in the UI",
            "upload_data_ui",
            default=True,
        ),
        *git_items,
        *app_items,
        show("ip_on", "On", "Off", True, "Network", "IP access lists", f"{len(ip_lists)} lists set up", "ip_access_lists"),
    ]

    lifetime = val["maxTokenLifetimeDays"]
    return {
        "metastore": None
        if summary is None
        else {
            "name": summary.name,
            "region": summary.region,
            "cloud": summary.cloud,
            "privilege_model_version": summary.privilege_model_version,
            "default_catalog": current.default_catalog_name if current else None,
        },
        "max_token_lifetime_days": int(lifetime) if lifetime and str(lifetime).isdigit() else None,
        "flags": {
            "restrict_workspace_admins": restrict_on,
            "disable_legacy_dbfs": val["dbfs"],
            "disable_legacy_access": val["legacy"],
            "ip_access_lists_enabled": ip_enabled,
        },
        "items": items,
        "git_allowed_urls": urls,
        "ip_access_lists": [
            {
                "name": i.label,
                "type": as_text(i.list_type),
                "addresses": i.address_count or len(i.ip_addresses or []),
                "enabled": bool(i.enabled),
            }
            for i in ip_lists
        ],
        "global_init_scripts": [
            {"name": g.name, "enabled": bool(g.enabled), "created_by": g.created_by} for g in (val["scripts"] or [])
        ],
        "notes": {k: r for k, r in why.items() if r},
    }
