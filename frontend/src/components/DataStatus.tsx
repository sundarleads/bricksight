// Data status panel: progress, calls and read time of each section, with a refresh per section.

import { AlertCircle, Check, RefreshCw } from "lucide-react";
import { Card } from "@/components/ui/card";
import { ago, clock } from "@/lib/format";
import type { RefreshStatus, SectionName, SectionProgress } from "@/lib/types";
import { cn } from "@/lib/utils";

function StateIcon({ state }: { state: SectionProgress["state"] }) {
  const base = "mr-2.5 inline-flex h-[18px] w-[18px] flex-none items-center justify-center rounded-full align-middle";
  if (state === "done")
    return (
      <span className={cn(base, "bg-ok-bg text-ok")}>
        <Check size={11} strokeWidth={3.5} aria-label="Done" />
      </span>
    );
  if (state === "failed")
    return (
      <span className={cn(base, "bg-bad-bg text-bad")}>
        <AlertCircle size={11} strokeWidth={3} aria-label="Not available" />
      </span>
    );
  if (state === "reading")
    return <span className={cn(base, "animate-spin border-2 border-[#e1ddfb] border-t-identity")} aria-label="Reading" />;
  return <span className={cn(base, "border-[1.5px] border-[#c9ccda]")} aria-label="Waiting" />;
}

function timeCell(s: SectionProgress) {
  if (s.state === "done") return `${(s.seconds ?? 0).toFixed(1)} s`;
  if (s.state === "reading") return <span className="text-muted">Reading</span>;
  if (s.state === "failed") return <span className="text-muted" title={s.reason ?? undefined}>Not available</span>;
  return "";
}

export function DataStatus({
  status,
  readAt,
  readTimes,
  timeZone,
  onRefresh,
  className,
}: {
  className?: string;
  status: RefreshStatus | null;
  readAt: number | null;
  readTimes: Partial<Record<SectionName, number>>;
  timeZone: string;
  onRefresh: (section: SectionName) => void;
}) {
  const running = status?.state === "running";
  const sections = status?.sections ?? [];
  const finished = sections.filter((s) => s.state === "done" || s.state === "failed");
  const calls = finished.reduce((a, s) => a + s.calls, 0);
  const slowest = finished.reduce((a, s) => Math.max(a, s.seconds ?? 0), 0);
  const failed = sections.filter((s) => s.state === "failed").length;

  let line = "Starting";
  if (running) line = `Reading ${finished.length} of ${sections.length} sections`;
  else if (readAt) {
    const newest = Math.max(...(Object.values(readTimes) as number[]));
    line =
      newest - readAt < 5
        ? `Last read at ${clock(readAt, timeZone)} (${ago(readAt)})`
        : `Oldest read at ${clock(readAt, timeZone)} (${ago(readAt)}). Point to a row to see its read time.`;
  }

  return (
    <Card className={cn("flex flex-col", className)}>
      <div className="flex items-baseline justify-between">
        <h2 className="text-base font-semibold">Data status</h2>
        {running && <span className="font-mono text-[13px] text-muted">{status?.percent}%</span>}
      </div>
      <p className="mt-1.5 text-xs text-muted">{line}</p>
      {!running && failed > 0 && (
        <p className="mt-1 text-xs text-bad">
          {failed === 1 ? "1 section is" : `${failed} sections are`} not available. Open the tab to see why, and which access to ask for.
        </p>
      )}
      <div className="mb-1 mt-2 h-2 overflow-hidden rounded bg-grey-bg">
        <span
          className={cn("block h-full rounded transition-[width] duration-300", running ? "bg-violet" : "bg-ok-strong")}
          style={{ width: `${running ? status?.percent ?? 0 : status ? 100 : 0}%` }}
        />
      </div>
      <table className="mt-1.5 w-full border-collapse">
        <thead>
          <tr className="text-xs text-muted">
            <th className="border-b border-line py-1.5 text-left font-semibold">Section</th>
            <th className="w-14 border-b border-line py-1.5 text-right font-semibold">Calls</th>
            <th className="w-16 border-b border-line py-1.5 text-right font-semibold">Time</th>
            <th className="w-8 border-b border-line py-1.5">
              <span className="sr-only">Refresh</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {sections.map((s) => (
            <tr
              key={s.name}
              className="text-[13px]"
              title={s.reason ?? (readTimes[s.name] ? `Read at ${clock(readTimes[s.name] as number, timeZone)}` : undefined)}
            >
              <td className="whitespace-nowrap border-b border-line-soft py-[7px]">
                <StateIcon state={s.state} />
                {s.label}
              </td>
              <td className="border-b border-line-soft py-[7px] text-right tabular-nums">{s.state === "done" || s.state === "failed" ? s.calls : ""}</td>
              <td className="border-b border-line-soft py-[7px] text-right tabular-nums">{timeCell(s)}</td>
              <td className="border-b border-line-soft py-[3px] text-right">
                <button
                  onClick={() => onRefresh(s.name)}
                  disabled={running}
                  aria-label={`Refresh ${s.label} only`}
                  title={`Refresh ${s.label} only`}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-head hover:text-ink disabled:opacity-35"
                >
                  <RefreshCw size={13} aria-hidden="true" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
        {sections.length > 0 && (
          <tfoot>
            <tr className="text-[13px] font-semibold">
              <td className="py-[7px]">Total</td>
              <td className="py-[7px] text-right tabular-nums">{calls}</td>
              <td className="py-[7px] text-right tabular-nums">{finished.length ? `${slowest.toFixed(1)} s` : ""}</td>
              <td />
            </tr>
          </tfoot>
        )}
      </table>
      <p className="pt-2.5 text-xs text-muted">
        The page does not update by itself. Click Refresh now to read all sections, or the refresh button on a row to read
        that section only.
      </p>
    </Card>
  );
}
