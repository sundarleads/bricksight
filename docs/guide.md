# Bricksight guide

Writing standard: ASD-STE100, British spelling. Set-up: [setup.md](setup.md). Full design: [spec/bricksight-v1.md](../spec/bricksight-v1.md).

## Purpose

Bricksight (Workspace Admin Kit) is a read-only Databricks App for workspace admins. The admin opens one web page and sees the state of one workspace:

- who has access (Identity),
- what compute exists and who can use it (Compute),
- what runs and what fails (Jobs),
- secrets and tokens (Secrets),
- serving endpoints, apps, Genie, AI Search, agents and Lakebase (AI & apps),
- workspace settings (Settings),
- Unity Catalog, as the logged-in user sees it (Unity Catalog),
- risky events from the audit log (Zero Trust),
- the cost of the workspace by tag, and the cost with no tag (Cost).

The page shows first what needs attention. The app changes nothing in the workspace, with one exception: "Send alert" makes a Databricks SQL alert when you click it.

## Who uses it

| User | Need |
|---|---|
| Workspace admin of a new agency | See the state of the workspace on day one, on one page |
| Platform team | Find risks: expiring secrets, unused tokens, jobs that run as a person, open access |

Only members of the `admins` group can open the app.

## How it works

1. The admin opens the app. The page asks the back end for a read.
2. The back end reads the workspace in 10 sections: `me`, `identity`, `compute`, `jobs`, `secrets`, `ai`, `settings`, `uc`, `zerotrust` and `cost`. The reads run in parallel.
3. The page shows the progress of each section. It shows the data of each section when that section is done.
4. The browser makes the Needs attention tiles and the 25 security checks from the loaded data.
5. Sliders, filters, search and selection use the loaded data. They make no API call.
6. The back end keeps each read for 60 seconds. "Refresh now" skips this cache.
7. If one read fails, only that part shows "Not available". The rest of the page works.

The app reads as two identities:

| Data | Reads as | Why |
|---|---|---|
| Identity, Compute, Jobs, Secrets, Settings, AI & apps | The app service principal (member of `admins`) | These are workspace objects. Admin reads, such as all tokens, need admin rights |
| Me (catalog items), Unity Catalog, AI Search indexes | The logged-in user (on-behalf-of-user token) | Unity Catalog answers each call for the caller only. Each admin sees only what they can access |
| Zero Trust, Cost | The logged-in user, on the SQL warehouse | System tables need grants. Each admin sees only what the grants allow |

## What it creates

| Object | Name |
|---|---|
| Databricks App | `bricksight` (target `prod`), `bricksight-<user name>` (target `dev`) or `bricksight-demo` (target `demo`) |
| Deploy folder | `/Workspace/Admins/bricksight/<target>` |
| Permission | `admins` gets CAN MANAGE on the app and the deploy folder |
| Group membership | The deploy script adds the app service principal to `admins` |

The app writes no table, job or file in the workspace. The only output is the page.

The page has these parts:
- Header, Welcome row, Me panel and Data status card.
- Needs attention: 4 tiles. 3 of them have a slider.
- Security checks: 25 checks, each with "Needs action" or "To review".
- Tabs: Identity, Compute, Jobs, Secrets, AI & apps, Settings, Unity Catalog, Zero Trust and Cost.
- Workspace menu: links to the Bricksight apps of other workspaces (optional).
- Sample data mode with synthetic "Agency A" data.

## Zero Trust and Cost

These two tabs read system tables as the logged-in user, on the SQL warehouse of Bricksight. They show this workspace only.

| Tab | What it shows | Tables | Grant to ask for |
|---|---|---|---|
| Zero Trust | 9 rules (ZT01 to ZT09): failed logins, logins and tokens from new IP addresses, tokens created, admin rights given, grant changes, result downloads, IP access list changes, users with no login for 90 days | `system.access.audit` | USE CATALOG on `system`, USE SCHEMA and SELECT on `system.access` |
| Cost | Cost by agency tag, share with the tag, items with no tag, cost by product | `system.billing.usage`, `system.billing.list_prices` | USE CATALOG on `system`, USE SCHEMA and SELECT on `system.billing` |

