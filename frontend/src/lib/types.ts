// Shapes of the back end responses (spec section 7).

export type SectionName = "me" | "identity" | "compute" | "jobs" | "secrets" | "ai" | "settings" | "uc" | "zerotrust" | "cost";

export interface Health {
  status: string;
  version: string;
  sdk_version: string;
  mock: boolean;
  brand_label: string;
  workspace_name: string | null;
  cache_seconds: number;
  display_time_zone: string;
  workspace_links: { name: string; url: string }[];
  // Workspace ID to name, for the Unity Catalog bindings.
  workspace_names: Record<string, string>;
  // Workspace URL, for links to Catalog Explorer. Empty in mock mode.
  workspace_url: string;
  sections: SectionName[];
}

export interface SectionProgress {
  name: SectionName;
  label: string;
  state: "waiting" | "reading" | "done" | "failed";
  calls: number;
  seconds: number | null;
  reason: string | null;
}

export interface RefreshStatus {
  refresh_id: string;
  state: "running" | "done";
  from_cache: boolean;
  percent: number;
  calls_done: number;
  calls_planned: number;
  started_at: number;
  finished_at: number | null;
  sections: SectionProgress[];
}

export interface SectionEnvelope<T> {
  section: SectionName;
  available: boolean;
  reason: string | null;
  read_at: number | null;
  data: T | null;
}

export interface MeData {
  user_name: string;
  display_name: string;
  first_name: string;
  groups: string[];
  entitlements: string[];
  roles: { workspace_admin: boolean; metastore_admin: boolean | null; can_create_catalogs: boolean | null };
  // null: not known (the app did not get the user token).
  catalogs_owned: number | null;
  tokens: { comment: string | null; expiry_time: number | null }[];
  notes: string[];
}

export interface Principal {
  principal: string;
  type: "user" | "group" | "service_principal";
  level: string;
  inherited?: boolean;
}

export interface SpSecret {
  id: string;
  create_time: number | null;
  expire_time: number | null;
  status?: string | null;
}

export interface ServicePrincipalRow {
  id: string;
  application_id: string;
  display_name: string;
  active: boolean;
  groups: string[];
  entitlements: string[];
  secrets: SpSecret[];
  // A missing value means available (sample data).
  secrets_available?: boolean;
  secrets_reason?: string | null;
}

export interface GroupRow {
  id: string;
  display_name: string;
  members: { type: string; name: string }[];
  entitlements: string[];
}

export interface UserRow {
  id: string;
  user_name: string;
  display_name: string;
  active: boolean;
  groups: string[];
  entitlements: string[];
}

export interface IdentityData {
  service_principals: ServicePrincipalRow[];
  groups: GroupRow[];
  users: UserRow[];
  // Groups that Databricks made (not shown).
  hidden_system_groups?: number;
}

export interface ClusterRow {
  cluster_id: string;
  cluster_name: string;
  state: string;
  cluster_source?: string | null;
  data_security_mode: string | null;
  single_user_name?: string | null;
  spark_version?: string | null;
  docker_image?: string | null;
  creator?: string | null;
  autotermination_minutes: number | null;
  policy_name?: string | null;
  permissions?: Principal[];
}

export interface WarehouseRow {
  id: string;
  name: string;
  state: string;
  warehouse_type?: string | null;
  serverless?: boolean;
  cluster_size?: string | null;
  min_num_clusters?: number | null;
  max_num_clusters?: number | null;
  auto_stop_mins?: number | null;
  creator?: string | null;
  permissions?: Principal[];
}

export interface ServerlessObject {
  key: string;
  name: string;
  id: string;
  used_for: string;
  permissions: Principal[];
  reason?: string | null;
}

export interface ComputeData {
  runtimes: Record<string, string>;
  clusters: ClusterRow[];
  warehouses: WarehouseRow[];
  serverless: { configured: boolean; objects: ServerlessObject[] };
}

