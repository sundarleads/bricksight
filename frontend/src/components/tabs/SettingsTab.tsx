// Settings tab: workspace settings, grouped into small tabs above one settings table.
import { sentence } from "@/lib/needs";
import { useState, type ReactNode } from "react";
import { Note, PALETTES } from "@/components/explorer/Explorer";
import { Badge } from "@/components/ui/badge";
import { plural } from "@/lib/format";
import type { SettingItem, SettingsData } from "@/lib/types";

const palette = PALETTES.settings;

/** Groups of settings. Each group is one small tab above the settings table. */
const GROUPS = [
  { key: "security", label: "Security", areas: ["Security"] },
  { key: "legacy", label: "Legacy", areas: ["Legacy"] },
  { key: "data", label: "Data in and out", areas: ["Data out", "Data in"] },
  { key: "git", label: "Git folders", areas: ["Git folders"] },
  { key: "apps", label: "Apps", areas: ["Apps"] },
  { key: "network", label: "Network", areas: ["Network"] },
];

function Tile({ label, value, sub }: { label: string; value: ReactNode; sub: ReactNode }) {
  return (
    <div className="rounded-xl px-3.5 py-3" style={{ background: palette.selected }}>
      <div className="text-[13px] font-medium" style={{ color: palette.text }}>
        {label}
      </div>
      <div className="my-1 break-words text-[17px] font-semibold leading-snug">{value}</div>
      <div className="text-xs text-muted">{sub}</div>
    </div>
  );
}

function valueBadge(item: SettingItem, urls?: string[]) {
  // A list of URLs is not a status, so it shows as plain text, one URL on each line.
  if (item.key === "git_allowed_urls" && item.level !== "na") {
    const list = urls?.length ? urls : item.value.split(",").map((u) => u.trim());
    return (
      <span className="flex flex-col gap-0.5 break-all font-mono text-xs">
        {list.map((u) => (
          <span key={u}>{u}</span>
        ))}
      </span>
    );
  }
  const tone = { good: "ok", warn: "warn", bad: "bad" }[item.level] as "ok" | "warn" | "bad" | undefined;
  return (
    <Badge tone={tone ?? "grey"} className="whitespace-normal">
      {item.level === "na" ? "Not known" : item.value}
    </Badge>
  );
}

const TH = "whitespace-nowrap border-b border-line bg-head px-2.5 py-2 text-left text-xs font-semibold text-muted";
const TD = "border-b border-line-soft px-2.5 py-[9px] align-top text-[13px]";

function Box({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="overflow-hidden rounded-xl border border-line">
      <div className="border-b border-line px-3.5 py-3 text-sm font-semibold">{title}</div>
      <div className="overflow-x-auto">{children}</div>
    </div>
  );
}

