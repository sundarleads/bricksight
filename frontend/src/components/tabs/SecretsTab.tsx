// Secrets tab: secret scopes, service principal secrets and personal tokens. Values are never read.
import { Explorer, PALETTES, type AnyView, type DetailTable, type View } from "@/components/explorer/Explorer";
import { Badge } from "@/components/ui/badge";
import { spNameMap } from "@/lib/access";
import { dateTime, daysSince, daysUntil, plural } from "@/lib/format";
import type { ScopeRow, SectionData, TokenRow } from "@/lib/types";

const palette = PALETTES.secrets;

const BACKENDS: Record<string, string> = { DATABRICKS: "Databricks", AZURE_KEYVAULT: "Azure Key Vault" };

/** Expiry badge: red at 30 days or less or no expiry, amber at 90 days or less, green after that. */
function expires(epochMs: number | null | undefined) {
  if (!epochMs) return <Badge tone="bad">No expiry</Badge>;
  const d = daysUntil(epochMs);
  if (d < 0) return <Badge tone="bad">Expired</Badge>;
  const text = d === 0 ? "Today" : `In ${plural(d, "day")}`;
  return <Badge tone={d <= 30 ? "bad" : d <= 90 ? "warn" : "ok"}>{text}</Badge>;
}

interface Owner {
  name: string;
  tokens: TokenRow[];
}

interface SpSecretItem {
  key: string;
  sp: string;
  id: string;
  create_time: number | null;
  expire_time: number | null;
}

