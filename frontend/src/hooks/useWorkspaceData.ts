// Loads the page data and follows each refresh (spec section 7).

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Health, RefreshStatus, SectionData, SectionErrors, SectionName } from "@/lib/types";

const POLL_MS = 500;

/** On open the refresh may use the cache. A running refresh is polled and each section loads when done. */
export function useWorkspaceData() {
  const [health, setHealth] = useState<Health | null>(null);
  const [status, setStatus] = useState<RefreshStatus | null>(null);
  const [data, setData] = useState<SectionData>({});
  const [errors, setErrors] = useState<SectionErrors>({});
  // Read time of each section. The page shows the oldest one.
  const [readTimes, setReadTimes] = useState<Partial<Record<SectionName, number>>>({});
  const [fatal, setFatal] = useState<string | null>(null);
  const loaded = useRef<Set<string>>(new Set());
  const timer = useRef<number | null>(null);

  const loadSection = useCallback(async (name: SectionName, runId: string) => {
    const key = `${runId}:${name}`;
    if (loaded.current.has(key)) return;
    loaded.current.add(key);
    const env = await api.section<unknown>(name);
    if (env.available && env.data) {
      setData((d) => ({ ...d, [name]: env.data }));
      setErrors((e) => {
        const next = { ...e };
        delete next[name];
        return next;
      });
    } else {
      setErrors((e) => ({ ...e, [name]: env.reason ?? "Not available" }));
    }
    if (env.read_at) setReadTimes((t) => ({ ...t, [name]: env.read_at as number }));
  }, []);

  const follow = useCallback(
    async (runId: string) => {
      try {
        const s = await api.refreshStatus(runId);
        setStatus(s);
        await Promise.all(
          s.sections.filter((x) => x.state === "done" || x.state === "failed").map((x) => loadSection(x.name, runId)),
        );
        if (s.state === "running") {
          timer.current = window.setTimeout(() => follow(runId), POLL_MS);
        }
      } catch (err) {
        setFatal(String(err));
      }
    },
    [loadSection],
  );

  const refresh = useCallback(
    async (force: boolean, section?: SectionName) => {
      if (timer.current) window.clearTimeout(timer.current);
      try {
        const s = await api.startRefresh(force, section);
        if (section) {
          setReadTimes((t) => {
            const next = { ...t };
            delete next[section];
            return next;
          });
        } else if (force || !s.from_cache) setReadTimes({});
        setStatus(s);
        await follow(s.refresh_id);
      } catch (err) {
        setFatal(String(err));
      }
    },
    [follow],
  );

  useEffect(() => {
    api.health().then(setHealth).catch((err) => setFatal(String(err)));
    refresh(false);
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [refresh]);

  const running = status?.state === "running";
  const times = Object.values(readTimes) as number[];
  const readAt = times.length ? Math.min(...times) : null;
  return { health, status, data, errors, readAt, readTimes, running, fatal, refresh };
}
