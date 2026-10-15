// Compute tab: clusters, SQL warehouses, serverless access and usage policies.
import type { ReactNode } from "react";
import { Explorer, PALETTES, type AnyView, type DetailTable, type View } from "@/components/explorer/Explorer";
import { Badge } from "@/components/ui/badge";
import {
  ACCESS_MODES,
  ALL_USERS,
  accessMode,
  levelLabel,
  principalLabel,
  reach,
  runtimeGroup,
  runtimeLabel,
  spNameMap,
  typeLabel,
} from "@/lib/access";
import { plural } from "@/lib/format";
import type { ClusterRow, JobRow, PipelineRow, Principal, SectionData, ServerlessObject, WarehouseRow } from "@/lib/types";

interface Policy {
  id: string;
  jobs: JobRow[];
  pipelines: PipelineRow[];
}

const RUNNING = new Set(["RUNNING", "RESIZING", "PENDING", "RESTARTING", "STARTING"]);
const MODE_COLOURS: Record<string, string> = { Dedicated: "#0A7C6E", Standard: "#4FB3A2", "No isolation": "#C2255C" };

function title(text: string): string {
  const t = text.toLowerCase().replaceAll("_", " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

function stateBadge(state: string) {
  if (state === "RUNNING") return <Badge tone="ok">Running</Badge>;
  if (state === "TERMINATED" || state === "STOPPED") return <Badge tone="grey">Stopped</Badge>;
  if (state === "ERROR" || state === "DELETED") return <Badge tone="bad">{title(state)}</Badge>;
  if (RUNNING.has(state) || state === "STOPPING" || state === "TERMINATING") return <Badge tone="warn">{title(state)}</Badge>;
  return <Badge tone="grey">{title(state || "Not known")}</Badge>;
}

function minutes(n: number | null | undefined, warnAbove?: number) {
  if (!n) return <Badge tone="warn">None</Badge>;
  if (warnAbove && n > warnAbove) return <Badge tone="warn">{n} min</Badge>;
  return `${n} min`;
}

/** Bar of access modes for the Clusters tile. */
function ModeStack({ clusters }: { clusters: ClusterRow[] }) {
  const count = (m: string) => clusters.filter((c) => accessMode(c.data_security_mode) === m).length;
  return (
    <>
      <span className="my-1 flex h-2 overflow-hidden rounded bg-[#eef0f6]">
        {ACCESS_MODES.map((m) => (
          <span key={m} style={{ width: `${clusters.length ? (count(m) / clusters.length) * 100 : 0}%`, background: MODE_COLOURS[m] }} />
        ))}
      </span>
      <span className="flex flex-wrap gap-x-2">
        {ACCESS_MODES.map((m) => (
          <span key={m} className="whitespace-nowrap">
            <span className="mr-1 inline-block h-2 w-2 rounded-sm" style={{ background: MODE_COLOURS[m] }} />
            {m} {count(m)}
          </span>
        ))}
      </span>
    </>
  );
}

export function ComputeTab({ data }: { data: SectionData }) {
  const compute = data.compute!;
  const spNames = spNameMap(data.identity);
  const runtimes = compute.runtimes ?? {};
  const clusters = compute.clusters;

  const permRows = <T,>(name: (x: T) => string, perms: (x: T) => Principal[] | undefined) => (x: T) =>
    (perms(x) ?? []).map((p) => [name(x), principalLabel(p, spNames), typeLabel(p.type), levelLabel(p.level)]);

  const who: DetailTable<ClusterRow> = {
    title: "Who can use it",
    columns: ["Cluster", "Principal", "Type", "Permission"],
    rows: permRows((c) => c.cluster_name, (c) => c.permissions),
    empty: "Only admins and the owner. No other permissions are set.",
  };

  const modeCell = (c: ClusterRow) => {
    const m = accessMode(c.data_security_mode);
    if (m === "No isolation") return <Badge tone="bad">No isolation</Badge>;
    if (m === "Legacy") return <Badge tone="warn">Legacy</Badge>;
    if (m === "Dedicated" && c.single_user_name) return `Dedicated (${spNames.get(c.single_user_name) ?? c.single_user_name})`;
    return m;
  };

  const clusterView = (key: string, label: string, list: ClusterRow[], sub: ReactNode, charts: boolean): View<ClusterRow> => ({
    key,
    label,
    count: list.length,
    sub,
    items: list,
    id: (c) => c.cluster_id,
    name: (c) => c.cluster_name,
    line: (c) => `${accessMode(c.data_security_mode)}, ${runtimeLabel(c, runtimes)}`,
    columns: [
      { label: "Cluster", value: (c) => c.cluster_name },
      { label: "State", value: (c) => stateBadge(c.state) },
      { label: "Access mode", value: modeCell },
      { label: "Runtime", value: (c) => runtimeLabel(c, runtimes) },
      { label: "Docker image", value: (c) => c.docker_image ?? "No" },
      { label: "Owner", value: (c) => (c.creator ? (spNames.get(c.creator) ?? c.creator) : "Not known") },
      { label: "Auto-stop", value: (c) => minutes(c.autotermination_minutes) },
      { label: "Policy", value: (c) => c.policy_name ?? <Badge tone="warn">None</Badge> },
      { label: "Cluster ID", value: (c) => <span className="font-mono text-xs">{c.cluster_id}</span> },
    ],
    compare: true,
    details: [who],
    charts: charts
      ? [
          {
            key: "mode",
            title: "Clusters by access mode",
            value: (c) => accessMode(c.data_security_mode),
            order: ACCESS_MODES,
          },
          {
            key: "runtime",
            title: "Clusters by runtime version",
            value: (c) => runtimeGroup(runtimeLabel(c, runtimes)),
            chip: (v) => `Runtime ${v}`,
          },
        ]
      : undefined,
    limit: 5,
    noun: "clusters",
    empty: "No clusters here.",
  });

  const running = clusters.filter((c) => RUNNING.has(c.state));
  const docker = clusters.filter((c) => c.docker_image);

  const whRunning = compute.warehouses.filter((w) => w.state === "RUNNING").length;
  const warehouseView: View<WarehouseRow> = {
    key: "warehouses",
    label: "SQL warehouses",
    count: compute.warehouses.length,
    sub: `${whRunning} running now`,
    items: compute.warehouses,
    id: (w) => w.id,
    name: (w) => w.name,
    line: (w) => `${w.serverless ? "Serverless" : title(w.warehouse_type ?? "Classic")}, ${w.cluster_size ?? "size not known"}`,
    columns: [
      { label: "Warehouse", value: (w) => w.name },
      { label: "State", value: (w) => stateBadge(w.state) },
      { label: "Type", value: (w) => (w.serverless ? "Serverless" : title(w.warehouse_type ?? "Classic")) },
      { label: "Size", value: (w) => w.cluster_size ?? "Not known" },
      { label: "Clusters", value: (w) => `${w.min_num_clusters ?? 1} to ${w.max_num_clusters ?? 1}` },
      { label: "Auto-stop", value: (w) => minutes(w.auto_stop_mins, 60) },
      { label: "Owner", value: (w) => w.creator ?? "Not known" },
    ],
    compare: true,
    details: [
      {
        title: "Who can use it",
        columns: ["Warehouse", "Principal", "Type", "Permission"],
        rows: permRows((w: WarehouseRow) => w.name, (w) => w.permissions),
        empty: "Only admins and the owner. No other permissions are set.",
      },
    ],
    limit: 5,
    noun: "warehouses",
    empty: "No SQL warehouses.",
  };

  // Serverless has no count. It shows who can use the 2 default serverless compute objects.
  const sless = compute.serverless;
  const reachOf = (s: ServerlessObject) => reach(s.permissions, data.identity);
  const allReach = sless.objects.map(reachOf);
  const most = allReach.reduce((n, r) => Math.max(n, r?.users ?? 0), 0);
  const serverlessView: View<ServerlessObject> = {
    key: "serverless",
    label: "Serverless access",
    count: !sless.configured ? "Not set" : data.identity ? most : "Not known",
    sub: !sless.configured ? "Set the compute IDs" : "Users with serverless access",
    items: sless.objects,
    id: (s) => s.key,
    name: (s) => s.name,
    line: (s) => {
      if (s.reason) return "Not available";
      const r = reachOf(s);
      if (!r) return s.used_for;
      return r.allUsers ? `${s.used_for.split(",")[0]}, open to all users` : `${plural(r.users, "user")} and ${plural(r.sps, "SP", "SPs")}`;
    },
    columns: [
      { label: "Compute", value: (s) => s.name },
      { label: "Used for", value: (s) => s.used_for },
      {
        label: "Who can use it",
        value: (s) => {
          if (s.reason) return "Not available";
          const r = reachOf(s);
          return r ? `${plural(r.users, "user")}, ${plural(r.sps, "SP", "SPs")}` : "Not known";
        },
      },
      {
        label: "All users group",
        value: (s) =>
          s.reason ? "Not available" : s.permissions.some((p) => p.type === "group" && p.principal === ALL_USERS) ? (
            <Badge tone="warn">Yes, can use</Badge>
          ) : (
            <Badge tone="ok">No</Badge>
          ),
      },
      {
        label: "Groups",
        value: (s) =>
          s.permissions
            .filter((p) => p.type === "group")
            .map((p) => p.principal)
            .join(", ") || "None",
      },
      { label: "Service principals", value: (s) => s.permissions.filter((p) => p.type === "service_principal").length },
      { label: "Users (direct)", value: (s) => s.permissions.filter((p) => p.type === "user").length },
      { label: "Compute ID", value: (s) => <span className="font-mono text-xs">{s.id || "Not set"}</span> },
    ],
    compare: true,
    details: [
      {
        title: "Who can use it",
        columns: ["Compute", "Principal", "Type", "Permission"],
        rows: (s) =>
          s.reason
            ? [[s.name, "Not available", "", s.reason]]
            : s.permissions.map((p) => [s.name, principalLabel(p, spNames), typeLabel(p.type), levelLabel(p.level)]),
      },
    ],
    note: sless.configured
      ? 'Serverless has no clusters to count. This view shows who can use the 2 default serverless compute objects. By default, all users can use both. Remove the "users" group to limit access.'
      : "The IDs of the 2 default serverless compute objects are not set. Run the deploy script again and give the IDs (Compute > Serverless > open the object > Copy compute ID).",
    limit: 5,
    noun: "compute objects",
    empty: "No serverless compute objects.",
  };

  // Serverless usage policies: the jobs and pipelines that use each policy (from the Jobs section).
  const jobsData = data.jobs;
  const policyIds = [
    ...new Set([...(jobsData?.jobs ?? []).map((j) => j.usage_policy_id), ...(jobsData?.pipelines ?? []).map((p) => p.usage_policy_id)]),
  ].filter((id): id is string => Boolean(id));
  const policies: Policy[] = policyIds.sort().map((id) => ({
    id,
    jobs: (jobsData?.jobs ?? []).filter((j) => j.usage_policy_id === id),
    pipelines: (jobsData?.pipelines ?? []).filter((p) => p.usage_policy_id === id),
  }));
  const jobsWithout = (jobsData?.jobs ?? []).filter((j) => !j.usage_policy_id).length;
  const pipesWithout = (jobsData?.pipelines ?? []).filter((p) => !p.usage_policy_id).length;
  const runAs = (name: string | null | undefined) => (name ? (spNames.get(name) ?? name) : "Not known");
  const policyView: View<Policy> = {
    key: "policies",
    label: "Usage policies",
    count: jobsData ? policies.length : "Not known",
    sub: jobsData ? `Used by ${plural(policies.reduce((n, p) => n + p.jobs.length, 0), "job")} and ${plural(policies.reduce((n, p) => n + p.pipelines.length, 0), "pipeline")}` : "Read Jobs first",
    items: policies,
    id: (p) => p.id,
    name: (p) => p.id,
    line: (p) => `${plural(p.jobs.length, "job")}, ${plural(p.pipelines.length, "pipeline")}`,
    columns: [
      { label: "Policy ID", value: (p) => <span className="font-mono text-xs">{p.id}</span> },
      { label: "Jobs", value: (p) => p.jobs.length },
      { label: "Pipelines", value: (p) => p.pipelines.length },
    ],
    compare: true,
    details: [
      {
        title: "Used by",
        columns: ["Policy ID", "Type", "Name", "Runs as"],
        rows: (p) => [
          ...p.jobs.map((j) => [<span className="font-mono text-xs">{p.id}</span>, "Job", j.name, runAs(j.run_as)]),
          ...p.pipelines.map((pl) => [<span className="font-mono text-xs">{p.id}</span>, "Pipeline", pl.name, runAs(pl.run_as)]),
        ],
      },
    ],
    note: jobsData
      ? `A serverless usage policy tags serverless use for cost reports. The page shows the policy ID only: policy names and members come from the account API, and the app reads at workspace level. Not in a policy: ${plural(jobsWithout, "job")} and ${plural(pipesWithout, "pipeline")}.`
      : "This view uses the Jobs section, which is not read yet.",
    limit: 5,
    noun: "policies",
    empty: "No job or pipeline uses a serverless usage policy.",
  };

  const views = [
    clusterView("clusters", "Clusters", clusters, <ModeStack clusters={clusters} />, true),
    clusterView("running", "Running now", running, "Clusters that cost money now", true),
    clusterView("docker", "Docker images", docker, "Clusters with a custom image", false),
    warehouseView,
    serverlessView,
    policyView,
  ];
  return <Explorer views={views as AnyView[]} palette={PALETTES.compute} />;
}
