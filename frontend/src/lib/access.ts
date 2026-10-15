// Helpers for the Identity and Compute tabs. All work on data that the page already has.

import type { ClusterRow, IdentityData, Principal, SectionData } from "@/lib/types";

export const ALL_USERS = "users";

/** "CAN_ATTACH_TO" to "CAN ATTACH TO". */
export function levelLabel(level: string): string {
  return level.replaceAll("_", " ");
}

export function typeLabel(kind: string): string {
  return kind === "service_principal" ? "Service principal" : kind === "group" ? "Group" : "User";
}

/** Group "users" is all workspace users and service principals. Show that. */
export function principalLabel(p: { principal: string; type: string }, spNames?: Map<string, string>): string {
  if (p.type === "group" && p.principal === ALL_USERS) return "users (all users)";
  if (p.type === "service_principal") return spNames?.get(p.principal) ?? p.principal;
  return p.principal;
}

/** Service principal application ID to display name. ACLs and job run as give the application ID. */
export function spNameMap(identity?: IdentityData): Map<string, string> {
  return new Map((identity?.service_principals ?? []).map((s) => [s.application_id, s.display_name]));
}

export type AccessMode = "Dedicated" | "Standard" | "No isolation" | "Legacy" | "Auto" | "Not set";
export const ACCESS_MODES: AccessMode[] = ["Dedicated", "Standard", "No isolation"];

export function accessMode(mode: string | null | undefined): AccessMode {
  switch (mode) {
    case "SINGLE_USER":
    case "DATA_SECURITY_MODE_DEDICATED":
      return "Dedicated";
    case "USER_ISOLATION":
    case "DATA_SECURITY_MODE_STANDARD":
      return "Standard";
    case "NONE":
      return "No isolation";
    case "DATA_SECURITY_MODE_AUTO":
      return "Auto";
    default:
      return mode?.startsWith("LEGACY") ? "Legacy" : "Not set";
  }
}

/** "16.4 LTS" from the runtime list, or the key when the runtime is not in the list. */
export function runtimeLabel(cluster: ClusterRow, runtimes: Record<string, string>): string {
  const key = cluster.spark_version ?? "";
  return runtimes[key] ?? (key || "Not known");
}

/** Runtime for the chart: "17.3 LTS ML" and "17.3 LTS" are the same version. */
export function runtimeGroup(label: string): string {
  return label.replace(/\s+ML$/, "");
}

export interface AccessRow {
  object: string;
  type: string;
  access: string;
  via: string;
}

export interface Who {
  // Names that identify the principal in ACLs: user name, group name, or SP application ID.
  names: string[];
  groups: string[];
  // Users and service principals are in the "users" group.
  inAllUsers: boolean;
}

/** Compute, jobs and secret scopes that a principal can use. Unity Catalog grants are not included. */
export function accessRows(who: Who, data: SectionData): { rows: AccessRow[]; missing: string[] } {
  const names = new Set(who.names.filter(Boolean));
  const groups = new Set(who.groups);
  const via = (principal: string): string | null => {
    if (names.has(principal)) return "Direct";
    if (who.inAllUsers && principal === ALL_USERS) return "users (all users)";
    if (groups.has(principal)) return principal;
    return null;
  };
  const rows: AccessRow[] = [];
  const add = (object: string, type: string, perms: Principal[] | undefined) => {
    for (const p of perms ?? []) {
      const by = via(p.principal);
      if (by) rows.push({ object, type, access: levelLabel(p.level), via: by });
    }
  };
  const missing: string[] = [];
  if (data.compute) {
    for (const c of data.compute.clusters) {
      add(c.cluster_name, "Cluster", c.permissions);
      if (c.single_user_name && accessMode(c.data_security_mode) === "Dedicated") {
        const by = via(c.single_user_name);
        if (by) rows.push({ object: c.cluster_name, type: "Cluster", access: "Dedicated to", via: by });
      }
    }
    for (const w of data.compute.warehouses) add(w.name, "SQL warehouse", w.permissions);
    for (const s of data.compute.serverless.objects) add(s.name, "Serverless compute", s.permissions);
  } else missing.push("Compute");
  if (data.jobs) {
    for (const j of data.jobs.jobs) if (names.has(j.run_as)) rows.push({ object: j.name, type: "Job", access: "Runs as", via: "Direct" });
  } else missing.push("Jobs");
  if (data.secrets) {
    for (const s of data.secrets.scopes) {
      for (const a of s.acl) {
        const by = via(a.principal);
        if (by) rows.push({ object: s.name, type: "Secret scope", access: a.permission, via: by });
      }
    }
  } else missing.push("Secrets");
  return { rows, missing };
}

/** Users and service principals that a permission list lets in, through groups or directly. */
export function reach(perms: Principal[], identity?: IdentityData): { users: number; sps: number; allUsers: boolean } | null {
  if (!identity) return null;
  if (perms.some((p) => p.type === "group" && p.principal === ALL_USERS)) {
    return { users: identity.users.filter((u) => u.active).length, sps: identity.service_principals.length, allUsers: true };
  }
  const users = new Set<string>();
  const sps = new Set<string>();
  const groups = new Map(identity.groups.map((g) => [g.display_name, g]));
  const seen = new Set<string>();
  const walk = (group: string) => {
    if (seen.has(group)) return;
    seen.add(group);
    for (const m of groups.get(group)?.members ?? []) {
      if (m.type === "user") users.add(m.name);
      else if (m.type === "service_principal") sps.add(m.name);
      else if (m.type === "group") walk(m.name);
    }
  };
  for (const p of perms) {
    if (p.type === "user") users.add(p.principal);
    else if (p.type === "service_principal") sps.add(p.principal);
    else walk(p.principal);
  }
  return { users: users.size, sps: sps.size, allUsers: false };
}
