// Counts for the Zero Trust and Cost tabs and their security checks. The browser counts from the loaded data.

import type { CostData, CostRow, IdentityData, ZeroTrustData, ZeroTrustEvent } from "@/lib/types";

const DAY_MS = 86_400_000;

/** Events of one rule in the last `days` days. */
export function eventsIn(zt: ZeroTrustData, rule: string, days: number, nowMs = Date.now()): ZeroTrustEvent[] {
  const from = nowMs - days * DAY_MS;
  return zt.events.filter((e) => e.rule === rule && (e.event_time ?? 0) >= from);
}

/** Active users with no successful login in the last 90 days. null: the logins were not read. */
export function inactiveUsers(zt: ZeroTrustData, identity: IdentityData): string[] | null {
  if (!zt.logins) return null;
  const seen = new Set(zt.logins.map((l) => l.user.toLowerCase()));
  return identity.users
    .filter((u) => u.active && !seen.has(u.user_name.toLowerCase()))
    .map((u) => u.user_name)
    .sort();
}

/** The tag value of a row, or null when the row has no tag with this key. */
export function tagValue(row: CostRow, key: string): string | null {
  const v = row.tags[key];
  return v && v.trim() ? v : null;
}

export function monthRows(cost: CostData, month: string): CostRow[] {
  return cost.rows.filter((r) => r.month === month);
}

export function total(rows: CostRow[]): number {
  return rows.reduce((a, r) => a + r.cost, 0);
}

/** Cost with no value for the tag key, in the month. */
export function untagged(cost: CostData, month: string, key: string): CostRow[] {
  return monthRows(cost, month).filter((r) => !tagValue(r, key));
}

/** "$1,240" for USD, "1,240 EUR" for another currency. */
export function money(value: number, currency: string): string {
  const n = Math.round(value).toLocaleString("en-GB");
  return currency === "USD" ? `$${n}` : `${n} ${currency}`;
}

/** "2026-10" to "October 2026". */
export function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  if (!y || !m) return month;
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
}

const PRODUCTS: Record<string, string> = {
  JOBS: "Jobs",
  SQL: "SQL",
  ALL_PURPOSE: "All-purpose compute",
  INTERACTIVE: "Serverless notebooks",
  MODEL_SERVING: "Model serving",
  APPS: "Apps",
  DLT: "Pipelines",
  VECTOR_SEARCH: "AI Search",
  DATABASE: "Lakebase",
  AI_GATEWAY: "AI Gateway",
};

/** billing_origin_product to a plain name, for example ALL_PURPOSE to "All-purpose compute". */
export function productName(value: string): string {
  if (PRODUCTS[value]) return PRODUCTS[value];
  const text = value.toLowerCase().replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
