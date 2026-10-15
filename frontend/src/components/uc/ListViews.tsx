// Workspace bindings, Models, Secrets, AI Gateway, Metastore objects and Access map views (spec FR-19).

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { day } from "@/lib/format";
import type { SectionData, UcData, UcModel, UcVersion } from "@/lib/types";
import {
  accessMap,
  isAllUsers,
  LEVEL_LABEL,
  type Level,
  principalKind,
  principalName,
  PROVIDER_LABEL,
  rateText,
  secretState,
  secretUsers,
  versionText,
  workspaces,
} from "@/lib/uc";
import { Box, BoxHead, Chip, Empty, Failed, Item, KV, matches, Mono, Owner, Pager, Scroll, SearchBox, Tag, Td, Th, UC, usePages } from "./ui";

export function Toolbar({ children }: { children: ReactNode }) {
  return <div className="mb-2.5 flex flex-none flex-wrap items-center gap-2 text-xs text-muted">{children}</div>;
}

export function Side({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("flex w-[270px] flex-none flex-col gap-2.5 overflow-auto", className)}>{children}</div>;
}

export function Panel({ title, children, tone }: { title: string; children: ReactNode; tone?: "risk" }) {
  return (
    <div className={`rounded-xl border p-3 text-xs leading-relaxed ${tone === "risk" ? "border-[#F5CFD9] bg-[#FFF5F7]" : "border-line bg-white"}`}>
      <h5 className={`mb-1.5 text-[13px] font-semibold ${tone === "risk" ? "text-bad" : ""}`}>{title}</h5>
      <div className={tone === "risk" ? "text-[#6E1029]" : "text-muted"}>{children}</div>
    </div>
  );
}

export function Bar({ label, n, total, color }: { label: string; n: number; total: number; color: string }) {
  return (
    <div className="my-1 flex items-center gap-2 text-[11px] text-ink">
      <span className="w-[100px]">{label}</span>
      <span className="h-2 flex-1 overflow-hidden rounded bg-line-soft">
        <span className="block h-full" style={{ width: `${total ? (n / total) * 100 : 0}%`, background: color }} />
      </span>
      <b className="w-6 text-right">{n}</b>
    </div>
  );
}

// Workspace bindings

const MODE_CELL = {
  open: ["Open", "bg-[#E1EEF8] text-[#124B78]"],
  rw: ["Read and write", "bg-ok-bg text-ok"],
  ro: ["Read only", "bg-warn-bg text-warn"],
  no: ["Not bound", "border border-dashed border-[#D3D6E2] bg-head text-[#B4B7C7]"],
  unknown: ["Not known", "bg-grey-bg text-grey"],
} as const;

