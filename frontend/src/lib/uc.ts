// Helpers for the Unity Catalog tab. They work only on data that the page already has.

import type { IdentityData, UcCatalog, UcData } from "@/lib/types";

/** True when the API needs the "unity-catalog" or "sharing" scope, which apps cannot ask for. */
export function isAppLimit(reason: string | null | undefined): boolean {
  return !!reason && /required scopes?:\s*(unity-catalog|sharing)\b/i.test(reason);
}

export const APP_LIMIT_TEXT = "Databricks apps cannot read this as you yet. The API needs a scope that apps cannot ask for.";

export type Level = "own" | "all" | "write" | "read" | "browse";
export const LEVELS: Level[] = ["own", "all", "write", "read", "browse"];
export const LEVEL_LABEL: Record<Level, string> = { own: "Owner", all: "All", write: "Write", read: "Read", browse: "Browse" };

const WRITE = /^(MODIFY|CREATE_|WRITE_|APPLY_TAG|REFRESH|MANAGE)/;
const READ = /^(SELECT|READ_|USE_|EXECUTE|EXTERNAL_USE)/;

/** Highest access from a list of privileges. */
export function levelOf(privileges: string[]): Level | null {
  if (privileges.includes("ALL_PRIVILEGES")) return "all";
  if (privileges.some((p) => WRITE.test(p))) return "write";
  if (privileges.some((p) => READ.test(p))) return "read";
  if (privileges.includes("BROWSE")) return "browse";
  return null;
}

export type PrincipalKind = "group" | "service_principal" | "user";

/** Grants give a user email, a group name or a service principal application ID. */
export function principalKind(name: string, identity?: IdentityData): PrincipalKind {
  if (name.includes("@")) return "user";
  if (identity?.service_principals.some((s) => s.application_id === name || s.display_name === name)) return "service_principal";
  if (/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(name)) return "service_principal";
  return "group";
}

export function principalName(name: string, identity?: IdentityData): string {
  if (name === "users" || name === "account users") return `${name} (all users)`;
  return identity?.service_principals.find((s) => s.application_id === name)?.display_name ?? name;
}

export function isAllUsers(name: string): boolean {
  return name === "users" || name === "account users";
}

/** principal -> catalog -> level. The catalog owner gets "own". */
export function accessMap(catalogs: UcCatalog[]): Map<string, Map<string, Level>> {
  const out = new Map<string, Map<string, Level>>();
  const put = (p: string, c: string, lv: Level) => {
    const row = out.get(p) ?? new Map<string, Level>();
    const old = row.get(c);
    if (!old || LEVELS.indexOf(lv) < LEVELS.indexOf(old)) row.set(c, lv);
    out.set(p, row);
  };
  for (const c of catalogs) {
    if (c.owner) put(c.owner, c.name, "own");
    for (const g of c.grants ?? []) {
      const lv = levelOf(g.privileges);
      if (lv) put(g.principal, c.name, lv);
    }
  }
  return out;
}

/** How this workspace can use a catalog: open, read and write, read only, or not bound. */
export function hereMode(c: UcCatalog, workspaceId: number | null): "open" | "rw" | "ro" | "no" | "unknown" {
  if (c.isolation !== "ISOLATED") return "open";
  if (!c.bindings) return "unknown";
  const b = c.bindings.find((x) => x.workspace_id === workspaceId);
  return b ? b.mode : "no";
}

/** [1..7] to "v1 to v7". With gaps: "v2, v4, v5". */
export function versionText(numbers: number[]): string {
  const nums = [...new Set(numbers)].sort((a, b) => a - b);
  if (!nums.length) return "None";
  if (nums.length > 2 && nums[nums.length - 1] - nums[0] === nums.length - 1) return `v${nums[0]} to v${nums[nums.length - 1]}`;
  return nums.map((n) => `v${n}`).join(", ");
}

/** UC secret full name -> provider services that keep their key in it. */
export function secretUsers(uc: UcData): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const p of uc.gateway.providers ?? []) {
    if (p.key_kind === "secret" && p.key_ref) out.set(p.key_ref, [...(out.get(p.key_ref) ?? []), p.name]);
  }
  return out;
}

export const DAY = 86_400_000;

export function secretState(expire: number | null, now = Date.now()): "expired" | "soon" | "none" | "ok" {
  if (expire === null) return "none";
  if (expire < now) return "expired";
  if (expire - now <= 60 * DAY) return "soon";
  return "ok";
}

/** The workspaces in the bindings, with this workspace first. */
export function workspaces(uc: UcData, names: Record<string, string>): { id: number; name: string; here: boolean }[] {
  const ids = new Set<number>();
  if (uc.workspace_id) ids.add(uc.workspace_id);
  for (const c of uc.catalogs) for (const b of c.bindings ?? []) ids.add(b.workspace_id);
  return [...ids]
    .map((id) => ({ id, name: names[String(id)] ?? `Workspace ${id}`, here: id === uc.workspace_id }))
    .sort((a, b) => Number(b.here) - Number(a.here) || a.name.localeCompare(b.name));
}

export const PROVIDER_LABEL: Record<string, string> = {
  azure_openai: "Azure OpenAI",
  openai: "OpenAI",
  anthropic: "Anthropic",
  amazon_bedrock: "Amazon Bedrock",
  bedrock_mantle: "Amazon Bedrock",
  gemini_enterprise: "Gemini Enterprise",
  microsoft_foundry: "Microsoft Foundry",
  custom: "Custom",
};

export function rateText(r: { requests: number | null; tokens: number | null; period: string | null; key: string | null; principal: string | null }): string {
  const amount = r.requests ? `${r.requests} requests` : r.tokens ? `${r.tokens} tokens` : "Limit";
  const period = (r.period ?? "minute").toLowerCase();
  const who = r.principal ? `for ${r.principal}` : r.key?.toLowerCase() === "user" ? "for each user" : "for the service";
  return `${amount} per ${period} ${who}`;
}
