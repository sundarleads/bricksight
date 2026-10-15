// AI and apps tab (spec FR-20). Data is read as the app service principal.
// A view shows only when its data was read. A grey line at the bottom names each missing view.

import { ChevronDown, ChevronRight } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Bar, Panel, Side } from "@/components/uc/ListViews";
import { Box, BoxHead, Empty, KV, Mono, Owner, Scroll, Tag, Td, Th, UC, VIEW_HEIGHT } from "@/components/uc/ui";
import { day } from "@/lib/format";
import type { AiApp, AiData, AiEndpoint, EndpointKind, Principal } from "@/lib/types";

type View = "endpoints" | "apps" | "genie" | "vector" | "agents" | "lakebase";

const KIND_LABEL: Record<EndpointKind, string> = { external: "External", custom: "Custom", foundation: "Foundation", agent: "Agent" };
const PROVIDER: Record<string, string> = {
  openai: "OpenAI",
  azure_openai: "Azure OpenAI",
  anthropic: "Anthropic",
  amazon_bedrock: "Amazon Bedrock",
  google_cloud_vertex_ai: "Google Vertex AI",
  cohere: "Cohere",
  databricks_model_serving: "Databricks",
  custom: "Custom provider",
};
const PART_LABEL: Record<string, string> = {
  endpoints: "Serving endpoints",
  apps: "Apps",
  genie: "Genie spaces",
  vector_endpoints: "AI Search",
  vector_indexes: "AI Search indexes",
  knowledge_assistants: "Knowledge assistants",
  supervisor_agents: "Supervisor agents",
  lakebase_instances: "Lakebase instances",
  lakebase_projects: "Lakebase projects",
};

const ALL_USERS = new Set(["users", "account users"]);

/** True when the "users" group (all users) has one of these levels. */
export function openToAll(perms: Principal[] | null, levels: string[]): boolean {
  return !!perms?.some((p) => p.type === "group" && ALL_USERS.has(p.principal) && levels.includes(p.level));
}

/** Counts the AI Gateway features that are on: usage tracking, inference table, guardrails, rate limits. */
export function gatewayCount(e: AiEndpoint): number {
  return [e.gateway.usage, e.gateway.inference, e.gateway.guardrails, e.gateway.rate_limits > 0].filter(Boolean).length;
}

function GatewayTag({ e }: { e: AiEndpoint }) {
  const n = gatewayCount(e);
  return n === 0 ? <Tag tone="amber">Off</Tag> : n === 4 ? <Tag tone="green">On</Tag> : <Tag tone="blue">{`${n} of 4`}</Tag>;
}

function onOff(on: boolean) {
  return on ? <Tag tone="green">On</Tag> : <Tag tone="amber">Off</Tag>;
}

/** Who can use or query: a red tag when all users can, else the principals with that level. */
function Who({ perms, levels, label }: { perms: Principal[] | null; levels: string[]; label: string }) {
  if (perms === null) return <span className="text-muted">Not known</span>;
  if (openToAll(perms, levels)) return <Tag tone="red">All users</Tag>;
  const names = perms.filter((p) => levels.includes(p.level)).map((p) => p.principal);
  return names.length ? <span className="whitespace-nowrap">{names[0]}{names.length > 1 ? ` +${names.length - 1}` : ""}</span> : <span className="text-muted">{label}</span>;
}

function PermsKV({ perms }: { perms: Principal[] | null }) {
  if (perms === null) return <p className="px-3 pb-3 text-xs text-muted">Not known.</p>;
  const label = (lv: string) => lv.toLowerCase().replace("can_", "Can ").replace(/_/g, " ");
  return (
    <KV
      rows={perms.map((p) => [
        p.principal,
        p.type === "group" && ALL_USERS.has(p.principal) ? <Tag tone="red">{`${label(p.level)}: all users`}</Tag> : label(p.level),
      ])}
    />
  );
}

function Section({ title }: { title: string }) {
  return <h6 className="px-3 pt-1 text-xs font-semibold">{title}</h6>;
}

