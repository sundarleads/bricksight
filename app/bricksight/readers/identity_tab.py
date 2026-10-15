"""Identity section: service principals with secrets, groups with members, users (spec FR-08)."""

from __future__ import annotations

from typing import Any

from ..client import get_client
from ..progress import ReadContext
from ..safe import reason_for
from .common import is_system_group, ref_type, shown_groups

SP_ATTRS = "id,applicationId,displayName,active,groups,entitlements"
USER_ATTRS = "id,userName,displayName,active,groups,entitlements"
GROUP_ATTRS = "id,displayName,members,entitlements"


def _names(values: list[Any] | None, attr: str = "display") -> list[str]:
    return shown_groups(sorted(getattr(v, attr) for v in (values or []) if getattr(v, attr, None)))


def read_identity(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    ctx.plan(3)
    sps = ctx.call(w.service_principals.list, attributes=SP_ATTRS)
    users = ctx.call(w.users.list, attributes=USER_ATTRS)
    groups = ctx.call(w.groups.list, attributes=GROUP_ATTRS)

    # One secrets call for each service principal, in parallel. The call takes the SCIM id.
    ctx.plan(len(sps))

    def secrets_of(sp: Any) -> dict[str, Any]:
        try:
            items = ctx.call(w.service_principal_secrets_proxy.list, sp.id)
        except Exception as err:  # noqa: BLE001 - one SP must not stop the section
            return {"available": False, "reason": reason_for(err), "items": []}
        # Metadata only. secret_hash is dropped.
        return {
            "available": True,
            "reason": None,
            "items": [
                {"id": s.id, "create_time": _ms(s.create_time), "expire_time": _ms(s.expire_time), "status": s.status}
                for s in items
            ],
        }

    secrets = ctx.map(secrets_of, sps)

    # Some workspaces leave out members and groups in list calls. Then read each record, in parallel.
    if groups and all(g.members is None for g in groups):
        ctx.plan(len(groups))
        groups = ctx.map(lambda g: ctx.call(w.groups.get, g.id), groups)
    if users and all(u.groups is None for u in users):
        ctx.plan(len(users))
        users = ctx.map(lambda u: ctx.call(w.users.get, u.id), users)

    user_by_id = {u.id: u.user_name for u in users}
    sp_by_id = {s.id: s.application_id for s in sps}

    def member(m: Any) -> dict[str, str]:
        kind = ref_type(m.ref, m.type)
        if kind == "user":
            return {"type": kind, "name": user_by_id.get(m.value, m.display or m.value)}
        if kind == "service_principal":
            return {"type": kind, "name": sp_by_id.get(m.value, m.display or m.value)}
        return {"type": kind, "name": m.display or m.value}

    return {
        "service_principals": [
            {
                "id": sp.id,
                "application_id": sp.application_id,
                "display_name": sp.display_name or sp.application_id,
                "active": sp.active is not False,
                "groups": _names(sp.groups),
                "entitlements": _names(sp.entitlements, "value"),
                "secrets": sec["items"],
                "secrets_available": sec["available"],
                "secrets_reason": sec["reason"],
            }
            for sp, sec in zip(sps, secrets, strict=True)
        ],
        "hidden_system_groups": sum(1 for g in groups if is_system_group(g.display_name)),
        "groups": [
            {
                "id": g.id,
                "display_name": g.display_name,
                "members": [member(m) for m in (g.members or [])],
                "entitlements": _names(g.entitlements, "value"),
            }
            for g in groups
            if not is_system_group(g.display_name)
        ],
        "users": [
            {
                "id": u.id,
                "user_name": u.user_name,
                "display_name": u.display_name or u.user_name,
                "active": u.active is not False,
                "groups": _names(u.groups),
                "entitlements": _names(u.entitlements, "value"),
            }
            for u in users
        ],
    }


def _ms(value: Any) -> int | None:
    """Service principal secret time (ISO text) to epoch milliseconds."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    from datetime import datetime

    return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
