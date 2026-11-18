# Bricksight

Workspace Admin Kit: a read-only Databricks App that shows the state of one workspace on one page.

A workspace admin must look in many places to see who has access, what runs, what fails and what expires soon. Bricksight reads the workspace and shows all of it on one page. It shows first what needs attention. The app changes nothing, except a Databricks SQL alert when you click "Send alert". It never shows a token, secret, password or key value.

![Bricksight overview with sample data](docs/images/overview.png)

## What it does

| Area | Content |
|---|---|
| Needs attention | Secrets and tokens that expire soon, failed jobs, unused tokens, jobs that run as a person |
| Security checks | 25 checks by severity, for example failed logins, cost with no agency tag and clusters with no isolation. Each check has a bell button to send a Databricks alert |
| Identity | Service principals, groups, users, workspace admins and their access |
| Compute | Clusters, SQL warehouses, serverless access, usage policies |
| Jobs | Jobs, failed runs, pipelines |
| Secrets | Secret scopes, service principal secrets, personal tokens (metadata only) |
| AI & apps | Serving endpoints, apps, Genie, AI Search, agents, Lakebase |
| Settings | Security, legacy, data in and out, Git folders, apps and network settings |
| Unity Catalog | Catalogs, assets, grants, metastore objects and an access map, as you see them |
| Zero Trust | 9 rules on the audit log: failed logins, new IP addresses, tokens, admin rights, grant changes, downloads, IP access lists, users with no login |
| Cost | Cost of this workspace by agency tag, and the items with no tag |

| AI & apps | Unity Catalog |
|---|---|
| ![AI & apps tab](docs/images/ai-apps.png) | ![Unity Catalog tab](docs/images/unity-catalog.png) |

| Zero Trust | Cost |
|---|---|
| ![Zero Trust tab](docs/images/zero-trust.png) | ![Cost tab](docs/images/cost.png) |

## What you need

- Databricks CLI 1.16.1 or newer, with a profile for the workspace.
- Python 3.11 and Node.js 18 or newer.
- Workspace admin rights on the target workspace.
- Optional: a SQL warehouse for the Unity Catalog, Zero Trust and Cost reads.
- Optional: grants on the system schemas `system.access` and `system.billing`, from a metastore admin, for the Zero Trust and Cost tabs. See [docs/setup.md](docs/setup.md).

## Quick start

1. Make the Python environment (one time): `python3.11 -m venv .venv`, then `.venv/bin/pip install -r requirements-dev.txt`, then `python scripts/vendor_packages.py`. The deploy and the app then need no internet.
2. Log in to the workspace: `databricks auth login --host https://<workspace-url> --profile <profile>`.
3. Run the deploy script: `.venv/bin/python scripts/deploy.py --profile <profile>`.
4. Give the workspace values. Press Enter to keep the value in brackets.
5. Open the app URL that the script shows. Accept the consent screen.

To try it with sample data on the laptop, see [docs/setup.md](docs/setup.md). All sample data is synthetic ("Agency A").

## Folder map

| Path | Content |
|---|---|
| `app/` | The Databricks App: FastAPI back end and the built page. Only this folder is deployed |
| `frontend/` | React and TypeScript source. The build goes to `app/static/` |
| `config/` | Example list of workspaces for the Workspace menu |
| `app/alerts/zero-trust/` | One SQL file for each Zero Trust alert rule (ZT01 to ZT08) |
| `scripts/` | `deploy.py`, `build_frontend.sh`, `check.sh`, `make_mock_data.py` and `system-tables-access-check.sql` |
| `tests/unit/` | Unit tests. They use no network |
| `tests/sql/` | SQL tests on local Spark for the system table queries and the alert files (optional, needs PySpark and Java) |
| `docs/` | Guide, set-up and screenshots |
| `spec/` | Design specification of version 1 |
| `databricks.yml` | The bundle: app, targets, variables and permissions |
| `requirements-dev.txt` | Laptop tools for the deploy script and the code checks |
| `requirements-app.txt`, `requirements-app.lock` | App packages. The lock has every package with its exact version |
| `app/vendor/` | The app packages for Linux, made by `scripts/vendor_packages.py`. Git ignores it. The deploy uploads it |
| `ruff.toml`, `bandit.yaml` | Lint and security scan settings |
| `LICENSE`, `NOTICE`, `CHANGELOG.md` | Licence, third-party parts and versions |

## Docs

- [docs/guide.md](docs/guide.md): what Bricksight does, how it works and its limits.
- [docs/setup.md](docs/setup.md): how to deploy, run and check Bricksight.
- [spec/bricksight-v1.md](spec/bricksight-v1.md): the design specification.

## Licence

Copyright (c) 2026 Yougasundar Panneer Selvam. All rights reserved. No use without written permission. See LICENSE and NOTICE.