function stateText(e: AiEndpoint): ReactNode {
  if (e.update === "UPDATE_FAILED") return <Tag tone="red">Update failed</Tag>;
  if (e.ready === "READY") return "Ready";
  if (e.ready === "NOT_READY") return <Tag tone="amber">Not ready</Tag>;
  return <span className="text-muted">Not known</span>;
}

function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr>{head.map((h) => <Th key={h}>{h}</Th>)}</tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}

function Row({ on, onClick, children }: { on?: boolean; onClick?: () => void; children: ReactNode }) {
  return (
    <tr onClick={onClick} className={onClick ? "cursor-pointer hover:bg-head" : undefined} style={on ? { background: UC.sel } : undefined}>
      {children}
    </tr>
  );
}

// Serving endpoints

// Workspace endpoints first, Databricks foundation models last.
const KIND_ORDER: EndpointKind[] = ["agent", "external", "custom", "foundation"];

function EndpointsView({ endpoints, timeZone }: { endpoints: AiEndpoint[]; timeZone: string }) {
  const groups = KIND_ORDER.map((k) => ({ kind: k, rows: endpoints.filter((x) => x.kind === k) })).filter((g) => g.rows.length);
  // Only the first group is open at the start.
  const [open, setOpen] = useState<Set<EndpointKind>>(() => new Set(groups.slice(0, 1).map((g) => g.kind)));
  const [picked, setPicked] = useState(groups[0]?.rows[0]?.name ?? null);
  const e = endpoints.find((x) => x.name === picked) ?? null;
  const kinds = (k: EndpointKind) => endpoints.filter((x) => x.kind === k).length;
  const total = endpoints.length;
  const toggle = (k: EndpointKind) =>
    setOpen((now) => {
      const next = new Set(now);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="min-w-0 flex-1">
        <BoxHead title="Serving endpoints" count={total} />
        <Scroll className="overflow-x-hidden">
          {/* Fixed columns: long names are cut and show in full on hover, so the table never scrolls sideways. */}
          <table className="w-full table-fixed border-collapse">
            <colgroup>
              <col className="w-[44%]" />
              <col className="w-[30%]" />
              <col className="w-[12%]" />
              <col className="w-[14%]" />
            </colgroup>
            <thead>
              <tr>{["Name", "Serves", "State", "AI Gateway"].map((h) => <Th key={h}>{h}</Th>)}</tr>
            </thead>
            {groups.map((g) => (
              <tbody key={g.kind}>
                <tr onClick={() => toggle(g.kind)} className="cursor-pointer bg-head hover:bg-line-soft">
                  <td colSpan={4} className="border-b border-line px-2.5 py-1.5 text-xs font-semibold">
                    {open.has(g.kind) ? <ChevronDown size={13} className="mr-1 inline align-[-2px] text-muted" aria-hidden="true" /> : <ChevronRight size={13} className="mr-1 inline align-[-2px] text-muted" aria-hidden="true" />}
                    {KIND_LABEL[g.kind]} <span className="font-normal text-muted">({g.rows.length})</span>
                  </td>
                </tr>
                {open.has(g.kind) &&
                  g.rows.map((x) => (
                    <Row key={x.name} on={x.name === picked} onClick={() => setPicked(x.name)}>
                      <Td className="truncate pl-6 font-semibold" title={x.name}>{x.name}</Td>
                      <Td className="truncate" title={x.serves ?? undefined}>{x.serves ?? <span className="text-muted">Not known</span>}</Td>
                      <Td>{stateText(x)}</Td>
                      <Td><GatewayTag e={x} /></Td>
                    </Row>
                  ))}
              </tbody>
            ))}
          </table>
          {!total && <Empty>No serving endpoints.</Empty>}
        </Scroll>
      </Box>
      <div className="flex w-[520px] flex-none flex-col gap-3">
        <Box className="min-h-0 flex-1">
          <BoxHead title={e?.name ?? "Select an endpoint"} />
          {e && (
            <Scroll>
              <div className="grid grid-cols-2">
                <KV
                  rows={[
                    ["Type", KIND_LABEL[e.kind]],
                    ...(e.kind === "external" ? ([["Provider", e.provider ? PROVIDER[e.provider] ?? e.provider : null]] as [string, ReactNode][]) : []),
                    ["Serves", e.serves],
                    ...(e.kind === "external"
                      ? ([["API key", e.key === "plain" ? <Tag tone="red">Typed in plain text</Tag> : e.key === "secret" ? <>In a secret <Tag tone="green">OK</Tag></> : null]] as [string, ReactNode][])
                      : []),
                    ["Task", e.task ? <Mono>{e.task}</Mono> : null],
                    ["State", stateText(e)],
                    ["Created", e.created_time ? `${day(e.created_time, timeZone)}${e.creator ? ` by ${e.creator}` : ""}` : null],
                  ]}
                />
                <div className="border-l border-line-soft">
                  <Section title="AI Gateway" />
                  <KV
                    rows={[
                      ["Usage tracking", onOff(e.gateway.usage)],
                      ["Inference table", onOff(e.gateway.inference)],
                      ["Guardrails", onOff(e.gateway.guardrails)],
                      ["Rate limits", e.gateway.rate_limits ? String(e.gateway.rate_limits) : <Tag tone="amber">None</Tag>],
                    ]}
                  />
                </div>
              </div>
              <div className="border-t border-line-soft pt-1.5">
                <Section title="Who can query" />
                <PermsKV perms={e.permissions} />
              </div>
            </Scroll>
          )}
        </Box>
        <div className="grid flex-none grid-cols-2 gap-3">
          <Panel title="Endpoint types">
            <Bar label="External" n={kinds("external")} total={total} color="#5E9FD0" />
            <Bar label="Custom" n={kinds("custom")} total={total} color="#0B9B72" />
            <Bar label="Foundation" n={kinds("foundation")} total={total} color="#A3A7BC" />
            <Bar label="Agent" n={kinds("agent")} total={total} color="#7B6FD6" />
          </Panel>
          <Panel title="AI Gateway">
            <Bar label="Usage tracking" n={endpoints.filter((x) => x.gateway.usage).length} total={total} color="#0B9B72" />
            <Bar label="Inference table" n={endpoints.filter((x) => x.gateway.inference).length} total={total} color="#0B9B72" />
            <Bar label="Guardrails" n={endpoints.filter((x) => x.gateway.guardrails).length} total={total} color="#0B9B72" />
            <p className="mt-1.5">Without usage tracking, no one can see who called a model and how much.</p>
          </Panel>
        </div>
      </div>
    </div>
  );
}

// Apps

function appState(a: AiApp): ReactNode {
  const s = a.app_state;
  return s === "RUNNING" ? <Tag tone="green">Running</Tag> : s === "CRASHED" ? <Tag tone="red">Crashed</Tag> : s === "DEPLOYING" ? <Tag tone="blue">Deploying</Tag> : <Tag tone="grey">{s ? "Not running" : "Not known"}</Tag>;
}

function computeState(a: AiApp): ReactNode {
  const s = a.compute_state;
  return s === "ACTIVE" ? <Tag tone="green">Active</Tag> : s === "STOPPED" ? <Tag tone="grey">Stopped</Tag> : s === "ERROR" ? <Tag tone="red">Error</Tag> : <Tag tone="blue">{s ? s.charAt(0) + s.slice(1).toLowerCase() : "Not known"}</Tag>;
}

const RESOURCE_LABEL: Record<string, string> = {
  sql_warehouse: "SQL warehouse",
  serving_endpoint: "Serving endpoint",
  secret: "Secret",
  uc_securable: "Unity Catalog",
  genie_space: "Genie space",
  job: "Job",
  database: "Lakebase database",
  postgres: "Lakebase",
  experiment: "Experiment",
  app: "App",
};

function AppsView({ apps, timeZone }: { apps: AiApp[]; timeZone: string }) {
  const [picked, setPicked] = useState(apps[0]?.name ?? null);
  const a = apps.find((x) => x.name === picked) ?? null;
  const total = apps.length;
  const open = apps.filter((x) => openToAll(x.permissions, ["CAN_USE", "CAN_MANAGE"])).length;
  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="min-w-0 flex-1">
        <BoxHead title="Apps" count={total} />
        <Scroll>
          <Table head={["Name", "App", "Compute", "Size", "Creator", "Who can use"]}>
            {apps.map((x) => (
              <Row key={x.name} on={x.name === picked} onClick={() => setPicked(x.name)}>
                <Td className="whitespace-nowrap font-semibold">{x.name}</Td>
                <Td>{appState(x)}</Td>
                <Td>{computeState(x)}</Td>
                <Td>{x.size ? x.size.charAt(0) + x.size.slice(1).toLowerCase() : <span className="text-muted">Not known</span>}</Td>
                <Td><Owner name={x.creator} /></Td>
                <Td><Who perms={x.permissions} levels={["CAN_USE", "CAN_MANAGE"]} label="Owners only" /></Td>
              </Row>
            ))}
          </Table>
          {!total && <Empty>No apps.</Empty>}
        </Scroll>
      </Box>
      <Box className="w-[320px] flex-none">
        <BoxHead title={a?.name ?? "Select an app"} />
        {a && (
          <Scroll>
            <KV
              rows={[
                ["App status", appState(a)],
                ["Compute", <>{computeState(a)} {a.compute_state === "ACTIVE" ? "It costs money while it runs." : ""}</>],
                ["Service principal", a.service_principal],
                ["User scopes", a.user_scopes.length ? <Mono>{a.user_scopes.join(", ")}</Mono> : "None (the app acts as itself)"],
                ["Created", a.created_time ? `${day(a.created_time, timeZone)}${a.creator ? ` by ${a.creator}` : ""}` : null],
                ["Last change", a.updated_time ? `${day(a.updated_time, timeZone)}${a.updater ? ` by ${a.updater}` : ""}` : null],
              ]}
            />
            <Section title={`Resources (${a.resources.length})`} />
            {a.resources.length ? (
              <KV rows={a.resources.map((r) => [RESOURCE_LABEL[r.kind] ?? r.kind, <>{r.target ?? r.name}{r.permission ? <span className="text-muted">{` (${r.permission.toLowerCase().replace(/_/g, " ")})`}</span> : null}</>])} />
            ) : (
              <p className="px-3 pb-2 text-xs text-muted">None.</p>
            )}
            <Section title="Who can use" />
            <PermsKV perms={a.permissions} />
          </Scroll>
        )}
      </Box>
      <Side className="w-[215px]">
        <Panel title="Compute">
          <Bar label="Active" n={apps.filter((x) => x.compute_state === "ACTIVE").length} total={total} color="#0B9B72" />
          <Bar label="Stopped" n={apps.filter((x) => x.compute_state === "STOPPED").length} total={total} color="#A3A7BC" />
          <p className="mt-1.5">Active app compute costs money, also when no one uses the app.</p>
        </Panel>
        <Panel title="Who can use">
          <Bar label="All users" n={open} total={total} color="#C2255C" />
          <Bar label="Named only" n={total - open} total={total} color="#5E9FD0" />
        </Panel>
      </Side>
    </div>
  );
}

