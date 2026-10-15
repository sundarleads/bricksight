# Bricksight: Workspace Admin Kit

Bricksight is a read-only Databricks App for workspace admins.
It shows the state of one workspace on one page, and it shows what needs attention first.

![Bricksight overview with sample data](docs/images/overview.png)

## What it shows

| Area | Content |
|---|---|
| Needs attention | Secrets and tokens that expire soon, failed jobs, unused tokens, jobs that run as a person |
| Security checks | 19 checks, for example clusters with no isolation and tokens with no expiry |
| Identity | Service principals, groups, users, workspace admins and their access |
| Compute | Clusters, SQL warehouses, serverless access, usage policies |
| Jobs | Jobs, failed runs, pipelines |
| Secrets | Secret scopes, service principal secrets, personal tokens (metadata only) |
| AI & apps | Serving endpoints, apps, Genie, AI Search, agents, Lakebase |
| Settings | Security, legacy, data in and out, Git folders, apps and network settings |
| Unity Catalog | Catalogs, assets, grants, metastore objects and an access map, as you see them |

The app changes nothing. It never shows a token, secret, password or key value.

## Requirements

- Databricks CLI 1.16.1 or newer.
- Python 3.11 and Node.js 18 or newer.
- Workspace admin rights on the target workspace.

## Deploy in 4 steps

1. Make the Python environment (one time):
   ```bash
   cd ~/Documents/bricksight
   python3.11 -m venv .venv
   .venv/bin/pip install -r requirements-dev.txt
   ```
2. Log in to the workspace with the CLI (one time for each workspace):
   ```bash
   databricks auth login --host https://<workspace-url> --profile <profile>
   ```
3. Run the deploy script:
   ```bash
   source .venv/bin/activate
   python scripts/deploy.py --profile <profile>
   ```
   The script asks for a few workspace values. Press Enter to keep the value in brackets.
4. Open the app URL that the script shows. Accept the consent screen.

Details and problem fixes: [docs/setup.md](docs/setup.md).

## Try it with sample data

```bash
./scripts/build_frontend.sh
cd app && USE_MOCK_DATA=true ../.venv/bin/uvicorn main:app --port 8000
```

Open http://localhost:8000. All data is synthetic ("Agency A").

## Check the code

```bash
./scripts/check.sh
```

It runs ruff (lint, naming and security rules), bandit, pip-audit, the unit tests, ESLint, the TypeScript check and npm audit.

## Project layout

| Folder | Content |
|---|---|
| `app/` | The Databricks App: FastAPI back end and the built page. Only this folder is deployed |
| `frontend/` | React and TypeScript source. The build goes to `app/static/` |
| `scripts/` | `deploy.py`, `build_frontend.sh`, `check.sh`, `make_mock_data.py` |
| `tests/unit/` | Unit tests. No network |
| `spec/` | The spec: the full design |
| `docs/` | Set-up guide and screenshots |
| `config/` | Example list of workspaces for the Workspace menu |

## Screens

| AI & apps | Unity Catalog |
|---|---|
| ![AI & apps tab](docs/images/ai-apps.png) | ![Unity Catalog tab](docs/images/unity-catalog.png) |

## Licence

See [LICENSE](LICENSE). Author: Yougasundar Panneer Selvam.
