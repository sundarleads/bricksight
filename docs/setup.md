# Set up and deploy Bricksight

Writing standard: ASD-STE100, British spelling. Full design: `spec/01_admin_kit_v1.md`.

## 1. What you need

- Databricks CLI 1.16.1 or newer, with a profile for the workspace. The deploy script checks the version. To update: `brew upgrade databricks`.
- Python 3.11 and Node.js 18 or newer.
- Workspace admin rights on the target workspace.

## 2. Prepare the laptop (one time)

```bash
cd ~/Documents/bricksight
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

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

The default target is `prod` (app `bricksight`). Use `--target dev` only for a test copy (app `bricksight-dev`).

The script asks before each change. You can run it again at any time.

| Step | What the script does |
|---|---|
| 1 | Checks the CLI version |
| 2 | Builds the page, only when the source changed |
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

## 4. First open

1. Open the app URL that the script shows.
2. Accept the consent screen. The app reads Unity Catalog and AI Search indexes as you.
3. After a change to the user scopes, each user gives consent again.

## 5. Workspace menu (optional)

To switch between the Bricksight apps of your workspaces:

1. Copy `config/workspaces.example.yml` to `config/workspaces.yml`. Git ignores this file.
2. Add each workspace: `name` and `url`.
3. Run the deploy script. It finds the app URL of each other workspace.

The entry for the workspace you deploy to gives the workspace name on the page.

## 6. Who can open the app

- The bundle gives `admins` CAN MANAGE on the app and on the deploy folder. No other user or group gets access.
- The app service principal must be in `admins`. The deploy script adds it.

## 7. Run on the laptop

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

## 8. Check the code

```bash
./scripts/check.sh
```

## 9. Problems and fixes

| Problem | Fix |
|---|---|
| `has reached the maximum limit of 3 apps` | Free Edition allows 3 apps. Delete an app you do not need: `databricks apps delete <name> --profile <profile>` |
| `is not a workspace admin` | A workspace admin must run the script |
| The first start shows "App is starting" for some minutes | Wait. The first start of an app takes some minutes |
| Data is missing after a deploy that changed the scopes | The browser keeps an older sign-in. Open the app in a private window, or delete the site data of `databricksapps.com` in the browser settings |
| The page shows the old version after a deploy | Reload with Cmd + Shift + R (Ctrl + Shift + R on Windows) |

## 10. Remove

```bash
databricks bundle destroy --profile <profile>
```

This deletes the app and its deploy folder. It does not change any workspace data.
