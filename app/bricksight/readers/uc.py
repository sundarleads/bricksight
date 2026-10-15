"""Unity Catalog section at refresh, read as the logged-in user (spec FR-19).

Copies named fields only. Never asks for a secret value (include_value) and never returns a provider key.
"""

from __future__ import annotations

import re
from typing import Any

from .. import uc_sql
from ..client import get_client, user_client
from ..progress import ReadContext
from ..safe import as_text, try_part
from .me import token_scopes

SKIP_CATALOG_TYPES = {"SYSTEM_CATALOG"}
# Owner of the workspace catalog that Databricks creates for each workspace. That catalog is hidden.
WORKSPACE_CATALOG_OWNER = re.compile(r"^_workspace_admins_workspace_\d+$")


def is_hidden_catalog(c: Any) -> bool:
    """System catalog, or the workspace catalog that Databricks creates."""
    return as_text(c.catalog_type) in SKIP_CATALOG_TYPES or bool(WORKSPACE_CATALOG_OWNER.match(c.owner or ""))


# Schemas that the tab does not show or count, with all their assets.
SKIP_SCHEMAS = frozenset({"information_schema", "default"})
# UC secrets are read for each schema. Above this number of schemas they are not read.
MAX_SECRET_SCHEMAS = 300

# Provider config keys in ModelProviderServiceConfig that are not the provider.
_NOT_PROVIDER = {
    "allow_all_targets",
    "forward_headers",
    "forward_query_parameters",
    "forward_unmanaged_paths",
    "inference_table",
    "pricing",
    "provider_type",
    "rate_limits",
    "targets",
}


def ms(value: Any) -> int | None:
    """A time from the API to epoch milliseconds. The catalog API gives ms; AI Gateway gives a timestamp."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    to_dt = getattr(value, "ToDatetime", None)
    if to_dt:
        return int(to_dt().timestamp() * 1000)
    if hasattr(value, "timestamp"):
        return int(value.timestamp() * 1000)
    return None


def split_name(full_name: str | None) -> tuple[str, str, str]:
    """catalog.schema.name to its 3 parts. A short name gives empty parts."""
    parts = (full_name or "").split(".")
    while len(parts) < 3:
        parts.insert(0, "")
    return parts[0], parts[1], ".".join(parts[2:])


def short_service_name(name: str | None) -> str:
    """AI Gateway resource name, for example "modelServices/cat.sch.svc", to "cat.sch.svc"."""
    return (name or "").split("/", 1)[-1]


def catalog_type(value: Any) -> str:
    return {
        "MANAGED_CATALOG": "Managed",
        "FOREIGN_CATALOG": "Foreign",
        "DELTASHARING_CATALOG": "Delta Sharing",
        "MANAGED_ONLINE_CATALOG": "Online",
        "INTERNAL_CATALOG": "Internal",
    }.get(as_text(value) or "", as_text(value) or "Not known")


def binding_mode(value: Any) -> str:
    return "ro" if as_text(value) == "BINDING_TYPE_READ_ONLY" else "rw"


def _walk(value: Any, path: tuple[str, ...] = ()):
    """Yield (path, value) for each item of a nested dict or list."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield (*path, key), inner
            yield from _walk(inner, (*path, key))
    elif isinstance(value, list):
        for inner in value:
            yield from _walk(inner, path)


def provider_summary(service: Any) -> dict[str, Any]:
    """Provider, provider URL, where the key is kept, and the models it allows. No key value."""
    config = service.config.as_dict() if service.config else {}
    provider = next((k for k in config if k not in _NOT_PROVIDER), None)
    key_kind, key_ref, base_url = "none", None, None
    for path, value in _walk(config.get(provider) if provider else {}):
        last = path[-1]
        if last == "secret_reference" and isinstance(value, dict):
            key_kind, key_ref = "secret", short_service_name(value.get("name"))
        elif last == "service_credential" and isinstance(value, dict) and key_kind == "none":
            key_kind, key_ref = "credential", value.get("name") or value.get("credential_name")
        elif last in ("api_key", "plaintext", "aws_access_key", "entra_service_principal") and key_kind == "none":
            key_kind = "inline"
        elif last in ("base_url", "endpoint", "url") and isinstance(value, str) and not base_url:
            base_url = value
    targets = [t.get("model") for t in config.get("targets") or [] if t.get("model")]
    return {
        "provider": provider,
        "base_url": base_url,
        "key_kind": key_kind,
        "key_ref": key_ref,
        "allow_all_targets": bool(config.get("allow_all_targets")),
        "targets": targets,
        "forward_headers": bool(config.get("forward_headers")),
    }


def rate_limits(items: Any) -> list[dict[str, Any]]:
    out = []
    for r in items or []:
        out.append(
            {
                "key": as_text(r.key),
                "period": as_text(r.renewal_period),
                "requests": r.requests,
                "tokens": r.tokens,
                "principal": r.principal,
            }
        )
    return out


