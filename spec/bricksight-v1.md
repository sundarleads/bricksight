# Bricksight spec: Workspace Admin Kit

Version 1.2.0. Writing standard: ASD-STE100, British spelling.
This file is the single source of truth for the design.

## 1. Purpose

Bricksight is a read-only Databricks App for workspace admins.
The admin opens one web page and sees the state of one workspace:

- who has access (Identity),
- what compute exists and who can use it (Compute),
- what runs and what fails (Jobs),
- secrets and tokens (Secrets),
- serving endpoints, apps, Genie, AI Search, agents and Lakebase (AI & apps),
- workspace settings (Settings),
- Unity Catalog, as the logged-in user sees it (Unity Catalog),
- risky events from the audit log (Zero Trust),
- the cost of the workspace by tag, and the cost with no tag (Cost).

The page shows what needs attention first. The app changes nothing in the workspace, with one exception: "Send alert" makes a Databricks SQL alert when the admin clicks it (8.17).

## 2. Users

| User | Need |
|---|---|
| Workspace admin of a new agency | See the state of the workspace on day one, on one page |
| Platform team | Find risks: expiring secrets, unused tokens, jobs that run as a person, open access |

Only members of the `admins` group can open the app.

## 3. Scope

In scope:
- Header, Welcome row, Me panel, Data status card.
- Needs attention: 4 tiles, 3 with sliders.
- Security checks: 25 checks.
- Tabs: Identity, Compute, Jobs, Secrets, AI & apps, Settings, Unity Catalog, Zero Trust, Cost.
- Zero Trust alert files: one SQL file for each alert rule.
- Send alert: a bell button on each check and on each Zero Trust rule. Bricksight makes a Databricks SQL alert, and Databricks sends the email.
- Layout for desktop, tablet and phone.
- Sample data mode with synthetic "Agency A" data.

Not in scope:
- Actions (create folders, catalogs, groups or grants).
- One view of many workspaces. The Workspace menu opens the Bricksight app of another workspace.
- Service principal last activity.
- Email that Bricksight sends itself. Databricks sends the alert emails.
- Recipients from outside the workspace.
- A copy of the Account Console usage dashboard. The Cost tab shows this workspace only.
- Account admin role (account level).

## 4. Rules

| ID | Rule |
|---|---|
| R1 | Use the Databricks SDK for Python for all reads. Do not call REST URLs directly. |
| R2 | Read only, except "Send alert" (8.17): one create call for a SQL alert, as the user, after the user clicks. No other create, update or delete call. SQL is SELECT only, with statement parameters. |
| R3 | Never read, return, log or show a token, secret value, secret hash, password, API key, prompt or answer. |
| R4 | Use synthetic data only in sample data, docs, screenshots and videos ("Agency A", `agency-a.example`). |
| R5 | Do not type a value that can change in the code. Example: runtime labels come from the workspace. |
| R6 | Do not put a company name in code, package or resource names. The brand text is one setting (`BRAND_LABEL`). |
| R7 | If one read fails, only that part shows "Not available" or is not shown. The rest of the page works. |
| R8 | All docs use ASD-STE100 and British spelling. |
| R9 | No middle dot, em dash, en dash, ellipsis character, double hyphen as punctuation, or text symbols as icons, in the page or the docs. Use SVG icons. |

## 5. Architecture

