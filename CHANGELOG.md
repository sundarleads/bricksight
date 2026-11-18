# Changelog

All changes to Bricksight are recorded here.

## 1.2.0 (25 October 2026)

- Send alert: a bell button on each security check, and "Set alert" on each Zero Trust rule with no alert. Bricksight makes a Databricks SQL alert as the user, and Databricks sends the email. Recipients come only from this workspace.
- New routes `GET /api/alerts/recipients` and `POST /api/alerts/send`.
- The alert files moved to `app/alerts/zero-trust/`, so the app can read them.
- The security checks show by severity. The group order is Zero Trust, Cost, Identity, Compute, Jobs, Secrets, Settings, AI & apps.
- No internet at deploy and at run time. The Python packages are in `app/vendor` (new script `scripts/vendor_packages.py`). `app/requirements.txt` moved to `requirements-app.txt`, with the new lock `requirements-app.lock`. The app starts with `python main.py`. The bundle uses the direct deployment engine. New deploy flag `--offline`. New check `scripts/check_offline.sh`.
- `app/vendor` keeps the shared packages in one zip file (`common.zip`), so the deploy copies about 90 files, not about 1,700. protobuf uses its pure Python engine. The app log shows the CPU type at start.
- google-auth is pinned at 2.47.0, because newer versions need cryptography, which has a file larger than the 10 MB limit of Databricks Apps.
- A tab that cannot be read shows why, the access that it needs, and who can give it.
- A missing token scope, a failed sign-in, no access to the SQL warehouse and a missing grant on system tables each give a plain reason.
- Fix: a group of security checks showed "All pass" when its checks were not read. It now shows "Not available".
- Fix: a security check that was not read had a bell. It now has none, and it shows the reason when you point to it.
- Fix: "Send alert" gave a server error when the notification destinations were not read. It now gives the reason.
- Fix: a Databricks error with no text, a column with no name, or a host with no name could stop a read.
- New setting `MOCK_FAIL` (sample data mode only) to test each no-access screen. New tests: `tests/unit/test_no_access.py`, `tests/unit/test_vendor.py`, and the browser check `tests/ui/check_screens.py`.

## 1.1.0 (25 October 2026)

- New tab Zero Trust: 9 rules on `system.access.audit` for this workspace, with a time window, the events of each rule, the fix, and the state of the SQL alerts.
- New tab Cost: cost of this workspace by tag from `system.billing.usage` and `system.billing.list_prices`, the share with the agency tag, and the items with no tag.
- 6 new security checks (25 in total): users with no login for 90 days, failed logins, admin rights given, tokens created and result downloads in the last 7 days, and cost with no agency tag.
- The security checks list shows a fade at the bottom when more checks are below.
- New alert files `ZT01.sql` to `ZT08.sql`.
- New access check file `scripts/system-tables-access-check.sql`.
- New bundle variable `cost_tag_keys`.
- New SQL tests on local Spark (`tests/sql`).

## 1.0.0 (24 October 2026)

First version.