def model_service_summary(service: Any) -> dict[str, Any]:
    cfg = service.config
    routing = cfg.routing if cfg else None
    dests = [
        {"name": short_service_name(d.name), "type": as_text(d.destination_type), "traffic": d.traffic_percentage}
        for d in (routing.destinations if routing and routing.destinations else [])
    ]
    fallback = [
        short_service_name(d.name)
        for d in (routing.fallback.destinations if routing and routing.fallback and routing.fallback.destinations else [])
    ]
    table = cfg.inference_table if cfg else None
    return {
        "destinations": dests,
        "fallback": fallback,
        "rate_limits": rate_limits(cfg.rate_limits if cfg else None),
        "inference_table": (table.table or table.table_name_prefix or table.parent) if table and not table.is_deleted else None,
        "api_types": list(service.supported_api_types or []),
    }


def mcp_summary(service: Any) -> dict[str, Any]:
    cfg = service.config
    conn = cfg.source_connection if cfg else None
    return {
        "connection": conn.name if conn else None,
        "tools": list(cfg.include_tool_selectors or []) if cfg else [],
        "rate_limits": rate_limits(cfg.rate_limits if cfg else None),
    }


def service_row(service: Any, extra: dict[str, Any]) -> dict[str, Any]:
    full = short_service_name(service.name)
    cat, sch, name = split_name(full)
    return {
        "full_name": full,
        "catalog": cat,
        "schema": sch,
        "name": name,
        "owner": service.effective_owner,
        "comment": service.comment,
        "created_by": service.created_by,
        "created_time": ms(service.create_time),
        "updated_time": ms(service.update_time),
        **extra,
    }


def cloud_identity(info: Any) -> str:
    if getattr(info, "aws_iam_role", None):
        return "AWS IAM role"
    if getattr(info, "azure_managed_identity", None):
        return "Azure managed identity"
    if getattr(info, "azure_service_principal", None):
        return "Azure service principal"
    if getattr(info, "databricks_gcp_service_account", None):
        return "Google service account"
    if getattr(info, "cloudflare_api_token", None):
        return "Cloudflare API token"
    return "Not known"


# The API needs a scope that apps cannot ask for, so the read cannot run as the user.
APP_LIMIT = re.compile(r"required scopes?:\s*(unity-catalog|sharing)\b", re.I)


def map_or_stop(ctx: ReadContext, fn: Any, items: list[Any]) -> list[Any]:
    """Run fn for the first item. If the app scope blocks it, do not call it for the others."""
    if not items:
        return []
    first = fn(items[0])
    reason = first[1] if isinstance(first, tuple) else first
    if isinstance(reason, str) and APP_LIMIT.search(reason):
        return [first] * len(items)
    return [first, *ctx.map(fn, items[1:])]


