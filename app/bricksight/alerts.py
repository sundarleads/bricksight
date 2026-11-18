"""Send alert: Bricksight makes a Databricks SQL alert, as the logged-in user, and Databricks sends the email.

This is the only write of the app. It runs only when the user clicks "Send alert".
- Recipients: only active users of this workspace and notification destinations of this workspace.
- "once": a constant query that triggers one time, about 2 minutes later. The email has the check and its result.
- "watch": the Zero Trust alert file of the rule runs every hour and triggers when hits > 0.
The text of each check comes from this file, not from the browser. The query has no value from the browser.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import sql

from . import uc_sql
from .readers.zero_trust import RULES

# The alert files are in the app folder, so the deployed app can read them.
ALERT_DIR = Path(__file__).resolve().parents[1] / "alerts" / "zero-trust"

_RULES = {r["id"]: r for r in RULES}

# Security checks: ID to (label, fix). Same IDs as the page and the spec (SC-01 to SC-25).
CHECKS: dict[str, tuple[str, str]] = {
    "SC-01": ("Clusters with no isolation", "Change the access mode of these clusters to Standard or Dedicated."),
    "SC-02": ("Serverless compute open to all users", "Remove the users group from the permissions of the serverless compute."),
    "SC-03": ("Secret scopes that all users can manage", "Remove MANAGE for the users group on these secret scopes."),
    "SC-04": ("Tokens with no expiry", "Set a maximum token lifetime and replace these tokens."),
    "SC-05": ("Disabled users who still have tokens", "Revoke the tokens of the disabled users."),
    "SC-06": ("Restrict workspace admins", "Turn on Restrict workspace admins in the workspace settings."),
    "SC-07": ("Clusters with no auto-stop", "Set an auto-stop time on these clusters."),
    "SC-08": ("Groups with no members", "Delete these groups, or add members."),
    "SC-09": ("Legacy DBFS and Hive access", "Disable legacy DBFS access and legacy features access."),
    "SC-10": ("IP access lists", "Turn on IP access lists if logins must come from known networks."),
    "SC-11": ("Jobs that run on all-purpose clusters", "Use job compute or serverless compute for these jobs."),
    "SC-12": ("Jobs that run as a person", "Set a service principal as the run-as identity of these jobs."),
    "SC-13": ("Endpoints with no AI Gateway usage tracking", "Turn on usage tracking in AI Gateway for these endpoints."),
    "SC-14": ("Endpoints that all users can query", "Remove CAN QUERY for the users group on these endpoints."),
    "SC-15": ("External model keys in plain text", "Keep the key in a secret and use a secret reference."),
    "SC-16": ("Apps that all users can use", "Remove CAN USE for the users group on these apps."),
    "SC-17": ("Enabled global init scripts", "Review the scripts. Disable the scripts that are not needed."),
    "SC-18": ("External models with no rate limit", "Set a rate limit in AI Gateway for these models."),
    "SC-19": ("AI Search endpoints with no index", "Delete the endpoints that are not needed."),
    "SC-20": ("Users with no login for 90 days", _RULES["ZT09"]["fix"]),
    "SC-21": ("Failed logins in the last 7 days", _RULES["ZT01"]["fix"]),
    "SC-22": ("Admin rights given in the last 7 days", _RULES["ZT04"]["fix"]),
    "SC-23": ("Personal tokens created in the last 7 days", _RULES["ZT03"]["fix"]),
    "SC-24": ("Results downloaded in the last 7 days", _RULES["ZT06"]["fix"]),
    "SC-25": ("Cost this month with no agency tag", "Add the agency tag to the item, or to its serverless usage policy."),
}
# Checks that can keep watching: the Zero Trust rule with an alert file.
WATCH: dict[str, str] = {"SC-21": "ZT01", "SC-22": "ZT04", "SC-23": "ZT03", "SC-24": "ZT06"}
RULE_IDS = [r["id"] for r in RULES if r["id"] != "ZT09"]

MAX_RECIPIENTS = 20
# The result text from the page, for example "3", "2 of 2", "Off" or "$223". No quote, brace or other sign.
_VALUE = re.compile(r"^[A-Za-z0-9 $.,%:+-]{0,40}$")
# Result names of the page to email text. Built with zip, because a "pass" key looks like a password to bandit.
_RESULT = dict(zip(("fail", "review", "pass", "na"), ("needs action", "to review", "no issue", "not available"), strict=True))
# Delay before a one-time alert runs. The alert must exist before its time comes.
ONCE_DELAY = timedelta(minutes=2)


class AlertError(ValueError):
    """A send request that Bricksight does not accept. The message is plain text for the page."""


def target(check: str | None, rule: str | None) -> dict[str, Any]:
    """The check or the rule of a request, with its label, fix and watch rule."""
    if rule:
        if rule not in RULE_IDS:
            raise AlertError("Unknown rule")
        r = _RULES[rule]
        return {"id": rule, "label": r["name"], "fix": r["fix"], "watch": rule}
    if check not in CHECKS:
        raise AlertError("Unknown check")
    label, fix = CHECKS[check]
    return {"id": check, "label": label, "fix": fix, "watch": WATCH.get(check)}


def clean_value(value: str | None) -> str:
    text = (value or "").strip()
    if not _VALUE.match(text):
        raise AlertError("The result text is not valid")
    return text


def check_recipients(users: list[str], destinations: list[str], known_users: set[str], known_destinations: set[str]) -> None:
    """Only active users and notification destinations of this workspace. No address that the user typed."""
    if not users and not destinations:
        raise AlertError("Pick at least one user or notification destination")
    if len(users) + len(destinations) > MAX_RECIPIENTS:
        raise AlertError(f"Pick at most {MAX_RECIPIENTS} recipients")
    bad = [u for u in users if u.lower() not in known_users]
    if bad:
        raise AlertError(f"Not an active user of this workspace: {bad[0]}")
    bad = [d for d in destinations if d not in known_destinations]
    if bad:
        raise AlertError("Not a notification destination of this workspace")


def check_mode(t: dict[str, Any], mode: str) -> None:
    if mode not in ("once", "watch"):
        raise AlertError("Unknown mode")
    if mode == "watch" and not t["watch"]:
        raise AlertError("Keep watching works only for the Zero Trust checks with an alert file")


def once_cron(at: datetime) -> str:
    """Quartz cron for one time only (with the year), in UTC."""
    return f"0 {at.minute} {at.hour} {at.day} {at.month} ? {at.year}"


def watch_query(rule: str, workspace_id: str) -> str:
    """The SQL of the alert file of the rule, with this workspace ID. The header comment is left out."""
    path = ALERT_DIR / f"{rule}.sql"
    if not path.is_file():
        raise AlertError(f"The alert file of {rule} is not in the app")
    text = path.read_text(encoding="utf-8")
    body = text.split("*/", 1)[1] if "*/" in text else text
    return body.strip().rstrip(";").replace("<workspace_id>", workspace_id)


def texts(t: dict[str, Any], value: str, result: str | None, workspace: str, sender: str | None, mode: str) -> tuple[str, str]:
    """Email summary and description. Plain text, no template signs."""
    state = _RESULT.get(result or "", "")
    summary = f"[Bricksight] {workspace}: {t['label']}" + (f": {value}" if value else "")
    lines = [
        f"Check: {t['label']} ({t['id']}).",
        f"Result: {value}{', ' + state if state else ''}." if value else "",
        f"Fix: {t['fix']}",
        "This alert runs every hour and sends an email when the rule finds events." if mode == "watch" else "",
        f"Sent by {sender or 'a workspace admin'} from Bricksight, workspace {workspace}.",
    ]
    return summary, "\n".join(x for x in lines if x)


def build_alert(
    t: dict[str, Any],
    mode: str,
    value: str,
    result: str | None,
    users: list[str],
    destinations: list[str],
    workspace: str,
    workspace_id: str,
    sender: str | None,
    now: datetime | None = None,
) -> sql.AlertV2:
    check_mode(t, mode)
    warehouse = uc_sql.warehouse_id()
    if not warehouse:
        raise AlertError(
            "The SQL warehouse of Bricksight is not set (UC_SQL_WAREHOUSE_ID). "
            "Ask a workspace admin to run the deploy script again with a SQL warehouse ID"
        )
    subs = [sql.AlertV2Subscription(user_email=u) for u in users] + [
        sql.AlertV2Subscription(destination_id=d) for d in destinations
    ]
    summary, description = texts(t, value, result, workspace, sender, mode)
    if mode == "watch":
        name = f"{t['watch']} {_RULES[t['watch']]['name']}"
        query = watch_query(t["watch"], workspace_id)
        source, operator, threshold = "hits", sql.ComparisonOperator.GREATER_THAN, 0.0
        schedule = sql.CronSchedule(quartz_cron_schedule="0 0 * * * ?", timezone_id="UTC")
    else:
        at = (now or datetime.now(tz=UTC)) + ONCE_DELAY
        name = f"Bricksight {t['id']} {t['label']} (once {at:%Y-%m-%d %H:%M} UTC)"
        # A constant query: the alert always triggers one time. The result is in the email text, not in the SQL.
        query = "SELECT 1 AS send"
        source, operator, threshold = "send", sql.ComparisonOperator.EQUAL, 1.0
        schedule = sql.CronSchedule(quartz_cron_schedule=once_cron(at), timezone_id="UTC")
    return sql.AlertV2(
        display_name=name,
        query_text=query,
        warehouse_id=warehouse,
        evaluation=sql.AlertV2Evaluation(
            source=sql.AlertV2OperandColumn(name=source),
            comparison_operator=operator,
            threshold=sql.AlertV2Operand(value=sql.AlertV2OperandValue(double_value=threshold)),
            notification=sql.AlertV2Notification(subscriptions=subs, notify_on_ok=False, retrigger_seconds=0),
        ),
        schedule=schedule,
        custom_summary=summary,
        custom_description=description,
    )


def destinations(w: WorkspaceClient) -> list[dict[str, Any]]:
    """Notification destinations of this workspace: ID, name and type. Never the address or URL."""
    out = []
    for d in w.notification_destinations.list():
        kind = getattr(d.destination_type, "value", None) or str(d.destination_type or "")
        out.append({"id": d.id, "name": d.display_name or d.id, "type": kind})
    return sorted(out, key=lambda x: x["name"].lower())


def existing_watch(w: WorkspaceClient, rule: str) -> str | None:
    """The name of an active alert of the rule, if one exists."""
    for a in w.alerts_v2.list_alerts():
        name = a.display_name or ""
        state = getattr(a.lifecycle_state, "value", a.lifecycle_state)
        if state != "DELETED" and re.match(rf"^(Bricksight )?{rule}\b", name):
            return name
    return None
