// Security checks (spec FR-14). The browser runs them on the loaded data.

import { AlertCircle, Check } from "lucide-react";
import type { TabKey } from "@/components/Tabs";
import { openToAll } from "@/components/tabs/AiTab";
import { Card } from "@/components/ui/card";
import { BellButton } from "@/components/SendAlert";
import { eventsIn, inactiveUsers, money, total, untagged } from "@/lib/systemTables";
import type { AlertTarget, SectionData, SectionErrors, SectionName } from "@/lib/types";
import { sentence } from "@/lib/needs";
import { cn } from "@/lib/utils";

type Result = "fail" | "review" | "pass" | "na" | "wait";

interface Check {
  // Same ID as the spec and the Send alert list of the back end (SC-01 to SC-25).
  id: string;
  label: string;
  // Short name for the right column, so each row fits on one line. The full name is the tooltip.
  short?: string;
  tab: TabKey;
  // The group in the right column, when it is not the tab. For example a login check is in Identity.
  group?: TabKey;
  // The part of the tab that the check opens, for example the rule "ZT01".
  focus?: string;
  needs: SectionName[];
  // The part of the Secrets section that this check needs.
  part?: "tokens" | "scopes";
  run: (d: Required<SectionData>) => { result: Result; value: string };
}

const count = (n: number, bad: Result = "fail") => ({ result: n > 0 ? bad : ("pass" as Result), value: String(n) });
const onOff = (v: boolean | null, goodWhenTrue: boolean, on = "On", off = "Off", bad: Result = "fail") =>
  v === null ? { result: "na" as Result, value: "Not known" } : { result: v === goodWhenTrue ? ("pass" as Result) : bad, value: v ? on : off };

// Checks that can keep watching through a Zero Trust rule with an alert file.
const WATCH: Record<string, string> = { "SC-21": "ZT01", "SC-22": "ZT04", "SC-23": "ZT03", "SC-24": "ZT06" };

// Zero Trust checks use a fixed window of 7 days, so the value does not change with the slider on the tab.
const ztCount = (rule: string, bad: Result) => (d: Required<SectionData>) => count(eventsIn(d.zerotrust, rule, 7).length, bad);

