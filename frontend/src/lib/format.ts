const DAY_MS = 86_400_000;

// Short names that people know. Intl gives "GMT+8" for most Asian zones.
const ZONE_NAMES: Record<string, string> = {
  UTC: "UTC",
  "Asia/Singapore": "SGT",
  "Asia/Kuala_Lumpur": "MYT",
  "Asia/Jakarta": "WIB",
  "Asia/Bangkok": "ICT",
  "Asia/Ho_Chi_Minh": "ICT",
  "Asia/Manila": "PHT",
  "Asia/Seoul": "KST",
  "Asia/Tokyo": "JST",
};

/** A valid IANA zone, or UTC when the value is not valid. */
export function safeZone(zone: string | undefined | null): string {
  if (!zone) return "UTC";
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone: zone });
    return zone;
  } catch {
    return "UTC";
  }
}

export function zoneName(zone: string): string {
  if (ZONE_NAMES[zone]) return ZONE_NAMES[zone];
  const part = new Intl.DateTimeFormat("en-GB", { timeZone: zone, timeZoneName: "short" })
    .formatToParts(new Date())
    .find((p) => p.type === "timeZoneName");
  return part?.value ?? zone;
}

/** "10:42:05 SGT" in the chosen time zone. */
export function clock(epochSeconds: number, zone: string): string {
  const time = new Date(epochSeconds * 1000).toLocaleTimeString("en-GB", { hour12: false, timeZone: zone });
  return `${time} ${zoneName(zone)}`;
}

/** "14 Oct 2026, 02:00 SGT" in the chosen time zone. */
export function dateTime(epochMs: number, zone: string): string {
  const text = new Date(epochMs).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: zone,
  });
  return `${text} ${zoneName(zone)}`;
}

/** "3 Mar 2026" in the chosen time zone. */
export function day(epochMs: number, zone: string): string {
  return new Date(epochMs).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: zone });
}

/** "just now", "1 min ago", "12 min ago", "2 h ago". */
export function ago(epochSeconds: number, nowMs = Date.now()): string {
  const mins = Math.floor((nowMs - epochSeconds * 1000) / 60_000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  return `${Math.floor(mins / 60)} h ago`;
}

/** Whole days from now to an epoch-ms time. Negative is in the past. */
export function daysUntil(epochMs: number, nowMs = Date.now()): number {
  return Math.floor((epochMs - nowMs) / DAY_MS);
}

/** Whole days from an epoch-ms time to now. */
export function daysSince(epochMs: number, nowMs = Date.now()): number {
  return Math.floor((nowMs - epochMs) / DAY_MS);
}

const ENTITLEMENTS: Record<string, string> = {
  "workspace-access": "Workspace access",
  "workspace-consume": "Consumer access",
  "databricks-sql-access": "SQL access",
  "allow-cluster-create": "Create cluster",
  "allow-instance-pool-create": "Create pool",
};

export function entitlementLabel(value: string): string {
  return ENTITLEMENTS[value] ?? value;
}

/** Entitlement labels in a fixed, natural order: workspace, SQL, cluster, pool. */
export function entitlementList(values: string[]): string {
  const order = Object.keys(ENTITLEMENTS);
  return [...values]
    .sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99))
    .map(entitlementLabel)
    .join(", ");
}

/** "Alex Tan" to "AT". */
export function initials(name: string): string {
  const parts = name.replace(/[^A-Za-z ]/g, " ").trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase() || "?";
}

/** "1 token", "3 tokens". */
export function plural(n: number, word: string, many = `${word}s`): string {
  return `${n} ${n === 1 ? word : many}`;
}