export function SecretsTab({
  data,
  timeZone,
  unusedDays,
  onUnused,
}: {
  data: SectionData;
  timeZone: string;
  unusedDays: number;
  onUnused: (v: number) => void;
}) {
  const secrets = data.secrets!;
  const spNames = spNameMap(data.identity);
  const who = (name: string) => spNames.get(name) ?? name;
  const disabled = new Set((data.identity?.users ?? []).filter((u) => !u.active).map((u) => u.user_name.toLowerCase()));

  const scopesOk = secrets.scopes_available !== false;
  const keys = secrets.scopes.reduce((n, s) => n + (s.keys ?? 0), 0);
  const managers = (s: ScopeRow) => s.acl.filter((a) => a.permission === "MANAGE").map((a) => (a.principal === "users" ? "users (all users)" : who(a.principal)));
  const openToAll = (s: ScopeRow) => s.acl.some((a) => a.principal === "users" && a.permission === "MANAGE");
  const scopeView: View<ScopeRow> = {
    key: "scopes",
    label: "Secret scopes",
    count: scopesOk ? secrets.scopes.length : "Not known",
    sub: scopesOk ? `${plural(keys, "key")} in all` : "Not available",
    items: secrets.scopes,
    id: (s) => s.name,
    name: (s) => s.name,
    line: (s) => `${BACKENDS[s.backend] ?? s.backend}, ${s.keys === null ? "keys not known" : plural(s.keys, "key")}`,
    columns: [
      { label: "Scope", value: (s) => s.name },
      { label: "Backend", value: (s) => BACKENDS[s.backend] ?? s.backend },
      { label: "Keys", value: (s) => (s.keys === null ? "Not known" : s.keys) },
      {
        label: "Who can manage",
        value: (s) => (openToAll(s) ? <Badge tone="warn">{managers(s).join(", ")}</Badge> : managers(s).join(", ") || "Not known"),
      },
    ],
    details: [
      {
        title: "Access list",
        columns: ["Scope", "Principal", "Permission"],
        rows: (s) =>
          s.reason
            ? [[s.name, "Not available", s.reason]]
            : s.acl.map((a) => [s.name, a.principal === "users" ? "users (all users)" : who(a.principal), a.permission]),
        empty: "No access list.",
      },
    ],
    note: scopesOk
      ? "The page shows the number of keys and the access list. It never reads a secret value."
      : `Secret scopes are not available: ${secrets.scopes_reason ?? "the read failed"}.`,
    limit: 50,
    noun: "scopes",
    empty: scopesOk ? "No secret scopes." : "Not available.",
  };

  // Service principal secrets come from the Identity section.
  const spItems: SpSecretItem[] = (data.identity?.service_principals ?? []).flatMap((sp) =>
    sp.secrets.map((s) => ({ key: `${sp.id}:${s.id}`, sp: sp.display_name, id: s.id, create_time: s.create_time, expire_time: s.expire_time })),
  );
  const spSoon = spItems.filter((s) => s.expire_time && daysUntil(s.expire_time) <= 30).length;
  const spView: View<SpSecretItem> = {
    key: "sp-secrets",
    label: "SP secrets",
    count: data.identity ? spItems.length : "Not known",
    sub: data.identity ? (spSoon ? `${spSoon} expire in 30 days` : "None expire in 30 days") : "Read Identity first",
    items: spItems,
    id: (s) => s.key,
    name: (s) => `${s.sp} / ${s.id}`,
    line: (s) => {
      if (!s.expire_time) return "No expiry";
      const d = daysUntil(s.expire_time);
      return d < 0 ? "Expired" : `Expires in ${plural(d, "day")}`;
    },
    search: (s) => `${s.sp} ${s.id}`,
    columns: [
      { label: "Service principal", value: (s) => s.sp },
      { label: "Secret ID", value: (s) => <span className="font-mono text-xs">{s.id}</span> },
      { label: "Created", value: (s) => (s.create_time ? dateTime(s.create_time, timeZone) : "Not known") },
      { label: "Expires", value: (s) => expires(s.expire_time) },
    ],
    note: data.identity
      ? "OAuth secrets of service principals. The page shows the secret ID and dates only."
      : "This list comes from the Identity section, which is not read yet.",
    limit: 50,
    noun: "secrets",
    empty: "No service principal secrets.",
  };

  // Personal tokens, one list row for each owner.
  const tokensOk = secrets.tokens_available !== false;
  const notUsed = (t: TokenRow) => t.last_used_day === null || daysSince(t.last_used_day) >= unusedDays;
  const owners: Owner[] = [...new Set(secrets.tokens.map((t) => t.owner))]
    .sort((a, b) => who(a).localeCompare(who(b)))
    .map((name) => ({ name, tokens: secrets.tokens.filter((t) => t.owner === name) }));
  const lastUsed = (t: TokenRow) => {
    if (t.last_used_day === null) return <Badge tone="warn">Never</Badge>;
    const d = daysSince(t.last_used_day);
    const text = d <= 0 ? "Today" : `${plural(d, "day")} ago`;
    return d >= unusedDays ? <Badge tone="warn">{text}</Badge> : text;
  };
  const tokenRow = (o: Owner, t: TokenRow) => [who(o.name), t.comment || "No comment", dateTime(t.creation_time, timeZone), expires(t.expiry_time), lastUsed(t)];
  const tokens = (filter: (t: TokenRow) => boolean, title: string): DetailTable<Owner> => ({
    title,
    columns: ["User", "Comment", "Created", "Expires", "Last used"],
    rows: (o) => o.tokens.filter(filter).map((t) => tokenRow(o, t)),
    note: "The page never shows a token value.",
  });
  const count = (n: number, tone: "warn" | "bad") => (n ? <Badge tone={tone}>{n}</Badge> : "0");
  const ownerColumns = [
    { label: "User", value: (o: Owner) => who(o.name) },
    {
      label: "Status",
      value: (o: Owner) =>
        disabled.has(o.name.toLowerCase()) ? <Badge tone="bad">Disabled user</Badge> : spNames.has(o.name) ? "Service principal" : "Enabled",
    },
    { label: "Tokens", value: (o: Owner) => o.tokens.length },
    { label: `Not used ${unusedDays}+ days`, value: (o: Owner) => count(o.tokens.filter(notUsed).length, "warn") },
    { label: "No expiry", value: (o: Owner) => count(o.tokens.filter((t) => !t.expiry_time).length, "bad") },
    {
      label: "Expire in 30 days",
      value: (o: Owner) => count(o.tokens.filter((t) => t.expiry_time && daysUntil(t.expiry_time) <= 30).length, "bad"),
    },
  ];
  const slider = (
    <div
      className="mb-3.5 flex flex-wrap items-center gap-3 rounded-[10px] border px-3.5 py-2.5 text-[13px]"
      style={{ background: palette.soft, borderColor: palette.border, color: palette.text }}
    >
      <label htmlFor="unused-days" className="font-semibold">
        Not used for
      </label>
      <input
        id="unused-days"
        type="range"
        min={1}
        max={100}
        value={unusedDays}
        onChange={(e) => onUnused(Number(e.target.value))}
        className="w-full max-w-[260px]"
        style={{ accentColor: palette.main }}
      />
      <span className="min-w-[70px] font-semibold">{unusedDays}+ days</span>
      <span className="text-xs text-muted">1 to 100 days. This slider and the slider in Needs attention have the same value.</span>
    </div>
  );
  const tokenNote = tokensOk ? undefined : `Personal tokens are not available: ${secrets.tokens_reason ?? "the read failed"}.`;
  const ownerLine = (o: Owner) => {
    const n = o.tokens.filter(notUsed).length;
    return `${plural(o.tokens.length, "token")}${n ? `, ${n} not used` : ""}`;
  };
  const unusedAll = secrets.tokens.filter(notUsed).length;
  const tokenView: View<Owner> = {
    key: "tokens",
    label: "Personal tokens",
    count: tokensOk ? secrets.tokens.length : "Not known",
    sub: tokensOk ? `${plural(owners.length, "user")}, ${unusedAll} not used for ${unusedDays}+ days` : "Not available",
    items: owners,
    id: (o) => o.name,
    name: (o) => who(o.name),
    line: ownerLine,
    columns: ownerColumns,
    details: [tokens(() => true, "Tokens")],
    note: tokenNote,
    top: tokensOk ? slider : undefined,
    limit: 50,
    noun: "users",
    empty: tokensOk ? "No personal tokens." : "Not available.",
  };
  const noExpiryOwners = owners.filter((o) => o.tokens.some((t) => !t.expiry_time));
  const noExpiry = secrets.tokens.filter((t) => !t.expiry_time).length;
  const noExpiryView: View<Owner> = {
    ...tokenView,
    key: "no-expiry",
    label: "Tokens with no expiry",
    count: tokensOk ? noExpiry : "Not known",
    sub: tokensOk ? "Set a lifetime" : "Not available",
    items: noExpiryOwners,
    details: [tokens((t) => !t.expiry_time, "Tokens with no expiry")],
    note: tokensOk
      ? "A token with no expiry works until someone deletes it. Replace these tokens with tokens that expire. The maximum token lifetime in Settings applies to new tokens only."
      : tokenNote,
    empty: "All tokens have an expiry.",
  };

  return <Explorer views={[scopeView, spView, tokenView, noExpiryView] as AnyView[]} palette={palette} />;
}
