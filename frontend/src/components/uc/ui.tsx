// Shared parts for the Unity Catalog views (spec FR-19).
// Each view has a fixed height. Each list scrolls in its own box, so the page does not grow.

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { APP_LIMIT_TEXT, isAppLimit } from "@/lib/uc";
import { cn } from "@/lib/utils";

export const UC = { main: "#1B6AA5", soft: "#F1F7FC", line: "#CFE2F1", sel: "#E1EEF8", text: "#124B78" };

/** Height of the view area under the tiles. */
export const VIEW_HEIGHT = "h-[620px]";

export function Box({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("flex min-h-0 flex-col overflow-hidden rounded-xl border border-line bg-white", className)}>{children}</div>;
}

export function BoxHead({ title, count, right }: { title: ReactNode; count?: number; right?: ReactNode }) {
  return (
    <div className="flex flex-none items-center justify-between gap-2 border-b border-line px-3 py-2.5 text-[13px] font-semibold">
      <span className="min-w-0 truncate">
        {title}
        {count !== undefined && <span className="ml-1 font-normal text-muted">({count})</span>}
      </span>
      {right}
    </div>
  );
}

export function Scroll({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("min-h-0 flex-1 overflow-auto", className)}>{children}</div>;
}

export function SearchBox({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string }) {
  return (
    <label className={cn("flex h-8 flex-none items-center gap-2 rounded-lg border border-[#D9DCE8] bg-white px-2.5 text-xs", className)}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#9A9DB2" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <input className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-[#9A9DB2]" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className="whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium"
      style={on ? { background: UC.main, borderColor: UC.main, color: "#fff" } : { background: "#fff", borderColor: UC.line, color: UC.text }}
    >
      {children}
    </button>
  );
}

/** Pages of a list. The page goes back to 1 when the list changes. */
export function usePages<T>(items: T[], size: number) {
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(items.length / size));
  useEffect(() => setPage(1), [items.length]);
  const current = Math.min(page, pages);
  const shown = useMemo(() => items.slice((current - 1) * size, current * size), [items, current, size]);
  return { shown, page: current, pages, setPage, from: items.length ? (current - 1) * size + 1 : 0, to: Math.min(current * size, items.length), total: items.length };
}

export function Pager({ p }: { p: ReturnType<typeof usePages> }) {
  const nums = Array.from({ length: p.pages }, (_, i) => i + 1).filter((n) => p.pages <= 7 || Math.abs(n - p.page) <= 2 || n === 1 || n === p.pages);
  return (
    <div className="flex flex-none items-center justify-between border-t border-line bg-head px-2.5 py-1.5 text-[11px] text-muted">
      <span>
        {p.from} to {p.to} of {p.total}
      </span>
      {p.pages > 1 && (
        <div className="flex gap-1">
          {nums.map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => p.setPage(n)}
              className="flex h-6 min-w-6 items-center justify-center rounded-md border px-1.5"
              style={n === p.page ? { background: UC.main, borderColor: UC.main, color: "#fff" } : { background: "#fff", borderColor: "#D9DCE8", color: "#16192C" }}
            >
              {n}
            </button>
          ))}
          {p.page < p.pages && (
            <button type="button" onClick={() => p.setPage(p.page + 1)} className="h-6 rounded-md border border-[#D9DCE8] bg-white px-2 text-ink">
              Next
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** A row in a list that the admin selects. */
export function Item({ on, onClick, title, sub, right }: { on: boolean; onClick: () => void; title: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center justify-between gap-2 border-b border-line-soft px-3 py-2 text-left text-xs"
      style={on ? { background: UC.sel, boxShadow: `inset 3px 0 0 ${UC.main}` } : undefined}
    >
      <span className="min-w-0">
        <span className="block truncate text-[13px] font-semibold">{title}</span>
        {sub && <span className="mt-px block text-[11px] text-muted">{sub}</span>}
      </span>
      {right && <span className="flex flex-none gap-1">{right}</span>}
    </button>
  );
}

export function Tag({ tone = "blue", children, title }: { tone?: "blue" | "green" | "amber" | "red" | "grey" | "violet" | "plum"; children: ReactNode; title?: string }) {
  const tones = {
    blue: "bg-[#E1EEF8] text-[#124B78]",
    green: "bg-ok-bg text-ok",
    amber: "bg-warn-bg text-warn",
    red: "bg-bad-bg text-bad",
    grey: "bg-grey-bg text-grey",
    violet: "bg-[#EEEBFF] text-[#3B2DB8]",
    plum: "bg-[#F5E3F1] text-[#6B1F5E]",
  };
  return (
    <span title={title} className={cn("inline-block whitespace-nowrap rounded-full px-2 py-px text-[11px] font-semibold", tones[tone])}>
      {children}
    </span>
  );
}

/** Label and value pairs in a detail panel. */
export function KV({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[100px_1fr] gap-x-2.5 gap-y-1.5 px-3 py-2.5 text-xs">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="min-w-0 text-muted [overflow-wrap:anywhere]">{k}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">{v ?? <span className="text-muted">Not known</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Note({ children }: { children: ReactNode }) {
  return <p className="text-[11px] text-muted">{children}</p>;
}

/** The workspace URL, for links to Catalog Explorer. Empty in sample data mode. */
export const WorkspaceUrl = createContext("");

export function ExplorerHome({ className }: { className?: string }) {
  const base = useContext(WorkspaceUrl);
  if (!base) return <span className={className}>Use Catalog Explorer to see it.</span>;
  return (
    <a href={`${base}/explore/data`} target="_blank" rel="noreferrer" className={cn("font-semibold underline-offset-2 hover:underline", className)} style={{ color: UC.main }}>
      Open Catalog Explorer
    </a>
  );
}

/** A part that the app cannot read as the user. Grey: it is a platform limit, not a fault. */
export function AppLimit({ what }: { what: string }) {
  return (
    <div className="m-3 rounded-lg border border-line bg-head px-3 py-2 text-xs text-muted">
      <b className="text-ink">{what}: not available in the app.</b> {APP_LIMIT_TEXT} <ExplorerHome />
    </div>
  );
}

/** A failed read. Shows the reason from Databricks. */
export function Failed({ what, reason }: { what: string; reason: string }) {
  if (isAppLimit(reason)) return <AppLimit what={what} />;
  return (
    <div className="m-3 rounded-lg border border-[#F5CFD9] bg-bad-bg px-3 py-2 text-xs text-bad">
      {what} could not be read: {reason}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="px-3 py-6 text-center text-xs text-muted">{children}</p>;
}

/** A user (email) as owner shows amber: ownership is better with a group. */
export function Owner({ name }: { name: string | null | undefined }) {
  if (!name) return <span className="text-muted">Not known</span>;
  return name.includes("@") ? (
    <Tag tone="amber" title={`${name}: a person. A group is better as owner.`}>
      {name.split("@")[0]}
    </Tag>
  ) : (
    <>{name}</>
  );
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono text-[11px]">{children}</span>;
}

export function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return <th className={cn("sticky top-0 z-[1] whitespace-nowrap border-b border-line bg-head px-2.5 py-1.5 text-left text-[11px] font-semibold text-muted", className)}>{children}</th>;
}

export function Td({ children, className, title }: { children?: ReactNode; className?: string; title?: string }) {
  return (
    <td title={title} className={cn("border-b border-line-soft px-2.5 py-1.5 text-xs", className)}>
      {children}
    </td>
  );
}

export function matches(q: string, ...values: (string | null | undefined)[]): boolean {
  const s = q.trim().toLowerCase();
  return !s || values.some((v) => v?.toLowerCase().includes(s));
}