const CHECKS: Check[] = [
  {
    id: "SC-01", label: "Clusters with no isolation",
    tab: "compute",
    needs: ["compute"],
    run: (d) => count(d.compute.clusters.filter((c) => c.data_security_mode === "NONE").length),
  },
  {
    id: "SC-02", label: "Serverless compute open to all users",
    short: "Serverless open to all users",
    tab: "compute",
    needs: ["compute"],
    run: (d) => {
      const objs = d.compute.serverless.objects;
      if (!d.compute.serverless.configured || objs.length === 0) return { result: "na", value: "IDs not set" };
      const open = objs.filter((o) => o.permissions.some((p) => p.type === "group" && p.principal === "users")).length;
      return { result: open > 0 ? "fail" : "pass", value: `${open} of ${objs.length}` };
    },
  },
  {
    id: "SC-11", label: "Jobs that run on all-purpose clusters",
    tab: "jobs",
    needs: ["jobs"],
    run: (d) => count(d.jobs.jobs.filter((j) => j.all_purpose_clusters.length > 0).length),
  },
  {
    id: "SC-12", label: "Jobs that run as a person",
    tab: "jobs",
    needs: ["jobs"],
    run: (d) => count(d.jobs.jobs.filter((j) => j.run_as_type === "user").length),
  },
  {
    id: "SC-03", label: "Secret scopes that all users can manage",
    short: "Scopes all users can manage",
    tab: "secrets",
    needs: ["secrets"],
    part: "scopes",
    run: (d) => count(d.secrets.scopes.filter((s) => s.acl.some((a) => a.principal === "users" && a.permission === "MANAGE")).length),
  },
  {
    id: "SC-04", label: "Tokens with no expiry",
    tab: "secrets",
    needs: ["secrets"],
    part: "tokens",
    run: (d) => count(d.secrets.tokens.filter((t) => !t.expiry_time || t.expiry_time <= 0).length),
  },
  {
    id: "SC-05", label: "Disabled users who still have tokens",
    tab: "secrets",
    needs: ["secrets", "identity"],
    part: "tokens",
    run: (d) => {
      const disabled = new Set(d.identity.users.filter((u) => !u.active).map((u) => u.user_name.toLowerCase()));
      return count(new Set(d.secrets.tokens.filter((t) => disabled.has(t.owner.toLowerCase())).map((t) => t.owner)).size);
    },
  },
  {
    id: "SC-06", label: "Restrict workspace admins",
    tab: "settings",
    needs: ["settings"],
    run: (d) => onOff(d.settings.flags.restrict_workspace_admins, true),
  },
  {
    id: "SC-07", label: "Clusters with no auto-stop",
    tab: "compute",
    needs: ["compute"],
    run: (d) => count(d.compute.clusters.filter((c) => !c.autotermination_minutes).length, "review"),
  },
  {
    id: "SC-08", label: "Groups with no members",
    tab: "identity",
    needs: ["identity"],
    run: (d) => count(d.identity.groups.filter((g) => g.members.length === 0).length, "review"),
  },
  {
    id: "SC-09", label: "Legacy DBFS and Hive access",
    tab: "settings",
    needs: ["settings"],
    run: (d) => {
      const f = d.settings.flags;
      if (f.disable_legacy_dbfs === null || f.disable_legacy_access === null) return { result: "na", value: "Not known" };
      const off = f.disable_legacy_dbfs && f.disable_legacy_access;
      return { result: off ? "pass" : "fail", value: off ? "Disabled" : "Enabled" };
    },
  },
  {
    id: "SC-10", label: "IP access lists",
    tab: "settings",
    needs: ["settings"],
    run: (d) => onOff(d.settings.flags.ip_access_lists_enabled, true, "On", "Off", "review"),
  },
  {
    id: "SC-17", label: "Enabled global init scripts",
    tab: "settings",
    needs: ["settings"],
    run: (d) =>
      d.settings.notes?.scripts || !d.settings.global_init_scripts
        ? { result: "na", value: "Not known" }
        : count(d.settings.global_init_scripts.filter((g) => g.enabled).length, "review"),
  },
  // AI and apps. A check whose list was not read shows "Not available".
  {
    id: "SC-13", label: "Endpoints with no AI Gateway usage tracking",
    short: "Endpoints with no usage tracking",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.endpoints ? count(d.ai.endpoints.filter((e) => !e.gateway.usage).length, "review") : { result: "na", value: "Not available" }),
  },
  {
    id: "SC-14", label: "Endpoints that all users can query",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.endpoints ? count(d.ai.endpoints.filter((e) => openToAll(e.permissions, ["CAN_QUERY", "CAN_MANAGE"])).length) : { result: "na", value: "Not available" }),
  },
  {
    id: "SC-15", label: "External model keys in plain text",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.endpoints ? count(d.ai.endpoints.filter((e) => e.key === "plain").length) : { result: "na", value: "Not available" }),
  },
  {
    id: "SC-18", label: "External models with no rate limit",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.endpoints ? count(d.ai.endpoints.filter((e) => e.kind === "external" && !e.gateway.rate_limits).length, "review") : { result: "na", value: "Not available" }),
  },
  {
    id: "SC-19", label: "AI Search endpoints with no index",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.vector.endpoints ? count(d.ai.vector.endpoints.filter((e) => !e.indexes).length, "review") : { result: "na", value: "Not available" }),
  },
  {
    id: "SC-16", label: "Apps that all users can use",
    tab: "ai",
    needs: ["ai"],
    run: (d) => (d.ai.apps ? count(d.ai.apps.filter((a) => openToAll(a.permissions, ["CAN_USE", "CAN_MANAGE"])).length) : { result: "na", value: "Not available" }),
  },
  // Read as the user from system tables. Hidden reasons show as "Not available".
  {
    id: "SC-20", label: "Users with no login for 90 days",
    tab: "zerotrust",
    group: "identity",
    focus: "ZT09",
    needs: ["zerotrust", "identity"],
    run: (d) => {
      const list = inactiveUsers(d.zerotrust, d.identity);
      return list === null ? { result: "na", value: "Not available" } : count(list.length, "review");
    },
  },
  { id: "SC-21", label: "Failed logins in the last 7 days", short: "Failed logins, 7 days", tab: "zerotrust", focus: "ZT01", needs: ["zerotrust"], run: ztCount("ZT01", "fail") },
  { id: "SC-22", label: "Admin rights given in the last 7 days", short: "Admin rights given, 7 days", tab: "zerotrust", focus: "ZT04", needs: ["zerotrust"], run: ztCount("ZT04", "fail") },
  { id: "SC-23", label: "Personal tokens created in the last 7 days", short: "Tokens created, 7 days", tab: "zerotrust", focus: "ZT03", needs: ["zerotrust"], run: ztCount("ZT03", "review") },
  { id: "SC-24", label: "Results downloaded in the last 7 days", short: "Result downloads, 7 days", tab: "zerotrust", focus: "ZT06", needs: ["zerotrust"], run: ztCount("ZT06", "review") },
  {
    id: "SC-25", label: "Cost this month with no agency tag",
    short: "Cost with no agency tag",
    tab: "cost",
    needs: ["cost"],
    run: (d) => {
      const c = d.cost;
      const amount = total(untagged(c, c.months[0], c.tag_keys[0]));
      return { result: Math.round(amount) > 0 ? "review" : "pass", value: money(amount, c.currency) };
    },
  },
];