- A metastore admin gives the grants, best to an account group of the Bricksight admins.
- Without a grant, the tab shows one grey line that names the grant.
- Alerts: use the bell button ("Send alert"), or make one SQL alert for each rule from `app/alerts/zero-trust/`. The Zero Trust tab shows the state of each alert and who gets it.
- Cost is at list price. Discounts are not in the number.

## Send alert

Each security check has a bell button. Each Zero Trust rule with no alert has "Set alert".

1. Pick the recipients. You can pick only active users and notification destinations of this workspace.
2. Pick "Send once" or "Keep watching". "Keep watching" works only for the Zero Trust checks.
3. Click "Send alert". Bricksight makes a Databricks SQL alert as you. Databricks sends the email.

| Mode | What Databricks does |
|---|---|
| Send once | Runs the alert one time, about 2 minutes later, and sends the email with the check, the result and the fix |
| Keep watching | Runs the alert file of the rule every hour, and sends an email when the rule finds events |

You own each alert. See, pause or delete it in Alerts.

## Databricks features it uses

- Databricks Apps, with on-behalf-of-user scopes: `catalog.catalogs`, `catalog.schemas`, `catalog.tables`, `catalog.connections`, `ai-gateway`, `sql` and `vector-search`.
- Declarative Automation Bundles (`databricks.yml`) with the targets `prod`, `dev` and `demo`.
- Databricks SDK for Python for all reads.
- Unity Catalog API, and `system.information_schema` on a SQL warehouse (optional, setting `UC_SQL_WAREHOUSE_ID`).
- System tables `system.access.audit`, `system.billing.usage` and `system.billing.list_prices` on the same SQL warehouse.
- SQL alerts: the alert list and its state, and "Send alert" (create, as the user).
- Serverless usage policy for cost tags (`app = bricksight` in `system.billing.usage`).
- Query tags on each SQL statement (`system.query.history`).
- The product name `bricksight` in the user agent of every SDK client (`system.access.audit`).

## Security

- Read only, except "Send alert": it makes one SQL alert, as you, after you click. SQL is SELECT only, with statement parameters.
- "Send alert" accepts only recipients of this workspace. The back end checks them again. The alert query has no value from the browser.
- The app never reads, returns, logs or shows a token, secret value, secret hash, password, API key, prompt or answer.
- The app does not return or log the user token.
- Only `admins` can open the app. No other user or group gets access.
- Error text on the page has no request ID and no client configuration.
- The app sends `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Cache-Control: no-store` on `/api/*`. It has no OpenAPI page.
- Fonts are in the build. The page makes no internet call.
- `scripts/check.sh` runs ruff, bandit, pip-audit, the unit tests, ESLint, the TypeScript check and npm audit.
- `tests/sql` runs the system table SQL and the alert files on local Spark tables (optional).

## Limits

- The app shows one workspace. The Workspace menu opens the Bricksight app of another workspace.
- The app takes no actions. It does not create folders, catalogs, groups or grants.
- It does not show service principal last activity or the account admin role. User logins come from the audit log, so they need the grant on `system.access`.
- Grants on `system.access` and `system.billing` also show the rows of other workspaces. The metastore admin decides if this is acceptable.
- Databricks Apps cannot ask for the scopes `unity-catalog` and `sharing`. So the app does not show workspace bindings, models, UC secrets and AI Gateway services. One grey line names them and links to Catalog Explorer.
- Grants, volumes, functions, external locations, credentials, shares and recipients show only when `UC_SQL_WAREHOUSE_ID` is set.
- Usage policies show as IDs. Their names need the account API.
- The app service principal must be in `admins`. The security review of each customer must accept this.
- No documented call lists the serverless compute objects. Their IDs come from the deploy script.
- Free Edition has no classic compute and fewer settings. Test the cluster parts in a full workspace.
- Databricks Apps has no supported log-out. After a scope change, sign in again in a private window.
