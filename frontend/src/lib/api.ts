// Typed calls to the Bricksight back end. Unity Catalog reads on select are spec API-05 to API-07.

import type { AlertRecipients, Health, RefreshStatus, SectionEnvelope, SectionName, SendAlertResult, UcAssetDetail, UcCatalogAssets, UcVersion } from "./types";

/** Plain text for a failed call with no reason from the back end. */
function statusText(status: number): string {
  if (status === 401 || status === 403) return "Your sign-in to the app is not valid. Open the app again";
  if (status === 404) return "Bricksight did not find this item";
  if (status === 422) return "Bricksight did not accept the request";
  if (status === 502 || status === 503 || status === 504) return "The Bricksight server is starting or does not answer. Try again in a minute";
  return `The Bricksight server had a problem (${status}). Try again. If this stays, look at the logs of the app`;
}

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, { headers: { Accept: "application/json" }, ...init });
  } catch {
    throw new Error("Bricksight cannot reach its server. Check the network, then reload the page");
  }
  if (!res.ok) {
    let detail: unknown = "";
    try {
      detail = ((await res.json()) as { detail?: unknown }).detail;
    } catch {
      // No JSON body, for example a page from a proxy.
    }
    // FastAPI gives a list for a request it did not accept. Show only a plain text reason.
    throw new Error(typeof detail === "string" && detail ? detail : statusText(res.status));
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => getJson<Health>("/api/health"),
  // With a section: refresh only that section.
  startRefresh: (force: boolean, section?: SectionName) =>
    getJson<RefreshStatus>(`/api/refresh?force=${force}${section ? `&section=${section}` : ""}`, { method: "POST" }),
  refreshStatus: (id: string) => getJson<RefreshStatus>(`/api/refresh/${id}`),
  section: <T>(name: SectionName) => getJson<SectionEnvelope<T>>(`/api/data/${name}`),
  // Unity Catalog reads on select.
  ucCatalog: (name: string) => getJson<UcCatalogAssets>(`/api/uc/catalog/${encodeURIComponent(name)}`),
  ucAsset: (kind: string, name: string) =>
    getJson<UcAssetDetail>(`/api/uc/asset?kind=${encodeURIComponent(kind)}&name=${encodeURIComponent(name)}`),
  ucVersions: (names: string[]) =>
    getJson<{ versions: Record<string, UcVersion[]>; notes: Record<string, string> }>(
      `/api/uc/versions?names=${encodeURIComponent(names.join(","))}`,
    ),
  // Send alert: Bricksight makes a Databricks SQL alert as the user.
  alertRecipients: () => getJson<AlertRecipients>("/api/alerts/recipients"),
  sendAlert: (body: { check?: string; rule?: string; mode: "once" | "watch"; value: string; result: string | null; users: string[]; destinations: string[] }) =>
    getJson<SendAlertResult>("/api/alerts/send", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(body) }),
};
