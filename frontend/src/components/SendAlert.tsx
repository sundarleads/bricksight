// "Send alert" window. Bricksight makes a Databricks SQL alert as the user, and Databricks sends the email.
// The recipients come only from this workspace: active users and notification destinations. No typed address.

import { Bell, BellRing, Check, X } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { sentence } from "@/lib/needs";
import type { AlertRecipients, AlertTarget, SendAlertResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const MAIN = "#6B1F5E";
const MAX = 20;
const RESULT_TEXT = { fail: "Needs action", review: "To review", pass: "Pass", na: "Not available" } as const;
const RESULT_TONE = { fail: "bg-bad-bg text-bad", review: "bg-warn-bg text-warn", pass: "bg-ok-bg text-ok", na: "bg-grey-bg text-grey" } as const;

/** The small bell button next to a check or a rule. */
export function BellButton({ onClick, label }: { onClick: () => void; label: string }) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      title={`Send alert: ${label}`}
      aria-label={`Send alert: ${label}`}
      className="inline-flex h-6 w-6 flex-none items-center justify-center rounded-md text-[#9A9DB2] hover:bg-[#F5E3F1] hover:text-[#6B1F5E] focus-visible:bg-[#F5E3F1] focus-visible:text-[#6B1F5E]"
    >
      <Bell size={14} strokeWidth={2.2} />
    </button>
  );
}