export function BindingsView({ uc, names }: { uc: UcData; names: Record<string, string> }) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "bound" | "open">("all");
  const ws = workspaces(uc, names);
  const list = useMemo(
    () => uc.catalogs.filter((c) => matches(q, c.name, c.owner) && (filter === "all" || (filter === "bound") === (c.isolation === "ISOLATED"))),
    [uc.catalogs, q, filter],
  );
  const pages = usePages(list, 50);
  const mode = (c: (typeof uc.catalogs)[number], id: number) => {
    if (c.isolation !== "ISOLATED") return "open" as const;
    if (!c.bindings) return "unknown" as const;
    return (c.bindings.find((b) => b.workspace_id === id)?.mode ?? "no") as "rw" | "ro" | "no";
  };
  const here = ws.find((w) => w.here);
  const tally = { rw: 0, ro: 0, open: 0, no: 0, unknown: 0 };
  for (const c of uc.catalogs) tally[here ? mode(c, here.id) : "unknown"] += 1;
  const bound = uc.catalogs.filter((c) => c.isolation === "ISOLATED").length;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <Toolbar>
        <SearchBox value={q} onChange={setQ} placeholder="Search catalogs" className="w-60" />
        <Chip on={filter === "all"} onClick={() => setFilter("all")}>All {uc.catalogs.length}</Chip>
        <Chip on={filter === "bound"} onClick={() => setFilter("bound")}>Bound {bound}</Chip>
        <Chip on={filter === "open"} onClick={() => setFilter("open")}>Open {uc.catalogs.length - bound}</Chip>
      </Toolbar>
      <div className="flex min-h-0 flex-1 gap-3">
        <Box className="min-w-0 flex-1">
          {uc.notes.bindings && <Failed what="The bindings" reason={uc.notes.bindings} />}
          <Scroll>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <Th className="sticky left-0 z-[2]">Catalog</Th>
                  <Th>Owner</Th>
                  {ws.map((w) => (
                    <Th key={w.id} className="text-center">
                      <span className="block text-ink">{w.name}</span>
                      <span className="block font-normal">{w.here ? "This workspace" : "Same metastore"}</span>
                    </Th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {pages.shown.map((c) => (
                  <tr key={c.name}>
                    <Td className="sticky left-0 bg-white font-semibold">{c.name}</Td>
                    <Td>
                      <Owner name={c.owner} />
                    </Td>
                    {ws.map((w) => {
                      const [text, cls] = MODE_CELL[mode(c, w.id)];
                      return (
                        <Td key={w.id} className={`text-center ${w.here ? "bg-[#F6F5FF]" : ""}`}>
                          <span className={`inline-flex h-6 min-w-[92px] items-center justify-center rounded-md text-[11px] font-semibold ${cls}`}>{text}</span>
                        </Td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
          <Pager p={pages} />
        </Box>
        <Side>
          <Panel title="How bindings work">
            A catalog is <b className="text-ink">open</b> to all workspaces on the metastore, or <b className="text-ink">isolated</b> to the bound workspaces. Each bound workspace gets read and write, or read only. Grants still decide which people can use it.
          </Panel>
          <Panel title="This workspace">
            <Bar label="Read and write" n={tally.rw} total={uc.catalogs.length} color={UC.main} />
            <Bar label="Read only" n={tally.ro} total={uc.catalogs.length} color="#E5A94B" />
            <Bar label="Open" n={tally.open} total={uc.catalogs.length} color="#7FB0D8" />
            <Bar label="Not bound" n={tally.no} total={uc.catalogs.length} color="#C8CBD8" />
          </Panel>
          {ws.some((w) => w.name.startsWith("Workspace ")) && (
            <Panel title="Workspace names">
              Some workspaces show an ID. Add them to config/workspaces.yml and deploy again to show their names.
            </Panel>
          )}
        </Side>
      </div>
    </div>
  );
}

// Models

export function ModelsView({ uc, data, timeZone }: { uc: UcData; data: SectionData; timeZone: string }) {
  const models = useMemo(() => uc.models ?? [], [uc.models]);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "alias" | "person">("all");
  const list = useMemo(
    () =>
      models.filter(
        (m) => matches(q, m.full_name, m.owner) && (filter === "all" || (filter === "alias" ? m.aliases.length > 0 : (m.owner ?? "").includes("@"))),
      ),
    [models, q, filter],
  );
  const pages = usePages(list, 25);
  const [versions, setVersions] = useState<Record<string, UcVersion[]>>({});
  const [selected, setSelected] = useState<UcModel | null>(models[0] ?? null);
  // Read versions only for the models on this page: one call for each model.
  const names = pages.shown.map((m) => m.full_name).filter((n) => !versions[n]);
  useEffect(() => {
    if (!names.length) return;
    let live = true;
    api
      .ucVersions(names)
      .then((d) => live && setVersions((v) => ({ ...v, ...d.versions })))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [names.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  void data;
  if (uc.models === null) return <Failed what="The models" reason={uc.notes.models ?? "not known"} />;
  const vs = selected ? versions[selected.full_name] : undefined;
  const aliasOf = (v: number) => selected?.aliases.filter((a) => a.version === v).map((a) => a.alias) ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <Toolbar>
        <SearchBox value={q} onChange={setQ} placeholder="Search models" className="w-60" />
        <Chip on={filter === "all"} onClick={() => setFilter("all")}>All {models.length}</Chip>
        <Chip on={filter === "alias"} onClick={() => setFilter("alias")}>With an alias {models.filter((m) => m.aliases.length).length}</Chip>
        <Chip on={filter === "person"} onClick={() => setFilter("person")}>Owned by a person {models.filter((m) => (m.owner ?? "").includes("@")).length}</Chip>
        <span className="ml-auto">Models in the workspace model registry (legacy) are not shown.</span>
      </Toolbar>
      <div className="flex min-h-0 flex-1 gap-3">
        <Box className="min-w-0 flex-1">
          <Scroll>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <Th>Model</Th>
                  <Th>Versions</Th>
                  <Th>Aliases</Th>
                  <Th>Owner</Th>
                </tr>
              </thead>
              <tbody>
                {pages.shown.map((m) => (
                  <tr key={m.full_name} onClick={() => setSelected(m)} className="cursor-pointer" style={selected?.full_name === m.full_name ? { background: UC.sel } : undefined}>
                    <Td className="font-semibold">{m.full_name}</Td>
                    <Td>
                      <Mono>{versions[m.full_name] ? versionText(versions[m.full_name].map((v) => v.version)) : "Reading"}</Mono>
                    </Td>
                    <Td>{m.aliases.length ? m.aliases.map((a) => `${a.alias}: v${a.version}`).join(", ") : <span className="text-muted">None</span>}</Td>
                    <Td className="whitespace-nowrap">
                      <Owner name={m.owner} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!list.length && <Empty>No models match.</Empty>}
          </Scroll>
          <Pager p={pages} />
        </Box>
        <Box className="w-[460px] flex-none">
          {selected ? (
            <>
              <BoxHead title={selected.full_name} />
              <div className="flex-none">
                <KV
                  rows={[
                    ["Owner", <Owner name={selected.owner} />],
                    ["Versions", vs ? <Mono>{vs.length ? `${vs.length} versions: ${versionText(vs.map((v) => v.version))}` : "None"}</Mono> : "Reading"],
                    ["Aliases", selected.aliases.length ? selected.aliases.map((a) => `${a.alias}: v${a.version}`).join(", ") : "None"],
                    ["Created", selected.created_time ? `${day(selected.created_time, timeZone)}${selected.created_by ? ` by ${selected.created_by}` : ""}` : null],
                    ["Changed", selected.updated_time ? day(selected.updated_time, timeZone) : null],
                  ]}
                />
              </div>
              <BoxHead title="Versions" count={vs?.length} />
              <Scroll>
                <table className="w-full border-collapse">
                  <thead>
                    <tr>
                      <Th>Version</Th>
                      <Th>Status</Th>
                      <Th>Alias</Th>
                      <Th>Created</Th>
                      <Th>By</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {(vs ?? []).map((v) => (
                      <tr key={v.version}>
                        <Td><Mono>v{v.version}</Mono></Td>
                        <Td>{v.status === "READY" ? <Tag tone="green">Ready</Tag> : <Tag tone={v.status?.includes("FAIL") ? "red" : "grey"}>{v.status ?? "Not known"}</Tag>}</Td>
                        <Td>{aliasOf(v.version).map((a) => <Tag key={a} tone="blue">{a}</Tag>)}</Td>
                        <Td>{v.created_time ? day(v.created_time, timeZone) : null}</Td>
                        <Td><Owner name={v.created_by} /></Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Scroll>
            </>
          ) : (
            <Empty>Select a model.</Empty>
          )}
        </Box>
      </div>
    </div>
  );
}

// Secrets

export function SecretsView({ uc, timeZone }: { uc: UcData; timeZone: string }) {
  const secrets = useMemo(() => uc.secrets ?? [], [uc.secrets]);
  const users = useMemo(() => secretUsers(uc), [uc]);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "expired" | "soon" | "none" | "gateway">("all");
  const count = (f: typeof filter) => secrets.filter((s) => (f === "gateway" ? users.has(s.full_name) : secretState(s.expire_time) === f)).length;
  const list = useMemo(
    () =>
      secrets.filter(
        (s) => matches(q, s.full_name, s.owner) && (filter === "all" || (filter === "gateway" ? users.has(s.full_name) : secretState(s.expire_time) === filter)),
      ),
    [secrets, q, filter, users],
  );
  const pages = usePages(list, 50);
  if (uc.secrets === null) return <Failed what="The UC secrets" reason={uc.notes.secrets ?? "not known"} />;
  const expires = (ms: number | null) => {
    const state = secretState(ms);
    if (state === "none") return <Tag tone="amber">No expiry</Tag>;
    const text = day(ms as number, timeZone);
    if (state === "expired") return <Tag tone="red">Expired {text}</Tag>;
    if (state === "soon") return <Tag tone="amber">{text}</Tag>;
    return text;
  };
  return (
    <div className="flex h-full min-h-0 flex-col">
      <Toolbar>
        <SearchBox value={q} onChange={setQ} placeholder="Search secrets" className="w-60" />
        <Chip on={filter === "all"} onClick={() => setFilter("all")}>All {secrets.length}</Chip>
        <Chip on={filter === "expired"} onClick={() => setFilter("expired")}>Expired {count("expired")}</Chip>
        <Chip on={filter === "soon"} onClick={() => setFilter("soon")}>Expire in 60 days {count("soon")}</Chip>
        <Chip on={filter === "none"} onClick={() => setFilter("none")}>No expiry {count("none")}</Chip>
        <Chip on={filter === "gateway"} onClick={() => setFilter("gateway")}>Used by AI Gateway {count("gateway")}</Chip>
        <span className="ml-auto">Names and dates only. Secret values are never read.</span>
      </Toolbar>
      <Box className="min-h-0 flex-1">
        <Scroll>
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <Th>Secret</Th>
                <Th>Owner</Th>
                <Th>Expires</Th>
                <Th>Used by</Th>
                <Th>Changed</Th>
              </tr>
            </thead>
            <tbody>
              {pages.shown.map((s) => (
                <tr key={s.full_name}>
                  <Td className="font-semibold">{s.full_name}</Td>
                  <Td><Owner name={s.owner} /></Td>
                  <Td>{expires(s.expire_time)}</Td>
                  <Td>{users.get(s.full_name)?.map((n) => `AI Gateway: ${n}`).join(", ") ?? <span className="text-muted">Not used by AI Gateway</span>}</Td>
                  <Td className="text-muted">{s.updated_time ? day(s.updated_time, timeZone) : null}</Td>
                </tr>
              ))}
            </tbody>
          </table>
          {!list.length && <Empty>No secrets match.</Empty>}
        </Scroll>
        <Pager p={pages} />
      </Box>
    </div>
  );
}

// AI Gateway

type Svc = "providers" | "models" | "mcp";
const SVC_LABEL: Record<Svc, string> = { providers: "Provider services", models: "Model services", mcp: "MCP services" };

export function GatewayView({ uc, timeZone }: { uc: UcData; timeZone: string }) {
  const [svc, setSvc] = useState<Svc>("providers");
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const items = (uc.gateway[svc] ?? []) as { full_name: string; name: string; catalog: string; schema: string }[];
  const list = items.filter((s) => matches(q, s.full_name));
  const current = list.find((s) => s.full_name === picked) ?? list[0];
  const providers = uc.gateway.providers ?? [];
  const keyCount = (k: string) => providers.filter((p) => p.key_kind === k).length;
  const dt = (ms: number | null) => (ms ? day(ms, timeZone) : null);

  let detail: ReactNode = <Empty>Nothing to show.</Empty>;
  const p = uc.gateway.providers?.find((x) => x.full_name === current?.full_name);
  const m = uc.gateway.models?.find((x) => x.full_name === current?.full_name);
  const c = uc.gateway.mcp?.find((x) => x.full_name === current?.full_name);
  if (svc === "providers" && p) {
    const usedBy = (uc.gateway.models ?? []).filter((x) => x.destinations.some((d) => d.name.startsWith(p.full_name)));
    detail = (
      <>
        <BoxHead title={p.full_name} right={<Tag tone="plum">Model provider service</Tag>} />
        <Scroll>
          <KV
            rows={[
              ["Provider", PROVIDER_LABEL[p.provider ?? ""] ?? p.provider],
              ["Provider URL", p.base_url ? <Mono>{p.base_url}</Mono> : "Default for the provider"],
              ["Key kept in", p.key_kind === "secret" ? <><Tag tone="green">UC secret</Tag> <Mono>{p.key_ref}</Mono></> : p.key_kind === "credential" ? <><Tag tone="green">Service credential</Tag> {p.key_ref}</> : p.key_kind === "inline" ? <Tag tone="grey">Inline, stored by Databricks</Tag> : "No key"],
              ["Models it allows", p.allow_all_targets ? <Tag tone="amber">All models of the provider</Tag> : p.targets.join(", ") || "None"],
              ["Used by", usedBy.length ? usedBy.map((x) => `Model service ${x.name}`).join(", ") : "No model service"],
              ["Forwards headers", p.forward_headers ? "Yes" : "No"],
              ["Owner", <Owner name={p.owner} />],
              ["Created", p.created_time ? `${dt(p.created_time)}${p.created_by ? ` by ${p.created_by}` : ""}` : null],
            ]}
          />
          <p className="px-3 text-[11px] text-muted">The page shows where the key is kept. It never reads the key.</p>
        </Scroll>
      </>
    );
  } else if (svc === "models" && m) {
    detail = (
      <>
        <BoxHead title={m.full_name} right={<Tag tone="plum">Model service</Tag>} />
        <Scroll>
          <KV
            rows={[
              ["Routes to", m.destinations.length ? m.destinations.map((d) => `${d.name}${d.traffic !== null ? ` (${d.traffic}%)` : ""}`).join(", ") : "None"],
              ["Fallback", m.fallback.join(", ") || "None"],
              ["Rate limits", m.rate_limits.length ? m.rate_limits.map((r, i) => <span key={i} className="block">{rateText(r)}</span>) : <Tag tone="amber">None</Tag>],
              ["Inference table", m.inference_table ? <><Tag tone="green">On</Tag> <Mono>{m.inference_table}</Mono></> : <Tag tone="grey">Off</Tag>],
              ["API types", m.api_types.join(", ") || "Not known"],
              ["Owner", <Owner name={m.owner} />],
              ["Created", m.created_time ? `${dt(m.created_time)}${m.created_by ? ` by ${m.created_by}` : ""}` : null],
            ]}
          />
        </Scroll>
      </>
    );
  } else if (svc === "mcp" && c) {
    const conn = uc.metastore.connections?.find((x) => x.name === c.connection);
    detail = (
      <>
        <BoxHead title={c.full_name} right={<Tag tone="plum">MCP service</Tag>} />
        <Scroll>
          <KV
            rows={[
              ["Connection", c.connection ? `${c.connection}${conn?.type ? ` (${conn.type})` : ""}` : null],
              ["Server URL", conn?.url ? <Mono>{conn.url}</Mono> : null],
              ["Tools allowed", c.tools.length ? <Mono>{c.tools.map((t) => <span key={t} className="block">{t}</span>)}</Mono> : "All tools of the server"],
              ["Rate limit", c.rate_limits.length ? c.rate_limits.map(rateText).join("; ") : <Tag tone="amber">None</Tag>],
              ["Owner", <Owner name={c.owner} />],
              ["Created", c.created_time ? `${dt(c.created_time)}${c.created_by ? ` by ${c.created_by}` : ""}` : null],
            ]}
          />
        </Scroll>
      </>
    );
  }
  const failed = uc.gateway[svc] === null ? uc.notes[`gateway_${svc}`] : null;

  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="w-[400px] flex-none">
        <div className="m-2.5 mb-1.5 flex flex-none gap-1 rounded-lg bg-line-soft p-[3px]">
          {(Object.keys(SVC_LABEL) as Svc[]).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => {
                setSvc(k);
                setPicked(null);
              }}
              className="flex-1 whitespace-nowrap rounded-md px-1.5 py-1 text-xs font-semibold"
              style={k === svc ? { background: "#fff", color: UC.text, boxShadow: "0 1px 2px rgba(22,25,44,.12)" } : { color: "#5A5E78" }}
            >
              {SVC_LABEL[k]} {uc.gateway[k]?.length ?? ""}
            </button>
          ))}
        </div>
        <div className="flex-none px-2.5 pb-2">
          <SearchBox value={q} onChange={setQ} placeholder={`Search ${{ providers: "provider services", models: "model services", mcp: "MCP services" }[svc]}`} />
        </div>
        <Scroll className="border-t border-line">
          {failed && <Failed what={SVC_LABEL[svc]} reason={failed} />}
          {list.map((s) => (
            <Item key={s.full_name} on={s.full_name === current?.full_name} onClick={() => setPicked(s.full_name)} title={s.name} sub={`${s.catalog}.${s.schema}`} />
          ))}
          {!failed && !list.length && <Empty>None.</Empty>}
        </Scroll>
      </Box>
      <Box className="min-w-0 flex-1">{detail}</Box>
      <Side>
        <Panel title="How the parts fit">
          A <b className="text-ink">provider service</b> holds the link and key for an outside provider. A <b className="text-ink">model service</b> is the name that users and apps call. It routes to a provider service. An <b className="text-ink">MCP service</b> gives agents the tools of an outside server.
        </Panel>
        <Panel title="Provider keys">
          <Bar label="In a UC secret" n={keyCount("secret")} total={providers.length} color="#0B9B72" />
          <Bar label="Credential" n={keyCount("credential")} total={providers.length} color="#5E9FD0" />
          <Bar label="Inline" n={keyCount("inline")} total={providers.length} color="#A3A7BC" />
        </Panel>
      </Side>
    </div>
  );
}

// Metastore objects

type Obj = "external_locations" | "storage_credentials" | "service_credentials" | "connections" | "shares" | "recipients";
const OBJ_LABEL: Record<Obj, [string, string]> = {
  external_locations: ["External locations", "Cloud paths that Unity Catalog can read and write"],
  storage_credentials: ["Storage credentials", "Cloud roles behind the external locations"],
  service_credentials: ["Service credentials", "Cloud roles that code can use for other cloud services"],
  connections: ["Connections", "Links to outside systems"],
  shares: ["Shares", "Data that this metastore gives to others with Delta Sharing"],
  recipients: ["Recipients", "Who receives the shares"],
};

// null: not known. The SQL views have no isolation mode, cloud identity type or IP list.
const iso = (v: string | null) => (v === null ? <span className="text-muted">Not known</span> : v === "ISOLATED" ? <Tag tone="green">Bound</Tag> : <Tag tone="blue">Open</Tag>);
const known = (v: ReactNode) => (v === null || v === undefined ? <span className="text-muted">Not known</span> : v);

export function MetastoreView({ uc }: { uc: UcData }) {
  // Show only the lists that were read. Start on the first one.
  const [obj, setObj] = useState<Obj>(() => (Object.keys(OBJ_LABEL) as Obj[]).find((k) => uc.metastore[k] !== null) ?? "connections");
  const [q, setQ] = useState("");
  const ms = uc.metastore;
  const rows = (ms[obj] ?? []) as { name: string }[];
  const list = rows.filter((r) => matches(q, r.name));
  const usedBy = (cred: string) => (ms.external_locations ?? []).filter((l) => l.credential === cred).length;
  const table = (() => {
    switch (obj) {
      case "external_locations":
        return { head: ["Name", "URL", "Credential", "Workspaces", "Access", "Owner"], rows: (ms.external_locations ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, <Mono>{r.url}</Mono>, r.credential, iso(r.isolation), r.read_only ? <Tag tone="grey">Read only</Tag> : "Read and write", <Owner name={r.owner} />]) };
      case "storage_credentials":
        return { head: ["Name", "Cloud identity", "Used by", "Workspaces", "Owner"], rows: (ms.storage_credentials ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, known(r.identity), `${usedBy(r.name)} locations`, iso(r.isolation), <Owner name={r.owner} />]) };
      case "service_credentials":
        return { head: ["Name", "Cloud identity", "Workspaces", "Owner"], rows: (ms.service_credentials ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, known(r.identity), iso(r.isolation), <Owner name={r.owner} />]) };
      case "connections":
        return { head: ["Name", "Type", "URL", "Used by", "Owner"], rows: (ms.connections ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, r.type, r.url ? <Mono>{r.url}</Mono> : null, [...(uc.gateway.mcp ?? []).filter((x) => x.connection === r.name).map((x) => `MCP service ${x.name}`)].join(", ") || null, <Owner name={r.owner} />]) };
      case "shares":
        return { head: ["Name", "Objects", "Owner"], rows: (ms.shares ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, known(r.objects), <Owner name={r.owner} />]) };
      default:
        return { head: ["Name", "Type", "IP access list", "Owner"], rows: (ms.recipients ?? []).filter((r) => matches(q, r.name)).map((r) => [r.name, r.type === "TOKEN" ? "Open sharing token" : r.type === "DATABRICKS" ? "Databricks" : r.type, r.type === "TOKEN" ? (r.ip_access_list === null ? known(null) : r.ip_access_list ? "Set" : <Tag tone="amber">Not set</Tag>) : "Not needed", <Owner name={r.owner} />]) };
    }
  })();
  return (
    <div className="flex h-full min-h-0 flex-col">
      <Toolbar>
        <SearchBox value={q} onChange={setQ} placeholder="Search" className="w-60" />
        {(Object.keys(OBJ_LABEL) as Obj[]).filter((k) => ms[k] !== null).map((k) => (
          <Chip key={k} on={k === obj} onClick={() => setObj(k)}>
            {OBJ_LABEL[k][0]} {ms[k]?.length ?? ""}
          </Chip>
        ))}
      </Toolbar>
      <Box className="min-h-0 flex-1">
        <BoxHead title={<>{OBJ_LABEL[obj][0]} <span className="ml-1.5 font-normal text-muted">{OBJ_LABEL[obj][1]}</span></>} count={list.length} />
        {ms[obj] === null ? (
          <Failed what={OBJ_LABEL[obj][0]} reason={uc.notes[obj] ?? "not known"} />
        ) : (
          <Scroll>
            <table className="w-full border-collapse">
              <thead>
                <tr>{table.head.map((h) => <Th key={h}>{h}</Th>)}</tr>
              </thead>
              <tbody>
                {table.rows.map((r, i) => (
                  <tr key={i}>
                    {r.map((cell, j) => (
                      <Td key={j} className={j === 0 ? "font-semibold" : undefined}>
                        {cell ?? <span className="text-muted">None</span>}
                      </Td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {!table.rows.length && <Empty>None.</Empty>}
          </Scroll>
        )}
      </Box>
    </div>
  );
}

// Access map

const LV_CLASS: Record<Level, string> = {
  own: "bg-[#0E3F66] text-white",
  all: "bg-[#1B6AA5] text-white",
  write: "bg-[#5E9FD0] text-white",
  read: "bg-[#BBD7EE] text-[#124B78]",
  browse: "bg-[#E7F0F8] text-[#5A7A96]",
};

export function AccessView({ uc, data }: { uc: UcData; data: SectionData }) {
  const [q, setQ] = useState("");
  const [who, setWho] = useState<"all" | "groups" | "users">("all");
  const map = useMemo(() => accessMap(uc.catalogs), [uc.catalogs]);
  const catalogs = uc.catalogs.filter((c) => c.grants !== null || c.owner);
  const principals = [...map.keys()]
    .map((p) => ({ p, kind: principalKind(p, data.identity), n: map.get(p)!.size }))
    .filter((x) => matches(q, x.p, principalName(x.p, data.identity)) && (who === "all" || (who === "users") === (x.kind === "user")))
    .sort((a, b) => b.n - a.n || a.p.localeCompare(b.p));
  const risky = [...map.entries()].filter(([p]) => isAllUsers(p)).flatMap(([, row]) => [...row.entries()].filter(([, lv]) => lv === "write" || lv === "all").map(([c]) => c));
  const widest = [...map.entries()].map(([p, row]) => [p, row.size] as const).sort((a, b) => b[1] - a[1]).slice(0, 5);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <Toolbar>
        <SearchBox value={q} onChange={setQ} placeholder="Search principals" className="w-60" />
        <Chip on={who === "all"} onClick={() => setWho("all")}>All {map.size}</Chip>
        <Chip on={who === "groups"} onClick={() => setWho("groups")}>Groups and service principals</Chip>
        <Chip on={who === "users"} onClick={() => setWho("users")}>Users with direct grants</Chip>
        <span className="ml-auto flex flex-wrap items-center gap-3 text-[11px]">
          {(Object.keys(LV_CLASS) as Level[]).map((lv) => (
            <span key={lv} className="flex items-center gap-1.5">
              <span className={`inline-block h-3 w-3 rounded-sm ${LV_CLASS[lv]}`} />
              {lv === "all" ? "All privileges" : LEVEL_LABEL[lv]}
            </span>
          ))}
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-3 w-3 rounded-sm outline outline-2 -outline-offset-2 outline-[#C2255C]" />
            Risk
          </span>
        </span>
      </Toolbar>
      <div className="flex min-h-0 flex-1 gap-3">
        <Box className="min-w-0 flex-1">
          {uc.notes.grants && <Failed what="The grants" reason={uc.notes.grants} />}
          {/* Both scroll bars are here, so the catalog names stay at the top and the principals at the left. */}
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="border-separate border-spacing-0">
              <thead>
                <tr>
                  <th className="sticky left-0 top-0 z-[3] min-w-[230px] border-b border-r border-line bg-head px-2.5 pb-1.5 text-left align-bottom text-[11px] font-semibold text-muted">Principal</th>
                  {catalogs.map((c) => (
                    <th key={c.name} className="sticky top-0 z-[2] h-[110px] min-w-[64px] border-b border-line bg-head px-1 pb-1.5 align-bottom">
                      <span className="mx-auto block max-h-[100px] overflow-hidden text-ellipsis whitespace-nowrap text-[11px] font-semibold text-ink [transform:rotate(180deg)] [writing-mode:vertical-rl]" title={c.name}>
                        {c.name}
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {principals.map(({ p, kind }) => (
                  <tr key={p}>
                    <td className="sticky left-0 z-[1] whitespace-nowrap border-b border-r border-line-soft bg-white px-2.5 py-1.5 text-xs">
                      <span className={`mr-2 inline-flex h-[18px] w-[22px] items-center justify-center rounded text-[9px] font-semibold ${kind === "group" ? "bg-[#EEEBFF] text-[#3B2DB8]" : kind === "user" ? "bg-warn-bg text-warn" : "bg-[#DDF3EF] text-[#0A6B5F]"}`}>
                        {kind === "group" ? "G" : kind === "user" ? "U" : "SP"}
                      </span>
                      {principalName(p, data.identity)}
                    </td>
                    {catalogs.map((c) => {
                      const lv = map.get(p)?.get(c.name);
                      const risk = lv && isAllUsers(p) && (lv === "write" || lv === "all");
                      return (
                        <td key={c.name} className="border-b border-line-soft p-0">
                          <span
                            title={`${principalName(p, data.identity)} on ${c.name}: ${lv ? LEVEL_LABEL[lv] : "no access"}`}
                            className={`flex h-[34px] items-center justify-center border-l border-white text-[10px] font-semibold ${lv ? LV_CLASS[lv] : "bg-head"} ${risk ? "outline outline-2 -outline-offset-[3px] outline-[#C2255C]" : ""}`}
                          >
                            {lv ? LEVEL_LABEL[lv] : ""}
                          </span>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            {!principals.length && <Empty>No principals match.</Empty>}
          </div>
        </Box>
        <Side>
          <Panel title="What the access map shows">
            Each row is a group, service principal or user. Each column is a catalog. A cell shows the highest access that the row has on that catalog. An empty cell means no access. The data comes from the grants on each catalog.
          </Panel>
          <Panel title="Access levels">
            <b className="text-ink">Read</b>: USE CATALOG and SELECT. <b className="text-ink">Write</b>: also MODIFY or CREATE. <b className="text-ink">All</b>: ALL PRIVILEGES. <b className="text-ink">Browse</b>: can see names only.
          </Panel>
          <Panel title="Widest access">
            {widest.map(([p, n]) => (
              <Bar key={p} label={principalName(p, data.identity)} n={n} total={uc.catalogs.length} color={UC.main} />
            ))}
            <span className="mt-1 block text-[11px]">Number of catalogs, of {uc.catalogs.length}, that each principal can use.</span>
          </Panel>
          {risky.length > 0 && (
            <Panel title="Risk" tone="risk">
              All users can write to {risky.join(", ")}.
            </Panel>
          )}
        </Side>
      </div>
    </div>
  );
}

