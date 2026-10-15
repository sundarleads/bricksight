// Typed calls to the Bricksight back end. Unity Catalog reads on select are spec API-05 to API-07.

import type { Health, RefreshStatus, SectionEnvelope, SectionName, UcAssetDetail, UcCatalogAssets, UcVersion } from "./types";

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { headers: { Accept: "application/json" }, ...init });
  if (!res.ok) {
    let detail = "";
    try {
      detail = ((await res.json()) as { detail?: string }).detail ?? "";
    } catch {
      // No JSON body.
    }
    throw new Error(detail || `${res.status} ${res.statusText}`);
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
};