// Genie, Vector Search, agents, Lakebase

function GenieView({ ai, timeZone }: { ai: AiData; timeZone: string }) {
  const spaces = ai.genie ?? [];
  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="min-w-0 flex-1">
        <BoxHead title="Genie spaces" count={spaces.length} />
        <Scroll>
          <Table head={["Title", "SQL warehouse", "Last change"]}>
            {spaces.map((s) => (
              <Row key={s.id}>
                <Td className="font-semibold">{s.title}</Td>
                <Td><Mono>{s.warehouse_id ?? "Not known"}</Mono></Td>
                <Td>{s.updated_time ? day(s.updated_time, timeZone) : <span className="text-muted">Not known</span>}</Td>
              </Row>
            ))}
          </Table>
          {!spaces.length && <Empty>No Genie spaces.</Empty>}
        </Scroll>
      </Box>
      <Side className="w-[215px]">
        <Panel title="What a Genie space is">A Genie space answers questions about data in plain language. It runs SQL on its warehouse as the person who asks. The app reads the title and the warehouse only, not the space content.</Panel>
      </Side>
    </div>
  );
}

function VectorView({ ai }: { ai: AiData }) {
  const eps = ai.vector.endpoints ?? [];
  const idx = ai.vector.indexes;
  const [picked, setPicked] = useState(eps[0]?.name ?? null);
  const ep = eps.find((e) => e.name === picked) ?? null;
  const shown = (idx ?? []).filter((i) => i.endpoint === picked);
  const total = ep?.indexes ?? 0;
  const why = ai.notes.vector_indexes;
  const stateTag = (s: string | null) => (s === "ONLINE" ? <Tag tone="green">Online</Tag> : s ? <Tag tone="amber">{s.charAt(0) + s.slice(1).toLowerCase().replace(/_/g, " ")}</Tag> : <span className="text-muted">Not known</span>);
  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="min-w-0 flex-1">
        <BoxHead title="AI Search endpoints" count={eps.length} />
        <Scroll>
          <Table head={["Name", "Type", "State", "Indexes", "Creator"]}>
            {eps.map((e) => (
              <Row key={e.name} on={e.name === picked} onClick={() => setPicked(e.name)}>
                <Td className="font-semibold">{e.name}</Td>
                <Td>{e.type ? e.type.charAt(0) + e.type.slice(1).toLowerCase() : null}</Td>
                <Td>{stateTag(e.state)}</Td>
                <Td>{e.indexes ?? 0}</Td>
                <Td><Owner name={e.creator} /></Td>
              </Row>
            ))}
          </Table>
          {!eps.length && <Empty>No AI Search endpoints.</Empty>}
        </Scroll>
      </Box>
      {idx !== null && ep && (
        <Box className="min-w-0 flex-1">
          <BoxHead title={`Indexes of ${ep.name}`} count={shown.length} />
          <Scroll>
            <Table head={["Name", "Type", "Primary key"]}>
              {shown.map((i) => (
                <Row key={i.name}>
                  <Td className="font-semibold break-all">{i.name}</Td>
                  <Td>{i.type === "DELTA_SYNC" ? "Delta sync" : i.type === "DIRECT_ACCESS" ? "Direct access" : i.type}</Td>
                  <Td><Mono>{i.primary_key ?? ""}</Mono></Td>
                </Row>
              ))}
            </Table>
            {!shown.length && !total && <Empty>This endpoint has no index.</Empty>}
            {shown.length < total && (
              <p className="px-3 py-2 text-[11px] leading-relaxed text-muted">
                This endpoint has {total} {total === 1 ? "index" : "indexes"}. {shown.length ? `${shown.length} shown. ` : ""}
                An index is a Unity Catalog table. {ai.vector.indexes_as === "user" ? "You see only the indexes that you can select." : "The app sees only the indexes that it can select."}
                {why ? ` Reason: ${why}` : ""}
              </p>
            )}
          </Scroll>
        </Box>
      )}
      <Side className="w-[215px]">
        <Panel title="AI Search">AI Search is the new name of Vector Search. Its endpoints serve the indexes for similarity search and retrieval.</Panel>
        <Panel title="Cost">An endpoint with no index still runs and costs money. Remove endpoints that are not used.</Panel>
      </Side>
    </div>
  );
}