export function SendAlertDialog({ target, workspace, sender, onClose }: { target: AlertTarget; workspace: string | null; sender: string | null; onClose: () => void }) {
  const [recipients, setRecipients] = useState<AlertRecipients | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<string[]>([]);
  const [dests, setDests] = useState<string[]>([]);
  const [mode, setMode] = useState<"once" | "watch">(target.rule ? "watch" : "once");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<SendAlertResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .alertRecipients()
      .then(setRecipients)
      .catch((err: unknown) => setLoadError(String(err instanceof Error ? err.message : err)));
  }, []);

  // Close with the Escape key.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const q = query.trim().toLowerCase();
  const destRows = useMemo(() => (recipients?.destinations ?? []).filter((d) => !q || d.name.toLowerCase().includes(q)), [recipients, q]);
  const userRows = useMemo(() => (recipients?.users ?? []).filter((u) => !q || u.toLowerCase().includes(q)), [recipients, q]);
  const count = users.length + dests.length;
  const toggle = (list: string[], set: (v: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : count >= MAX ? list : [...list, v]);
  const destName = (id: string) => recipients?.destinations.find((d) => d.id === id)?.name ?? id;
  const ws = workspace ?? "this workspace";
  const subject = `[Bricksight] ${ws}: ${target.label}${target.value ? `: ${target.value}` : ""}`;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const out = await api.sendAlert({
        check: target.check,
        rule: target.rule,
        mode,
        value: target.value,
        result: target.result,
        users,
        destinations: dests,
      });
      setDone(out);
    } catch (err) {
      setError(String(err instanceof Error ? err.message : err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-[rgba(22,25,44,0.45)] px-4 py-10" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Send alert" className="w-full max-w-[760px] rounded-2xl bg-white p-6 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <BellRing size={18} style={{ color: MAIN }} aria-hidden="true" />
              Send alert
            </h2>
            <p className="mt-0.5 text-[13px] text-muted">Bricksight makes a Databricks SQL alert. Databricks sends the email.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted hover:bg-head">
            <X size={18} />
          </button>
        </div>

        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl border border-line px-3.5 py-3 text-sm">
          <span className="min-w-0">
            <b>{target.label}</b> <span className="text-muted">{target.check ?? target.rule}</span>
          </span>
          <span className="flex flex-none items-center gap-2">
            {target.result && <span className={cn("rounded-full px-2 py-px text-[11px] font-semibold", RESULT_TONE[target.result])}>{RESULT_TEXT[target.result]}</span>}
            {target.value && <b className="tabular-nums">{target.value}</b>}
          </span>
        </div>

        {done ? (
          <div className="mt-5 rounded-xl border border-[#CDEBE4] bg-ok-bg px-4 py-3 text-[13px] text-ok">
            <p className="flex items-center gap-2 font-semibold">
              <Check size={16} /> Alert made: {done.name}
            </p>
            <p className="mt-1">
              {done.sample
                ? "Sample data: no alert was made in Databricks."
                : done.mode === "once"
                  ? "Databricks runs it one time in about 2 minutes and sends the email. You can see and delete it in Alerts."
                  : "Databricks runs it every hour and sends an email when the rule finds events. You can see, pause or delete it in Alerts."}
            </p>
            <div className="mt-3 text-right">
              <button type="button" onClick={onClose} className="rounded-[10px] border border-line bg-white px-4 py-2 text-sm font-semibold text-ink">
                Close
              </button>
            </div>
          </div>
        ) : (
          <>
            <p className="mb-2 mt-5 text-[13px] font-semibold">Send to (only users and notification destinations of this workspace)</p>
            {loadError ? (
              <p role="status" className="px-1 py-2 text-xs text-muted">The recipients were not read: {sentence(loadError)}</p>
            ) : !recipients ? (
              <p className="px-1 py-3 text-xs text-muted">Reading the users and notification destinations.</p>
            ) : (
              <div className="rounded-xl border border-[#D9DCE8] p-2">
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search users and notification destinations"
                  aria-label="Search users and notification destinations"
                  className="w-full rounded-lg border border-line px-3 py-2 text-[13px] outline-none placeholder:text-[#9A9DB2]"
                />
                <div className="mt-1 max-h-[200px] overflow-y-auto">
                  {destRows.map((d) => (
                    <Row key={d.id} on={dests.includes(d.id)} onClick={() => toggle(dests, setDests, d.id)} name={d.name} kind={`Notification destination (${d.type.toLowerCase()})`} />
                  ))}
                  {userRows.map((u) => (
                    <Row key={u} on={users.includes(u)} onClick={() => toggle(users, setUsers, u)} name={u} kind="Workspace user" />
                  ))}
                  {!destRows.length && !userRows.length && <p className="px-2 py-3 text-xs text-muted">No match in this workspace.</p>}
                </div>
                {recipients.notes.destinations && (
                  <p className="px-2 pt-1 text-[11px] text-muted">
                    Notification destinations not read: {sentence(recipients.notes.destinations)} You can still pick users.
                  </p>
                )}
              </div>
            )}
            {count > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {dests.map((d) => (
                  <span key={d} className="rounded-full bg-[#F5E3F1] px-2.5 py-1 text-xs font-semibold text-[#6B1F5E]">
                    {destName(d)}
                  </span>
                ))}
                {users.map((u) => (
                  <span key={u} className="rounded-full bg-[#F5E3F1] px-2.5 py-1 text-xs font-semibold text-[#6B1F5E]">
                    {u}
                  </span>
                ))}
                {count >= MAX && <span className="px-1 py-1 text-xs text-muted">At most {MAX} recipients.</span>}
              </div>
            )}

            <p className="mb-2 mt-5 text-[13px] font-semibold">How often</p>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <Option on={mode === "once"} onClick={() => setMode("once")} title="Send once">
                The alert runs one time in about 2 minutes and sends the email with this result.
              </Option>
              <Option on={mode === "watch"} disabled={!target.watch} onClick={() => setMode("watch")} title="Keep watching">
                {target.watch
                  ? `The alert runs rule ${target.watch} every hour and sends an email when it finds events.`
                  : "Only for the Zero Trust checks, which have a SQL query."}
              </Option>
            </div>

            <p className="mb-2 mt-5 text-[13px] font-semibold">Email preview</p>
            <div className="rounded-xl border border-line bg-head px-3.5 py-2.5 text-[12.5px] leading-relaxed text-muted">
              <p>
                <b className="text-ink">Subject:</b> {subject}
              </p>
              <p>
                Check: {target.label}.{target.value ? ` Result: ${target.value}${target.result ? `, ${RESULT_TEXT[target.result].toLowerCase()}` : ""}.` : ""}
              </p>
              {target.fix && <p>Fix: {target.fix}</p>}
              <p>
                Sent by {sender ?? "you"} from Bricksight.
              </p>
            </div>

            {error && (
              <p role="status" className="mt-3 text-[13px] text-muted">
                <b className="text-ink">The alert was not made.</b> {sentence(error)}
              </p>
            )}

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
              <p className="max-w-[440px] text-xs text-muted">
                The alert is owned by you and runs as you, so you need CAN USE on the SQL warehouse of Bricksight.
                {mode === "watch" ? " Keep watching also needs SELECT on system.access." : ""} You can see, pause or delete it in Alerts.
              </p>
              <div className="flex gap-2">
                <button type="button" onClick={onClose} className="rounded-[10px] border border-line bg-white px-4 py-2.5 text-sm font-semibold">
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={busy || count === 0 || !recipients}
                  onClick={send}
                  className="flex items-center gap-2 rounded-[10px] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                  style={{ background: MAIN }}
                >
                  <BellRing size={15} aria-hidden="true" />
                  {busy ? "Sending" : "Send alert"}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function Row({ on, onClick, name, kind }: { on: boolean; onClick: () => void; name: string; kind: string }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on} className="flex w-full items-center gap-2.5 border-b border-line-soft px-2 py-2 text-left text-[13px] last:border-b-0 hover:bg-head">
      <span
        className="inline-flex h-4 w-4 flex-none items-center justify-center rounded border-[1.5px]"
        style={on ? { background: MAIN, borderColor: MAIN, color: "#fff" } : { borderColor: "#B9BCCD" }}
        aria-hidden="true"
      >
        {on && <Check size={11} strokeWidth={3.5} />}
      </span>
      <span className="min-w-0 flex-1 truncate">{name}</span>
      <span className="flex-none text-[11px] text-muted">{kind}</span>
    </button>
  );
}

function Option({ on, onClick, title, children, disabled }: { on: boolean; onClick: () => void; title: string; children: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={on}
      className="rounded-xl border px-3.5 py-2.5 text-left text-[13px] disabled:cursor-not-allowed disabled:opacity-55"
      style={on ? { borderColor: MAIN, background: "#F8EEF6" } : { borderColor: "#D9DCE8" }}
    >
      <b className="block">{title}</b>
      <span className="text-muted">{children}</span>
    </button>
  );
}
