"""Secrets section: secret scopes with key counts and access lists, personal tokens (spec FR-11, R3).

Metadata only. The app never reads a secret value or a token value.
"""

from __future__ import annotations

from typing import Any

from ..client import get_client
from ..progress import ReadContext
from ..safe import PartsReadError, as_text, reason_for, try_part
from .common import no_expiry


def read_secrets(ctx: ReadContext, _email: str | None) -> dict[str, Any]:
    w = get_client()
    ctx.plan(2)
    # Two parts, so that one failure does not hide the other.
    scopes, scopes_reason = try_part(lambda: ctx.call(w.secrets.list_scopes), None)
    tokens, tokens_reason = try_part(lambda: ctx.call(w.token_management.list), None)
    if scopes is None and tokens is None:
        raise PartsReadError(f"Secret scopes: {scopes_reason}. Tokens: {tokens_reason}")
    scopes = scopes or []

    # Two calls for each scope: key names (count only) and the access list.
    ctx.plan(2 * len(scopes))

    def scope_row(s: Any) -> dict[str, Any]:
        row: dict[str, Any] = {"name": s.name, "backend": as_text(s.backend_type), "keys": None, "acl": [], "reason": None}
        try:
            row["keys"] = len(ctx.call(w.secrets.list_secrets, s.name))
            row["acl"] = [
                {"principal": a.principal, "permission": as_text(a.permission)} for a in ctx.call(w.secrets.list_acls, s.name)
            ]
        except Exception as err:  # noqa: BLE001 - one scope must not stop the section
            row["reason"] = reason_for(err)
        return row

    return {
        "scopes_available": scopes_reason is None,
        "scopes_reason": scopes_reason,
        "tokens_available": tokens is not None,
        "tokens_reason": tokens_reason,
        "scopes": ctx.map(scope_row, scopes),
        "tokens": [
            {
                "token_id": t.token_id,
                "owner": t.created_by_username,
                "comment": t.comment,
                "creation_time": t.creation_time,
                "expiry_time": no_expiry(t.expiry_time),
                "last_used_day": t.last_used_day,
            }
            for t in (tokens or [])
        ],
    }
