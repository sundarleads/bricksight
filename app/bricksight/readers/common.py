"""Small helpers that the readers share."""

from __future__ import annotations

import re
from typing import Any

from ..safe import as_text

# Permission levels from strongest to weakest.
_LEVELS = [
    "IS_OWNER",
    "CAN_MANAGE",
    "CAN_RESTART",
    "CAN_ATTACH_TO",
    "CAN_MONITOR",
    "CAN_USE",
    "CAN_QUERY",
    "CAN_VIEW",
]


def acl_rows(acl: list[Any] | None) -> list[dict[str, Any]]:
    """ACL to rows (principal, type, level, inherited). Keeps the strongest level of each principal."""
    rows = []
    for item in acl or []:
        if item.group_name:
            principal, kind = item.group_name, "group"
        elif item.service_principal_name:
            principal, kind = item.service_principal_name, "service_principal"
        else:
            principal, kind = item.user_name, "user"
        perms = item.all_permissions or []
        levels = [as_text(p.permission_level) for p in perms if p.permission_level]
        level = min(levels, key=lambda v: _LEVELS.index(v) if v in _LEVELS else 99) if levels else None
        inherited = bool(perms) and all(p.inherited for p in perms)
        if principal and level:
            rows.append({"principal": principal, "type": kind, "level": level, "inherited": inherited})
    return rows


def ref_type(ref: str | None, fallback: str | None = None) -> str:
    """SCIM member $ref, for example "Groups/9", to a member type."""
    text = (ref or fallback or "").lower()
    if text.startswith("group"):
        return "group"
    if text.startswith("serviceprincipal") or "serviceprincipal" in text:
        return "service_principal"
    return "user"


def no_expiry(value: int | None) -> int | None:
    """Token expiry. Empty, zero or negative means no expiry."""
    return value if value and value > 0 else None


# Groups that Databricks creates, for example "users-clone-... (created by Databricks)".
# The page hides them. Role checks still use all groups.
_SYSTEM_GROUP = re.compile(r"\(created by databricks\)\s*$", re.IGNORECASE)


def is_system_group(name: str | None) -> bool:
    return bool(name and _SYSTEM_GROUP.search(name))


def shown_groups(names: list[str]) -> list[str]:
    return [n for n in names if not is_system_group(n)]
