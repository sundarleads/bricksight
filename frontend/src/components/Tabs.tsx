// The tab bar and the content of the open tab.

import { useState } from "react";
import { AiTab } from "@/components/tabs/AiTab";
import { ComputeTab } from "@/components/tabs/ComputeTab";
import { IdentityTab } from "@/components/tabs/IdentityTab";
import { JobsTab } from "@/components/tabs/JobsTab";
import { SecretsTab } from "@/components/tabs/SecretsTab";
import { SettingsTab } from "@/components/tabs/SettingsTab";
import { UnityCatalogTab, type UcView } from "@/components/tabs/UnityCatalogTab";
import { CostTab, COST_COLOR } from "@/components/tabs/CostTab";
import { ZeroTrustTab, ZT_COLOR } from "@/components/tabs/ZeroTrustTab";
import { Card } from "@/components/ui/card";
import { plural } from "@/lib/format";
import { NEEDS, sentence, type Need } from "@/lib/needs";
import type { AlertTarget, Health, SectionData, SectionErrors, SectionName } from "@/lib/types";

export type TabKey = "identity" | "compute" | "jobs" | "secrets" | "uc" | "ai" | "settings" | "zerotrust" | "cost";

// After the divider: the tabs that read as the logged-in user through the SQL warehouse.
// Unity Catalog is metastore level. Zero Trust and Cost read system tables, for this workspace only.
const TABS: { key: TabKey; label: string; color: string; later?: boolean; metastore?: boolean; title?: string }[] = [
  { key: "identity", label: "Identity", color: "#6246EA" },
  { key: "compute", label: "Compute", color: "#0A7C6E" },
  { key: "jobs", label: "Jobs", color: "#C0521C" },
  { key: "secrets", label: "Secrets", color: "#C2255C" },
  { key: "ai", label: "AI & apps", color: "#5A5E78" },
  { key: "settings", label: "Settings", color: "#2F4A61" },
  { key: "uc", label: "Unity Catalog", color: "#1B6AA5", metastore: true },
  { key: "zerotrust", label: "Zero Trust", color: ZT_COLOR, title: "Read as you from system.access.audit, for this workspace" },
  { key: "cost", label: "Cost", color: COST_COLOR, title: "Read as you from system.billing, for this workspace" },
];

/** Counts of what a section holds, for the placeholder text. */
function summary(tab: TabKey, data: SectionData): string | null {
  switch (tab) {
    case "identity":
      return data.identity
        ? `${plural(data.identity.service_principals.length, "service principal")}, ${plural(data.identity.groups.length, "group")} and ${plural(data.identity.users.length, "user")}`
        : null;
    case "compute":
      return data.compute
        ? `${plural(data.compute.clusters.length, "cluster")}, ${plural(data.compute.warehouses.length, "SQL warehouse")} and ${plural(data.compute.serverless.objects.length, "serverless compute object")}`
        : null;
    case "jobs":
      return data.jobs ? `${plural(data.jobs.jobs.length, "job")}, ${plural(data.jobs.runs.length, "run")} and ${plural(data.jobs.pipelines.length, "pipeline")}` : null;
    case "secrets":
      return data.secrets ? `${plural(data.secrets.scopes.length, "secret scope")} and ${plural(data.secrets.tokens.length, "personal token")}` : null;
    case "settings":
      return data.settings ? `${plural(data.settings.items.length, "setting")}` : null;
    case "uc":
      return data.uc ? `${plural(data.uc.catalogs.length, "catalog")}` : null;
    case "zerotrust":
      return data.zerotrust ? `${plural(data.zerotrust.events.length, "audit event")}` : null;
    case "cost":
      return data.cost ? `${plural(data.cost.rows.length, "cost line")}` : null;
    case "ai":
      return data.ai ? `${plural(data.ai.endpoints?.length ?? 0, "serving endpoint")} and ${plural(data.ai.apps?.length ?? 0, "app")}` : null;
    default:
      return null;
  }
}