export interface JobRow {
  job_id: number;
  name: string;
  // User name, or the application ID of a service principal.
  run_as: string;
  run_as_type: "user" | "service_principal";
  // Quartz cron text with the time zone, "Trigger", "Continuous", or null (manual).
  schedule: string | null;
  paused?: boolean;
  creator?: string | null;
  // IDs of all-purpose clusters that the job tasks use (task existing_cluster_id).
  all_purpose_clusters: string[];
  // Serverless usage policy ID. Names come from the account API, so the app has the ID only.
  usage_policy_id?: string | null;
}

export interface RunRow {
  job_id: number;
  run_id: number;
  job_name: string;
  start_time: number;
  result: string | null;
  message: string;
}

export interface PipelineRow {
  pipeline_id: string;
  name: string;
  state?: string | null;
  health: string | null;
  continuous?: boolean | null;
  run_as?: string | null;
  last_update_state?: string | null;
  last_update_time?: number | null;
  usage_policy_id?: string | null;
}

export interface JobsData {
  jobs: JobRow[];
  runs: RunRow[];
  pipelines: PipelineRow[];
}

export interface ScopeRow {
  name: string;
  backend: string;
  // null: the key list could not be read (see reason).
  keys: number | null;
  acl: { principal: string; permission: string }[];
  reason?: string | null;
}

export interface TokenRow {
  token_id: string;
  owner: string;
  comment: string | null;
  creation_time: number;
  expiry_time: number | null;
  last_used_day: number | null;
}

export interface SecretsData {
  // Parts of the section. A missing value means available (sample data).
  scopes_available?: boolean;
  scopes_reason?: string | null;
  tokens_available?: boolean;
  tokens_reason?: string | null;
  scopes: ScopeRow[];
  tokens: TokenRow[];
}

export interface SettingItem {
  area: string;
  key?: string;
  label: string;
  value: string;
  // good, warn, neutral, or na (not available).
  level: string;
  meaning?: string;
}

export interface SettingsData {
  metastore: { name: string; region: string; cloud: string; privilege_model_version?: string | null; default_catalog?: string | null } | null;
  max_token_lifetime_days?: number | null;
  items: SettingItem[];
  flags: {
    restrict_workspace_admins: boolean | null;
    disable_legacy_dbfs: boolean | null;
    disable_legacy_access: boolean | null;
    ip_access_lists_enabled: boolean | null;
  };
  git_allowed_urls?: string[];
  ip_access_lists?: { name: string; type: string; addresses: number; enabled: boolean }[];
  global_init_scripts?: { name: string; enabled: boolean; created_by: string | null }[];
  // Why a read was not available, by read name.
  notes?: Record<string, string>;
}

export interface SectionData {
  me?: MeData;
  identity?: IdentityData;
  compute?: ComputeData;
  jobs?: JobsData;
  secrets?: SecretsData;
  settings?: SettingsData;
  uc?: UcData;
  ai?: AiData;
  zerotrust?: ZeroTrustData;
  cost?: CostData;
}

// Zero Trust. Read as the logged-in user from system.access.audit. Times are epoch milliseconds.
export interface ZeroTrustRule {
  id: string;
  name: string;
  level: "high" | "medium" | "low";
  audience: string;
  what: string;
  fix: string;
}

export interface ZeroTrustEvent {
  rule: string;
  event_time: number | null;
  user: string | null;
  ip: string | null;
  action: string | null;
  detail: string | null;
}

export interface ZeroTrustAlert {
  rule: string;
  name: string;
  state: string | null;
  paused: boolean;
  schedule: string | null;
  run_as: string | null;
  owner: string | null;
  sends_to: string[];
}

export interface ZeroTrustData {
  workspace_id: string;
  rules: ZeroTrustRule[];
  // Events of the last 30 days, at most 200 for each rule.
  events: ZeroTrustEvent[];
  // Users with a successful login in the last 90 days. null: not read.
  logins: { user: string; last_login_time: number | null }[] | null;
  // SQL alerts whose name starts with a rule ID. null: not read.
  alerts: ZeroTrustAlert[] | null;
  notes: Record<string, string>;
}

