// Zero Trust tab: audit events of this workspace for 9 rules, read as the logged-in user.
// Bricksight changes nothing. The alerts are SQL alerts that an admin makes; the tab shows their state.

import { sentence } from "@/lib/needs";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Box, BoxHead, Empty, Scroll, Tag, Td, Th } from "@/components/uc/ui";
import { dateTime, plural } from "@/lib/format";
import { eventsIn, inactiveUsers } from "@/lib/systemTables";
import { BellRing } from "lucide-react";
import type { AlertTarget, SectionData, ZeroTrustAlert, ZeroTrustData, ZeroTrustRule } from "@/lib/types";
import { cn } from "@/lib/utils";

export const ZT_COLOR = "#6B1F5E";
const SOFT = "#F8EEF6";
const SEL = "#F5E3F1";

// The 6 tiles: rule, title, sub-line, colour when the count is not 0.
const TILES: { rule: string; title: string; sub: string; bad: "red" | "amber" }[] = [
  { rule: "ZT01", title: "Failed logins", sub: "Status 401 or 403", bad: "red" },
  { rule: "ZT02", title: "New IP addresses", sub: "Browser logins", bad: "amber" },
  { rule: "ZT03", title: "Tokens created", sub: "Personal access tokens", bad: "amber" },
  { rule: "ZT04", title: "Admin rights given", sub: "Added to admins", bad: "red" },
  { rule: "ZT05", title: "Grant changes", sub: "Unity Catalog grants", bad: "amber" },
  { rule: "ZT06", title: "Result downloads", sub: "SQL and notebook results", bad: "amber" },
];

const LEVEL_TONE = { high: "red", medium: "amber", low: "grey" } as const;
const LEVEL_TEXT = { high: "High", medium: "Medium", low: "Low" } as const;

function Tile({ title, value, sub, tone }: { title: string; value: ReactNode; sub: string; tone: "red" | "amber" | "green" | "grey" }) {
  const color = { red: "#9B1C3C", amber: "#7A5000", green: "#0B5A45", grey: "#4A4E66" }[tone];
  return (
    <div className="rounded-xl px-3.5 py-3" style={{ background: SOFT }}>
      <div className="text-[13px] font-medium" style={{ color: ZT_COLOR }}>
        {title}
      </div>
      <div className="my-1 font-mono text-[22px] leading-tight" style={{ color }}>
        {value}
      </div>
      <div className="text-xs text-muted">{sub}</div>
    </div>
  );
}

function alertState(a: ZeroTrustAlert | undefined): ReactNode {
  if (!a) return <Tag tone="grey">Not set</Tag>;
  if (a.paused) return <Tag tone="grey">Paused</Tag>;
  if (a.state === "TRIGGERED") return <Tag tone="red">Triggered</Tag>;
  if (a.state === "ERROR") return <Tag tone="amber">Error</Tag>;
  return <Tag tone="green">On</Tag>;
}

function AlertLine({ rule, alert, read, onSet }: { rule: ZeroTrustRule; alert: ZeroTrustAlert | undefined; read: boolean; onSet?: () => void }) {
  if (rule.id === "ZT09") return <span>This rule has no SQL alert, because it needs the user list of the app.</span>;
  if (!read) return <span className="text-muted">The alerts were not read. The reason is at the bottom of the tab.</span>;
  if (!alert)
    return (
      <span>
        No alert.{" "}
        {onSet && (
          <button type="button" onClick={onSet} className="ml-1 inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-semibold text-white" style={{ background: ZT_COLOR }}>
            <BellRing size={12} aria-hidden="true" />
            Set alert
          </button>
        )}
      </span>
    );
  return (
    <span>
      SQL alert &quot;{alert.name}&quot;, runs as {alert.run_as ?? "not known"}, sends to {alert.sends_to.length ? alert.sends_to.join(", ") : "nobody"}.{" "}
      {alertState(alert)}
    </span>
  );
}

