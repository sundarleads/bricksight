// Unity Catalog tab (spec FR-19 and 5.2). Shows a view only when the app can read its data as the user.
// One grey line at the bottom names the parts that Databricks Apps cannot read.

import { useEffect } from "react";
import { CatalogsView } from "@/components/uc/CatalogsView";
import { AccessView, BindingsView, GatewayView, MetastoreView, ModelsView, SecretsView } from "@/components/uc/ListViews";
import { ExplorerHome, UC, VIEW_HEIGHT, WorkspaceUrl } from "@/components/uc/ui";
import type { Health, SectionData, UcData } from "@/lib/types";
import { accessMap, isAppLimit } from "@/lib/uc";

/** Names of the parts that the reader reports in notes. */
const PART_LABEL: Record<string, string> = {
  read_as: "Your user name",
  schemas: "Schemas",
  bindings: "Workspace bindings",
  grants: "Grants (Access map)",
  models: "Models",
  secrets: "UC secrets",
  gateway_providers: "AI Gateway",
  gateway_models: "AI Gateway",
  gateway_mcp: "AI Gateway",
  external_locations: "External locations",
  storage_credentials: "Storage credentials",
  service_credentials: "Service credentials",
  connections: "Connections",
  shares: "Shares",
  recipients: "Recipients",
};

export type UcView = "catalogs" | "bindings" | "models" | "secrets" | "gateway" | "metastore" | "access";

/** Views that the app can show, with a count each. The main tab row shows them as buttons. */
export function ucViews(uc: UcData): { key: UcView; label: string; count: number | null }[] {
  const gw = uc.gateway;
  const gwParts = [gw.providers, gw.models, gw.mcp];
  const gwTotal = gwParts.every((x) => x === null) ? null : gwParts.reduce((n, x) => n + (x?.length ?? 0), 0);
  const ms = Object.values(uc.metastore);
  const msTotal = ms.every((x) => x === null) ? null : ms.reduce((n, x) => n + (x?.length ?? 0), 0);
  const hasGrants = uc.catalogs.some((c) => c.grants);
  const hasBindings = uc.catalogs.some((c) => c.bindings);
  // Show a view only when its data was read.
  const all: { key: UcView; label: string; count: number | null; show: boolean }[] = [
    { key: "catalogs", label: "Catalogs", count: uc.catalogs.length, show: true },
    { key: "bindings", label: "Workspace bindings", count: uc.catalogs.filter((c) => c.isolation === "ISOLATED").length, show: hasBindings },
    { key: "models", label: "Models", count: uc.models?.length ?? null, show: uc.models !== null },
    { key: "secrets", label: "Secrets", count: uc.secrets?.length ?? null, show: uc.secrets !== null },
    { key: "gateway", label: "AI Gateway", count: gwTotal, show: gwTotal !== null },
    { key: "metastore", label: "Metastore objects", count: msTotal, show: msTotal !== null },
    { key: "access", label: "Access map", count: hasGrants ? accessMap(uc.catalogs).size : null, show: hasGrants },
  ];
  return all.filter((v) => v.show).map(({ key, label, count }) => ({ key, label, count }));
}

export function UnityCatalogTab({ uc, data, health, timeZone, view, onView }: { uc: UcData; data: SectionData; health: Health | null; timeZone: string; view: UcView; onView: (v: UcView) => void }) {
  // Parts that were not read are not shown. One grey line names them; its tooltip gives the reasons.
  const notes = Object.entries(uc.notes).filter(([k]) => k !== "scopes");
  const limited = [...new Set(notes.map(([k]) => PART_LABEL[k] ?? k.replace(/_/g, " ")))];
  const reasons = notes.map(([k, v]) => `${PART_LABEL[k] ?? k}: ${v}`).join("\n");
  const allLimit = notes.every(([, v]) => isAppLimit(v));
  const shownKeys = ucViews(uc).map((t) => t.key).join(",");
  const open = (v: UcView) => onView(shownKeys.split(",").includes(v) ? v : "catalogs");
  // After a refresh, a view may not be there any more.
  useEffect(() => {
    if (!shownKeys.split(",").includes(view)) onView("catalogs");
  }, [shownKeys, view, onView]);

  return (
    <WorkspaceUrl.Provider value={health?.workspace_url ?? ""}>
    <div className="2xl:flex 2xl:min-h-0 2xl:flex-1 2xl:flex-col">
      {/* View buttons and the read-as line, in the same layout as the AI & apps tab. */}
      <div className="mb-2.5 flex flex-none flex-wrap items-center gap-3">
        <div className="flex gap-1 rounded-lg bg-line-soft p-[3px] text-xs font-semibold" role="group" aria-label="Unity Catalog views">
          {ucViews(uc).map((v) => {
            const on = v.key === view;
            return (
              <button
                key={v.key}
                type="button"
                aria-pressed={on}
                onClick={() => onView(v.key)}
                className="flex items-baseline gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5"
                style={on ? { background: "#fff", color: UC.text, boxShadow: "0 1px 2px rgba(22,25,44,.12)" } : { color: "#5A5E78" }}
              >
                {v.label}
                <span className="font-mono text-[11px] font-normal text-muted">{v.count ?? "Not known"}</span>
              </button>
            );
          })}
        </div>
        <span className="min-w-0 flex-1 text-[11px] text-muted">
          Read as <b className="text-ink">{uc.read_as ?? "you"}</b>. You see only the objects you can access. Secret values are never read.
        </span>
      </div>
      {/* Fixed height on a smaller screen. On a wide screen the view fills the rest of the card. */}
      <div className={`${VIEW_HEIGHT} 2xl:relative 2xl:h-auto 2xl:min-h-[360px] 2xl:flex-1`}>
        <div className="h-full 2xl:absolute 2xl:inset-0">
        {view === "catalogs" && <CatalogsView uc={uc} data={data} timeZone={timeZone} base={health?.workspace_url ?? ""} onOpen={open} />}
        {view === "bindings" && <BindingsView uc={uc} names={health?.workspace_names ?? {}} />}
        {view === "models" && <ModelsView uc={uc} data={data} timeZone={timeZone} />}
        {view === "secrets" && <SecretsView uc={uc} timeZone={timeZone} />}
        {view === "gateway" && <GatewayView uc={uc} timeZone={timeZone} />}
        {view === "metastore" && <MetastoreView uc={uc} />}
        {view === "access" && <AccessView uc={uc} data={data} />}
        </div>
      </div>
      {limited.length > 0 && (
        <p className="mt-2.5 flex-none rounded-lg border border-line bg-head px-3 py-1.5 text-[11px] text-muted" title={reasons}>
          Not shown in the app: {limited.join(", ")}. {allLimit ? "Databricks apps cannot read them as you yet." : "The app could not read them."} <ExplorerHome />
        </p>
      )}
    </div>
    </WorkspaceUrl.Provider>
  );
}