function AgentsView({ ai, timeZone }: { ai: AiData; timeZone: string }) {
  const ka = ai.agents.knowledge;
  const sa = ai.agents.supervisors;
  const when = (t: number | null, who: string | null) => (t ? `${day(t, timeZone)}${who ? ` by ${who}` : ""}` : null);
  return (
    <div className="flex h-full min-h-0 gap-3">
      {ka !== null && (
        <Box className="min-w-0 flex-1">
          <BoxHead title="Knowledge assistants" count={ka.length} />
          <Scroll>
            <Table head={["Name", "State", "Endpoint", "Created"]}>
              {ka.map((a) => (
                <Row key={a.name}>
                  <Td className="font-semibold">{a.name}</Td>
                  <Td>{a.state === "ACTIVE" ? <Tag tone="green">Active</Tag> : a.state ?? <span className="text-muted">Not known</span>}</Td>
                  <Td><Mono>{a.endpoint ?? ""}</Mono></Td>
                  <Td>{when(a.created_time, a.creator)}</Td>
                </Row>
              ))}
            </Table>
            {!ka.length && <Empty>No knowledge assistants.</Empty>}
          </Scroll>
        </Box>
      )}
      {sa !== null && (
        <Box className="min-w-0 flex-1">
          <BoxHead title="Supervisor agents" count={sa.length} />
          <Scroll>
            <Table head={["Name", "Endpoint", "Created"]}>
              {sa.map((a) => (
                <Row key={a.name}>
                  <Td className="font-semibold">{a.name}</Td>
                  <Td><Mono>{a.endpoint ?? ""}</Mono></Td>
                  <Td>{when(a.created_time, a.creator)}</Td>
                </Row>
              ))}
            </Table>
            {!sa.length && <Empty>No supervisor agents.</Empty>}
          </Scroll>
        </Box>
      )}
      <Side className="w-[215px]">
        <Panel title="Agent Bricks">A knowledge assistant answers from your documents. A supervisor agent sends each question to other agents and tools. Each one runs on a serving endpoint; see Serving endpoints for who can query it.</Panel>
      </Side>
    </div>
  );
}