export function ZeroTrustTab({ data, timeZone, focus, onAlert }: { data: SectionData; timeZone: string; focus: string | null; onAlert?: (t: AlertTarget) => void }) {
  const zt = data.zerotrust as ZeroTrustData;
  const [days, setDays] = useState(7);
  const [ruleId, setRuleId] = useState(focus ?? "ZT01");
  // A security check opens the tab on its rule.
  useEffect(() => {
    if (focus) setRuleId(focus);
  }, [focus]);

  const inactive = useMemo(() => (data.identity ? inactiveUsers(zt, data.identity) : null), [zt, data.identity]);
  const hits = (id: string): number | null => (id === "ZT09" ? (inactive ? inactive.length : null) : eventsIn(zt, id, days).length);
  const alerts = zt.alerts ?? [];
  const rule = zt.rules.find((r) => r.id === ruleId) ?? zt.rules[0];
  const alert = alerts.find((a) => a.rule === rule.id);
  const events = rule.id === "ZT09" ? [] : eventsIn(zt, rule.id, days);
  const withHits = zt.rules.filter((r) => (hits(r.id) ?? 0) > 0).length;

  return (
    <div className="flex flex-col gap-3.5 2xl:min-h-0 2xl:flex-1">
      <div className="flex flex-none flex-wrap items-center gap-3 text-[13px] text-muted">
        <span>Time window</span>
        <input
          type="range"
          min={1}
          max={30}
          value={days}
          aria-label="Time window in days"
          onChange={(e) => setDays(Number(e.target.value))}
          className="w-56"
          style={{ accentColor: ZT_COLOR }}
        />
        <b className="text-ink">Last {plural(days, "day")}</b>
        <span>(1 to 30 days)</span>
      </div>

      <div className="grid flex-none grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {TILES.map((t) => {
          const n = eventsIn(zt, t.rule, days).length;
          return <Tile key={t.rule} title={t.title} value={n} sub={t.sub} tone={n > 0 ? t.bad : "green"} />;
        })}
      </div>

      <div className="grid h-[460px] grid-cols-1 gap-3.5 lg:grid-cols-[1.1fr_1fr] 2xl:h-auto 2xl:min-h-[280px] 2xl:flex-1">
        <Box>
          <BoxHead title="Rules" right={<span className="text-xs font-normal text-muted">{plural(zt.rules.length, "rule")}, {withHits} with hits</span>} />
          <Scroll>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <Th>Rule</Th>
                  <Th>Level</Th>
                  <Th className="text-right">Hits</Th>
                  <Th>Alert</Th>
                  <Th>Sends to</Th>
                </tr>
              </thead>
              <tbody>
                {zt.rules.map((r) => {
                  const a = alerts.find((x) => x.rule === r.id);
                  const n = hits(r.id);
                  return (
                    <tr
                      key={r.id}
                      onClick={() => setRuleId(r.id)}
                      className="cursor-pointer hover:bg-head"
                      style={r.id === rule.id ? { background: SEL, boxShadow: `inset 3px 0 0 ${ZT_COLOR}` } : undefined}
                    >
                      <Td>
                        <span className="font-semibold">{r.id}</span> {r.name}
                      </Td>
                      <Td>
                        <Tag tone={LEVEL_TONE[r.level]}>{LEVEL_TEXT[r.level]}</Tag>
                      </Td>
                      <Td className="text-right font-semibold tabular-nums">{n ?? <span className="font-normal text-muted">Not known</span>}</Td>
                      <Td>{r.id === "ZT09" ? <span className="text-muted">None</span> : zt.alerts ? alertState(a) : <span className="text-muted">Not read</span>}</Td>
                      <Td className={cn(!a?.sends_to.length && "text-muted")}>{a?.sends_to.length ? a.sends_to.join(", ") : r.audience}</Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Scroll>
        </Box>

        <Box>
          <BoxHead
            title={
              <>
                {rule.id === "ZT09" ? "Users" : "Events"} <span className="font-normal text-muted">{rule.id} {rule.name}</span>
              </>
            }
          />
          <Scroll>
            {rule.id === "ZT09" ? (
              inactive === null ? (
                <Empty>The logins were not read: {sentence(zt.notes.logins ?? "not known")}</Empty>
              ) : inactive.length === 0 ? (
                <Empty>Every active user logged in during the last 90 days.</Empty>
              ) : (
                <table className="w-full border-collapse">
                  <thead>
                    <tr>
                      <Th>User</Th>
                      <Th>Last login</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {inactive.map((u) => (
                      <tr key={u}>
                        <Td>{u}</Td>
                        <Td className="text-muted">None in 90 days</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )
            ) : events.length === 0 ? (
              <Empty>No events in the last {plural(days, "day")}.</Empty>
            ) : (
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <Th>Time</Th>
                    <Th>User</Th>
                    <Th>IP address</Th>
                    <Th>Action</Th>
                    <Th>Detail</Th>
                  </tr>
                </thead>
                <tbody>
                  {events.map((e, i) => (
                    <tr key={`${e.event_time}-${i}`}>
                      <Td className="whitespace-nowrap">{e.event_time ? dateTime(e.event_time, timeZone) : "Not known"}</Td>
                      <Td className="[overflow-wrap:anywhere]">{e.user ?? "Not known"}</Td>
                      <Td className="whitespace-nowrap font-mono text-[11px]">{e.ip ?? ""}</Td>
                      <Td>{e.action}</Td>
                      <Td className="[overflow-wrap:anywhere]">{e.detail ?? ""}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Scroll>
          <div className="flex-none border-t border-line px-3 py-2.5 text-xs leading-relaxed">
            <p>
              <b>What it checks:</b> {rule.what}
            </p>
            <p>
              <b>Fix:</b> {rule.fix}
            </p>
            <p>
              <b>Alert:</b>{" "}
              <AlertLine
                rule={rule}
                alert={alert}
                read={zt.alerts !== null}
                onSet={onAlert ? () => onAlert({ rule: rule.id, label: rule.name, value: "", result: null, watch: rule.id, fix: rule.fix }) : undefined}
              />
            </p>
          </div>
        </Box>
      </div>

      <div className="flex-none text-xs text-muted">
        <p>
          Read as you from system.access.audit, for this workspace only (workspace ID {zt.workspace_id}). Bricksight changes nothing.
        </p>
        {zt.notes.alerts && <p>Alerts not read: {sentence(zt.notes.alerts)}</p>}
        {zt.notes.logins && <p>Logins not read: {sentence(zt.notes.logins)}</p>}
      </div>
    </div>
  );
}