| Item | Choice |
|---|---|
| Back end | Python 3.11, FastAPI, uvicorn, `databricks-sdk==0.152.0`. Exact versions in `requirements-app.lock`. The packages are in `app/vendor`; Databricks installs nothing |
| Front end | React and TypeScript (Vite), Tailwind CSS, Recharts. The build goes to `app/static/` |
| Deploy | One Databricks Asset Bundle (`databricks.yml`). Target `prod` (default): app `bricksight`, folder `/Workspace/Admins/bricksight/prod`. Target `dev`: a test copy, app `bricksight-<user name>`. Target `demo`: sample data, app `bricksight-demo` |
| Access | The bundle gives `admins` CAN MANAGE on the app and the deploy folder. No other user or group gets access |
| Logged-in admin | Header `X-Forwarded-Email`. The user token is in `X-Forwarded-Access-Token`. The app never returns or logs it |
| Cache | 60 seconds. "Refresh now" skips the cache |
| Browser work | Sliders, filters, search and selection use the loaded data. They make no API call |
| Security headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Cache-Control: no-store` on `/api/*`. No OpenAPI page |

### 5.1 Who the app reads as

| Data | Reads as | Why |
|---|---|---|
| Identity, Compute, Jobs, Secrets, Settings, AI & apps | The app service principal (member of `admins`) | These are workspace objects. Admin reads such as all tokens need admin rights |
| Me (catalog items), Unity Catalog, AI Search indexes | The logged-in user (on-behalf-of-user token) | Unity Catalog answers each call for the caller only. Each admin sees only what they can access |
| Zero Trust events, Cost | The logged-in user, on the SQL warehouse | System tables need grants. Each admin sees only what the grants allow |
| Zero Trust alert list, workspace ID | The app service principal | The alert list and the workspace ID are workspace objects |

User scopes in `databricks.yml`: `catalog.catalogs`, `catalog.schemas`, `catalog.tables`, `catalog.connections`, `ai-gateway`, `sql`, `vector-search`.
A change to this list makes each user give consent again.

### 5.2 Limits of app scopes

Databricks Apps cannot ask for the API scopes `unity-catalog` and `sharing`.
So the app cannot use the API, as the user, to read some objects. These are grants, workspace bindings, models, UC secrets, volumes and functions. They also include AI Gateway services, external locations, credentials, shares and recipients.

The app does not read these objects as the service principal. If it did, every app user would see what the service principal sees. Instead:
- With `UC_SQL_WAREHOUSE_ID` set, the app reads grants, volumes, functions, external locations, credentials, shares and recipients from `system.information_schema`, as the user, on that SQL warehouse.
- Workspace bindings, models, UC secrets and AI Gateway services are not shown in the app. One grey line names them and links to Catalog Explorer.

### 5.3 System tables (Zero Trust and Cost)

The Zero Trust and Cost tabs read system tables as the user, on the SQL warehouse in `UC_SQL_WAREHOUSE_ID`. The app uses no other warehouse.

| Tab | Tables | Grants that a metastore admin gives (to the user or an account group) |
|---|---|---|
| Zero Trust | `system.access.audit` | USE CATALOG on `system`, USE SCHEMA and SELECT on `system.access` |
| Cost | `system.billing.usage`, `system.billing.list_prices` | USE CATALOG on `system`, USE SCHEMA and SELECT on `system.billing` |

Rules:
- Each query filters to this workspace (`workspace_id`). The workspace ID is a statement parameter.
- `system.billing.usage` is global and `system.access.audit` is regional. A grant on the schema also gives the rows of other workspaces. The metastore admin decides this.
- Without the grant, the tab shows one grey line that names the grant to ask for.
- `scripts/system-tables-access-check.sql` shows which tables the user can read.

### 5.4 Cost tracking

| Cost | How to find it |
|---|---|
| App compute | The serverless usage policy in `usage_policy_id` puts the tag `app = bricksight` on the app usage in `system.billing.usage` (`custom_tags`) |
| SQL reads | Each statement has the query tags `app = bricksight` and `section` (`unity_catalog`, `zero_trust` or `cost`) in `system.query.history` (`query_tags`) |
| API calls | Every SDK client has the product name `bricksight` in the user agent (`system.access.audit`) |

## 6. Configuration

The bundle sets these environment variables. The deploy script asks for the workspace values and keeps them in `.databricks/bundle/<target>/variable-overrides.json` (Git ignores it).
An app variable must not be empty, so a value that is not set is the word `none`.

| Variable | Default | Use |
|---|---|---|
| `USE_MOCK_DATA` | `false` | `true`: show the synthetic Agency A data and the "Sample data" badge |
| `CACHE_SECONDS` | `60` | Reuse window for a read. Nothing runs on a timer |
| `BRAND_LABEL` | `Accelerator for Databricks` | Text under the product name |
| `SERVERLESS_INTERACTIVE_ID` | `none` | ID of "Default interactive compute" |
| `SERVERLESS_AUTOMATED_ID` | `none` | ID of "Default automated compute" |
| `DISPLAY_TIME_ZONE` | `UTC` | IANA time zone for the page. A wrong value falls back to UTC |
| `WORKSPACE_LABEL` | `none` | Workspace name on the page, from `config/workspaces.yml`. `none`: the first part of the URL |
| `WORKSPACE_LINKS` | `[]` | Other workspaces for the Workspace menu, as JSON. Only `https://` links are used |
| `WORKSPACE_NAMES` | `{}` | Workspace ID to name, as JSON, for the Unity Catalog bindings |
| `UC_SQL_WAREHOUSE_ID` | `none` | SQL warehouse for the reads as the user: Unity Catalog (5.2), Zero Trust and Cost (5.3). `none`: the app runs no SQL |
| `COST_TAG_KEYS` | `agency,project,cost_centre` | Tag keys for the Cost tab, at most 3. The first key is the agency key |
| `DATABRICKS_CONFIG_PROFILE` | none | Laptop only: the CLI profile |
| `DEV_USER_EMAIL` | empty | Laptop only: the user when there is no `X-Forwarded-Email` header |
| `MOCK_DELAY_SECONDS` | `0.6` | Sample data only: a short wait for each section, so the progress shows |

Bundle variable `usage_policy_id`: the serverless usage policy for the app compute (5.4).

The serverless compute IDs do not change. Find them in the workspace: Compute > Serverless > open the object > Copy compute ID.

## 7. Back end API

The page reads data in 10 sections: `me`, `identity`, `compute`, `jobs`, `secrets`, `ai`, `settings`, `uc`, `zerotrust`, `cost`.
The `me`, `uc`, `zerotrust` and `cost` sections are cached for each user. The other sections are cached for the workspace.

| ID | Route | Returns |
|---|---|---|
| API-01 | `GET /api/health` | Status, versions, sample or live, brand label, workspace name and links |
| API-02 | `POST /api/refresh?force=<true or false>[&section=<name>]` | Starts a read and returns `refresh_id`. With `force=false`, the app uses a cached read. With `section`, it reads that section only. If a read already runs, it returns that `refresh_id` |
| API-03 | `GET /api/refresh/{refresh_id}` | Progress: state, percent, calls, and for each section: state, calls, seconds, reason |
| API-04 | `GET /api/data/{section}` | The data of one section from the last read |
| API-05 | `GET /api/uc/catalog/{name}` | Schemas and assets of one catalog (names and types only) |
| API-06 | `GET /api/uc/asset?kind=<table, view, volume or function>&name=<full name>` | Detail of one asset. No column names, no function body, no view text, no data |
| API-07 | `GET /api/uc/versions?names=<full name>,...` | Versions of up to 25 models |
| API-08 | `GET /api/alerts/recipients` | Active users (from the last Identity read) and notification destinations of this workspace: ID, name and type, never the address |
| API-09 | `POST /api/alerts/send` | Makes one SQL alert as the user. Body: check or rule, mode (`once` or `watch`), result text, users, destination IDs |

Rules:
- The page calls API-02 on open (`force=false`) and on "Refresh now" (`force=true`).
- The page calls API-03 every 500 ms until the read is done. It calls API-04 for each section when that section is done.
- The percentage never goes down. The progress is kept in app memory (one uvicorn worker).
- API-05 to API-07 run as the user. No user token: 403. A failed SDK call: 502 with the reason from Databricks.

## 8. Page

### 8.1 Header (FR-01)

- Left: logo, "Bricksight Workspace Admin Kit", `BRAND_LABEL`, and the "Sample data" badge in sample data mode.
- Right: "Data read at HH:MM:SS <zone>", "Refresh now" (shows "Refreshing N%" during a read), the Workspace menu, the avatar.
- The header stays at the top on a tablet or a computer. On a phone it scrolls with the page.

### 8.2 Welcome row and Me panel (FR-02, FR-03)

- "Welcome, <first name>" and "Here is the state of <workspace> today."
- Role badges: Workspace admin, Can create catalogs, Metastore admin or Not metastore admin.
- Me: avatar, name, user name, My groups, Entitlements, Catalogs I own, My tokens (red when one expires in 30 days or less).

### 8.3 Needs attention (FR-05)

The browser makes these tiles from the Identity, Jobs and Secrets data.

| Tile | Slider | Default | Rule |
|---|---|---|---|
| Secrets and tokens expire within N days | 7 to 90 days | 30 | Service principal secrets and tokens that expire in the next N days |
| Job failures in the last N days | 1 to 30 days | 7 | Runs with result FAILED |
| Tokens not used for N days | 1 to 100 days | 90 | Tokens with a last used day older than N days, or never used |
| Jobs that run as a person | none | none | The run-as identity is a user, not a service principal |

### 8.4 Tabs (FR-06)

Order: Identity, Compute, Jobs, Secrets, AI & apps, Settings, a thin divider, Unity Catalog, Zero Trust, Cost.
The tabs after the divider read as the logged-in user on the SQL warehouse. Unity Catalog is at metastore level. Zero Trust and Cost show this workspace only.

### 8.5 List and detail pattern (FR-07)

Used by Identity, Compute, Jobs and Secrets.
1. Tiles at the top select the list. Tile 1 is selected first.
2. List on the left: search, "Select page", rows with a check box, pages (10, 20, 50, 100 or 200 rows).
3. Multi-select: up to 5 on Compute, 50 on the other tabs. At the limit a note shows.
4. Detail on the right: a Summary table (Compute: a Compare table), then more tables.
5. The page does not grow. Lists and tables scroll inside their boxes. At most two vertical scroll bars show.

### 8.6 Identity tab (FR-08)

- Tiles: Service principals, Groups, Users, Workspace admins.
- Summary: name, status, groups, entitlements. Service principals also show the application ID and the number of secrets.
- Service principal secrets: ID, created, expires. Never a secret value.
- "Access in this workspace": the browser makes it from the loaded data. The data is the cluster, warehouse and serverless permissions, the jobs that run as the principal, and the secret scope ACLs.
- Groups that Databricks made are not shown. A note gives their number.

### 8.7 Compute tab (FR-09)

- Tiles: Clusters, Running now, Docker images, SQL warehouses, Serverless access, Usage policies.
- Clusters by access mode (Dedicated, Standard, No isolation) and by runtime. A bar click filters the list.
- Compare rows: state, access mode, runtime, image, owner, auto-stop, policy. Then "Who can use it".
- Serverless access: who can use "Default interactive compute" and "Default automated compute".
- Usage policies: the policy IDs that jobs and pipelines use. Names need the account API, so the page shows IDs.

### 8.8 Jobs tab (FR-10)

- Tiles: Jobs, Failed, Run as a person, On all-purpose clusters, Pipelines.
- Summary: last result, runs as, schedule in plain words, owner, all-purpose clusters.
- Recent runs: completed runs of the last 30 days, up to 20 for each job.

### 8.9 Secrets tab (FR-11)

- Tiles: Secret scopes, Service principal secrets, Personal tokens, Tokens with no expiry.
- Tokens are grouped by user: count, not used, no expiry, expire in 30 days.
- Secret scopes: backend, number of keys, who can manage (amber when all users). Never a secret value.

### 8.10 AI & apps tab (FR-20)

View buttons on the first line select the view. A view whose data was not read is not shown.

| View | Shows |
|---|---|
| Serving endpoints | Grouped by type (agent, external, custom, foundation). Name, what it serves, state, AI Gateway. Detail: type, provider, where the API key is kept, task, AI Gateway settings, who can query. Below: endpoint types and AI Gateway coverage |
| Apps | Status, compute, size, creator, who can use. Detail: service principal, user scopes, resources |
| Genie | Title, SQL warehouse, last change. Not the space content |
| AI Search | Endpoints (type, state, index count). Select an endpoint to see its indexes, read as the user. If the user cannot see all indexes, a grey line gives the count |
| Agents | Knowledge assistants and supervisor agents: name, state, endpoint, creator. Not the instructions |
| Lakebase | Projects and database instances |

### 8.11 Settings tab (FR-12)

- Tiles: Metastore, Default catalog, IP access lists, Global init scripts, Max token lifetime, Privilege model.
- Groups: Security, Legacy, Data in and out, Git folders, Apps, Network. Each group shows "N to review".
- Table: setting, value, what it means. When an admin never changed a setting, the page shows the Databricks default with "(default)".
- A failed read shows "Not known". The tooltip gives the reason.

### 8.12 Unity Catalog tab (FR-19)

Read as the logged-in user. View buttons on the first line select the view. A view, sub-tab or list shows only when its data was read. One grey line at the bottom names the parts that are not shown.

| View | Shows |
|---|---|
| Catalogs | Catalog list with owner and binding state. Select a catalog: schemas and assets (tables, views, volumes, functions), grants, bindings. Select an asset: its detail |
| Workspace bindings | Catalogs against workspaces |
| Models | Models, aliases and versions |
| Secrets | UC secrets: owner, expiry, used by. Never the value |
| AI Gateway | Provider, model and MCP services. Never the key |
| Metastore objects | External locations, credentials, connections, shares, recipients. No tokens or links |
| Access map | Principals against catalogs, with the highest access in each cell |

Not shown: the system catalog, the workspace catalog that Databricks makes, `information_schema`, and the `default` schema with its assets.

### 8.13 Zero Trust tab (FR-21)

Read as the logged-in user from `system.access.audit`, for this workspace only. The app changes nothing.

- A time window slider: 1 to 30 days, default 7.
- Tiles: Failed logins, New IP addresses, Tokens created, Admin rights given, Grant changes, Result downloads.
- Rules box: rule, level, hits in the window, alert state, sends to. A click selects the rule.
- Events box: time, user, IP address, action and detail of the selected rule. Below: what the rule checks, the fix, and the alert.
- The alert state comes from the SQL alerts whose name starts with the rule ID. "Sends to" shows the alert subscriptions, or the default audience when there is no alert.

| Rule | Name | Level | Default audience | Events (audit `action_name`) |
|---|---|---|---|---|
| ZT01 | Failed logins | High | Security operations | Login actions with status 401 or 403 |
| ZT02 | Login from a new IP address | Medium | Security team | First browser login from an IP address in 90 days before |
| ZT03 | Personal token created | Medium | Platform team | `generateDbToken` |
| ZT04 | Admin rights given | High | Security team | `setAdmin`, or `addPrincipalToGroup` to `admins` |
| ZT05 | Grants changed on data | Medium | Data owners | `updatePermissions` (Unity Catalog) |
| ZT06 | Results downloaded | Low | Security team | `downloadPreviewResults`, `downloadLargeResults`, `downloadQueryResult` (not `arrows`) |
| ZT07 | Token used from a new IP address | High | Security operations | First token login from an IP address in 90 days before |
| ZT08 | IP access list changed | High | Security team | `createIpAccessList`, `updateIpAccessList`, `deleteIpAccessList` |
| ZT09 | Users with no login for 90 days | Medium | Platform team | Active users with no successful login in 90 days |

Login actions: `aadBrowserLogin`, `aadTokenLogin`, `certLogin`, `jwtLogin`, `login`, `oidcBrowserLogin`, `samlLogin`, `tokenLogin`. Events of `System-User` are not counted.

Alert files: `app/alerts/zero-trust/ZT01.sql` to `ZT08.sql`. Each file has a header (rule ID, name, what it checks, why, severity, fix) and counts the events of the last hour. ZT09 has no alert file, because it needs the user list of the app.

### 8.14 Cost tab (FR-22)

Read as the logged-in user from `system.billing.usage` and `system.billing.list_prices`, for this workspace only.

- Cost is usage times the list price that was valid at the end of the usage (`pricing.effective_list.default`). Discounts are not in the number.
- Month choice: this month and last month.
- Tiles: cost of the month, cost of the other month, share with the agency tag, cost with no agency tag, number of agency values, top product.
- Left box: cost by the value of the selected tag key (`COST_TAG_KEYS`), with "No tag" last. Below: cost by product.
- Right box: the items with no value for the selected key: item, type, owner, cost. The fix: tag the item or its serverless usage policy.

The Account Console usage dashboard shows account cost by tag for account admins. The Cost tab adds the cost and the tag coverage of this workspace for the workspace admin.

### 8.15 Data status card (FR-13)

- Left column, under Me. It fills the column to the bottom.
- One row for each section: state icon, calls, time, and a refresh button for that section.
- A progress bar during a read. A failed row shows "Not available". Its tooltip gives the reason.

### 8.16 Security checks (FR-14)

- Wide screen (1536 px and up): the right column, grouped by tab, in this order: Zero Trust, Cost, Identity, Compute, Jobs, Secrets, Settings, AI & apps. Inside each group the checks show by severity: needs action, to review, not available, pass. It ends on the same line as Data status. The counts are small chips on the title line. Each check is one line. The list scrolls with the mouse wheel. No scroll bar shows. A soft fade at the bottom shows that more checks are below.
- Smaller screen: one card below Needs attention, in two columns, by severity.
- A click on a check opens its tab. A Zero Trust check opens its rule. A check whose section was not read shows "Not available".
- The Zero Trust checks use a fixed window of 7 days.
- Each check has a bell button that opens "Send alert" (8.17).

| ID | Check | Result |
|---|---|---|
| SC-01 | Clusters with no isolation | Needs action when more than 0 |
| SC-02 | Serverless compute open to all users | Needs action when more than 0 |
| SC-03 | Secret scopes that all users can manage | Needs action when more than 0 |
| SC-04 | Tokens with no expiry | Needs action when more than 0 |
| SC-05 | Disabled users who still have tokens | Needs action when more than 0 |
| SC-06 | Restrict workspace admins | Needs action when Off |
| SC-07 | Clusters with no auto-stop | To review when more than 0 |
| SC-08 | Groups with no members | To review when more than 0 |
| SC-09 | Legacy DBFS and Hive access | Needs action when Enabled |
| SC-10 | IP access lists | To review when Off |
| SC-11 | Jobs that run on all-purpose clusters | Needs action when more than 0 |
| SC-12 | Jobs that run as a person | Needs action when more than 0 |
| SC-13 | Endpoints with no AI Gateway usage tracking | To review when more than 0 |
| SC-14 | Endpoints that all users can query | Needs action when more than 0 |
| SC-15 | External model keys in plain text | Needs action when more than 0 |
| SC-16 | Apps that all users can use | Needs action when more than 0 |
| SC-17 | Enabled global init scripts | To review when more than 0 |
| SC-18 | External models with no rate limit | To review when more than 0 |
| SC-19 | AI Search endpoints with no index | To review when more than 0 |
| SC-20 | Users with no login for 90 days (group Identity, opens rule ZT09) | To review when more than 0 |
| SC-21 | Failed logins in the last 7 days | Needs action when more than 0 |
| SC-22 | Admin rights given in the last 7 days | Needs action when more than 0 |
| SC-23 | Personal tokens created in the last 7 days | To review when more than 0 |
| SC-24 | Results downloaded in the last 7 days | To review when more than 0 |
| SC-25 | Cost this month with no agency tag | To review when more than 0 |

### 8.17 Send alert (FR-23)

A bell button on each security check, and "Set alert" on a Zero Trust rule with no alert, open the "Send alert" window.

1. The window shows the check, its result and its value.
2. Recipients: only active users of this workspace (from the last Identity read) and notification destinations of this workspace. The user cannot type an address. The back end checks each recipient again. At most 20.
3. How often:
   - Send once: the alert runs one time, about 2 minutes later (Quartz cron with the year, UTC). The query is the constant `SELECT 1 AS send`. The result and the fix are in the email text, not in the SQL.
   - Keep watching: only for the checks SC-21 to SC-24 and the rules ZT01 to ZT08. The query is the alert file of the rule, with the workspace ID. It runs every hour and triggers when `hits` is more than 0. Bricksight refuses a second alert for the same rule.
4. Bricksight makes the alert with `alerts_v2.create_alert`, as the logged-in user (scope `sql`). The user owns the alert, and the alert runs as the user, on the warehouse in `UC_SQL_WAREHOUSE_ID`.
5. The check text and the fix come from the back end list, not from the browser. The value text must match `[A-Za-z0-9 $.,%:+-]`, at most 40 characters.
6. In sample data mode, no alert is made.

### 8.18 Avatar panel, Workspace menu and time zone (FR-15 to FR-17)

- Avatar panel: name, groups, sample or live data, time zone choice, avatar style, app and SDK versions. Choices are saved in the browser only.
- A help line explains how to sign in again when the browser keeps an older sign-in.
- Workspace menu: this workspace first, then the links in `WORKSPACE_LINKS`.
- All times show the zone name. The default zone is `DISPLAY_TIME_ZONE`.

### 8.19 Small screens (FR-18)

- Below 1024 px: one column. Needs attention, Security checks and the tabs come first.
- The tab bar scrolls sideways. The page never scrolls sideways.

## 9. Reads

All reads use `databricks-sdk==0.152.0`. `w` is the app service principal. `u` is the logged-in user.

| Section | Calls |
|---|---|
| Me | `w.users.list`, `w.users.get`, `w.metastores.summary`, `w.grants.get_effective`, `w.token_management.list`, `u.catalogs.list` |
| Identity | `w.service_principals.list`, `w.service_principal_secrets_proxy.list` (for each SP), `w.groups.list`, `w.users.list` |
| Compute | `w.clusters.list`, `w.clusters.spark_versions`, `w.clusters.get_permissions`, `w.warehouses.list`, `w.warehouses.get_permissions`, `w.permissions.get("serverless-compute", <id>)` |
| Jobs | `w.jobs.list`, `w.jobs.get` (for each job), `w.jobs.list_runs`, `w.pipelines.list_pipelines`, `w.pipelines.get` |
| Secrets | `w.secrets.list_scopes`, `w.secrets.list_secrets` (keys only), `w.secrets.list_acls`, `w.token_management.list` |
| AI & apps | `w.serving_endpoints.list` and `get_permissions`, `w.apps.list`, `get` and `get_permissions`, `w.genie.list_spaces`, `w.vector_search_endpoints.list_endpoints`, `u.vector_search_indexes.list_indexes`, `w.knowledge_assistants.list_knowledge_assistants`, `w.supervisor_agents.list_supervisor_agents`, `w.database.list_database_instances`, `w.postgres.list_projects` |
| Settings | `w.settings.*` readers, `w.workspace_conf.get_status` (one key at a time), `w.metastores.summary`, `w.metastores.current`, `w.ip_access_lists.list`, `w.global_init_scripts.list` |
| Unity Catalog (API) | `u.catalogs.list`, `u.schemas.list`, `u.tables.list_summaries`, `u.tables.get`, `u.connections.list` |
| Unity Catalog (SQL) | `system.information_schema` views: `catalog_privileges`, `volumes`, `routines`, `parameters`, `external_locations`, `credentials`, `shares`, `recipients`. Never `routine_definition` or `recipient_tokens` |
| Zero Trust | SQL as `u`: `system.access.audit` (events of 30 days, at most 200 for each rule; logins of 90 days). SDK as `w`: `w.get_workspace_id`, `w.alerts_v2.list_alerts`, `w.notification_destinations.list` |
| Cost | SQL as `u`: `system.billing.usage` joined to `system.billing.list_prices`, this month and last month. SDK as `w`: `w.get_workspace_id` |

Data rules:

| ID | Rule |
|---|---|
| D1 | All-purpose clusters only: `cluster_source` is `UI` or `API`. |
| D2 | Access mode: Dedicated (`SINGLE_USER`, `DATA_SECURITY_MODE_DEDICATED`, `LEGACY_SINGLE_USER`), Standard (`USER_ISOLATION`, `DATA_SECURITY_MODE_STANDARD`), No isolation (`NONE`). |
| D3 | Runtime label: `spark_versions` maps the key to the name. |
| D4 | Run-as: `jobs.get(...).run_as_user_name`. A value equal to an SP application ID is a service principal. Any other value is a person. |
| D5 | Token "no expiry": `expiry_time` is empty, zero or negative. `last_used_day` can be empty: count it as not used. |
| D6 | Groups that Databricks made (name ends with "(created by Databricks)") are not shown. Role checks still use them. |
| D7 | Group `users` means all workspace users. |
| D8 | External model key: the app keeps only where the key is (`secret` or `plain`), never the key. |
| D9 | Error text on the page has no request ID and no client configuration. |

## 10. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | First page load in less than 10 seconds on a workspace with 500 users and 200 jobs. |
| NFR-02 | SDK reads run in parallel (thread pool). |
| NFR-03 | A slider, filter or selection change makes no API call. |
| NFR-04 | The page works at 390 px, 768 px, 1280 px and 1920 px wide, with no sideways scroll of the page. |
| NFR-05 | Fonts are in the build. The page makes no internet call. |
| NFR-06 | The deploy and the app need no internet. The Python packages are in `app/vendor` for Linux x86_64 and aarch64, Python 3.11. The app folder has no `requirements.txt`. The bundle uses the direct deployment engine. No file is larger than 10 MB. `scripts/check_offline.sh` proves the start with no network. |
| NFR-07 | When a tab cannot be read, it shows why, the access that it needs, and who can give it. No error box. A security check that was not read shows "Not available" with the reason, never "pass", and has no bell. |
| NFR-06 | Logs show no token, secret or secret hash. |
| NFR-07 | Code checks pass: ruff (with naming and security rules), bandit, pip-audit, ESLint, npm audit, unit tests. |
| NFR-08 | The system table SQL and the alert files run on local Spark tables with the documented columns (`tests/sql`). |

## 11. Acceptance tests

| ID | Test |
|---|---|
| AT-01 | The app opens in Databricks. `/api/health` returns `ok`. |
| AT-02 | A user who is not in `admins` cannot open the app. |
| AT-03 | Counts match the Databricks UI: users, groups, service principals, clusters, warehouses, jobs. |
| AT-04 | Dedicated + Standard + No isolation = Clusters total. |
| AT-05 | A read that is not allowed shows "Not available". The other sections work. |
| AT-06 | Sliders change counts with no new API call. |
| AT-07 | "Refresh now" reads again. The percentage never goes down. |
| AT-08 | No token, secret value, secret hash, password or API key in any response. |
| AT-09 | Sample data mode shows "Sample data" and only synthetic names. |
| AT-10 | Each security check gives the expected result on the sample data. A click opens the right tab. |
| AT-11 | Unity Catalog: the catalog count matches Catalog Explorer, without the system catalog. |
| AT-12 | AI Search: an endpoint shows the indexes that the user can see. |
| AT-13 | At 390 px and 768 px the page has no sideways scroll. |
| AT-14 | With the grants, the Zero Trust tab shows the events of this workspace. Without the grant, one grey line names the grant. |
| AT-15 | The Cost tab total for a month matches a query on `system.billing.usage` and `system.billing.list_prices` for this workspace. |
| AT-16 | A SQL alert made from an alert file shows its state in the Zero Trust rules box. |
| AT-17 | "Send alert" with "Send once" makes one alert. The recipients get one email in about 2 minutes. |
| AT-18 | "Send alert" refuses an address that is not an active user of the workspace. |

## 12. Known limits

1. Free Edition has no classic compute and fewer settings. Test the cluster parts in a full workspace.
2. The app service principal must be in `admins`. The security review of each client must accept this.
3. No documented call lists the serverless compute objects. Their IDs come from the deploy script.
4. The Zero Trust and Cost tabs need grants on system tables from a metastore admin. These grants also show the rows of other workspaces in the table.
5. Audit action names come from the Databricks audit log reference. Some request parameter names (for example the securable of a grant change) are not documented, so the detail can be empty.
6. Databricks Apps has no supported log-out. After a scope change, sign in again in a private window, or delete the site data of `databricksapps.com`.
