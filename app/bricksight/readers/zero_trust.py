"""Zero Trust section: audit events of this workspace, read as the logged-in user from system.access.audit.

Bricksight only reads. The alerts are SQL alerts that an admin makes from the files in app/alerts/zero-trust.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from .. import system_sql
from ..client import get_client
from ..progress import ReadContext
from ..safe import as_text, try_part
from .system_common import need_warehouse, number, read_table, reader_client, workspace_id

# Rule list. "audience" is the default team for the alert of the rule.
RULES: list[dict[str, str]] = [
    {
        "id": "ZT01",
        "name": "Failed logins",
        "level": "high",
        "audience": "Security operations",
        "what": "Logins that failed with status 401 or 403.",
        "fix": "Check with the user. If the user did not try to log in, block the account and review the IP address.",
    },
    {
        "id": "ZT02",
        "name": "Login from a new IP address",
        "level": "medium",
        "audience": "Security team",
        "what": "A browser login from an IP address that the user did not use in the 90 days before.",
        "fix": "Confirm the login with the user. Add an IP access list if logins must come from known networks.",
    },
    {
        "id": "ZT03",
        "name": "Personal token created",
        "level": "medium",
        "audience": "Platform team",
        "what": "A personal access token was made.",
        "fix": "Use a service principal with OAuth for automation. Set a maximum token lifetime.",
    },
    {
        "id": "ZT04",
        "name": "Admin rights given",
        "level": "high",
        "audience": "Security team",
        "what": "A user or service principal was added to the admins group.",
        "fix": "Confirm that the change was approved. Remove the admin right if it is not needed.",
    },
    {
        "id": "ZT05",
        "name": "Grants changed on data",
        "level": "medium",
        "audience": "Data owners",
        "what": "Unity Catalog grants were changed.",
        "fix": "Confirm that the data owner approved the grant. Grant to groups, not to persons.",
    },
    {
        "id": "ZT06",
        "name": "Results downloaded",
        "level": "low",
        "audience": "Security team",
        "what": "Query or notebook results were downloaded.",
        "fix": "Turn off result downloads in the workspace settings if data must stay in the platform.",
    },
    {
        "id": "ZT07",
        "name": "Token used from a new IP address",
        "level": "high",
        "audience": "Security operations",
        "what": "A token login from an IP address that the user did not use in the 90 days before.",
        "fix": "Confirm that the token is still needed and safe. Revoke it if the IP address is not known.",
    },
    {
        "id": "ZT08",
        "name": "IP access list changed",
        "level": "high",
        "audience": "Security team",
        "what": "An IP access list was made, changed or deleted.",
        "fix": "Confirm that the change was approved.",
    },
    {
        "id": "ZT09",
        "name": "Users with no login for 90 days",
        "level": "medium",
        "audience": "Platform team",
        "what": "Active users with no successful login in the last 90 days.",
        "fix": "Remove the user from the workspace, or disable the user, if the access is not needed.",
    },
]

# A Bricksight alert name starts with the rule ID, for example "ZT01 Failed logins".
_ALERT_NAME = re.compile(r"^(ZT\d{2})\b")


def token_expiry(value: str | None) -> str:
    """The tokenExpirationTime request parameter (epoch milliseconds) to plain text."""
    ms = number(value)
    if ms is None or ms <= 0:
        return "No expiry"
    return "Expires " + datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d")


def event_row(r: dict[str, Any]) -> dict[str, Any]:
    detail = r.get("detail")
    if r.get("rule") == "ZT03":
        detail = token_expiry(detail)
    elif r.get("rule") == "ZT01" and detail:
        detail = f"Status {detail}"
    return {
        "rule": r.get("rule"),
        "event_time": number(r.get("event_time")),
        "user": r.get("who"),
        "ip": r.get("ip"),
        "action": r.get("action"),
        "detail": detail,
    }


def alert_rows(ctx: ReadContext) -> list[dict[str, Any]]:
    """The SQL alerts whose name starts with a rule ID. Read as the app service principal (workspace admin)."""
    w = get_client()
    names, _ = try_part(lambda: {d.id: d.display_name for d in ctx.call(w.notification_destinations.list)}, {})
    rows = []
    for a in ctx.call(w.alerts_v2.list_alerts):
        match = _ALERT_NAME.match(a.display_name or "")
        if not match or as_text(a.lifecycle_state) == "DELETED":
            continue
        subs = a.evaluation.notification.subscriptions if a.evaluation and a.evaluation.notification else None
        run_as = a.effective_run_as or a.run_as
        rows.append(
            {
                "rule": match.group(1),
                "name": a.display_name,
                "state": as_text(a.evaluation.state) if a.evaluation else None,
                "paused": as_text(a.schedule.pause_status) == "PAUSED" if a.schedule else False,
                "schedule": a.schedule.quartz_cron_schedule if a.schedule else None,
                "run_as": (run_as.user_name or run_as.service_principal_name) if run_as else a.run_as_user_name,
                "owner": a.owner_user_name,
                "sends_to": [s.user_email or names.get(s.destination_id or "", "A notification destination") for s in subs or []],
            }
        )
    return sorted(rows, key=lambda r: r["name"] or "")


def read_zerotrust(ctx: ReadContext, email: str | None) -> dict[str, Any]:
    need_warehouse()
    u = reader_client(ctx, email)
    ctx.plan(5)
    ws = workspace_id(ctx)
    table, schema = "system.access.audit", "system.access"
    events = read_table(ctx, u, system_sql.ZERO_TRUST_EVENTS, table, schema, "zero_trust", ws=ws)
    notes: dict[str, str] = {}
    logins, reason = try_part(lambda: read_table(ctx, u, system_sql.ZERO_TRUST_LOGINS, table, schema, "zero_trust", ws=ws), None)
    if reason:
        notes["logins"] = reason
    alerts, reason = try_part(lambda: alert_rows(ctx), None)
    if reason:
        notes["alerts"] = reason
    return {
        "workspace_id": ws,
        "rules": RULES,
        "events": [event_row(r) for r in events],
        "logins": None
        if logins is None
        else [{"user": r["who"], "last_login_time": number(r["last_login"])} for r in logins if r.get("who")],
        "alerts": alerts,
        "notes": notes,
    }
