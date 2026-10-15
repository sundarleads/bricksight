// Personal choices, saved in this browser only. The app writes nothing to the workspace.

import { useCallback, useState } from "react";

export type ZoneChoice = "workspace" | "utc" | "local";

const KEY = "bricksight.prefs";

interface Prefs {
  avatar: number;
  zone: ZoneChoice;
}

const DEFAULTS: Prefs = { avatar: 0, zone: "workspace" };

function read(): Prefs {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? { ...DEFAULTS, ...(JSON.parse(raw) as Partial<Prefs>) } : DEFAULTS;
  } catch {
    return DEFAULTS;
  }
}

export function usePrefs() {
  const [prefs, setPrefs] = useState<Prefs>(read);
  const update = useCallback((change: Partial<Prefs>) => {
    setPrefs((p) => {
      const next = { ...p, ...change };
      try {
        window.localStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        // A private window can block storage. The choice then lasts until the page closes.
      }
      return next;
    });
  }, []);
  return { prefs, update };
}

/** The IANA zone for a choice. */
export function zoneFor(choice: ZoneChoice, workspaceZone: string): string {
  if (choice === "utc") return "UTC";
  if (choice === "local") return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  return workspaceZone;
}