// Cost. Read as the logged-in user from system.billing. List price, no discounts.
export interface CostRow {
  month: string;
  product: string;
  tags: Record<string, string | null>;
  kind: string;
  item: string | null;
  owner: string | null;
  cost: number;
}

export interface CostData {
  workspace_id: string;
  tag_keys: string[];
  // This month first, then last month (yyyy-MM).
  months: string[];
  currency: string;
  rows: CostRow[];
  notes: Record<string, string>;
}

// AI and apps. Read as the app service principal. Times are epoch milliseconds.
// A list is null when its read failed; notes give the reason.
export type EndpointKind = "external" | "custom" | "foundation" | "agent";

export interface AiEndpoint {
  name: string;
  id: string;
  kind: EndpointKind;
  provider: string | null;
  serves: string | null;
  task: string | null;
  ready: string | null;
  update: string | null;
  // Where an external model keeps its key. The key itself is never read.
  key: "secret" | "plain" | null;
  gateway: { usage: boolean; inference: boolean; guardrails: boolean; rate_limits: number };
  creator: string | null;
  created_time: number | null;
  permissions: Principal[] | null;
}

export interface AiApp {
  name: string;
  app_state: string | null;
  compute_state: string | null;
  size: string | null;
  creator: string | null;
  service_principal: string | null;
  user_scopes: string[];
  resources: { kind: string; name: string; target: string | null; permission: string | null }[];
  created_time: number | null;
  updated_time: number | null;
  updater: string | null;
  permissions: Principal[] | null;
}

export interface AiData {
  endpoints: AiEndpoint[] | null;
  apps: AiApp[] | null;
  genie: { id: string; title: string; warehouse_id: string | null; updated_time: number | null }[] | null;
  vector: {
    endpoints: { name: string; type: string | null; state: string | null; indexes: number | null; creator: string | null; created_time: number | null }[] | null;
    indexes: { name: string; endpoint: string; type: string | null; primary_key: string | null; creator: string | null }[] | null;
    indexes_as?: "user" | "app";
  };
  agents: {
    knowledge: { name: string; state: string | null; endpoint: string | null; creator: string | null; created_time: number | null }[] | null;
    supervisors: { name: string; endpoint: string | null; creator: string | null; created_time: number | null }[] | null;
  };
  lakebase: {
    instances: { name: string; state: string | null; capacity: string | null; stopped: boolean; pg_version: string | null; creator: string | null; created_time: number | null }[] | null;
    projects: { name: string; id: string; pg_version: number | string | null; owner: string | null; last_active_time: number | null; created_time: number | null }[] | null;
  };
  notes: Record<string, string>;
}

export type SectionErrors = Partial<Record<SectionName, string>>;

// Unity Catalog. Read as the logged-in user. Times are epoch milliseconds.

export interface UcGrant {
  principal: string;
  privileges: string[];
}

export interface UcCatalog {
  name: string;
  type: string;
  owner: string | null;
  isolation: "OPEN" | "ISOLATED" | string;
  browse_only: boolean;
  comment: string | null;
  storage_root: string | null;
  created_by: string | null;
  created_time: number | null;
  // Number of schemas, without information_schema. null: the read failed (see notes.schemas).
  schemas: number | null;
  // null: open catalog, or the read failed (see notes.bindings).
  bindings: { workspace_id: number; mode: "rw" | "ro" }[] | null;
  // null: the read failed (see notes.grants).
  grants: UcGrant[] | null;
}

interface UcNamed {
  full_name: string;
  catalog: string;
  schema: string;
  name: string;
  owner: string | null;
  comment: string | null;
  created_by: string | null;
  created_time: number | null;
  updated_time: number | null;
}

export interface UcModel extends UcNamed {
  aliases: { alias: string; version: number }[];
}

