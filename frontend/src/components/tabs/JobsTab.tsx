// Jobs tab: jobs, recent runs and pipelines.
import { Explorer, PALETTES, type AnyView, type DetailTable, type View } from "@/components/explorer/Explorer";
import { Badge } from "@/components/ui/badge";
import { spNameMap } from "@/lib/access";
import { dateTime, daysSince, plural } from "@/lib/format";
import type { JobRow, PipelineRow, RunRow, SectionData } from "@/lib/types";

const RECENT_RUNS = 20;

function title(text: string): string {
  const t = text.toLowerCase().replaceAll("_", " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

const pad = (n: string) => n.padStart(2, "0");

/**
 * Converts a Quartz cron to plain words for common cases ("Daily 02:00"), else shows the cron text.
 * The API gives "<cron> (<time zone>)".
 */
export function scheduleText(schedule: string | null, paused?: boolean): string {
  if (!schedule) return "Manual";
  if (schedule === "Trigger") return "File arrival or table trigger";
  if (schedule === "Continuous") return "Continuous";
  const match = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(schedule);
  const cron = (match ? match[1] : schedule).trim();
  const zone = match ? match[2] : "";
  let text = cron;
  const parts = cron.split(/\s+/);
  if (parts.length >= 6) {
    const [sec, min, hour, dom, mon, dow] = parts;
    const anyDay = (dom === "*" || dom === "?") && mon === "*" && (dow === "*" || dow === "?");
    const num = (v: string) => /^\d+$/.test(v);
    if (anyDay && num(sec) && num(min) && num(hour)) text = `Daily ${pad(hour)}:${pad(min)}`;
    else if (anyDay && num(sec) && num(min) && hour === "*") text = `Hourly at :${pad(min)}`;
  }
  return `${text}${zone ? ` (${zone})` : ""}${paused ? ", paused" : ""}`;
}

function resultBadge(result: string | null | undefined) {
  if (!result) return <Badge tone="grey">No runs in 30 days</Badge>;
  if (result === "SUCCESS" || result === "SUCCESS_WITH_FAILURES") return <Badge tone={result === "SUCCESS" ? "ok" : "warn"}>{result === "SUCCESS" ? "Succeeded" : "Succeeded with failures"}</Badge>;
  if (result === "FAILED" || result === "TIMEDOUT" || result === "INTERNAL_ERROR") return <Badge tone="bad">{result === "FAILED" ? "Failed" : title(result)}</Badge>;
  return <Badge tone="warn">{title(result)}</Badge>;
}

const FAILED = new Set(["FAILED", "TIMEDOUT", "INTERNAL_ERROR"]);

export function JobsTab({ data, timeZone, failDays }: { data: SectionData; timeZone: string; failDays: number }) {
  const jobs = data.jobs!;
  const spNames = spNameMap(data.identity);
  const who = (name: string | null | undefined) => (name ? (spNames.get(name) ?? name) : "Not known");
  const clusterNames = new Map((data.compute?.clusters ?? []).map((c) => [c.cluster_id, c.cluster_name]));

  // Runs of each job, newest first.
  const runsOf = new Map<number, RunRow[]>();
  for (const r of [...jobs.runs].sort((a, b) => b.start_time - a.start_time)) {
    const list = runsOf.get(r.job_id) ?? [];
    list.push(r);
    runsOf.set(r.job_id, list);
  }
  const last = (j: JobRow) => runsOf.get(j.job_id)?.[0];
  const failedIn = (j: JobRow) =>
    (runsOf.get(j.job_id) ?? []).filter((r) => r.result && FAILED.has(r.result) && daysSince(r.start_time) < failDays);

  const runAsCell = (j: JobRow) =>
    j.run_as_type === "user" ? <Badge tone="warn">{who(j.run_as)}</Badge> : who(j.run_as);

  const runs: DetailTable<JobRow> = {
    title: "Recent runs",
    columns: ["Job", "Started", "Result", "Message"],
    rows: (j) =>
      (runsOf.get(j.job_id) ?? []).slice(0, RECENT_RUNS).map((r) => [j.name, dateTime(r.start_time, timeZone), resultBadge(r.result), r.message || "None"]),
    note: `Completed runs of the last 30 days, newest first. Up to ${RECENT_RUNS} for each job.`,
    empty: "No completed runs in the last 30 days.",
  };

  const clusterTable: DetailTable<JobRow> = {
    title: "All-purpose clusters",
    columns: ["Job", "Cluster", "Cluster ID"],
    rows: (j) => j.all_purpose_clusters.map((id) => [j.name, clusterNames.get(id) ?? "Not in the Compute list", <span className="font-mono text-xs">{id}</span>]),
    empty: "This job does not use an all-purpose cluster.",
  };

  const jobView = (key: string, label: string, list: JobRow[], sub: string, extra: Partial<View<JobRow>> = {}): View<JobRow> => ({
    key,
    label,
    count: list.length,
    sub,
    items: list,
    id: (j) => String(j.job_id),
    name: (j) => j.name,
    line: (j) => `Runs as ${who(j.run_as)}`,
    search: (j) => `${j.name} ${who(j.run_as)} ${j.job_id}`,
    columns: [
      { label: "Job", value: (j) => j.name },
      { label: "Last result", value: (j) => resultBadge(last(j)?.result) },
      { label: "Runs as", value: runAsCell },
      { label: "Schedule", value: (j) => scheduleText(j.schedule, j.paused) },
      { label: "Owner", value: (j) => who(j.creator) },
      {
        label: "All-purpose clusters",
        value: (j) => (j.all_purpose_clusters.length ? <Badge tone="warn">{j.all_purpose_clusters.length}</Badge> : "0"),
      },
      { label: "Job ID", value: (j) => <span className="font-mono text-xs">{j.job_id}</span> },
    ],
    details: [runs, clusterTable],
    limit: 50,
    noun: "jobs",
    empty: "No jobs here.",
    ...extra,
  });

  const failed = jobs.jobs.filter((j) => failedIn(j).length > 0);
  const person = jobs.jobs.filter((j) => j.run_as_type === "user");
  const allPurpose = jobs.jobs.filter((j) => j.all_purpose_clusters.length > 0);
  const failedRuns = jobs.runs.filter((r) => r.result && FAILED.has(r.result) && daysSince(r.start_time) < failDays).length;

  const healthBadge = (p: PipelineRow) => {
    if (p.health === "HEALTHY") return <Badge tone="ok">Healthy</Badge>;
    if (p.health === "UNHEALTHY") return <Badge tone="bad">Unhealthy</Badge>;
    return <Badge tone="grey">{p.health ? title(p.health) : "Not known"}</Badge>;
  };
  const mode = (p: PipelineRow) => (p.continuous === true ? "Continuous" : p.continuous === false ? "Triggered" : "Not known");
  const unhealthy = jobs.pipelines.filter((p) => p.health === "UNHEALTHY").length;
  const pipelineView: View<PipelineRow> = {
    key: "pipelines",
    label: "Pipelines",
    count: jobs.pipelines.length,
    sub: unhealthy ? `${unhealthy} unhealthy` : jobs.pipelines.length ? "All healthy" : "No pipelines",
    items: jobs.pipelines,
    id: (p) => p.pipeline_id,
    name: (p) => p.name,
    line: (p) => `${mode(p)}, ${p.health ? title(p.health).toLowerCase() : "health not known"}`,
    columns: [
      { label: "Pipeline", value: (p) => p.name },
      { label: "Health", value: healthBadge },
      { label: "State", value: (p) => (p.state ? title(p.state) : "Not known") },
      { label: "Mode", value: mode },
      {
        label: "Runs as",
        value: (p) => (data.identity && p.run_as && !spNames.has(p.run_as) ? <Badge tone="warn">{p.run_as}</Badge> : who(p.run_as)),
      },
      {
        label: "Last update",
        value: (p) =>
          p.last_update_time ? `${dateTime(p.last_update_time, timeZone)}${p.last_update_state ? `, ${title(p.last_update_state).toLowerCase()}` : ""}` : "None",
      },
      { label: "Pipeline ID", value: (p) => <span className="font-mono text-xs">{p.pipeline_id}</span> },
    ],
    limit: 50,
    noun: "pipelines",
    empty: "No pipelines.",
  };

  const views = [
    jobView("jobs", "Jobs", jobs.jobs, "All jobs in this workspace"),
    jobView("failed", "Failed", failed, `${plural(failedRuns, "failed run")} in the last ${plural(failDays, "day")}`, {
      note: `Jobs with a failed run in the last ${plural(failDays, "day")}. The slider in Needs attention sets the window.`,
      empty: "No failed runs in this window.",
    }),
    jobView("person", "Run as a person", person, "Move to a service principal", {
      note: "These jobs run as a user. If the user leaves or loses access, the job fails. Set a service principal in Run as.",
      empty: "All jobs run as a service principal.",
    }),
    jobView("all-purpose", "On all-purpose clusters", allPurpose, "Move to job compute or serverless", {
      note: "These jobs run tasks on an all-purpose cluster. All-purpose compute costs more than job compute, and other users can share the cluster.",
      empty: "No job uses an all-purpose cluster.",
    }),
    pipelineView,
  ];
  return <Explorer views={views as AnyView[]} palette={PALETTES.jobs} />;
}