def read_uc(ctx: ReadContext, email: str | None) -> dict[str, Any]:
    token = ctx.run.user_token
    if not token and not email:
        # Laptop only: the CLI profile is the user.
        u = get_client()
    elif not token:
        raise PermissionError("The app did not get your user token. Open the app again to give consent.")
    else:
        u = user_client(token)
    w = get_client()
    notes: dict[str, str] = {}
    ctx.plan(12)

    read_as, reason = try_part(lambda: ctx.call(u.current_user.me).user_name, None)
    if token:
        # Scope names only, never the token. The page shows them when a read fails for a scope.
        notes["scopes"] = token_scopes(token)
    workspace_id, _ = try_part(lambda: ctx.call(w.get_workspace_id), None)

    # Catalogs
    raw, why = try_part(lambda: ctx.call(u.catalogs.list, include_browse=True), None)
    if raw is None:
        # The whole tab fails here, so the error names the token scopes.
        scopes = f" Scopes in your user token: {notes['scopes']}." if "scopes" in notes else ""
        if token and "catalog.catalogs" not in notes.get("scopes", ""):
            # An older browser sign-in keeps a token with default scopes only, even after new consent.
            raise PermissionError(
                "Your browser has an older sign-in to this app, with fewer permissions. "
                "Close the app, delete the cookies of this app site (or open it in a private window), "
                f"and open it again.{scopes}"
            )
        raise PermissionError(f"{why}.{scopes}")
    catalogs = []
    for c in raw:
        if is_hidden_catalog(c):
            continue
        catalogs.append(
            {
                "name": c.name,
                "type": catalog_type(c.catalog_type),
                "owner": c.owner,
                "isolation": as_text(c.isolation_mode) or "OPEN",
                "browse_only": bool(c.browse_only),
                "comment": c.comment,
                "storage_root": c.storage_root,
                "created_by": c.created_by,
                "created_time": c.created_at,
                "schemas": None,
                "bindings": None,
                "grants": None,
            }
        )
    catalogs.sort(key=lambda c: c["name"])

    isolated = [c for c in catalogs if c["isolation"] == "ISOLATED"]
    ctx.plan(len(isolated) + len(catalogs))

    def _bindings(c: dict[str, Any]) -> str | None:
        items, why = try_part(lambda: ctx.call(u.workspace_bindings.get_bindings, "catalog", c["name"]), None)
        if items is not None:
            c["bindings"] = [{"workspace_id": b.workspace_id, "mode": binding_mode(b.binding_type)} for b in items]
        return why

    def _grants(c: dict[str, Any]) -> str | None:
        result, why = try_part(lambda: ctx.call(u.grants.get, "catalog", c["name"]), None)
        if result is not None:
            c["grants"] = [
                {"principal": a.principal, "privileges": sorted(as_text(p) or "" for p in (a.privileges or []))}
                for a in result.privilege_assignments or []
            ]
        return why

    # Schemas of each catalog: for the schema count and the UC secrets, which are listed by schema.
    def _schemas(c: dict[str, Any]) -> str | None:
        items, why = try_part(lambda: ctx.call(u.schemas.list, c["name"], include_browse=True), None)
        c["schemas"] = None if items is None else [x.name for x in items if x.name not in SKIP_SCHEMAS]
        return why

    ctx.plan(len(catalogs))
    reasons = [r for r in ctx.map(_schemas, catalogs) if r]
    if reasons:
        notes["schemas"] = f"{len(reasons)} of {len(catalogs)} catalogs: {reasons[0]}"

    reasons = [r for r in map_or_stop(ctx, _bindings, isolated) if r]
    if reasons:
        notes["bindings"] = f"{len(reasons)} of {len(isolated)} catalogs: {reasons[0]}"
    if uc_sql.enabled():
        # One SQL read for the grants of all catalogs, as the user.
        found, reason = try_part(lambda: ctx.call(uc_sql.catalog_grants, u), None)
        if reason:
            notes["grants"] = reason
        else:
            for c in catalogs:
                c["grants"] = found.get(c["name"], [])
    else:
        reasons = [r for r in map_or_stop(ctx, _grants, catalogs) if r]
        if reasons:
            notes["grants"] = f"{len(reasons)} of {len(catalogs)} catalogs: {reasons[0]}"

    # Models
    def _models() -> list[dict[str, Any]]:
        rows = []
        # With no catalog and schema, a page has at most 100 models unless max_results is set (max 1000).
        for m in ctx.call(u.registered_models.list, max_results=1000):
            if m.catalog_name == "system":
                continue
            rows.append(
                {
                    "full_name": m.full_name,
                    "catalog": m.catalog_name,
                    "schema": m.schema_name,
                    "name": m.name,
                    "owner": m.owner,
                    "comment": m.comment,
                    "aliases": [{"alias": a.alias_name, "version": a.version_num} for a in m.aliases or []],
                    "created_by": m.created_by,
                    "created_time": m.created_at,
                    "updated_time": m.updated_at,
                }
            )
        return sorted(rows, key=lambda r: r["full_name"] or "")

    models, reason = try_part(_models, None)
    if reason:
        notes["models"] = reason

    # UC secrets: named fields only, never value or effective_value.
    # The secrets API needs a catalog and a schema, so it is read for each schema.
    pairs = [(c["name"], sch) for c in catalogs for sch in c.get("schemas") or []]

    def _schema_secrets(pair: tuple[str, str]) -> tuple[list[Any], str | None]:
        return try_part(lambda: ctx.call(u.secrets_uc.list_secrets, catalog_name=pair[0], schema_name=pair[1]), [])

    unread = [c["name"] for c in catalogs if c.get("schemas") is None]

    def _secrets() -> list[dict[str, Any]]:
        # With no schemas read, the secret count is unknown, not 0.
        if unread and not pairs:
            raise PermissionError(f"The schemas could not be read, so the secrets were not read: {notes['schemas']}")
        if len(pairs) > MAX_SECRET_SCHEMAS:
            raise PermissionError(
                f"Not read: {len(pairs)} schemas, more than {MAX_SECRET_SCHEMAS}. Select a catalog to see its secrets."
            )
        ctx.plan(len(pairs))
        results = map_or_stop(ctx, _schema_secrets, pairs)
        failed = [why for _, why in results if why]
        if failed and len(failed) == len(results):
            raise PermissionError(failed[0])
        parts = []
        if unread:
            parts.append(f"{len(unread)} catalogs not read, because their schemas could not be read")
        if failed:
            parts.append(f"{len(failed)} of {len(results)} schemas: {failed[0]}")
        if parts:
            notes["secrets"] = ". ".join(parts)
        rows = []
        for s in [x for items, _ in results for x in items]:
            rows.append(
                {
                    "full_name": s.full_name or f"{s.catalog_name}.{s.schema_name}.{s.name}",
                    "catalog": s.catalog_name,
                    "schema": s.schema_name,
                    "name": s.name,
                    "owner": s.effective_owner or s.owner,
                    "comment": s.comment,
                    "expire_time": ms(s.expire_time),
                    "created_by": s.created_by,
                    "created_time": ms(s.create_time),
                    "updated_time": ms(s.update_time),
                }
            )
        return sorted(rows, key=lambda r: r["full_name"])

    secrets, reason = try_part(_secrets, None)
    if reason:
        notes["secrets"] = reason
    for c in catalogs:
        c["schemas"] = len(c["schemas"]) if c.get("schemas") is not None else None

    # AI Gateway
    gateway: dict[str, Any] = {}
    parts = {
        "providers": (u.ai_gateway.list_model_provider_services, provider_summary),
        "models": (u.ai_gateway.list_model_services, model_service_summary),
        "mcp": (u.ai_gateway.list_mcp_services, mcp_summary),
    }
    for key, (fn, summary) in parts.items():
        rows, reason = try_part(lambda fn=fn, summary=summary: [service_row(s, summary(s)) for s in ctx.call(fn)], None)
        gateway[key] = sorted(rows, key=lambda r: r["full_name"]) if rows is not None else None
        if reason:
            notes[f"gateway_{key}"] = reason

    # Metastore objects
    def _locations() -> list[dict[str, Any]]:
        return [
            {
                "name": x.name,
                "url": x.url,
                "credential": x.credential_name,
                "isolation": as_text(x.isolation_mode) or "OPEN",
                "read_only": bool(x.read_only),
                "owner": x.owner,
                "comment": x.comment,
            }
            for x in ctx.call(u.external_locations.list, include_browse=True)
        ]

    def _storage_credentials() -> list[dict[str, Any]]:
        return [
            {
                "name": x.name,
                "identity": cloud_identity(x),
                "isolation": as_text(x.isolation_mode) or "OPEN",
                "read_only": bool(x.read_only),
                "owner": x.owner,
                "comment": x.comment,
            }
            for x in ctx.call(u.storage_credentials.list)
        ]

    def _service_credentials() -> list[dict[str, Any]]:
        return [
            {
                "name": x.name,
                "identity": cloud_identity(x),
                "isolation": as_text(x.isolation_mode) or "OPEN",
                "owner": x.owner,
                "comment": x.comment,
            }
            for x in ctx.call(u.credentials.list_credentials)
            if as_text(x.purpose) == "SERVICE"
        ]

    def _connections() -> list[dict[str, Any]]:
        # Options can hold external system settings, so the page gets the type and URL only.
        return [
            {"name": x.name, "type": as_text(x.connection_type), "url": x.url, "owner": x.owner, "comment": x.comment}
            for x in ctx.call(u.connections.list)
        ]

    def _shares() -> list[dict[str, Any]]:
        return [
            {"name": x.name, "objects": len(x.objects or []), "owner": x.owner, "comment": x.comment}
            for x in ctx.call(u.shares.list_shares)
        ]

    def _recipients() -> list[dict[str, Any]]:
        # Never copies activation links or tokens.
        return [
            {
                "name": x.name,
                "type": as_text(x.authentication_type),
                "ip_access_list": bool(x.ip_access_list and x.ip_access_list.allowed_ip_addresses),
                "owner": x.owner,
                "comment": x.comment,
            }
            for x in ctx.call(u.recipients.list)
        ]

    readers = {
        "external_locations": _locations,
        "storage_credentials": _storage_credentials,
        "service_credentials": _service_credentials,
        "connections": _connections,
        "shares": _shares,
        "recipients": _recipients,
    }
    if uc_sql.enabled():
        # Apps cannot read these through the API as the user. Connections stay on the API (catalog.connections).
        readers |= {
            "external_locations": lambda: ctx.call(uc_sql.external_locations, u),
            "storage_credentials": lambda: ctx.call(uc_sql.credentials, u, "STORAGE"),
            "service_credentials": lambda: ctx.call(uc_sql.credentials, u, "SERVICE"),
            "shares": lambda: ctx.call(uc_sql.shares, u),
            "recipients": lambda: ctx.call(uc_sql.recipients, u),
        }
    metastore: dict[str, Any] = {}
    for key, fn in readers.items():
        rows, reason = try_part(fn, None)
        metastore[key] = sorted(rows, key=lambda r: r["name"] or "") if rows is not None else None
        if reason:
            notes[key] = reason

    return {
        "read_as": read_as,
        "workspace_id": workspace_id,
        "catalogs": catalogs,
        "models": models,
        "secrets": secrets,
        "gateway": gateway,
        "metastore": metastore,
        "notes": notes,
        "sql": uc_sql.enabled(),
    }