function LakebaseView({ ai, timeZone }: { ai: AiData; timeZone: string }) {
  const projects = ai.lakebase.projects;
  const instances = ai.lakebase.instances;
  return (
    <div className="flex h-full min-h-0 gap-3">
      {projects !== null && (
        <Box className="min-w-0 flex-1">
          <BoxHead title="Lakebase projects" count={projects.length} />
          <Scroll>
            <Table head={["Name", "Postgres", "Owner", "Last active"]}>
              {projects.map((p) => (
                <Row key={p.id}>
                  <Td className="font-semibold">{p.name}</Td>
                  <Td>{p.pg_version ?? ""}</Td>
                  <Td><Owner name={p.owner} /></Td>
                  <Td>{p.last_active_time ? day(p.last_active_time, timeZone) : <span className="text-muted">Not known</span>}</Td>
                </Row>
              ))}
            </Table>
            {!projects.length && <Empty>No Lakebase projects.</Empty>}
          </Scroll>
        </Box>
      )}
      {instances !== null && instances.length > 0 && (
        <Box className="min-w-0 flex-1">
          <BoxHead title="Lakebase instances" count={instances.length} />
          <Scroll>
            <Table head={["Name", "State", "Capacity", "Postgres", "Creator"]}>
              {instances.map((i) => (
                <Row key={i.name}>
                  <Td className="font-semibold">{i.name}</Td>
                  <Td>{i.stopped ? <Tag tone="grey">Stopped</Tag> : <Tag tone="green">{i.state ? i.state.charAt(0) + i.state.slice(1).toLowerCase() : "Running"}</Tag>}</Td>
                  <Td>{i.capacity}</Td>
                  <Td>{i.pg_version}</Td>
                  <Td><Owner name={i.creator} /></Td>
                </Row>
              ))}
            </Table>
          </Scroll>
        </Box>
      )}
      <Side className="w-[215px]">
        <Panel title="Lakebase">Lakebase is managed Postgres for apps and agents. A project scales its compute down when it is not used. An instance runs until someone stops it.</Panel>
      </Side>
    </div>
  );
}

