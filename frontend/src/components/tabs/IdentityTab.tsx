// Identity tab: users, groups and service principals with their entitlements.
import { Explorer, PALETTES, type AnyView, type DetailTable, type View } from "@/components/explorer/Explorer";
import { Badge } from "@/components/ui/badge";
import { accessRows, spNameMap, typeLabel } from "@/lib/access";
import { dateTime, daysUntil, entitlementList, plural } from "@/lib/format";
import type { IdentityData, SectionData, SpSecret } from "@/lib/types";

type Kind = "user" | "group" | "service_principal";

/** One row for users, groups and service principals, so the views can share columns. */
interface IdItem {
  key: string;
  kind: Kind;
  name: string;
  display: string;
  appId?: string;
  active: boolean;
  groups: string[];
  entitlements: string[];
  members?: { type: string; name: string }[];
  secrets?: SpSecret[];
  secretsKnown?: boolean;
  secretsReason?: string | null;
}

function items(identity: IdentityData): { sps: IdItem[]; groups: IdItem[]; users: IdItem[] } {
  return {
    sps: identity.service_principals.map((s) => ({
      key: `sp:${s.id}`,
      kind: "service_principal",
      name: s.display_name,
      display: s.display_name,
      appId: s.application_id,
      active: s.active,
      groups: s.groups,
      entitlements: s.entitlements,
      secrets: s.secrets,
      secretsKnown: s.secrets_available !== false,
      secretsReason: s.secrets_reason,
    })),
    groups: identity.groups.map((g) => ({
      key: `group:${g.id}`,
      kind: "group",
      name: g.display_name,
      display: g.display_name,
      active: true,
      groups: [],
      entitlements: g.entitlements,
      members: g.members,
    })),
    users: identity.users.map((u) => ({
      key: `user:${u.id}`,
      kind: "user",
      name: u.user_name,
      display: u.display_name,
      active: u.active,
      groups: u.groups,
      entitlements: u.entitlements,
    })),
  };
}

/** Days to the first secret expiry. null: no secret with an expiry. */
function soonest(secrets: SpSecret[] = []): number | null {
  const days = secrets.filter((s) => s.expire_time).map((s) => daysUntil(s.expire_time!));
  return days.length ? Math.min(...days) : null;
}

function spStatus(x: IdItem) {
  if (!x.active) return <Badge tone="grey">Disabled</Badge>;
  if (!x.secretsKnown) return <Badge tone="grey">Not known</Badge>;
  if (!x.secrets?.length) return <Badge tone="grey">No secret</Badge>;
  const d = soonest(x.secrets);
  if (d === null) return <Badge tone="warn">No expiry</Badge>;
  if (d < 0) return <Badge tone="bad">Secret expired</Badge>;
  if (d <= 30) return <Badge tone="bad">Secret in {plural(d, "day")}</Badge>;
  if (d <= 90) return <Badge tone="warn">Secret in {plural(d, "day")}</Badge>;
  return <Badge tone="ok">OK</Badge>;
}

function spLine(x: IdItem): string {
  if (!x.secretsKnown) return "Secrets not known";
  if (!x.secrets?.length) return "No secret";
  const d = soonest(x.secrets);
  if (d === null) return "Secret has no expiry";
  return d < 0 ? "Secret expired" : `Secret expires in ${plural(d, "day")}`;
}

function userStatus(x: IdItem) {
  if (!x.active) return <Badge tone="bad">Disabled</Badge>;
  if (!x.groups.length) return <Badge tone="warn">In no group</Badge>;
  return <Badge tone="ok">Enabled</Badge>;
}

function memberText(members: { type: string }[] = []): string {
  const n = (t: string) => members.filter((m) => m.type === t).length;
  const parts = [
    n("user") ? plural(n("user"), "user") : "",
    n("service_principal") ? plural(n("service_principal"), "SP", "SPs") : "",
    n("group") ? plural(n("group"), "group") : "",
  ].filter(Boolean);
  return parts.join(", ") || "None";
}

const list = (v: string[]) => v.join(", ") || "None";

