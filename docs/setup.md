# Set up and deploy Bricksight

Writing standard: ASD-STE100, British spelling. What Bricksight does: [guide.md](guide.md). Full design: [spec/bricksight-v1.md](../spec/bricksight-v1.md).

## 1. What you need

- Databricks CLI 1.16.1 or newer, with a profile for the workspace. The deploy script checks the version. To update: `brew upgrade databricks`.
- Python 3.11 and Node.js 18 or newer.
- Workspace admin rights on the target workspace.

## 2. Prepare the laptop (one time)

```bash
cd bricksight
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
python scripts/vendor_packages.py
```

The last command puts the Python packages of the app in `app/vendor`. It needs a package index one time: PyPI, or a mirror in `PIP_INDEX_URL`.

### No internet at deploy and at run time

- Databricks installs nothing. The app folder has no `requirements.txt`. The deploy uploads the packages in `app/vendor` with the app.
- `app/vendor` has the Linux packages for Python 3.11. The packages that are the same on both CPU types are in one file, `common.zip`, so the deploy copies about 90 files only. The packages with compiled files are in `x86_64/` and `aarch64/`. The app uses only these packages.
- The bundle uses the direct deployment engine, so the deploy downloads no Terraform.
- The app calls only this workspace. The page loads only from the app.
- On a laptop with no internet: copy the release folder, with `app/static` and `app/vendor` in it. Then deploy with `--offline`. The script builds nothing and stops if a part is missing.
- To prove it on Linux: `./scripts/check_offline.sh` starts the app with no network and reads every section.

## 3. Deploy

1. Log in to the workspace (one time for each workspace):
   ```bash
   databricks auth login --host https://<workspace-url> --profile <profile>
   ```
2. Run the deploy script:
   ```bash
   source .venv/bin/activate
   python scripts/deploy.py --profile <profile>
   ```

The default target is `prod` (app `bricksight`). Use `--target dev` only for a test copy (app `bricksight-<user name>`). Use `--target demo` for a copy with sample data (app `bricksight-demo`).

The script asks before each change. You can run it again at any time.

| Step | What the script does |
|---|---|
| 0 | Checks the CLI version |
| 1 | Builds the page, only when the source changed |
| 2 | Puts the Python packages in `app/vendor`, only when `requirements-app.lock` changed |
| 3 | Checks that you are a workspace admin |
| 4 | Makes `/Workspace/Admins` if it is not there |
| 5 | Asks for the workspace values (table below) and keeps them for this target |
| 6 | Runs `bundle validate`, `bundle deploy` and `bundle run` |
| 7 | Adds the app service principal to the `admins` group |

Workspace values. Press Enter to keep the value in brackets.

| Value | Where to find it |
|---|---|
| ID of Default interactive compute | Compute > Serverless > open the object > Copy compute ID |
| ID of Default automated compute | Same place |
| Time zone | For example `Asia/Singapore` or `UTC` |
| SQL warehouse ID for Unity Catalog reads | SQL Warehouses > open the warehouse > Overview. `none` turns the SQL reads off |
| Serverless usage policy ID for cost tags | Settings > Compute > Serverless usage policies. Make a policy with the tag `app = bricksight` |

The script keeps these values in `.databricks/bundle/<target>/variable-overrides.json`. Git ignores this file.

For a pipeline, give all values and `--yes`:

```bash
python scripts/deploy.py --profile <profile> --yes \
  --serverless-interactive-id <id> --serverless-automated-id <id> --time-zone Asia/Singapore \
  --uc-sql-warehouse-id <id or none> --usage-policy-id <id>
```

## 4. System tables for Zero Trust and Cost (optional)

The Zero Trust and Cost tabs read system tables as you, on the SQL warehouse of Bricksight (`UC_SQL_WAREHOUSE_ID`).

1. Ask an account admin to make an account group, for example `bricksight-admins`, and to add the Bricksight admins to it. The workspace `admins` group cannot get Unity Catalog grants.
2. Ask a metastore admin to run:
   ```sql
   GRANT USE CATALOG ON CATALOG system TO `bricksight-admins`;
   GRANT USE SCHEMA, SELECT ON SCHEMA system.access TO `bricksight-admins`;
   GRANT USE SCHEMA, SELECT ON SCHEMA system.billing TO `bricksight-admins`;
   ```