function Icon({ result }: { result: Result }) {
  const base = "inline-flex h-[18px] w-[18px] flex-none items-center justify-center rounded-full";
  if (result === "pass")
    return (
      <span className={cn(base, "bg-ok-bg text-ok")}>
        <Check size={11} strokeWidth={3.5} aria-label="Pass" />
      </span>
    );
  if (result === "fail" || result === "review")
    return (
      <span className={cn(base, result === "fail" ? "bg-bad-bg text-bad" : "bg-warn-bg text-warn")}>
        <AlertCircle size={11} strokeWidth={3} aria-label={result === "fail" ? "Needs action" : "To review"} />
      </span>
    );
  if (result === "wait") return <span className={cn(base, "animate-spin border-2 border-[#e1ddfb] border-t-identity")} aria-label="Reading" />;
  return <span className={cn(base, "border-[1.5px] border-[#c9ccda]")} aria-label="Not available" />;
}

const TAB_LABEL: Partial<Record<TabKey, string>> = {
  identity: "Identity",
  compute: "Compute",
  jobs: "Jobs",
  secrets: "Secrets",
  ai: "AI & apps",
  settings: "Settings",
  zerotrust: "Zero Trust",
  cost: "Cost",
};

// Zero Trust and Cost first, AI & apps last.
const RAIL_ORDER: TabKey[] = ["zerotrust", "cost", "identity", "compute", "jobs", "secrets", "settings", "ai"];
// Inside each group the checks show by severity: needs action, to review, not available, pass.
const SEVERITY: Record<Result, number> = { fail: 0, review: 1, na: 2, wait: 3, pass: 4 };

/**
 * variant "grid": 2 columns in the middle of the page (screens below 1536 px).
 * variant "rail": one column on the right, grouped by tab, with the count of each group (wide screens).
 */
