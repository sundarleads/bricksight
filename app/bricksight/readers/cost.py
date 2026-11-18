"""Cost section: cost of this workspace by tag, read as the logged-in user from system.billing.

Cost is usage times the list price. Discounts are not in the number.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .. import system_sql
from ..config import MAX_TAG_KEYS, get_settings
from ..progress import ReadContext
from .system_common import need_warehouse, read_table, reader_client, workspace_id


def months(now: datetime | None = None) -> list[str]:
    """This month and last month, as yyyy-MM."""
    now = now or datetime.now(tz=UTC)
    last = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    return [f"{now.year:04d}-{now.month:02d}", f"{last[0]:04d}-{last[1]:02d}"]


def cost_value(value: Any) -> float:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return 0.0


def read_cost(ctx: ReadContext, email: str | None) -> dict[str, Any]:
    need_warehouse()
    u = reader_client(ctx, email)
    ctx.plan(2)
    ws = workspace_id(ctx)
    keys = list(get_settings().cost_tag_keys)
    # Three tag slots in the SQL. An empty key finds no tag.
    slots = {f"k{i}": (keys[i] if i < len(keys) else "") for i in range(MAX_TAG_KEYS)}
    rows = read_table(
        ctx,
        u,
        system_sql.COST_ROWS,
        "system.billing.usage and system.billing.list_prices",
        "system.billing",
        "cost",
        ws=ws,
        **slots,
    )
    out = []
    currencies = set()
    for r in rows:
        if r.get("currency"):
            currencies.add(r["currency"])
        out.append(
            {
                "month": r.get("month"),
                "product": r.get("product") or "Other",
                "tags": {k: r.get(f"tag_{i}") for i, k in enumerate(keys)},
                "kind": r.get("kind") or "Other",
                "item": r.get("item"),
                "owner": r.get("owner"),
                "cost": cost_value(r.get("cost")),
            }
        )
    return {
        "workspace_id": ws,
        "tag_keys": keys,
        "months": months(),
        "currency": sorted(currencies)[0] if len(currencies) == 1 else ("USD" if not currencies else "mixed"),
        "rows": out,
        "notes": {},
    }