export interface UcSecret extends UcNamed {
  expire_time: number | null;
}

export interface UcRateLimit {
  key: string | null;
  period: string | null;
  requests: number | null;
  tokens: number | null;
  principal: string | null;
}

export interface UcProvider extends UcNamed {
  provider: string | null;
  base_url: string | null;
  key_kind: "secret" | "credential" | "inline" | "none";
  key_ref: string | null;
  allow_all_targets: boolean;
  targets: string[];
  forward_headers: boolean;
}

export interface UcModelService extends UcNamed {
  destinations: { name: string; type: string | null; traffic: number | null }[];
  fallback: string[];
  rate_limits: UcRateLimit[];
  inference_table: string | null;
  api_types: string[];
}

export interface UcMcp extends UcNamed {
  connection: string | null;
  tools: string[];
  rate_limits: UcRateLimit[];
}

export interface UcMetastore {
  // With the SQL reads some fields are null: the information_schema views do not have them.
  external_locations: { name: string; url: string | null; credential: string | null; isolation: string | null; read_only: boolean; owner: string | null }[] | null;
  storage_credentials: { name: string; identity: string | null; isolation: string | null; read_only: boolean | null; owner: string | null }[] | null;
  service_credentials: { name: string; identity: string | null; isolation: string | null; owner: string | null }[] | null;
  connections: { name: string; type: string | null; url: string | null; owner: string | null }[] | null;
  shares: { name: string; objects: number | null; owner: string | null }[] | null;
  recipients: { name: string; type: string | null; ip_access_list: boolean | null; owner: string | null }[] | null;
}

export interface UcData {
  read_as: string | null;
  workspace_id: number | null;
  catalogs: UcCatalog[];
  models: UcModel[] | null;
  secrets: UcSecret[] | null;
  gateway: { providers: UcProvider[] | null; models: UcModelService[] | null; mcp: UcMcp[] | null };
  metastore: UcMetastore;
  // true: the app reads part of the data with SQL on a warehouse.
  sql?: boolean;
  notes: Record<string, string>;
}

// Unity Catalog reads on select.
export type UcAssetKind = "table" | "view" | "volume" | "function" | "model" | "secret" | "service";

export interface UcAsset {
  schema: string;
  name: string;
  kind: UcAssetKind;
  sub: string;
}

export interface UcCatalogAssets {
  catalog: string;
  schemas: { name: string; owner: string | null; comment: string | null }[];
  assets: UcAsset[];
  notes: Record<string, string>;
}

export interface UcAssetDetail {
  kind: string;
  sub: string;
  full_name: string;
  owner: string | null;
  comment: string | null;
  created_by: string | null;
  created_time: number | null;
  updated_time: number | null;
  // Table and view
  format?: string | null;
  columns?: number;
  masked_columns?: number;
  row_filter?: string | null;
  pipeline_id?: string | null;
  storage?: string | null;
  // Function
  parameters?: { name: string; type: string }[];
  returns?: string | null;
  deterministic?: boolean | null;
  security?: string | null;
  data_access?: string | null;
}

export interface UcVersion {
  version: number;
  status: string | null;
  created_by: string | null;
  created_time: number | null;
  run_id: string | null;
  comment: string | null;
}

// Send alert. Recipients are only active users and notification destinations of this workspace.
export interface AlertRecipients {
  users: string[];
  destinations: { id: string; name: string; type: string }[];
  notes: Record<string, string>;
}

export interface AlertTarget {
  // A security check (SC-01 to SC-25) or a Zero Trust rule (ZT01 to ZT08).
  check?: string;
  rule?: string;
  label: string;
  value: string;
  result: "fail" | "review" | "pass" | "na" | null;
  // The Zero Trust rule that can keep watching, if any.
  watch: string | null;
  fix?: string;
}

export interface SendAlertResult {
  id: string;
  name: string;
  mode: "once" | "watch";
  sample: boolean;
}