/** A tab that Bricksight could not read: why, what access it needs, and who can give it. No error box. */
export function NoAccess({ label, color, reason, need }: { label: string; color: string; reason: string; need?: Need }) {
  return (
    <div role="status" className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-line px-6 py-8 2xl:min-h-[300px] 2xl:flex-1">
      <div className="w-full max-w-xl text-sm">
        <p className="text-center text-[15px] font-semibold" style={{ color }}>
          {label}: you cannot see this data
        </p>
        <p className="mt-3 text-muted">
          <b className="text-ink">Why:</b> {sentence(reason)}
        </p>
        {need && (
          <>
            <p className="mt-3 text-muted">{need.reads}</p>
            <p className="mt-3 font-semibold text-ink">To see this tab, you need:</p>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
              {need.needs.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
            <p className="mt-3 text-muted">
              <b className="text-ink">Who can give it:</b> {need.who}
            </p>
          </>
        )}
        <p className="mt-3 text-muted">After the change, click Refresh.</p>
      </div>
    </div>
  );
}

export interface Windows {
  failDays: number;
  unusedDays: number;
  onUnused: (v: number) => void;
}

const BUILT: TabKey[] = ["identity", "compute", "jobs", "secrets", "ai", "settings", "uc", "zerotrust", "cost"];

function Content({ tab, data, timeZone, windows, health, uc, focus, onAlert }: { tab: TabKey; data: SectionData; timeZone: string; windows: Windows; health: Health | null; uc: { view: UcView; onView: (v: UcView) => void }; focus: string | null; onAlert?: (t: AlertTarget) => void }) {
  if (tab === "identity" && data.identity) return <IdentityTab data={data} timeZone={timeZone} />;
  if (tab === "compute" && data.compute) return <ComputeTab data={data} />;
  if (tab === "jobs" && data.jobs) return <JobsTab data={data} timeZone={timeZone} failDays={windows.failDays} />;
  if (tab === "secrets" && data.secrets)
    return <SecretsTab data={data} timeZone={timeZone} unusedDays={windows.unusedDays} onUnused={windows.onUnused} />;
  if (tab === "settings" && data.settings) return <SettingsTab settings={data.settings} />;
  if (tab === "ai" && data.ai) return <AiTab ai={data.ai} timeZone={timeZone} />;
  if (tab === "zerotrust" && data.zerotrust) return <ZeroTrustTab data={data} timeZone={timeZone} focus={focus} onAlert={onAlert} />;
  if (tab === "cost" && data.cost) return <CostTab cost={data.cost} />;
  if (tab === "uc" && data.uc) return <UnityCatalogTab uc={data.uc} data={data} health={health} timeZone={timeZone} view={uc.view} onView={uc.onView} />;
  return null;
}

export function TabArea({
  tab,
  onTab,
  data,
  errors,
  timeZone,
  windows,
  health,
  focus = null,
  onAlert,
}: {
  focus?: string | null;
  onAlert?: (t: AlertTarget) => void;
  tab: TabKey;
  onTab: (t: TabKey) => void;
  data: SectionData;
  errors: SectionErrors;
  timeZone: string;
  windows: Windows;
  health: Health | null;
}) {
  const current = TABS.find((t) => t.key === tab)!;
  const section = tab as SectionName;
  const text = summary(tab, data);
  const error = errors[section];
  // Kept here so the Unity Catalog view stays when the admin opens another tab and comes back.
  const [ucView, setUcView] = useState<UcView>("catalogs");
  return (
    <Card className="flex-1 2xl:flex 2xl:min-h-0 2xl:flex-col">
      <div className="-mx-1 mb-[18px] flex flex-none gap-2 overflow-x-auto px-1 pb-1" role="tablist">
        {TABS.map((t) => {
          const on = t.key === tab;
          return (
            <span key={t.key} className="flex flex-none gap-2">
              {t.metastore && <span className="mx-1.5 w-px self-stretch bg-[#d9dce8]" aria-hidden="true" />}
            <button
              role="tab"
              title={t.title ?? (t.metastore ? "Metastore level: the same for each workspace on this metastore" : "This workspace")}
              aria-selected={on}
              disabled={t.later}
              onClick={() => onTab(t.key)}
              className="min-h-[42px] whitespace-nowrap rounded-[10px] border px-4 text-sm font-semibold disabled:cursor-default disabled:opacity-55"
              style={on ? { background: t.color, color: "#fff", borderColor: t.color } : { color: t.color, borderColor: "#D9DCE8", background: "#fff" }}
            >
              {t.label}
              {t.later ? " (next)" : ""}
            </button>
            </span>
          );
        })}
      </div>
      {/* On a wide screen the tab content scrolls inside the card. */}
      <div className="2xl:-mr-2 2xl:flex 2xl:min-h-0 2xl:flex-1 2xl:flex-col 2xl:overflow-auto 2xl:pr-2">
      {!error && <Content tab={tab} data={data} timeZone={timeZone} windows={windows} health={health} uc={{ view: ucView, onView: setUcView }} focus={focus} onAlert={onAlert} />}
      {error && <NoAccess label={current.label} color={current.color} reason={error} need={NEEDS[section]} />}
      {!error && (!BUILT.includes(tab) || !data[section]) && (
        <div className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-line px-6 text-center 2xl:min-h-[300px] 2xl:flex-1">
          <p className="text-[15px] font-semibold" style={{ color: current.color }}>
            {current.label}
          </p>
          <p className="mt-2 max-w-md text-sm text-muted">
            {text ? `The data is ready: ${text}. The full ${current.label} view comes in the next build.` : "Reading the data for this tab."}
          </p>
        </div>
      )}
      </div>
    </Card>
  );
}
