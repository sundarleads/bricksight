// Top bar: logo, read time, Refresh now, workspace menu (spec FR-16) and avatar menu (spec FR-15).

import { RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { ZoneChoice } from "@/hooks/usePrefs";
import { ago, clock, zoneName } from "@/lib/format";
import type { Health, MeData } from "@/lib/types";

/** 10 avatar styles: background and text colour. */
export const AVATARS: [string, string][] = [
  ["#FFB347", "#3D2300"],
  ["#7B61FF", "#FFFFFF"],
  ["#0A7C6E", "#FFFFFF"],
  ["#C2255C", "#FFFFFF"],
  ["#2F4A61", "#FFFFFF"],
  ["#DDF5EC", "#0B5A45"],
  ["#FDE4E8", "#9B1C3C"],
  ["#E6E3FF", "#2A1F8A"],
  ["#FFF1D6", "#6B4500"],
  ["#16192C", "#FFFFFF"],
];

export function Avatar({ text, style, size = 40 }: { text: string; style: number; size?: number }) {
  const [bg, fg] = AVATARS[style] ?? AVATARS[0];
  return (
    <span
      className="flex flex-none items-center justify-center rounded-full text-sm font-semibold"
      style={{ width: size, height: size, background: bg, color: fg }}
    >
      {text}
    </span>
  );
}

function Logo() {
  return (
    <div className="flex h-9 w-9 flex-none items-center justify-center rounded-[9px] bg-violet">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" />
        <path d="M12 12l8-4.5M12 12v9M12 12L4 7.5" />
      </svg>
    </div>
  );
}

/** Each other workspace has its own Bricksight app, so a choice opens that app. */
function WorkspaceMenu({ current, links }: { current: string | null; links: Health["workspace_links"] }) {
  return (
    <label className="flex flex-col gap-0.5">
      <span className="text-[11px] text-lilac">Workspace</span>
      <select
        aria-label="Workspace"
        className="h-9 min-w-[180px] cursor-pointer rounded-lg border border-navy-line bg-navy-2 px-2.5 text-sm text-white"
        value="current"
        onChange={(e) => {
          const url = e.target.value;
          if (url && url !== "current") window.location.assign(url);
        }}
      >
        <option value="current">{current ?? "Loading"}</option>
        {links.map((l) => (
          <option key={l.name} value={l.url} disabled={!l.url}>
            {l.url ? l.name : `${l.name} (sample)`}
          </option>
        ))}
      </select>
    </label>
  );
}

interface MenuProps {
  me?: MeData;
  health: Health | null;
  initials: string;
  avatar: number;
  zone: ZoneChoice;
  onAvatar: (i: number) => void;
  onZone: (z: ZoneChoice) => void;
}

/** Profile and settings panel. Choices are saved in this browser only. */
function AvatarMenu({ me, health, initials, avatar, zone, onAvatar, onZone }: MenuProps) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const wsZone = health?.display_time_zone ?? "UTC";
  return (
    <div className="relative" ref={box}>
      <button aria-label="My profile and settings" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="rounded-full">
        <Avatar text={initials} style={avatar} />
      </button>
      {open && (
        <div className="absolute right-0 top-12 z-20 w-[320px] max-w-[calc(100vw-2rem)] rounded-xl border border-line bg-white p-4 text-ink shadow-[0_12px_32px_rgba(22,25,44,0.18)]">
          <div className="flex items-center gap-3">
            <Avatar text={initials} style={avatar} size={44} />
            <div className="min-w-0">
              <div className="font-semibold">{me?.display_name ?? ""}</div>
              <div className="truncate text-xs text-muted">{me?.user_name ?? ""}</div>
            </div>
          </div>
          <div className="mt-2.5 text-xs text-muted">Groups</div>
          <div className="mt-0.5 text-[13px] font-medium">{me?.groups.join(", ") || "No groups"}</div>
          <div className="mt-2.5 text-xs text-muted">Data</div>
          <div className="mt-0.5 text-[13px] font-medium">{health?.mock ? "Sample data (Agency A)" : "Live data from this workspace"}</div>
          <label className="mt-2.5 block text-xs text-muted">
            Time zone
            <select
              className="mt-1 h-8 w-full rounded-md border border-[#d9dce8] px-1.5 text-[13px] text-ink"
              value={zone}
              onChange={(e) => onZone(e.target.value as ZoneChoice)}
            >
              <option value="workspace">Workspace default ({zoneName(wsZone)})</option>
              <option value="utc">UTC</option>
              <option value="local">This computer</option>
            </select>
          </label>
          <div className="mt-2.5 text-xs text-muted">Avatar</div>
          <div className="mt-1.5 grid grid-cols-5 gap-2.5" role="radiogroup" aria-label="Avatar">
            {AVATARS.map((_, i) => (
              <button
                key={i}
                role="radio"
                aria-checked={i === avatar}
                aria-label={`Avatar style ${i + 1}`}
                onClick={() => onAvatar(i)}
                className={`justify-self-start rounded-full border-2 p-px ${i === avatar ? "border-ink" : "border-transparent"}`}
              >
                <Avatar text={initials} style={i} size={30} />
              </button>
            ))}
          </div>
          {/* Databricks Apps has no log out. A new Databricks login gives the app a token with new scopes. */}
          {!health?.mock && health?.workspace_url && (
            <div className="mt-3 rounded-lg bg-head px-2.5 py-2 text-[11px] leading-relaxed text-muted">
              <b className="text-ink">Data missing after an update?</b> Your browser may keep an older sign-in. Log out of
              Databricks and log in again, or use a private window.{" "}
              <a href={health.workspace_url} target="_blank" rel="noreferrer" className="font-semibold text-violet hover:underline">
                Open the workspace to log out
              </a>
            </div>
          )}
          <p className="mt-3 border-t border-line-soft pt-2.5 text-[11px] text-muted">
            Saved in this browser. Bricksight {health?.version}, Databricks SDK {health?.sdk_version}
          </p>
        </div>
      )}
    </div>
  );
}

