"""Me section: the logged-in admin (spec FR-02, FR-03)."""

from __future__ import annotations

import base64
import json
from typing import Any

from ..client import get_client, user_client
from ..progress import ReadContext
from ..safe import as_text, try_part
from .common import shown_groups


def token_scopes(token: str) -> str:
    """Scope names in an OAuth token, never the token. No signature check: the names are for a note only."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        scope = claims.get("scope") or claims.get("scp") or ""
        return " ".join(scope) if isinstance(scope, list) else str(scope) or "none in the token"
    except (IndexError, ValueError):
        return "not readable (the token is not a JWT)"


def read_me(ctx: ReadContext, email: str | None) -> dict[str, Any]:
    w = get_client()
    ctx.plan(6)
    if not email:
        # Laptop only: no header and no DEV_USER_EMAIL, so use the CLI user.
        email = ctx.call(w.current_user.me).user_name.lower()

    users = ctx.call(
        w.users.list,
        filter=f'userName eq "{email}"',
        attributes="id,userName,displayName,groups,entitlements",
    )
    if not users:
        raise LookupError("The logged-in user is not in this workspace")
    # The list call does not always return groups and entitlements, so read the user record.
    user = ctx.call(w.users.get, users[0].id)
    all_groups = sorted(g.display for g in (user.groups or []) if g.display)
    groups = shown_groups(all_groups)
    entitlements = sorted(e.value for e in (user.entitlements or []) if e.value)
    principals = {email, *all_groups}
    notes: list[str] = []

    summary, reason = try_part(lambda: ctx.call(w.metastores.summary), None)
    if reason:
        notes.append(f"Metastore: {reason}")
    metastore_admin = bool(summary and summary.owner in principals) if summary else None

    # Unity Catalog answers for the caller only, so read catalog items as the logged-in user.
    token = ctx.run.user_token
    u = user_client(token) if token else None
    if u is None:
        notes.append("Catalog items: the app did not get your user token (user authorisation)")
    else:
        # Show the identity of the user token. iam.current-user:read is a default scope.
        who, reason = try_part(lambda: ctx.call(u.current_user.me).user_name, None)
        notes.append(f"Catalog items read as: {who}" if who else f"User token check: {reason}")
        notes.append(f"User token scopes: {token_scopes(token)}")

    can_create_catalogs = None
    if u is not None and summary and summary.metastore_id:

        def _create_catalog() -> bool:
            result = ctx.call(u.grants.get_effective, "metastore", summary.metastore_id, principal=email)
            for assignment in result.privilege_assignments or []:
                for priv in assignment.privileges or []:
                    if as_text(priv.privilege) == "CREATE_CATALOG":
                        return True
            return False

        can_create_catalogs, reason = try_part(_create_catalog, None)
        if reason:
            notes.append(f"Catalog rights: {reason}")

    catalogs_owned = None
    if u is not None:
        catalogs, reason = try_part(lambda: ctx.call(u.catalogs.list), None)
        if reason:
            notes.append(f"Catalogs: {reason}")
        else:
            catalogs_owned = sum(1 for c in catalogs if c.owner in principals)

    tokens, reason = try_part(lambda: ctx.call(w.token_management.list, created_by_username=email), [])
    if reason:
        notes.append(f"Tokens: {reason}")

    display_name = user.display_name or email.split("@")[0]
    return {
        "user_name": email,
        "display_name": display_name,
        "first_name": display_name.split()[0] if display_name else email,
        "groups": groups,
        "entitlements": entitlements,
        "roles": {
            "workspace_admin": "admins" in all_groups,
            "metastore_admin": metastore_admin,
            "can_create_catalogs": can_create_catalogs,
        },
        "catalogs_owned": catalogs_owned,
        # Metadata only. TokenInfo has no token value.
        "tokens": [{"comment": t.comment, "expiry_time": t.expiry_time} for t in tokens],
        "notes": notes,
    }
