// Catalogs view: catalog, then schema, then type, then asset (spec FR-19).
// Schemas, assets and asset detail are read only when the admin selects them.

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { day } from "@/lib/format";
import type { SectionData, UcAsset, UcAssetDetail, UcCatalog, UcCatalogAssets, UcData, UcVersion } from "@/lib/types";
import { hereMode, LEVEL_LABEL, levelOf, principalName, PROVIDER_LABEL, rateText, versionText } from "@/lib/uc";
import { Box, BoxHead, Chip, Empty, Failed, Item, KV, matches, Mono, Note, Owner, Pager, Scroll, SearchBox, Tag, Td, Th, UC, usePages } from "./ui";

type TypeKey = "table" | "view" | "volume" | "function" | "model" | "secret" | "service";
const TYPES: { key: TypeKey; label: string }[] = [
  { key: "table", label: "Tables" },
  { key: "view", label: "Views" },
  { key: "volume", label: "Volumes" },
  { key: "function", label: "Functions" },
  { key: "model", label: "Models" },
  { key: "secret", label: "Secrets" },
  { key: "service", label: "AI Gateway" },
];
const SUB_LABEL: Record<string, string> = {
  managed: "managed",
  external: "external",
  streaming: "streaming",
  foreign: "foreign",
  standard: "standard",
  materialized: "materialized",
  metric: "metric",
};
const LAYERS: [RegExp, string][] = [
  [/landing|raw_?zone/i, "Landing"],
  [/bronze/i, "Bronze"],
  [/silver/i, "Silver"],
  [/gold/i, "Gold"],
];

function layer(schema: string): string | null {
  return LAYERS.find(([re]) => re.test(schema))?.[1] ?? null;
}

const cache = new Map<string, UcCatalogAssets>();

function kindLabel(a: UcAsset): string {
  switch (a.kind) {
    case "table":
      return a.sub === "streaming" ? "Streaming table" : a.sub === "external" ? "External table" : a.sub === "foreign" ? "Foreign table" : "Managed table";
    case "view":
      return a.sub === "materialized" ? "Materialized view" : a.sub === "metric" ? "Metric view" : "View";
    case "volume":
      return a.sub === "external" ? "External volume" : "Managed volume";
    case "function":
      return `${a.sub} function`;
    case "model":
      return "Registered model";
    case "secret":
      return "UC secret";
    default:
      return a.sub;
  }
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

export function CatalogsView({ uc, data, timeZone, base, onOpen }: { uc: UcData; data: SectionData; timeZone: string; base: string; onOpen: (view: "models" | "gateway") => void }) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "bound" | "foreign" | "shared">("all");
  const [selected, setSelected] = useState<string | null>(uc.catalogs[0]?.name ?? null);
  const counts = {
    all: uc.catalogs.length,
    bound: uc.catalogs.filter((c) => c.isolation === "ISOLATED").length,
    foreign: uc.catalogs.filter((c) => c.type === "Foreign").length,
    shared: uc.catalogs.filter((c) => c.type === "Delta Sharing").length,
  };
  const list = useMemo(
    () =>
      uc.catalogs.filter(
        (c) =>
          matches(q, c.name, c.owner) &&
          (filter === "all" ||
            (filter === "bound" && c.isolation === "ISOLATED") ||
            (filter === "foreign" && c.type === "Foreign") ||
            (filter === "shared" && c.type === "Delta Sharing")),
      ),
    [uc.catalogs, q, filter],
  );
  const pages = usePages(list, 25);
  const catalog = uc.catalogs.find((c) => c.name === selected) ?? null;

  return (
    <div className="flex h-full min-h-0 gap-3">
      <Box className="w-[230px] flex-none">
        <div className="flex-none p-2.5">
          <SearchBox value={q} onChange={setQ} placeholder={`Search ${uc.catalogs.length} catalogs`} />
          <div className="mt-2 flex flex-wrap gap-1">
            <Chip on={filter === "all"} onClick={() => setFilter("all")}>All {counts.all}</Chip>
            <Chip on={filter === "bound"} onClick={() => setFilter("bound")}>Bound {counts.bound}</Chip>
            {counts.foreign > 0 && <Chip on={filter === "foreign"} onClick={() => setFilter("foreign")}>Foreign {counts.foreign}</Chip>}
            {counts.shared > 0 && <Chip on={filter === "shared"} onClick={() => setFilter("shared")}>Shared {counts.shared}</Chip>}
          </div>
        </div>
        <Scroll className="overflow-x-hidden border-t border-line">
          {pages.shown.map((c) => (
            <Item
              key={c.name}
              on={c.name === selected}
              onClick={() => setSelected(c.name)}
              title={c.name}
              sub={<Owner name={c.owner} />}
              right={
                <>
                  {c.type !== "Managed" && <Tag tone="violet">{c.type === "Delta Sharing" ? "Shared" : c.type}</Tag>}
                  <HereTag c={c} id={uc.workspace_id} />
                </>
              }
            />
          ))}
          {!list.length && <Empty>No catalogs match.</Empty>}
        </Scroll>
        <Pager p={pages} />
      </Box>
      {catalog ? <CatalogDetail key={catalog.name} catalog={catalog} uc={uc} data={data} timeZone={timeZone} base={base} onOpen={onOpen} /> : <Box className="flex-1"><Empty>Select a catalog.</Empty></Box>}
    </div>
  );
}