interface Props extends MenuProps {
  readAt: number | null;
  running: boolean;
  percent: number;
  timeZone: string;
  onRefresh: () => void;
}

export function Header(p: Props) {
  const { health, readAt, running, percent, timeZone, onRefresh } = p;
  return (
    <header className="z-40 flex flex-wrap items-center justify-between gap-x-4 gap-y-3 bg-navy px-4 py-3.5 text-white md:sticky md:top-0 md:px-8">
      <div className="flex items-center gap-3">
        <Logo />
        <div className="flex flex-col">
          <span className="text-[17px] font-semibold">
            Bricksight <span className="font-normal text-lilac">Workspace Admin Kit</span>
          </span>
          {health?.brand_label && <span className="hidden text-xs text-lilac sm:block">{health.brand_label}</span>}
        </div>
        {health?.mock && <span className="ml-1 rounded-full bg-[#ffe7a3] px-2 py-0.5 text-[11px] font-semibold text-[#5c4200]">Sample data</span>}
      </div>
      <div className="flex flex-wrap items-center gap-3.5">
        <span className="hidden text-right text-xs leading-tight text-lilac sm:block">
          {readAt ? (
            <>
              Data read at {clock(readAt, timeZone)}
              <br />
              {ago(readAt)}
            </>
          ) : (
            "Reading data"
          )}
        </span>
        <Button onClick={onRefresh} disabled={running} className="min-w-[44px] sm:min-w-[150px]" aria-live="polite">
          <RefreshCw size={16} strokeWidth={2.2} className={running ? "animate-spin" : undefined} aria-hidden="true" />
          <span className="hidden sm:inline">{running ? `Refreshing ${percent}%` : "Refresh now"}</span>
          <span className="sm:hidden">{running ? `${percent}%` : "Refresh"}</span>
        </Button>
        <span className="hidden h-8 w-px bg-navy-line sm:block" />
        <WorkspaceMenu current={health?.workspace_name ?? null} links={health?.workspace_links ?? []} />
        <AvatarMenu {...p} />
      </div>
    </header>
  );
}
