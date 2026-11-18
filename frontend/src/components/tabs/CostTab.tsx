// Cost tab: cost of this workspace by tag, and the cost with no tag. Read as the logged-in user.
// The Account Console already shows account cost by tag. This tab is for the workspace admin:
// it shows tag coverage for this workspace and the items to tag.

import { useMemo, useState, type ReactNode } from "react";
import { Box, BoxHead, Empty, Scroll, Td, Th } from "@/components/uc/ui";
import { plural } from "@/lib/format";
import { money, monthLabel, monthRows, productName, tagValue, total, untagged } from "@/lib/systemTables";
import type { CostData } from "@/lib/types";

export const COST_COLOR = "#1F6F43";
const SOFT = "#EEF7F1";
const BAR = "#7B61FF";
const NO_TAG = "#E0952B";

function Tile({ title, value, sub, color }: { title: string; value: ReactNode; sub: ReactNode; color?: string }) {
  return (
    <div className="rounded-xl px-3.5 py-3" style={{ background: SOFT }}>
      <div className="text-[13px] font-medium" style={{ color: COST_COLOR }}>
        {title}
      </div>
      <div className="my-1 break-words text-[20px] font-semibold leading-tight" style={color ? { color } : undefined}>
        {value}
      </div>
      <div className="text-xs text-muted">{sub}</div>
    </div>
  );
}

function Pill({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className="whitespace-nowrap rounded-full border px-3 py-1 text-xs font-semibold"
      style={on ? { background: COST_COLOR, borderColor: COST_COLOR, color: "#fff" } : { background: "#fff", borderColor: "#D9DCE8", color: COST_COLOR }}
    >
      {children}
    </button>
  );
}

