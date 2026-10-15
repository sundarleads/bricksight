// Shared explorer layout for the admin tabs: tiles, charts, a paged list and a detail box.

import { ChevronLeft, ChevronRight, Info, Search, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Colours of one tab: main, tile background, tile border, selected background, text. */
export interface Palette {
  main: string;
  soft: string;
  border: string;
  selected: string;
  text: string;
}

export const PALETTES = {
  identity: { main: "#6246EA", soft: "#F6F5FF", border: "#E1DDFB", selected: "#EEEBFF", text: "#3B2DB8" },
  compute: { main: "#0A7C6E", soft: "#F2FAF8", border: "#CDEBE4", selected: "#DDF3EF", text: "#0A6B5F" },
  jobs: { main: "#C0521C", soft: "#FFF7F1", border: "#F5D9C6", selected: "#FFEBDD", text: "#8F3A0E" },
  secrets: { main: "#C2255C", soft: "#FFF5F7", border: "#F5CFD9", selected: "#FDE4E8", text: "#9B1C3C" },
  settings: { main: "#2F4A61", soft: "#F4F7FA", border: "#D5DFE8", selected: "#E7EDF2", text: "#2F4A61" },
} satisfies Record<string, Palette>;

export interface Column<T> {
  label: string;
  value: (item: T) => ReactNode;
}

/** A table under the summary. Each selected item adds its rows. */
export interface DetailTable<T> {
  title: string;
  columns: string[];
  rows: (item: T) => ReactNode[][];
  empty?: string;
  note?: ReactNode;
}

/** A bar chart above the list. A click on a bar filters the list. */
export interface Chart<T> {
  key: string;
  title: string;
  value: (item: T) => string;
  // Bars that always show, in this order. Other values follow.
  order?: string[];
  chip?: (value: string) => string;
}

export interface View<T> {
  key: string;
  label: string;
  count: ReactNode;
  sub: ReactNode;
  items: T[];
  id: (item: T) => string;
  name: (item: T) => string;
  line: (item: T) => string;
  search?: (item: T) => string;
  // The first column is the name.
  columns: Column<T>[];
  // true: one column for each selected item (good for 2 to 5 items).
  compare?: boolean;
  details?: DetailTable<T>[];
  charts?: Chart<T>[];
  note?: ReactNode;
  // A control above the list, for example a slider.
  top?: ReactNode;
  limit: number;
  noun: string;
  empty?: string;
}

// The views of one tab have different item types.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnyView = View<any>;

interface ViewState {
  query: string;
  page: number;
  size: number;
  // null: nothing chosen yet, so the first item shows.
  selected: string[] | null;
  filters: Record<string, string>;
}

const START: ViewState = { query: "", page: 0, size: 10, selected: null, filters: {} };
const SIZES = [10, 20, 50, 100, 200];
const TILE_COLUMNS: Record<number, string> = {
  3: "lg:grid-cols-3",
  4: "lg:grid-cols-4",
  5: "lg:grid-cols-5",
  6: "lg:grid-cols-3 2xl:grid-cols-6",
};

export function Note({ children, palette }: { children: ReactNode; palette: Palette }) {
  return (
    <div
      className="mb-3.5 flex items-start gap-2.5 rounded-[10px] border px-3.5 py-2.5 text-[13px]"
      style={{ background: palette.soft, borderColor: palette.border, color: palette.text }}
    >
      <Info size={16} className="mt-px flex-none" aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}

export function Explorer({ views, palette }: { views: AnyView[]; palette: Palette }) {
  const [active, setActive] = useState(views[0]?.key ?? "");
  const [states, setStates] = useState<Record<string, ViewState>>({});
  const view = views.find((v) => v.key === active) ?? views[0];
  if (!view) return null;
  const state = states[view.key] ?? START;
  const set = (patch: Partial<ViewState>) => setStates((all) => ({ ...all, [view.key]: { ...(all[view.key] ?? START), ...patch } }));

  // Filters from the charts, then the search text.
  let items = view.items;
  for (const chart of view.charts ?? []) {
    const wanted = state.filters[chart.key];
    if (wanted) items = items.filter((x) => chart.value(x) === wanted);
  }
  const query = state.query.trim().toLowerCase();
  if (query) items = items.filter((x) => (view.search ? view.search(x) : view.name(x)).toLowerCase().includes(query));

  const pages = Math.max(1, Math.ceil(items.length / state.size));
  const page = Math.min(state.page, pages - 1);
  const shown = items.slice(page * state.size, (page + 1) * state.size);
  const selected = state.selected ?? (items[0] ? [view.id(items[0])] : []);
  const chosen = selected.map((id) => view.items.find((x) => view.id(x) === id)).filter((x) => x !== undefined);
  const full = selected.length >= view.limit;

  const toggle = (id: string) => {
    if (selected.includes(id)) set({ selected: selected.filter((s) => s !== id) });
    else if (!full) set({ selected: [...selected, id] });
  };
  const pageIds = shown.map(view.id);
  const pageAll = pageIds.length > 0 && pageIds.every((id) => selected.includes(id));
  const selectPage = (on: boolean) => {
    if (!on) return set({ selected: selected.filter((id) => !pageIds.includes(id)) });
    const next = [...selected];
    for (const id of pageIds) if (!next.includes(id) && next.length < view.limit) next.push(id);
    set({ selected: next });
  };

  return (
    // On a wide screen the tab fits the card. Only the list and the detail box scroll.
    <div className="2xl:flex 2xl:min-h-0 2xl:flex-1 2xl:flex-col 2xl:*:flex-none">
      <div className={cn("mb-3.5 grid grid-cols-2 gap-3", TILE_COLUMNS[views.length] ?? "lg:grid-cols-4")}>
        {views.map((v) => {
          const on = v.key === view.key;
          return (
            <button
              key={v.key}
              onClick={() => setActive(v.key)}
              aria-pressed={on}
              className="rounded-xl border px-3.5 py-3 text-left text-ink"
              style={{
                background: on ? palette.selected : palette.soft,
                borderColor: on ? palette.main : palette.border,
                boxShadow: on ? `inset 0 0 0 1px ${palette.main}` : undefined,
              }}
            >
              <div className="text-[13px] font-medium" style={{ color: palette.text }}>
                {v.label}
              </div>
              <div className="font-mono text-[26px] leading-tight">{v.count}</div>
              <div className="text-xs text-muted">{v.sub}</div>
            </button>
          );
        })}
      </div>

      {view.note && <Note palette={palette}>{view.note}</Note>}
      {view.top}

      {view.charts && view.items.length > 0 && (
        <div className="mb-3.5 grid gap-4 md:grid-cols-2">
          {view.charts.map((chart) => (
            <BarChart
              key={chart.key}
              chart={chart}
              items={view.items}
              palette={palette}
              current={state.filters[chart.key]}
              onPick={(value) =>
                set({ page: 0, filters: { ...state.filters, [chart.key]: state.filters[chart.key] === value ? "" : value } })
              }
            />
          ))}
        </div>
      )}

      {Object.values(state.filters).some(Boolean) && (
        <div className="mb-3.5 flex flex-wrap items-center gap-2 text-[13px]">
          <span className="text-muted">Filter:</span>
          {(view.charts ?? [])
            .filter((c) => state.filters[c.key])
            .map((c) => (
              <button
                key={c.key}
                onClick={() => set({ page: 0, filters: { ...state.filters, [c.key]: "" } })}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-white"
                style={{ background: palette.main }}
                aria-label={`Clear filter ${state.filters[c.key]}`}
              >
                {c.chip ? c.chip(state.filters[c.key]) : state.filters[c.key]}
                <X size={12} aria-hidden="true" />
              </button>
            ))}
        </div>
      )}

      <div className="flex flex-col gap-4 lg:h-[620px] lg:flex-row 2xl:!flex-1 2xl:h-auto 2xl:min-h-[300px]">
        <div className="flex h-[460px] flex-col overflow-hidden rounded-xl border border-line lg:h-auto lg:w-[300px] lg:flex-none">
          <div className="border-b border-line p-2.5">
            <label className="relative block">
              <span className="sr-only">Search by name</span>
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input
                value={state.query}
                onChange={(e) => set({ query: e.target.value, page: 0 })}
                placeholder="Search by name"
                className="h-9 w-full rounded-lg border border-[#d9dce8] pl-9 pr-3 text-sm outline-none focus:border-[color:var(--c)]"
                style={{ ["--c" as string]: palette.main }}
              />
            </label>
          </div>
          <div className="flex items-center justify-between border-b border-line px-3.5 py-2 text-xs text-muted">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={pageAll}
                onChange={(e) => selectPage(e.target.checked)}
                className="h-4 w-4"
                style={{ accentColor: palette.main }}
              />
              Select page
            </label>
            <span>
              {selected.length} of {view.limit} max
            </span>
          </div>
          {full && (
            <div className="border-b border-line bg-warn-bg px-3.5 py-1.5 text-xs text-warn">
              Limit reached. You can compare up to {view.limit} {view.noun}. Clear one to add another.
            </div>
          )}
          <div className="flex-1 overflow-y-auto">
            {shown.length === 0 && <p className="p-4 text-sm text-muted">{query ? "No match." : (view.empty ?? "Nothing to show.")}</p>}
            {shown.map((x) => {
              const id = view.id(x);
              const on = selected.includes(id);
              return (
                <button
                  key={id}
                  onClick={() => toggle(id)}
                  aria-pressed={on}
                  className="flex h-[50px] w-full items-center gap-2.5 border-b border-line-soft px-3.5 text-left"
                  style={{ background: on ? palette.selected : "#fff" }}
                >
                  <input
                    type="checkbox"
                    checked={on}
                    readOnly
                    tabIndex={-1}
                    aria-hidden="true"
                    className="pointer-events-none h-4 w-4 flex-none"
                    style={{ accentColor: palette.main }}
                  />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-semibold">{view.name(x)}</span>
                    <span className="block truncate text-xs text-muted">{view.line(x)}</span>
                  </span>
                </button>
              );
            })}
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-line px-3 py-2 text-xs text-muted">
            <span>
              {items.length ? page * state.size + 1 : 0} to {Math.min(items.length, (page + 1) * state.size)} of {items.length}
            </span>
            <label className="flex items-center gap-1.5">
              Rows
              <select
                value={state.size}
                onChange={(e) => set({ size: Number(e.target.value), page: 0 })}
                className="h-[30px] rounded-md border border-[#d9dce8] bg-white px-1 text-xs"
              >
                {SIZES.map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <span className="flex gap-1.5">
              <button
                onClick={() => set({ page: page - 1 })}
                disabled={page === 0}
                aria-label="Previous page"
                className="grid h-[30px] w-[30px] place-items-center rounded-md border border-[#d9dce8] bg-white disabled:opacity-40"
              >
                <ChevronLeft size={15} />
              </button>
              <button
                onClick={() => set({ page: page + 1 })}
                disabled={page >= pages - 1}
                aria-label="Next page"
                className="grid h-[30px] w-[30px] place-items-center rounded-md border border-[#d9dce8] bg-white disabled:opacity-40"
              >
                <ChevronRight size={15} />
              </button>
            </span>
          </div>
        </div>

        <Detail view={view} chosen={chosen} palette={palette} onClear={(id) => toggle(id)} />
      </div>
    </div>
  );
}

function BarChart<T>({
  chart,
  items,
  palette,
  current,
  onPick,
}: {
  chart: Chart<T>;
  items: T[];
  palette: Palette;
  current?: string;
  onPick: (value: string) => void;
}) {
  const counts = new Map<string, number>();
  for (const x of items) counts.set(chart.value(x), (counts.get(chart.value(x)) ?? 0) + 1);
  const fixed = chart.order ?? [];
  const others = [...counts.keys()].filter((k) => !fixed.includes(k)).sort((a, b) => parseFloat(b) - parseFloat(a) || a.localeCompare(b));
  const keys = [...fixed, ...others];
  const most = Math.max(1, ...counts.values());
  return (
    <div className="rounded-xl border border-line px-3.5 py-3">
      <div className="mb-1.5 text-[13px] font-semibold text-muted">
        {chart.title} <span className="font-normal">({keys.length})</span>
      </div>
      <div className="max-h-[146px] overflow-y-auto pr-1">
        {keys.map((k) => {
          const n = counts.get(k) ?? 0;
          const on = current === k;
          return (
            <button
              key={k}
              onClick={() => onPick(k)}
              aria-pressed={on}
              className="flex w-full items-center gap-2.5 rounded-md px-1.5 py-[5px] text-left hover:bg-head"
              style={on ? { background: palette.selected } : undefined}
            >
              <span className="w-[110px] flex-none truncate text-[13px]">{k}</span>
              <span className="block h-3.5 flex-1 overflow-hidden rounded bg-[#eef0f6]">
                <span className="block h-full rounded" style={{ width: `${(n / most) * 100}%`, background: palette.main }} />
              </span>
              <span className="w-7 text-right text-[13px] font-semibold tabular-nums">{n}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function Table({ head, rows, firstBold, nameFirst }: { head: ReactNode[]; rows: ReactNode[][]; firstBold?: boolean; nameFirst?: boolean }) {
  return (
    <table className="w-full min-w-[480px] border-collapse">
      <thead>
        <tr>
          {head.map((h, i) => (
            <th
              key={i}
              className="sticky top-0 whitespace-nowrap border-b border-line bg-head px-2.5 py-2 text-left text-xs font-semibold text-muted"
            >
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            {r.map((v, j) => (
              <td
                key={j}
                className={cn(
                  "border-b border-line-soft px-2.5 py-[9px] align-top text-[13px]",
                  firstBold && j === 0 && "whitespace-nowrap text-muted",
                  nameFirst && j === 0 && "whitespace-nowrap font-medium",
                  // Short values stay on one line. The last column (often a message) can wrap.
                  !firstBold && !nameFirst && j < r.length - 1 && "whitespace-nowrap",
                )}
              >
                {v}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Detail<T>({ view, chosen, palette, onClear }: { view: View<T>; chosen: T[]; palette: Palette; onClear: (id: string) => void }) {
  return (
    <div className="flex min-h-[320px] min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-line">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-[18px] py-3.5">
        <h3 className="mr-2 text-[17px] font-semibold">
          {chosen.length === 1 ? view.name(chosen[0]) : chosen.length === 0 ? "Nothing selected" : `${chosen.length} selected`}
        </h3>
        {chosen.length > 1 &&
          chosen.map((x) => (
            <button
              key={view.id(x)}
              onClick={() => onClear(view.id(x))}
              className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium"
              style={{ background: palette.selected, color: palette.text }}
              aria-label={`Clear ${view.name(x)}`}
            >
              {view.name(x)}
              <X size={11} aria-hidden="true" />
            </button>
          ))}
      </div>
      <div className="flex-1 overflow-auto px-[18px] pb-[18px] pt-1">
        {chosen.length === 0 ? (
          <p className="mt-4 text-sm text-muted">Select one or more {view.noun} in the list.</p>
        ) : (
          <>
            <h4 className="mb-1.5 mt-3.5 text-[13px] font-semibold text-muted">{view.compare && chosen.length > 1 ? "Compare" : "Summary"}</h4>
            <div className="overflow-x-auto">
              {view.compare ? (
                <Table
                  head={["", ...chosen.map((x) => <span className="text-ink">{view.name(x)}</span>)]}
                  rows={view.columns.slice(1).map((c) => [c.label, ...chosen.map((x) => c.value(x))])}
                  firstBold
                />
              ) : (
                <Table head={view.columns.map((c) => c.label)} rows={chosen.map((x) => view.columns.map((c) => c.value(x)))} nameFirst />
              )}
            </div>
            {view.details?.map((d) => {
              const rows = chosen.flatMap((x) => d.rows(x));
              return (
                <div key={d.title}>
                  <h4 className="mb-1.5 mt-3.5 text-[13px] font-semibold text-muted">
                    {d.title} <span className="font-normal">({rows.length === 1 ? "1 row" : `${rows.length} rows`})</span>
                  </h4>
                  {d.note && <p className="mb-2 text-xs text-muted">{d.note}</p>}
                  {rows.length === 0 ? (
                    <p className="text-sm text-muted">{d.empty ?? "None."}</p>
                  ) : (
                    <div className="overflow-x-auto rounded-lg border border-line-soft">
                      <Table head={d.columns} rows={rows} />
                    </div>
                  )}
                </div>
              );
            })}
          </>
        )}
      </div>
    </div>
  );
}
