"""Sample data mode only: failures on request, so that tests can check each no-access screen.

MOCK_FAIL=identity:admin,cost:grant makes these sections fail as on a workspace with no access.
The errors go through the same reason text as live errors. The Databricks texts here are samples.
"""

from __future__ import annotations

from databricks.sdk.errors import NotFound, PermissionDenied, Unauthenticated

from .readers.system_common import NO_WAREHOUSE, NO_WAREHOUSE_ACCESS, no_grant
from .safe import NO_CONSENT, SqlReadError

# Section to (tables, schemas) for a missing grant on system tables.
_TABLES = {
    "zerotrust": ("system.access.audit", "system.access"),
    "cost": ("system.billing.usage and system.billing.list_prices", "system.billing"),
}

KINDS = ("admin", "token", "scope", "grant", "warehouse", "warehouse_access", "signin", "timeout", "notfound")


def error_for(section: str, kind: str) -> Exception:
    """The error that a live read gives for this kind of failure."""
    if kind == "admin":
        return PermissionDenied("Only workspace admins can use this API")
    if kind == "token":
        return PermissionError(NO_CONSENT)
    if kind == "scope":
        return PermissionDenied("Provided OAuth token does not have required scopes: sql")
    if kind == "grant":
        tables, schemas = _TABLES.get(section, ("system.access.audit", "system.access"))
        return PermissionError(no_grant(tables, schemas))
    if kind == "warehouse":
        return PermissionError(NO_WAREHOUSE)
    if kind == "warehouse_access":
        return PermissionError(NO_WAREHOUSE_ACCESS)
    if kind == "signin":
        return Unauthenticated("Invalid access token")
    if kind == "timeout":
        return SqlReadError("The SQL warehouse did not answer in time. Try Refresh again in a minute")
    if kind == "notfound":
        return NotFound("Resource not found")
    return RuntimeError(kind)