export function CostTab({ cost }: { cost: CostData }) {
  const [month, setMonth] = useState(cost.months[0]);
  const [key, setKey] = useState(cost.tag_keys[0]);
  const agencyKey = cost.tag_keys[0];
  const other = cost.months.find((m) => m !== month) ?? month;
  const cur = cost.currency;

  const rows = useMemo(() => monthRows(cost, month), [cost, month]);
  const sum = total(rows);
  const otherSum = total(monthRows(cost, other));
  const noAgency = untagged(cost, month, agencyKey);
  const noAgencySum = total(noAgency);
  const agencyValues = new Set(rows.map((r) => tagValue(r, agencyKey)).filter(Boolean)).size;

  // Cost for each value of the selected tag key, and "No tag" last.
  const byTag = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of rows) {
      const v = tagValue(r, key) ?? "";
      m.set(v, (m.get(v) ?? 0) + r.cost);
    }
    const list = [...m.entries()].filter(([v]) => v).sort((a, b) => b[1] - a[1]);
    if (m.get("")) list.push(["", m.get("") as number]);
    return list;
  }, [rows, key]);
  const maxBar = Math.max(1, ...byTag.map(([, v]) => v));

  const byProduct = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of rows) m.set(r.product, (m.get(r.product) ?? 0) + r.cost);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [rows]);

  // Items with no value for the selected key, one line for each item.
  const items = useMemo(() => {
    const m = new Map<string, { kind: string; item: string; owner: string | null; cost: number }>();
    for (const r of untagged(cost, month, key)) {
      const id = `${r.kind}|${r.item ?? ""}|${r.owner ?? ""}`;
      const found = m.get(id) ?? { kind: r.kind, item: r.item ?? "Not known", owner: r.owner, cost: 0 };
      found.cost += r.cost;
      m.set(id, found);
    }
    return [...m.values()].filter((x) => x.cost >= 0.5).sort((a, b) => b.cost - a.cost);
  }, [cost, month, key]);
  const itemsSum = items.reduce((a, x) => a + x.cost, 0);
  const covered = sum > 0 ? Math.round(((sum - noAgencySum) * 100) / sum) : null;

  return (
    <div className="flex flex-col gap-3.5 2xl:min-h-0 2xl:flex-1">
      <div className="flex flex-none flex-wrap items-center gap-2 text-[13px] text-muted">
        <span className="mr-1">Month</span>
        {cost.months.map((m) => (
          <Pill key={m} on={m === month} onClick={() => setMonth(m)}>
            {monthLabel(m)}
          </Pill>
        ))}
        <span className="ml-3">
          Tag key for agencies: <b className="text-ink">{agencyKey}</b> (from the deploy settings)
        </span>
      </div>

      <div className="grid flex-none grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Tile title={monthLabel(month)} value={money(sum, cur)} sub="This workspace, list price" />
        <Tile title={monthLabel(other)} value={money(otherSum, cur)} sub="Full month" />
        <Tile title={`With ${agencyKey} tag`} value={covered === null ? "None" : `${covered}%`} sub={`${money(sum - noAgencySum, cur)} of ${money(sum, cur)}`} color="#0B5A45" />
        <Tile
          title={`No ${agencyKey} tag`}
          value={money(noAgencySum, cur)}
          sub={key === agencyKey ? `${plural(items.length, "item")} to tag` : "Cost to tag"}
          color={noAgencySum > 0 ? "#7A5000" : "#0B5A45"}
        />
        <Tile title={`Values of ${agencyKey}`} value={agencyValues} sub="Tag values in the month" />
        <Tile title="Top product" value={byProduct[0] ? productName(byProduct[0][0]) : "None"} sub={byProduct[0] ? money(byProduct[0][1], cur) : ""} />
      </div>

      <div className="grid h-[440px] grid-cols-1 gap-3.5 lg:grid-cols-[1fr_1.15fr] 2xl:h-auto 2xl:min-h-[280px] 2xl:flex-1">
        <Box>
          <BoxHead title={`Cost by ${key}`} right={<span className="text-xs font-normal text-muted">{monthLabel(month)}</span>} />
          <div className="flex flex-none flex-wrap gap-1.5 px-3 pt-2.5">
            {cost.tag_keys.map((k) => (
              <Pill key={k} on={k === key} onClick={() => setKey(k)}>
                {k}
              </Pill>
            ))}
          </div>
          <Scroll className="px-3 py-2.5">
            {byTag.length === 0 ? (
              <Empty>No cost in this month.</Empty>
            ) : (
              <div className="flex flex-col gap-3">
                {byTag.map(([v, c]) => (
                  <div key={v || "_none"} className="grid grid-cols-[130px_1fr_80px] items-center gap-3 text-[13px]">
                    <span className="truncate" title={v || "No tag"} style={v ? undefined : { color: "#7A5000", fontWeight: 600 }}>
                      {v || "No tag"}
                    </span>
                    <span className="h-[16px] rounded" style={{ width: `${Math.max(2, (c * 100) / maxBar)}%`, background: v ? BAR : NO_TAG }} />
                    <b className="text-right tabular-nums" style={v ? undefined : { color: "#7A5000" }}>
                      {money(c, cur)}
                    </b>
                  </div>
                ))}
              </div>
            )}
          </Scroll>
          <div className="flex-none border-t border-line px-3 py-2.5 text-xs text-muted">
            <b className="text-ink">By product:</b> {byProduct.map(([p, c]) => `${productName(p)} ${money(c, cur)}`).join(", ") || "None"}.
          </div>
        </Box>

        <Box>
          <BoxHead
            title={`Cost with no ${key} tag`}
            right={
              <span className="text-xs font-normal text-muted">
                {plural(items.length, "item")}, {money(itemsSum, cur)}
              </span>
            }
          />
          <Scroll>
            {items.length === 0 ? (
              <Empty>All cost in this month has the tag {key}.</Empty>
            ) : (
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <Th>Item</Th>
                    <Th>Type</Th>
                    <Th>Owner</Th>
                    <Th className="text-right">Cost</Th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((x) => (
                    <tr key={`${x.kind}|${x.item}|${x.owner}`}>
                      <Td className="[overflow-wrap:anywhere]">{x.item}</Td>
                      <Td className="whitespace-nowrap">{x.kind}</Td>
                      <Td className="[overflow-wrap:anywhere]">{x.owner ?? <span className="text-muted">Not known</span>}</Td>
                      <Td className="text-right font-semibold tabular-nums">{money(x.cost, cur)}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Scroll>
          <div className="flex-none border-t border-line px-3 py-2.5 text-xs">
            <b>Fix:</b> add the tag {key} to the item, or to its serverless usage policy. New usage then has the tag.
          </div>
        </Box>
      </div>

      <div className="flex-none text-xs text-muted">
        Read as you from system.billing.usage and system.billing.list_prices, for this workspace only. List price: your discounts are not in these numbers.
      </div>
    </div>
  );
}
