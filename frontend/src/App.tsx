// Page layout: header, side panels, attention tiles, security checks and tabs.

import { useEffect, useState } from "react";
import { Attention } from "@/components/Attention";
import { DataStatus } from "@/components/DataStatus";
import { Header } from "@/components/Header";
import { MePanel } from "@/components/MePanels";
import { SecurityChecks } from "@/components/SecurityChecks";
import { SendAlertDialog } from "@/components/SendAlert";
import { TabArea, type TabKey } from "@/components/Tabs";
import { usePrefs, zoneFor } from "@/hooks/usePrefs";
import { useWorkspaceData } from "@/hooks/useWorkspaceData";
import { initials, safeZone } from "@/lib/format";
import type { AlertTarget } from "@/lib/types";

export default function App() {
  const { health, status, data, errors, readAt, readTimes, running, fatal, refresh } = useWorkspaceData();
  const { prefs, update } = usePrefs();
  const [tab, setTab] = useState<TabKey>("identity");
  // A rule or part that a security check opens, for example "ZT01" on the Zero Trust tab.
  const [focus, setFocus] = useState<string | null>(null);
  // The check or rule of the open "Send alert" window.
  const [alertTarget, setAlertTarget] = useState<AlertTarget | null>(null);
  const [expireDays, setExpireDays] = useState(30);
  const [failDays, setFailDays] = useState(7);
  const [unusedDays, setUnusedDays] = useState(90);
  const [, setTick] = useState(0);

  // Update the "N min ago" text every 30 seconds.
  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 30_000);
    return () => window.clearInterval(id);
  }, []);

  const workspaceZone = safeZone(health?.display_time_zone);
  const timeZone = safeZone(zoneFor(prefs.zone, workspaceZone));
  const workspace = health?.workspace_name ?? null;
  const openTab = (t: TabKey, part?: string) => {
    setTab(t);
    setFocus(part ?? null);
    document.getElementById("tabs")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    // From 2xl (1536 px) the page fits the window and each box scrolls inside itself.
    <div className="2xl:flex 2xl:h-screen 2xl:min-h-[820px] 2xl:flex-col">
      <Header
        me={data.me}
        health={health ? { ...health, display_time_zone: workspaceZone } : null}
        initials={data.me ? initials(data.me.display_name) : ""}
        avatar={prefs.avatar}
        zone={prefs.zone}
        onAvatar={(avatar) => update({ avatar })}
        onZone={(zone) => update({ zone })}
        readAt={running ? null : readAt}
        running={running}
        percent={status?.percent ?? 0}
        timeZone={timeZone}
        onRefresh={() => refresh(true)}
      />
      <main className="w-full px-4 pb-10 pt-6 md:px-8 2xl:flex 2xl:min-h-0 2xl:flex-1 2xl:flex-col 2xl:pb-6 2xl:pt-5">
        {fatal && (
          <div className="mb-4 rounded-lg border border-[#f5cfd9] bg-bad-bg px-4 py-3 text-sm text-bad">
            The app cannot reach its back end ({fatal}). Reload the page. If this continues, look at the app logs.
          </div>
        )}
        {/* On a phone or tablet the checks come first and the side panels move below them. */}
        <div className="flex flex-col gap-6 lg:flex-row lg:items-stretch 2xl:min-h-0 2xl:flex-1 2xl:gap-5">
          <aside className="order-last flex flex-col gap-4 lg:order-first lg:w-[290px] lg:flex-none 2xl:min-h-0">
            <MePanel me={data.me} error={errors.me} workspace={workspace} />
            <DataStatus
              status={status}
              readAt={readAt}
              readTimes={readTimes}
              timeZone={timeZone}
              onRefresh={(section) => refresh(true, section)}
              className="2xl:min-h-0 2xl:flex-1 2xl:overflow-auto"
            />
          </aside>
          <div className="flex min-w-0 flex-1 flex-col gap-5 2xl:min-h-0">
            <Attention
              identity={data.identity}
              secrets={data.secrets}
              jobs={data.jobs}
              missing={{ identity: errors.identity, secrets: errors.secrets, jobs: errors.jobs }}
              expireDays={expireDays}
              failDays={failDays}
              unusedDays={unusedDays}
              onExpire={setExpireDays}
              onFail={setFailDays}
              onUnused={setUnusedDays}
            />
            {/* Below 1536 px the checks are here. On a wider screen they are in the right column. */}
            <div className="2xl:hidden">
              <SecurityChecks data={data} errors={errors} onOpen={openTab} onAlert={setAlertTarget} />
            </div>
            <div id="tabs" className="flex flex-1 scroll-mt-24 flex-col 2xl:min-h-0">
              <TabArea
                tab={tab}
                onTab={setTab}
                data={data}
                errors={errors}
                timeZone={timeZone}
                windows={{ failDays, unusedDays, onUnused: setUnusedDays }}
                health={health}
                focus={focus}
                onAlert={setAlertTarget}
              />
            </div>
          </div>
          <aside className="hidden 2xl:flex 2xl:min-h-0 2xl:w-[320px] 2xl:flex-none 2xl:flex-col 2xl:gap-4">
            {/* The checks fill the column, so the box ends on the same line as Data status. */}
            <SecurityChecks data={data} errors={errors} onOpen={openTab} onAlert={setAlertTarget} variant="rail" />
          </aside>
        </div>
      </main>
      {alertTarget && <SendAlertDialog target={alertTarget} workspace={workspace} sender={data.me?.user_name ?? null} onClose={() => setAlertTarget(null)} />}
    </div>
  );
}