function HereTag({ c, id }: { c: UcCatalog; id: number | null }) {
  const mode = hereMode(c, id);
  if (mode === "open") return <Tag tone="blue">Open</Tag>;
  if (mode === "rw") return <Tag tone="green">Bound</Tag>;
  if (mode === "ro") return <Tag tone="amber">Read only</Tag>;
  if (mode === "no") return <Tag tone="grey">Not here</Tag>;
  return <Tag tone="grey">Bound</Tag>;
}

function CatalogDetail({ catalog, uc, data, timeZone, base, onOpen }: { catalog: UcCatalog; uc: UcData; data: SectionData; timeZone: string; base: string; onOpen: (view: "models" | "gateway") => void }) {
  const [tab, setTab] = useState<"assets" | "grants" | "bindings">("assets");
  const mode = hereMode(catalog, uc.workspace_id);
  return (
    <Box className="min-w-0 flex-1">
      <div className="flex flex-none items-center justify-between gap-3 border-b border-line px-3.5 py-2.5">
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 text-base font-semibold">
            <span className="truncate">{catalog.name}</span>
            {mode === "rw" && <Tag tone="green">Read and write here</Tag>}
            {mode === "ro" && <Tag tone="amber">Read only here</Tag>}
            {mode === "open" && <Tag tone="blue">Open to all workspaces</Tag>}
          </h3>
          <p className="mt-0.5 truncate text-[11px] text-muted">
            {catalog.type} catalog{catalog.schemas != null ? ` with ${plural(catalog.schemas, "schema")}` : ""}. Owner {catalog.owner ?? "not known"}.
            {catalog.isolation === "ISOLATED" ? ` Isolated, bound to ${catalog.bindings ? plural(catalog.bindings.length, "workspace") : "some workspaces"}.` : ""}
            {catalog.created_time ? ` Created ${day(catalog.created_time, timeZone)}.` : ""}
          </p>
        </div>
        <div className="flex flex-none gap-1 rounded-lg bg-line-soft p-[3px] text-xs font-semibold">
          {(
            [
              ["assets", "Schemas and assets"],
              ["grants", `Grants${catalog.grants ? ` (${catalog.grants.length})` : ""}`],
              ["bindings", `Bindings${catalog.bindings ? ` (${catalog.bindings.length})` : ""}`],
            ] as const
          )
            // Show a sub-tab only when its data was read.
            .filter(([k]) => (k === "grants" ? catalog.grants !== null : k === "bindings" ? catalog.bindings !== null : true))
            .map(([k, label]) => (
            <button key={k} type="button" onClick={() => setTab(k)} className="rounded-md px-2.5 py-1" style={tab === k ? { background: "#fff", color: UC.text, boxShadow: "0 1px 2px rgba(22,25,44,.12)" } : { color: "#5A5E78" }}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {tab === "assets" && <Assets catalog={catalog} uc={uc} data={data} timeZone={timeZone} base={base} onOpen={onOpen} />}
      {tab === "grants" && <Grants catalog={catalog} uc={uc} data={data} />}
      {tab === "bindings" && <Bindings catalog={catalog} uc={uc} />}
    </Box>
  );
}

function Grants({ catalog, uc, data }: { catalog: UcCatalog; uc: UcData; data: SectionData }) {
  if (!catalog.grants) return <Failed what="The grants" reason={uc.notes.grants ?? "not known"} />;
  return (
    <Scroll>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <Th>Principal</Th>
            <Th>Level</Th>
            <Th>Privileges</Th>
          </tr>
        </thead>
        <tbody>
          {catalog.owner && (
            <tr>
              <Td className="font-semibold">{principalName(catalog.owner, data.identity)}</Td>
              <Td><Tag tone="blue">Owner</Tag></Td>
              <Td className="text-muted">All privileges, as owner</Td>
            </tr>
          )}
          {catalog.grants.map((g) => {
            const lv = levelOf(g.privileges);
            return (
              <tr key={g.principal}>
                <Td className="font-semibold">{principalName(g.principal, data.identity)}</Td>
                <Td>{lv ? <Tag tone={lv === "browse" ? "grey" : "blue"}>{LEVEL_LABEL[lv]}</Tag> : null}</Td>
                <Td className="text-muted">{g.privileges.map((p) => p.replaceAll("_", " ")).join(", ")}</Td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!catalog.grants.length && <Empty>No grants on this catalog. Only the owner and admins can use it.</Empty>}
    </Scroll>
  );
}

function Bindings({ catalog, uc }: { catalog: UcCatalog; uc: UcData }) {
  if (catalog.isolation !== "ISOLATED") return <Empty>This catalog is open: all workspaces on the metastore can use it.</Empty>;
  if (!catalog.bindings) return <Failed what="The bindings" reason={uc.notes.bindings ?? "not known"} />;
  return (
    <Scroll>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <Th>Workspace ID</Th>
            <Th>Access</Th>
          </tr>
        </thead>
        <tbody>
          {catalog.bindings.map((b) => (
            <tr key={b.workspace_id}>
              <Td>
                <Mono>{b.workspace_id}</Mono> {b.workspace_id === uc.workspace_id && <Tag tone="grey">This workspace</Tag>}
              </Td>
              <Td>{b.mode === "ro" ? <Tag tone="amber">Read only</Tag> : <Tag tone="green">Read and write</Tag>}</Td>
            </tr>
          ))}
        </tbody>
      </table>
      <Note>
        <span className="block px-3 py-2">The Workspace bindings tile shows the names of the workspaces.</span>
      </Note>
    </Scroll>
  );
}

/** Catalog assets, plus models, secrets and AI Gateway services from the refresh. */
function useAssets(catalog: string, uc: UcData) {
  const [state, setState] = useState<{ data: UcCatalogAssets | null; error: string | null }>({ data: cache.get(catalog) ?? null, error: null });
  useEffect(() => {
    if (cache.has(catalog)) return;
    let live = true;
    api
      .ucCatalog(catalog)
      .then((d) => {
        cache.set(catalog, d);
        if (live) setState({ data: d, error: null });
      })
      .catch((e) => live && setState({ data: null, error: String(e.message ?? e) }));
    return () => {
      live = false;
    };
  }, [catalog]);
  const extra: UcAsset[] = useMemo(
    () => [
      ...(uc.models ?? []).filter((m) => m.catalog === catalog).map((m) => ({ schema: m.schema, name: m.name, kind: "model" as const, sub: "registered" })),
      ...(uc.secrets ?? []).filter((s) => s.catalog === catalog).map((s) => ({ schema: s.schema, name: s.name, kind: "secret" as const, sub: "secret" })),
      ...(uc.gateway.providers ?? []).filter((s) => s.catalog === catalog).map((s) => ({ schema: s.schema, name: s.name, kind: "service" as const, sub: "Model provider service" })),
      ...(uc.gateway.models ?? []).filter((s) => s.catalog === catalog).map((s) => ({ schema: s.schema, name: s.name, kind: "service" as const, sub: "Model service" })),
      ...(uc.gateway.mcp ?? []).filter((s) => s.catalog === catalog).map((s) => ({ schema: s.schema, name: s.name, kind: "service" as const, sub: "MCP service" })),
    ],
    [catalog, uc],
  );
  // Leave out the "default" schema and its assets. The back end also leaves them out.
  const assets = useMemo(() => (state.data ? [...state.data.assets, ...extra].filter((a) => a.schema !== "default") : []), [state.data, extra]);
  return { ...state, assets };
}

function Assets({ catalog, uc, data, timeZone, base, onOpen }: { catalog: UcCatalog; uc: UcData; data: SectionData; timeZone: string; base: string; onOpen: (view: "models" | "gateway") => void }) {
  const { data: read, error, assets } = useAssets(catalog.name, uc);
  const [schema, setSchema] = useState<string | null>(null);
  const [type, setType] = useState<TypeKey>("table");
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<UcAsset | null>(null);

  const inScope = useMemo(() => assets.filter((a) => schema === null || a.schema === schema), [assets, schema]);
  const strip = TYPES.map((t) => {
    const items = inScope.filter((a) => a.kind === t.key);
    const subs = new Map<string, number>();
    for (const a of items) subs.set(a.sub, (subs.get(a.sub) ?? 0) + 1);
    const text =
      t.key === "table" || t.key === "view"
        ? [...subs.entries()].map(([s, n]) => `${n} ${SUB_LABEL[s] ?? s}`).join(", ")
        : t.key === "function"
          ? [...subs.keys()].join(" and ")
          : t.key === "secret"
            ? "Names only"
            : t.key === "service"
              ? "Services"
              : t.key === "volume"
                ? [...subs.entries()].map(([s, n]) => `${n} ${s}`).join(", ")
                : "Registered";
    // A part that was not read shows a note, never 0.
    const cut =
      t.key === "model"
        ? uc.models === null
        : t.key === "secret"
          ? uc.secrets === null
          : t.key === "service"
            ? [uc.gateway.providers, uc.gateway.models, uc.gateway.mcp].every((x) => x === null)
            : t.key === "volume" || t.key === "function"
              ? Boolean(read?.notes[t.key === "volume" ? "volumes" : "functions"])
              : false;
    return { ...t, n: items.length, text: cut ? "See Catalog Explorer" : items.length ? text : "None", cut };
  });
  // Show the first type that has assets, when the chosen type has none.
  useEffect(() => {
    if (!read) return;
    const current = strip.find((s) => s.key === type);
    if (current && current.n === 0) {
      const first = strip.find((s) => s.n > 0);
      if (first) setType(first.key);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [read, schema]);

  const list = inScope.filter((a) => a.kind === type && matches(q, a.name, a.schema));
  useEffect(() => setPicked(list[0] ?? null), [schema, type, read]); // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <Failed what="The schemas of this catalog" reason={error} />;
  if (!read) return <Empty>Reading the schemas and assets of {catalog.name}.</Empty>;

  const perSchema = (name: string) => {
    const items = assets.filter((a) => a.schema === name);
    const parts = TYPES.map((t) => [t, items.filter((a) => a.kind === t.key).length] as const)
      .filter(([, n]) => n)
      .map(([t, n]) => (t.key === "service" ? `${n} AI Gateway` : plural(n, t.label.toLowerCase().replace(/s$/, ""))));
    return parts.join(", ") || "Empty";
  };
  // Databricks makes a "default" schema in each catalog. Hide it when it is empty.
  const shownSchemas = read.schemas.filter((s) => s.name !== "default" || assets.some((a) => a.schema === "default"));

  return (
    <>
      <div className="grid flex-none grid-cols-7 gap-1.5 px-3.5 py-2.5">
        {strip.map((s) => (
          <button
            key={s.key}
            type="button"
            disabled={s.cut}
            onClick={() => setType(s.key)}
            title={s.cut ? "Databricks apps cannot read this as you yet. Catalog Explorer shows it." : undefined}
            className="rounded-lg border px-2 py-1 text-left disabled:cursor-default"
            style={s.key === type && !s.cut ? { borderColor: UC.main, background: UC.sel, boxShadow: `inset 0 0 0 1px ${UC.main}` } : { borderColor: "#EEF0F6", background: "#FAFAFD", opacity: s.n || s.cut ? 1 : 0.45 }}
          >
            <span className="block text-[11px] text-muted">{s.label}</span>
            {s.cut ? <span className="block text-[12px] leading-[22px] text-muted">Not in app</span> : <span className="block font-mono text-[15px]">{s.n}</span>}
            <span className="block truncate text-[10px] text-muted" title={s.text}>{s.text}</span>
          </button>
        ))}
      </div>
      <div className="flex min-h-0 flex-1 gap-2.5 px-3.5 pb-3">
        <Box className="w-[180px] flex-none">
          <BoxHead title="Schemas" count={shownSchemas.length} />
          <Scroll>
            <Item on={schema === null} onClick={() => setSchema(null)} title="All schemas" sub={`${assets.length} assets`} />
            {shownSchemas.map((s) => (
              <Item
                key={s.name}
                on={schema === s.name}
                onClick={() => setSchema(s.name)}
                title={
                  <>
                    {s.name}
                    {layer(s.name) && (
                      <span className="ml-1.5 rounded px-1.5 py-px align-[1px] text-[10px] font-semibold" style={{ background: UC.sel, color: UC.text }}>
                        {layer(s.name)}
                      </span>
                    )}
                  </>
                }
                sub={perSchema(s.name)}
              />
            ))}
          </Scroll>
        </Box>
        <Box className="min-w-0 flex-1">
          <BoxHead
            title={`${TYPES.find((t) => t.key === type)!.label} in ${schema ?? "all schemas"}`}
            count={list.length}
            right={<SearchBox value={q} onChange={setQ} placeholder="Search" className="h-7 w-28" />}
          />
          <Scroll>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <Th>Name</Th>
                  {schema === null && <Th>Schema</Th>}
                  <Th>Type</Th>
                </tr>
              </thead>
              <tbody>
                {list.map((a) => {
                  const on = picked?.name === a.name && picked.schema === a.schema;
                  return (
                    <tr key={`${a.schema}.${a.name}`} onClick={() => setPicked(a)} className="cursor-pointer" style={on ? { background: UC.sel } : undefined}>
                      <Td className="font-semibold">{a.name}</Td>
                      {schema === null && <Td className="text-muted">{a.schema}</Td>}
                      <Td className="text-muted">{kindLabel(a)}</Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!list.length && <Empty>Nothing of this type here.</Empty>}
          </Scroll>
        </Box>
        <Box className="w-[280px] flex-none">
          {picked ? <AssetDetail key={`${picked.kind}:${picked.schema}.${picked.name}`} catalog={catalog.name} asset={picked} uc={uc} data={data} timeZone={timeZone} base={base} onOpen={onOpen} /> : <Empty>Select an asset.</Empty>}
        </Box>
      </div>
    </>
  );
}

/** Tables and views open the table page in Catalog Explorer. Other assets open the schema page. */
function ExplorerLink({ base, path }: { base: string; path: string[] }) {
  if (!base) return <p className="px-3 pb-3 text-[11px] text-muted">Catalog Explorer has the full detail.</p>;
  const href = `${base}/explore/data/${path.map(encodeURIComponent).join("/")}`;
  return (
    <a href={href} target="_blank" rel="noreferrer" className="mx-3 mb-3 inline-flex items-center gap-1.5 text-xs font-semibold" style={{ color: UC.main }}>
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
      </svg>
      Open in Catalog Explorer
    </a>
  );
}

function AssetDetail({ catalog, asset, uc, data, timeZone, base, onOpen }: { catalog: string; asset: UcAsset; uc: UcData; data: SectionData; timeZone: string; base: string; onOpen: (view: "models" | "gateway") => void }) {
  const full = `${catalog}.${asset.schema}.${asset.name}`;
  const dt = (ms: number | null | undefined) => (ms ? day(ms, timeZone) : null);
  const [detail, setDetail] = useState<UcAssetDetail | null>(null);
  const [versions, setVersions] = useState<UcVersion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reads = ["table", "view", "volume", "function"].includes(asset.kind);

  useEffect(() => {
    let live = true;
    if (reads) api.ucAsset(asset.kind, full).then((d) => live && setDetail(d)).catch((e) => live && setError(String(e.message ?? e)));
    if (asset.kind === "model")
      api.ucVersions([full]).then((d) => live && setVersions(d.versions[full] ?? [])).catch((e) => live && setError(String(e.message ?? e)));
    return () => {
      live = false;
    };
  }, [asset.kind, full, reads]);

  const head = <BoxHead title={asset.name} right={<Tag tone={asset.kind === "service" ? "plum" : asset.kind === "function" ? "violet" : "grey"}>{kindLabel(asset)}</Tag>} />;
  if (error) return <>{head}<Failed what="The detail" reason={error} /></>;

  if (asset.kind === "secret") {
    const s = uc.secrets?.find((x) => x.full_name === full);
    return (
      <>
        {head}
        <Scroll>
          <KV rows={[["Full name", <Mono>{full}</Mono>], ["Owner", <Owner name={s?.owner} />], ["Expires", s?.expire_time ? dt(s.expire_time) : "No expiry"], ["Created", s?.created_time ? `${dt(s.created_time)}${s.created_by ? ` by ${s.created_by}` : ""}` : null], ["Comment", s?.comment ?? "None"]]} />
          <p className="px-3 text-[11px] text-muted">The page shows names and dates only. It never reads a secret value.</p>
        </Scroll>
      </>
    );
  }
  if (asset.kind === "service") {
    const p = uc.gateway.providers?.find((x) => x.full_name === full);
    const m = uc.gateway.models?.find((x) => x.full_name === full);
    const c = uc.gateway.mcp?.find((x) => x.full_name === full);
    const rows: [string, React.ReactNode][] = p
      ? [["Provider", PROVIDER_LABEL[p.provider ?? ""] ?? p.provider], ["Key kept in", p.key_kind === "secret" ? <><Tag tone="green">UC secret</Tag> <Mono>{p.key_ref}</Mono></> : p.key_kind === "credential" ? `Service credential ${p.key_ref ?? ""}` : p.key_kind === "inline" ? "Inline, stored by Databricks" : "None"]]
      : m
        ? [["Routes to", m.destinations.map((d) => d.name).join(", ") || "None"], ["Rate limits", m.rate_limits.map(rateText).join("; ") || "None"]]
        : c
          ? [["Connection", c.connection], ["Tools allowed", c.tools.join(", ") || "All tools of the server"]]
          : [];
    const owner = p?.owner ?? m?.owner ?? c?.owner;
    return (
      <>
        {head}
        <Scroll>
          <KV rows={[["Full name", <Mono>{full}</Mono>], ...rows, ["Owner", <Owner name={owner} />]]} />
          <button type="button" className="px-3 text-xs font-semibold" style={{ color: UC.main }} onClick={() => onOpen("gateway")}>
            Open in the AI Gateway view
          </button>
        </Scroll>
      </>
    );
  }
  if (asset.kind === "model") {
    const m = uc.models?.find((x) => x.full_name === full);
    return (
      <>
        {head}
        <Scroll>
          <KV
            rows={[
              ["Full name", <Mono>{full}</Mono>],
              ["Owner", <Owner name={m?.owner} />],
              ["Versions", versions ? <Mono>{versions.length ? `${versions.length}: ${versionText(versions.map((v) => v.version))}` : "None"}</Mono> : "Reading"],
              ["Aliases", m?.aliases.length ? m.aliases.map((a) => `${a.alias}: v${a.version}`).join(", ") : "None"],
              ["Changed", dt(m?.updated_time)],
            ]}
          />
          <button type="button" className="px-3 text-xs font-semibold" style={{ color: UC.main }} onClick={() => onOpen("models")}>
            Open in the Models view
          </button>
        </Scroll>
      </>
    );
  }
  if (!detail) return <>{head}<Empty>Reading the detail.</Empty></>;

  if (detail.kind === "function") {
    return (
      <>
        {head}
        <Scroll>
          <KV
            rows={[
              ["Full name", <Mono>{detail.full_name}</Mono>],
              ["Parameters", detail.parameters?.length ? <Mono>{detail.parameters.map((p) => <span key={p.name} className="block">{p.name} {p.type}</span>)}</Mono> : "None"],
              ["Returns", <Mono>{detail.returns}</Mono>],
              ["Deterministic", detail.deterministic === null || detail.deterministic === undefined ? null : detail.deterministic ? "Yes" : "No"],
              ["Runs as", detail.security === "DEFINER" ? "Owner (DEFINER)" : detail.security],
              ["Reads data", detail.data_access === "NO_SQL" ? "No" : detail.data_access ? detail.data_access.replaceAll("_", " ").toLowerCase() : null],
              ["Owner", <Owner name={detail.owner} />],
              ["Created", detail.created_time ? `${dt(detail.created_time)}${detail.created_by ? ` by ${detail.created_by}` : ""}` : null],
              ["Comment", detail.comment ?? "None"],
            ]}
          />
          <p className="px-3 pb-2 text-[11px] text-muted">The page does not show the function body.</p>
          <ExplorerLink base={base} path={[catalog, asset.schema]} />
        </Scroll>
      </>
    );
  }
  if (detail.kind === "volume") {
    return (
      <>
        {head}
        <Scroll>
          <KV rows={[["Full name", <Mono>{detail.full_name}</Mono>], ["Storage", <Mono>{detail.storage}</Mono>], ["Owner", <Owner name={detail.owner} />], ["Created", detail.created_time ? `${dt(detail.created_time)}${detail.created_by ? ` by ${detail.created_by}` : ""}` : null], ["Changed", dt(detail.updated_time)], ["Comment", detail.comment ?? "None"]]} />
          <ExplorerLink base={base} path={[catalog, asset.schema]} />
        </Scroll>
      </>
    );
  }
  const pipeline = detail.pipeline_id ? data.jobs?.pipelines.find((p) => p.pipeline_id === detail.pipeline_id)?.name ?? detail.pipeline_id : null;
  return (
    <>
      {head}
      <Scroll>
        <KV
          rows={[
            ["Full name", <Mono>{detail.full_name}</Mono>],
            ["Format", detail.format ? detail.format.charAt(0) + detail.format.slice(1).toLowerCase() : "Not known"],
            ["Owner", <Owner name={detail.owner} />],
            ["Columns", detail.columns ?? null],
            ["Column masks", detail.masked_columns ? <Tag tone="green">{plural(detail.masked_columns, "column")}</Tag> : "None"],
            ["Row filter", detail.row_filter ?? "None"],
            ["Written by", pipeline ? `Pipeline ${pipeline}` : "Not a pipeline table"],
            ["Created", detail.created_time ? `${dt(detail.created_time)}${detail.created_by ? ` by ${detail.created_by}` : ""}` : null],
            ["Changed", dt(detail.updated_time)],
            ["Storage", detail.storage === "managed" ? "Managed by Unity Catalog" : <Mono>{detail.storage}</Mono>],
            ["Comment", detail.comment ?? "None"],
          ]}
        />
        <p className="px-3 pb-2 text-[11px] text-muted">The page shows the column count only. It does not list columns or read data.</p>
        <ExplorerLink base={base} path={[catalog, asset.schema, asset.name]} />
      </Scroll>
    </>
  );
}