export function SecurityChecks({
  data,
  errors,
  onOpen,
  onAlert,
  variant = "grid",
}: {
  data: SectionData;
  errors: SectionErrors;
  onOpen: (t: TabKey, focus?: string) => void;
  onAlert?: (t: AlertTarget) => void;
  variant?: "grid" | "rail";
}) {
  const rows: { c: Check; result: Result; value: string; why?: string }[] = CHECKS.map((c) => {
    const failed = c.needs.find((n) => errors[n]);
    if (failed) return { c, result: "na" as Result, value: "Not available", why: `${TAB_LABEL[failed as TabKey] ?? failed} was not read: ${sentence(errors[failed] ?? "")} Open the tab for the access to ask for.` };
    if (c.needs.some((n) => !data[n])) return { c, result: "wait" as Result, value: "" };
    if (c.part === "tokens" && data.secrets?.tokens_available === false) return { c, result: "na" as Result, value: "Not available", why: "The token list was not read. The Secrets tab gives the reason." };
    if (c.part === "scopes" && data.secrets?.scopes_available === false) return { c, result: "na" as Result, value: "Not available", why: "The secret scopes were not read. The Secrets tab gives the reason." };
    return { c, ...c.run(data as Required<SectionData>) };
  });
  // A bell only on a check with a result. A check that was not read has nothing to send.
  const canAlert = (r: Result) => r !== "na" && r !== "wait";
  const n = (r: Result) => rows.filter((x) => x.result === r).length;
  const alertFor = (c: Check, result: Result, value: string): AlertTarget => ({
    check: c.id,
    label: c.label,
    value: result === "wait" ? "" : value,
    result: result === "wait" ? null : result,
    watch: WATCH[c.id] ?? null,
  });
  const parts = [n("review") && `${n("review")} to review`, n("pass") && `${n("pass")} pass`, n("na") && `${n("na")} not available`].filter(Boolean);

  if (variant === "rail") {
    // The counts are chips on the title line, to save a line.
    const chips: [Result, string][] = [
      ["fail", "need action"],
      ["review", "to review"],
      ["pass", "pass"],
      ["na", "not available"],
    ];
    return (
      <Card className="flex min-h-0 flex-1 flex-col px-4 pb-2 pt-4">
        <div className="flex flex-none items-center justify-between gap-2">
          <h2 className="whitespace-nowrap text-base font-semibold">Security checks</h2>
          {n("wait") === 0 && (
            <div className="flex items-center gap-1">
              {chips
                .filter(([r]) => n(r) > 0)
                .map(([r, text]) => (
                  <span
                    key={r}
                    title={`${n(r)} ${text}`}
                    aria-label={`${n(r)} ${text}`}
                    className={cn(
                      "inline-flex items-center gap-1 rounded-full py-0.5 pl-0.5 pr-1.5 text-[11px] font-semibold tabular-nums",
                      r === "fail" && "bg-bad-bg text-bad",
                      r === "review" && "bg-warn-bg text-warn",
                      r === "pass" && "bg-ok-bg text-ok",
                      r === "na" && "bg-head text-muted",
                    )}
                  >
                    <Icon result={r} />
                    {n(r)}
                  </span>
                ))}
            </div>
          )}
        </div>
        {/* Each row is one line. The list scrolls with the mouse wheel, with no scroll bar. */}
        <div className="relative -mx-4 flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4 pb-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {RAIL_ORDER.map((tab) => {
            const group = rows.filter((r) => (r.c.group ?? r.c.tab) === tab).sort((x, y) => SEVERITY[x.result] - SEVERITY[y.result]);
            if (!group.length) return null;
            const bad = group.filter((r) => r.result === "fail").length;
            const review = group.filter((r) => r.result === "review").length;
            const na = group.filter((r) => r.result === "na").length;
            const wait = group.filter((r) => r.result === "wait").length;
            // Never "All pass" for a check that was not read.
            const state = bad
              ? `${bad} of ${group.length} need action`
              : review
                ? `${review} to review`
                : wait
                  ? "Reading"
                  : na === group.length
                    ? "Not available"
                    : na
                      ? `${na} not available`
                      : "All pass";
            const tone = bad ? "text-bad" : review ? "text-warn" : wait || na ? "text-muted" : "text-ok";
            return (
              <section key={tab} className="mt-2">
                <button onClick={() => onOpen(tab)} className="flex w-full items-center justify-between border-b border-line pb-1 text-left text-xs font-semibold text-muted hover:text-ink">
                  <span>{TAB_LABEL[tab]}</span>
                  <span className={tone}>{state}</span>
                </button>
                {group.map(({ c, result, value, why }) => (
                  <div key={c.label} className="flex w-full min-w-0 items-center gap-1 border-b border-line-soft last:border-b-0 hover:bg-head">
                    <button onClick={() => onOpen(c.tab, c.focus)} title={why ? `${c.label}. ${why}` : c.label} className="flex min-w-0 flex-1 items-center gap-2 py-[7px] text-left text-[13px]">
                      <Icon result={result} />
                      <span className="min-w-0 flex-1 truncate">{c.short ?? c.label}</span>
                      <span className={cn("flex-none whitespace-nowrap font-semibold tabular-nums", result === "na" && "font-normal text-muted")}>{value}</span>
                    </button>
                    {onAlert && (canAlert(result) ? <BellButton label={c.label} onClick={() => onAlert(alertFor(c, result, value))} /> : <span className="h-6 w-6 flex-none" aria-hidden="true" />)}
                  </div>
                ))}
              </section>
            );
          })}
        </div>
        {/* A soft fade at the bottom shows that more checks are below. */}
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-gradient-to-t from-white to-transparent" aria-hidden="true" />
        </div>
      </Card>
    );
  }

  return (
    <Card className="px-5 pb-2.5 pt-4">
      <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">Security checks</h2>
        {n("wait") === 0 && (
          <span className="text-[13px] text-muted">
            <b className={n("fail") ? "text-bad" : n("na") ? "text-ink" : "text-ok"}>
              {n("fail") ? `${n("fail")} need action` : n("na") ? "No action found in the checks that were read" : "No action needed"}
            </b>
            {parts.length ? `, ${parts.join(", ")}` : ""}
          </span>
        )}
      </div>
      <div className="grid grid-cols-1 gap-x-7 md:grid-cols-2">
        {[...rows].sort((x, y) => SEVERITY[x.result] - SEVERITY[y.result]).map(({ c, result, value, why }) => (
          <div key={c.label} className="flex w-full items-center gap-1 border-b border-line-soft hover:bg-head">
            <button onClick={() => onOpen(c.tab, c.focus)} title={why ? `${c.label}. ${why}` : undefined} className="flex min-w-0 flex-1 items-center gap-2.5 px-0.5 py-[9px] text-left text-[13px]">
              <Icon result={result} />
              <span className="flex-1">{c.label}</span>
              <span className={cn("font-semibold tabular-nums", result === "na" && "font-normal text-muted")}>{value}</span>
              <span className="w-16 text-right text-xs text-muted">{TAB_LABEL[c.group ?? c.tab]}</span>
            </button>
            {onAlert && (canAlert(result) ? <BellButton label={c.label} onClick={() => onAlert(alertFor(c, result, value))} /> : <span className="h-6 w-6 flex-none" aria-hidden="true" />)}
          </div>
        ))}
      </div>
    </Card>
  );
}