3. Check your access: open `scripts/system-tables-access-check.sql` in the SQL editor, on the Bricksight warehouse. Run Part 1 in one go. Run each query of Part 2 alone.
4. Optional: set the tag keys for the Cost tab in `databricks.yml` (variable `cost_tag_keys`, default `agency,project,cost_centre`). The first key is the agency key.

Note: these grants also show the rows of other workspaces in the tables. Bricksight shows this workspace only.

### Zero Trust alerts (optional)

The easy way: click the bell button of a Zero Trust check, or "Set alert" on a rule, and pick "Keep watching". To make an alert by hand:

1. Open the file, for example `app/alerts/zero-trust/ZT01.sql`. Replace `<workspace_id>` with the workspace ID. The Zero Trust tab shows it at the bottom.
2. In the workspace, open Alerts and make a new alert. Name: the rule ID and name from the file header, for example `ZT01 Failed logins`. The name must start with the rule ID.
3. Query: the file. Condition: `hits` greater than 0. Schedule: every hour.
4. Add the notification destination or the email of the audience, for example the security team.
5. The owner (or the run-as identity) of the alert needs the grant on `system.access`.

The Zero Trust tab shows the state of each alert and who gets it.

## 5. First open

1. Open the app URL that the script shows.
2. Accept the consent screen. The app reads Unity Catalog, AI Search indexes and the system tables as you.
3. After a change to the user scopes, each user gives consent again.

## 6. Workspace menu (optional)

To switch between the Bricksight apps of your workspaces:

1. Copy `config/workspaces.example.yml` to `config/workspaces.yml`. Git ignores this file.
2. Add each workspace: `name` and `url`.
3. Run the deploy script. It finds the app URL of each other workspace.

The entry for the workspace you deploy to gives the workspace name on the page.

## 7. Who can open the app

- The bundle gives `admins` CAN MANAGE on the app and on the deploy folder. No other user or group gets access.
- The app service principal must be in `admins`. The deploy script adds it.

## 8. Run on the laptop

With sample data:

```bash
./scripts/build_frontend.sh
cd app && USE_MOCK_DATA=true ../.venv/bin/uvicorn main:app --port 8000
```

With live data (the CLI profile is the identity):

```bash
cd app && DATABRICKS_CONFIG_PROFILE=<profile> ../.venv/bin/uvicorn main:app --port 8000
```

Open http://localhost:8000. Stop with Ctrl+C.

## 9. Check the code

```bash
./scripts/check.sh
```

Optional browser check of all screens, with full data and with no access (needs Playwright and Chromium):

```bash
python tests/ui/check_screens.py --shots tests/results/screens
```

Optional SQL tests on local Spark (needs Java):

```bash
.venv/bin/pip install pyspark==4.0.1
.venv/bin/python -m pytest tests/sql -q
```

## 10. Problems and fixes

| Problem | Fix |
|---|---|
| `has reached the maximum limit of 3 apps` | Free Edition allows 3 apps. Delete an app you do not need: `databricks apps delete <name> --profile <profile>` |
| `is not a workspace admin` | A workspace admin must run the script |
| The first start shows "App is starting" for some minutes | Wait. The first start of an app takes some minutes |
| Data is missing after a deploy that changed the scopes | The browser keeps an older sign-in. Open the app in a private window, or delete the site data of `databricksapps.com` in the browser settings |
| The page shows the old version after a deploy | Reload with Cmd + Shift + R (Ctrl + Shift + R on Windows) |
| Zero Trust or Cost shows "No access to system..." | Ask a metastore admin for the grants in section 4 |
| Zero Trust or Cost shows "the SQL warehouse of Bricksight is not set" | Run the deploy script again and give the SQL warehouse ID |
| A tab shows "you cannot see this data" | The screen gives the reason, the access that the tab needs, and who can give it. After the change, click Refresh |
| The app does not start: "app/vendor has no packages" | Run `python scripts/vendor_packages.py`, then deploy again |
| The deploy says that a file is larger than 10 MB | Databricks Apps does not accept it. Do not add a package with a large file to `requirements-app.txt` |
| To change a package version | Change `requirements-app.txt`, run `python scripts/vendor_packages.py --update-lock`, run `./scripts/check.sh`, then deploy |

## 11. Remove

```bash
databricks bundle destroy --profile <profile>
```

This deletes the app and its deploy folder. It does not change any workspace data.