export function SettingsTab({ settings }: { settings: SettingsData }) {
  const notes = settings.notes ?? {};
  const ip = settings.ip_access_lists ?? [];
  const scripts = settings.global_init_scripts ?? [];
  const allow = ip.filter((i) => i.type === "ALLOW").length;
  const block = ip.filter((i) => i.type === "BLOCK").length;
  const ms = settings.metastore;
  const notKnown = settings.items.filter((i) => i.level === "na").length;
  const [groupKey, setGroupKey] = useState(GROUPS[0].key);
  const group = GROUPS.find((g) => g.key === groupKey) ?? GROUPS[0];
  const rows = settings.items.filter((i) => group.areas.includes(i.area));
  const showArea = group.areas.length > 1;

  return (
    <div>
      <div className="mb-[18px] grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Tile label="Metastore" value={ms?.name ?? "Not known"} sub={ms ? `${ms.region}, ${ms.cloud.toUpperCase()}` : (notes.summary ?? "Not available")} />
        <Tile label="Default catalog" value={ms?.default_catalog ?? "Not set"} sub="For this workspace" />
        <Tile
          label="IP access lists"
          value={notes.ip ? "Not known" : ip.length}
          sub={notes.ip ? "Not available" : ip.length ? `${allow} allow, ${block} block` : "No lists"}
        />
        <Tile
          label="Global init scripts"
          value={notes.scripts ? "Not known" : scripts.length}
          sub={notes.scripts ? "Not available" : "Run on every cluster"}
        />
        <Tile
          label="Max token lifetime"
          value={settings.max_token_lifetime_days ? plural(settings.max_token_lifetime_days, "day") : "Not set"}
          sub={settings.max_token_lifetime_days ? "For new tokens" : "New tokens can have no expiry"}
        />
        <Tile label="Privilege model" value={ms?.privilege_model_version ?? "Not known"} sub="Unity Catalog" />
      </div>

      {(notKnown > 0 || settings.items.some((i) => i.value.endsWith("(default)"))) && (
        <Note palette={palette}>
          {notKnown > 0 &&
            `${plural(notKnown, "setting")} could not be read. The reason is in the "What it means" column. Some settings are not available on all plans, for example on Free Edition. `}
          "(default)" means that an admin did not change the setting, so the Databricks default applies.
        </Note>
      )}

      <div className="mb-3 flex flex-wrap gap-2" role="tablist" aria-label="Setting groups">
        {GROUPS.map((g) => {
          const items = settings.items.filter((i) => g.areas.includes(i.area));
          const review = items.filter((i) => i.level === "warn" || i.level === "bad").length;
          const on = g.key === group.key;
          return (
            <button
              key={g.key}
              role="tab"
              aria-selected={on}
              onClick={() => setGroupKey(g.key)}
              className="inline-flex min-h-9 items-center gap-2 rounded-lg border px-3 text-[13px] font-semibold"
              style={
                on
                  ? { background: palette.main, borderColor: palette.main, color: "#fff" }
                  : { background: "#fff", borderColor: "#D9DCE8", color: palette.text }
              }
            >
              {g.label}
              <span
                className="rounded-full px-1.5 text-[11px] font-semibold"
                style={on ? { background: "rgba(255,255,255,.2)" } : review ? { background: "#FFF1D6", color: "#6B4500" } : { background: "#ECEDF3" }}
                title={review ? `${review} to review` : `${items.length} settings`}
              >
                {review ? `${review} to review` : items.length}
              </span>
            </button>
          );
        })}
      </div>
      <Box title={group.label}>
        <table className="w-full min-w-[520px] table-fixed border-collapse">
          <colgroup>
            {showArea && <col className="w-[92px]" />}
            <col className="w-[30%]" />
            <col className="w-[32%]" />
            <col />
          </colgroup>
          <thead>
            <tr>
              {showArea && <th className={TH}>Area</th>}
              <th className={TH}>Setting</th>
              <th className={TH}>Value</th>
              <th className={TH}>What it means</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((item, i) => (
              <tr key={item.key ?? item.label}>
                {showArea && (
                  <td className={`${TD} whitespace-nowrap text-muted`}>
                    {i === 0 || rows[i - 1].area !== item.area ? item.area : ""}
                  </td>
                )}
                <td className={`${TD} font-medium`}>{item.label}</td>
                <td className={TD} title={item.level === "na" ? item.meaning : undefined}>
                  {valueBadge(item, settings.git_allowed_urls)}
                </td>
                <td className={`${TD} text-muted`}>{item.level === "na" ? `Not available: ${item.meaning}` : item.meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Box>
      {group.key === "security" && (
        <div className="mt-4">
          <Box title="Global init scripts">
            {notes.scripts ? (
              <p className="px-3.5 py-3 text-sm text-muted">Not available: {sentence(notes.scripts)}</p>
            ) : scripts.length === 0 ? (
              <p className="px-3.5 py-3 text-sm text-muted">No global init scripts.</p>
            ) : (
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className={TH}>Name</th>
                    <th className={TH}>Enabled</th>
                    <th className={TH}>Created by</th>
                  </tr>
                </thead>
                <tbody>
                  {scripts.map((g) => (
                    <tr key={g.name}>
                      <td className={TD}>{g.name}</td>
                      <td className={TD}>{g.enabled ? "Yes" : "No"}</td>
                      <td className={TD}>{g.created_by ?? "Not known"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Box>
        </div>
      )}
      {group.key === "network" && (
        <div className="mt-4">
          <Box title="IP access lists">
            {notes.ip ? (
              <p className="px-3.5 py-3 text-sm text-muted">Not available: {sentence(notes.ip)}</p>
            ) : ip.length === 0 ? (
              <p className="px-3.5 py-3 text-sm text-muted">No IP access lists. Any network address can reach the workspace.</p>
            ) : (
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className={TH}>Name</th>
                    <th className={TH}>Type</th>
                    <th className={TH}>Addresses</th>
                    <th className={TH}>Enabled</th>
                  </tr>
                </thead>
                <tbody>
                  {ip.map((l) => (
                    <tr key={l.name}>
                      <td className={TD}>{l.name}</td>
                      <td className={TD}>{l.type === "BLOCK" ? "Block" : "Allow"}</td>
                      <td className={TD}>{plural(l.addresses, "range")}</td>
                      <td className={TD}>{l.enabled ? "Yes" : <Badge tone="warn">No</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Box>
        </div>
      )}
    </div>
  );
}