// The tab

export function AiTab({ ai, timeZone }: { ai: AiData; timeZone: string }) {
  const views = useMemo(() => {
    const vecCount = ai.vector.endpoints?.length ?? null;
    const agentParts = [ai.agents.knowledge, ai.agents.supervisors];
    const lakeParts = [ai.lakebase.projects, ai.lakebase.instances];
    const sum = (parts: (unknown[] | null)[]) => (parts.every((p) => p === null) ? null : parts.reduce((n: number, p) => n + (p?.length ?? 0), 0));
    const all: { key: View; label: string; count: number | null }[] = [
      { key: "endpoints", label: "Serving endpoints", count: ai.endpoints?.length ?? null },
      { key: "apps", label: "Apps", count: ai.apps?.length ?? null },
      { key: "genie", label: "Genie", count: ai.genie?.length ?? null },
      { key: "vector", label: "AI Search", count: vecCount },
      { key: "agents", label: "Agents", count: sum(agentParts) },
      { key: "lakebase", label: "Lakebase", count: sum(lakeParts) },
    ];
    // A null count means the data was not read.
    return all.filter((v) => v.count !== null);
  }, [ai]);
  const [view, setView] = useState<View>("endpoints");
  const keys = views.map((v) => v.key).join(",");
  useEffect(() => {
    if (!keys.split(",").includes(view) && views.length) setView(views[0].key);
  }, [keys, view, views]);
  const notShown = [...new Set(Object.keys(ai.notes).map((k) => PART_LABEL[k] ?? k.replace(/_/g, " ")))];
  const reasons = Object.entries(ai.notes).map(([k, v]) => `${PART_LABEL[k] ?? k}: ${v}`).join("\n");

  return (
    <div className="2xl:flex 2xl:min-h-0 2xl:flex-1 2xl:flex-col">
      <div className="mb-2.5 flex flex-none flex-wrap items-center gap-3">
        <div className="flex gap-1 rounded-lg bg-line-soft p-[3px] text-xs font-semibold" role="group" aria-label="AI and apps views">
          {views.map((v) => {
            const on = v.key === view;
            return (
              <button
                key={v.key}
                type="button"
                aria-pressed={on}
                onClick={() => setView(v.key)}
                className="flex items-baseline gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5"
                style={on ? { background: "#fff", color: "#3A3D52", boxShadow: "0 1px 2px rgba(22,25,44,.12)" } : { color: "#5A5E78" }}
              >
                {v.label}
                <span className="font-mono text-[11px] font-normal text-muted">{v.count}</span>
              </button>
            );
          })}
        </div>
        <span className="text-[11px] text-muted">Read as the app service principal (admins group). AI Search indexes are read as you. Keys, tokens, prompts and answers are never read.</span>
      </div>
      <div className={`${VIEW_HEIGHT} 2xl:relative 2xl:h-auto 2xl:min-h-[360px] 2xl:flex-1`}>
        <div className="h-full 2xl:absolute 2xl:inset-0">
          {view === "endpoints" && ai.endpoints && <EndpointsView endpoints={ai.endpoints} timeZone={timeZone} />}
          {view === "apps" && ai.apps && <AppsView apps={ai.apps} timeZone={timeZone} />}
          {view === "genie" && <GenieView ai={ai} timeZone={timeZone} />}
          {view === "vector" && <VectorView ai={ai} />}
          {view === "agents" && <AgentsView ai={ai} timeZone={timeZone} />}
          {view === "lakebase" && <LakebaseView ai={ai} timeZone={timeZone} />}
          {!views.length && <Empty>The app could not read any AI or app objects.</Empty>}
        </div>
      </div>
      {notShown.length > 0 && (
        <p className="mt-2.5 flex-none rounded-lg border border-line bg-head px-3 py-1.5 text-[11px] text-muted" title={reasons}>
          Not shown: {notShown.join(", ")}. The app could not read them.
        </p>
      )}
    </div>
  );
}
