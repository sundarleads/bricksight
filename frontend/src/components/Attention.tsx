// The 4 "Needs attention" tiles (spec FR-05). The browser counts them from the loaded data.

import type { ReactNode } from "react";
import { Placeholder } from "@/components/ui/card";
import { daysSince, daysUntil } from "@/lib/format";
import type { IdentityData, JobsData, SecretsData } from "@/lib/types";

interface Tone {
  bg: string;
  num: string;
  text: string;
  accent: string;
}

const TONES: Record<string, Tone> = {
  expire: { bg: "#FDE4E8", num: "#9B1C3C", text: "#6E1029", accent: "#9B1C3C" },
  fail: { bg: "#FFEBDD", num: "#8F3A0E", text: "#6B2A08", accent: "#C0521C" },
  unused: { bg: "#FFF1D6", num: "#7A5000", text: "#5C3C00", accent: "#9A6400" },
  person: { bg: "#E6E3FF", num: "#3B2DB8", text: "#2A1F8A", accent: "#3B2DB8" },
};

// A tile with no data: grey, with one line that names the tab that gives the reason.
const GREY: Tone = { bg: "#F1F2F6", num: "#5A5E78", text: "#5A5E78", accent: "#9A9DB2" };

function Tile({ tone, value, title, children, unread }: { tone: Tone; value: ReactNode; title: ReactNode; children: ReactNode; unread?: string }) {
  const t = unread ? GREY : tone;
  return (
    <div className="flex h-[150px] flex-col rounded-xl px-4 py-3.5 2xl:h-[132px] 2xl:py-3" style={{ background: t.bg }}>
      <div className={unread ? "text-base font-semibold leading-[1.6]" : "font-mono text-[30px] leading-[1.1]"} style={{ color: t.num }}>
        {unread ? "Not available" : value}
      </div>
      <div className="mt-1 min-h-9 text-[13px] font-medium" style={{ color: t.text }}>
        {title}
      </div>
      <div className="mt-auto">{unread ? <p className="pb-0.5 text-xs text-muted">{unread}</p> : children}</div>
    </div>
  );
}

/** The grey line of a tile with no data. */
function unreadLine(tabs: string[]): string {
  const many = tabs.length > 1;
  return `${tabs.join(" and ")} ${many ? "were" : "was"} not read. The ${many ? "tabs give" : "tab gives"} the reason.`;
}

function Slider(props: { tone: Tone; min: number; max: number; value: number; unit: string; label: string; onChange: (v: number) => void }) {
  const { tone, min, max, value, unit, label, onChange } = props;
  return (
    <>
      <input
        type="range"
        min={min}
        max={max}
        value={value}
        aria-label={label}
        onChange={(e) => onChange(Number(e.target.value))}
        className="m-0 w-full"
        style={{ accentColor: tone.accent }}
      />
      <div className="mt-0.5 flex justify-between text-xs" style={{ color: tone.text }}>
        <span>
          {min} {min === 1 ? unit : `${unit}s`}
        </span>
        <span>
          {max} {unit}s
        </span>
      </div>
    </>
  );
}

interface Props {
  identity?: IdentityData;
  secrets?: SecretsData;
  jobs?: JobsData;
  missing: { identity?: string; secrets?: string; jobs?: string };
  expireDays: number;
  failDays: number;
  unusedDays: number;
  onExpire: (v: number) => void;
  onFail: (v: number) => void;
  onUnused: (v: number) => void;
}

/** No heading: the colours and titles identify the tiles. */
export function Attention(p: Props) {
  const na = null;
  const wait = <Placeholder className="h-7 w-10" />;
  const noTokenList = p.secrets?.tokens_available === false;
  const expireUnread = [p.missing.identity && "Identity", (p.missing.secrets || noTokenList) && "Secrets"].filter(Boolean) as string[];
  const secretsUnread = p.missing.secrets || noTokenList ? ["Secrets"] : [];
  const jobsUnread = p.missing.jobs ? ["Jobs"] : [];

  let expiring: ReactNode = wait;
  const noTokens = p.secrets?.tokens_available === false;
  if (p.missing.identity || p.missing.secrets || noTokens) expiring = na;
  else if (p.identity && p.secrets) {
    const sp = p.identity.service_principals.flatMap((s) => s.secrets).filter((s) => s.expire_time && daysUntil(s.expire_time) <= p.expireDays).length;
    const tok = p.secrets.tokens.filter((t) => t.expiry_time && daysUntil(t.expiry_time) <= p.expireDays).length;
    expiring = sp + tok;
  }

  let failures: ReactNode = wait;
  if (p.missing.jobs) failures = na;
  else if (p.jobs) failures = p.jobs.runs.filter((r) => r.result === "FAILED" && daysSince(r.start_time) < p.failDays).length;

  let unused: ReactNode = wait;
  if (p.missing.secrets || noTokens) unused = na;
  else if (p.secrets) unused = p.secrets.tokens.filter((t) => t.last_used_day === null || daysSince(t.last_used_day) >= p.unusedDays).length;

  let person: ReactNode = wait;
  if (p.missing.jobs) person = na;
  else if (p.jobs) person = p.jobs.jobs.filter((j) => j.run_as_type === "user").length;

  return (
    <section aria-label="Needs attention" className="flex-none">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile tone={TONES.expire} value={expiring} unread={expireUnread.length ? unreadLine(expireUnread) : undefined} title={`Secrets and tokens expire within ${p.expireDays} days`}>
          <Slider tone={TONES.expire} min={7} max={90} value={p.expireDays} unit="day" label="Expiry window" onChange={p.onExpire} />
        </Tile>
        <Tile tone={TONES.fail} value={failures} unread={jobsUnread.length ? unreadLine(jobsUnread) : undefined} title={`Job failures in the last ${p.failDays} ${p.failDays === 1 ? "day" : "days"}`}>
          <Slider tone={TONES.fail} min={1} max={30} value={p.failDays} unit="day" label="Failure window" onChange={p.onFail} />
        </Tile>
        <Tile tone={TONES.unused} value={unused} unread={secretsUnread.length ? unreadLine(secretsUnread) : undefined} title={`Tokens not used for ${p.unusedDays} days`}>
          <Slider tone={TONES.unused} min={1} max={100} value={p.unusedDays} unit="day" label="Unused window" onChange={p.onUnused} />
        </Tile>
        <Tile tone={TONES.person} value={person} unread={jobsUnread.length ? unreadLine(jobsUnread) : undefined} title="Jobs that run as a person">
          <p className="pb-0.5 text-xs" style={{ color: TONES.person.text }}>
            No time window. A job should run as a service principal.
          </p>
        </Tile>
      </div>
    </section>
  );
}