export function IdentityTab({ data, timeZone }: { data: SectionData; timeZone: string }) {
  const identity = data.identity!;
  const { sps, groups, users } = items(identity);
  const spNames = spNameMap(identity);

  const access: DetailTable<IdItem> = {
    title: "Access in this workspace",
    columns: ["Principal", "Object", "Type", "Access", "Given by"],
    rows: (x) =>
      accessRows(
        { names: [x.name, x.appId ?? ""], groups: x.groups, inAllUsers: x.kind !== "group" },
        data,
      ).rows.map((r) => [x.name, r.object, r.type, r.access, r.via]),
    empty: "No access found on clusters, SQL warehouses, serverless compute, jobs or secret scopes.",
    note: (() => {
      const missing = accessRows({ names: [], groups: [], inAllUsers: false }, data).missing;
      return `Clusters, SQL warehouses, serverless compute, jobs (run as) and secret scopes. Unity Catalog grants are not in this list.${
        missing.length ? ` Not read yet: ${missing.join(", ")}.` : ""
      }`;
    })(),
  };

  const spView: View<IdItem> = {
    key: "sps",
    label: "Service principals",
    count: sps.length,
    sub: sps.some((s) => !s.secretsKnown)
      ? "Secrets not known"
      : (() => {
          const n = sps.flatMap((s) => s.secrets ?? []).filter((s) => s.expire_time && daysUntil(s.expire_time) <= 30).length;
          return n ? `${plural(n, "secret")} expire in 30 days` : "No secret expires in 30 days";
        })(),
    items: sps,
    id: (x) => x.key,
    name: (x) => x.name,
    line: spLine,
    search: (x) => `${x.name} ${x.appId}`,
    columns: [
      { label: "Name", value: (x) => x.name },
      { label: "Status", value: spStatus },
      { label: "Application ID", value: (x) => <span className="font-mono text-xs">{x.appId}</span> },
      { label: "Groups", value: (x) => list(x.groups) },
      { label: "Entitlements", value: (x) => entitlementList(x.entitlements) || "Through groups only" },
      { label: "Secrets", value: (x) => (x.secretsKnown ? x.secrets?.length ?? 0 : "Not known") },
    ],
    details: [
      {
        title: "Secrets",
        columns: ["Service principal", "Secret ID", "Created", "Expires"],
        rows: (x) =>
          x.secretsKnown
            ? (x.secrets ?? []).map((s) => [
                x.name,
                <span className="font-mono text-xs">{s.id}</span>,
                s.create_time ? dateTime(s.create_time, timeZone) : "Not known",
                s.expire_time ? dateTime(s.expire_time, timeZone) : <Badge tone="warn">No expiry</Badge>,
              ])
            : [[x.name, "Not known", x.secretsReason ?? "Not available", ""]],
        note: "The page shows the secret ID and dates only. It never shows a secret value.",
        empty: "No secrets.",
      },
      access,
    ],
    limit: 50,
    noun: "service principals",
    empty: "No service principals.",
  };

  const empty = groups.filter((g) => !g.members?.length).length;
  const groupView: View<IdItem> = {
    key: "groups",
    label: "Groups",
    count: groups.length,
    sub: empty ? `${plural(empty, "group has", "groups have")} no members` : "All groups have members",
    items: groups,
    id: (x) => x.key,
    name: (x) => x.name,
    line: (x) => (x.members?.length ? memberText(x.members) : "No members"),
    columns: [
      { label: "Name", value: (x) => x.name },
      {
        label: "Status",
        value: (x) => (x.members?.length ? <Badge tone="grey">{plural(x.members.length, "member")}</Badge> : <Badge tone="bad">No members</Badge>),
      },
      { label: "Members", value: (x) => memberText(x.members) },
      { label: "Entitlements", value: (x) => entitlementList(x.entitlements) || "None" },
    ],
    details: [
      {
        title: "Members",
        columns: ["Group", "Member", "Type"],
        rows: (x) =>
          (x.members ?? []).map((m) => [x.name, m.type === "service_principal" ? (spNames.get(m.name) ?? m.name) : m.name, typeLabel(m.type)]),
        empty: "This group has no members.",
      },
      access,
    ],
    note: identity.hidden_system_groups
      ? `${plural(identity.hidden_system_groups, "group")} that Databricks made (names that end in "(created by Databricks)") ${
          identity.hidden_system_groups === 1 ? "is" : "are"
        } not shown.`
      : undefined,
    limit: 50,
    noun: "groups",
    empty: "No groups.",
  };

  const disabled = users.filter((u) => !u.active).length;
  const noGroup = users.filter((u) => u.active && !u.groups.length).length;
  const userColumns = [
    { label: "Name", value: (x: IdItem) => x.name },
    { label: "Display name", value: (x: IdItem) => x.display },
    { label: "Status", value: userStatus },
    { label: "Groups", value: (x: IdItem) => list(x.groups) },
    { label: "Entitlements", value: (x: IdItem) => entitlementList(x.entitlements) || "Through groups only" },
  ];
  const userView: View<IdItem> = {
    key: "users",
    label: "Users",
    count: users.length,
    sub: `${disabled} disabled, ${noGroup} in no group`,
    items: users,
    id: (x) => x.key,
    name: (x) => x.name,
    line: (x) => (!x.active ? "Disabled" : x.groups.length ? x.groups.join(", ") : "No group"),
    search: (x) => `${x.name} ${x.display}`,
    columns: userColumns,
    details: [access],
    limit: 50,
    noun: "users",
    empty: "No users.",
  };

  const admins = [...users, ...sps].filter((x) => x.groups.includes("admins"));
  const adminView: View<IdItem> = {
    key: "admins",
    label: "Workspace admins",
    count: admins.length,
    sub: `Members of admins${admins.some((a) => a.kind === "service_principal") ? `, ${plural(admins.filter((a) => a.kind === "service_principal").length, "SP", "SPs")}` : ""}`,
    items: admins,
    id: (x) => x.key,
    name: (x) => x.name,
    line: (x) => (x.kind === "service_principal" ? "Service principal" : x.groups.join(", ")),
    search: (x) => `${x.name} ${x.display}`,
    columns: [
      { label: "Name", value: (x) => x.name },
      { label: "Type", value: (x) => typeLabel(x.kind) },
      { label: "Status", value: (x) => (x.kind === "service_principal" ? spStatus(x) : userStatus(x)) },
      { label: "Groups", value: (x) => list(x.groups) },
      { label: "Entitlements", value: (x) => entitlementList(x.entitlements) || "Through groups only" },
    ],
    details: [access],
    note: "In a live workspace, the Bricksight app service principal is also in this list. It must be in admins to read the workspace.",
    limit: 50,
    noun: "admins",
    empty: "No admins found.",
  };

  return <Explorer views={[spView, groupView, userView, adminView] as AnyView[]} palette={PALETTES.identity} />;
}
