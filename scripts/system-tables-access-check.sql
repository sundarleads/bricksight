/*
  Bricksight: system tables access check.

  Run this file in the SQL editor of the workspace, on the SQL warehouse that
  Bricksight uses (UC_SQL_WAREHOUSE_ID). Use your own login.

  Part 1: run all the queries in one go. They show what you can see and your grants.
  Part 2: run each query alone (select it, then click Run selected).
          A result row means that you can read the table.
          PERMISSION_DENIED, INSUFFICIENT_PERMISSIONS or TABLE_OR_VIEW_NOT_FOUND
          means that you cannot read it.

  All queries only read. They count rows. They do not show user data.
*/

/* ===== Part 1: what you can see ===== */

/* 1a. The schemas of the system catalog that you can see */
SELECT schema_name
FROM system.information_schema.schemata
WHERE catalog_name = 'system'
ORDER BY schema_name;

/* 1b. The system tables that the 7 features need, if you can see them */
SELECT table_schema, table_name
FROM system.information_schema.tables
WHERE table_catalog = 'system'
  AND table_schema IN ('access', 'billing', 'ai_gateway', 'serving',
                       'data_classification', 'lakeflow', 'query', 'compute')
ORDER BY table_schema, table_name;

/* 1c. Grants on the system catalog */
SELECT grantee, catalog_name, privilege_type
FROM system.information_schema.catalog_privileges
WHERE catalog_name = 'system'
ORDER BY grantee, privilege_type;

/* 1d. Grants on the system schemas */
SELECT grantee, schema_name, privilege_type
FROM system.information_schema.schema_privileges
WHERE catalog_name = 'system'
ORDER BY schema_name, grantee, privilege_type;

/* ===== Part 2: one query for each table. Run each query alone. ===== */

/* 2.1 system.access.audit (features 1, 3, 6, 7) */
SELECT 'system.access.audit' AS table_name,
       count(*) AS rows_last_7_days,
       count(DISTINCT workspace_id) AS workspaces
FROM system.access.audit
WHERE event_date >= date_sub(current_date(), 7);

/* 2.2 system.billing.usage (features 2, 4) */
SELECT 'system.billing.usage' AS table_name,
       count(*) AS rows_last_30_days,
       count(DISTINCT workspace_id) AS workspaces,
       count_if(size(custom_tags) > 0) AS rows_with_custom_tags
FROM system.billing.usage
WHERE usage_date >= date_sub(current_date(), 30);

/* 2.3 The tag keys in system.billing.usage (feature 4: which tags exist today) */
SELECT tag_key, count(*) AS usage_rows
FROM (
  SELECT explode(map_keys(custom_tags)) AS tag_key
  FROM system.billing.usage
  WHERE usage_date >= date_sub(current_date(), 30)
)
GROUP BY tag_key
ORDER BY usage_rows DESC;

/* 2.4 system.billing.list_prices (feature 4) */
SELECT 'system.billing.list_prices' AS table_name,
       count(*) AS price_rows,
       max(price_start_time) AS latest_price_start
FROM system.billing.list_prices;

/* 2.5 system.ai_gateway.usage (feature 2) */
SELECT 'system.ai_gateway.usage' AS table_name, count(*) AS all_rows
FROM system.ai_gateway.usage;

/* 2.6 system.serving.endpoint_usage (feature 2) */
SELECT 'system.serving.endpoint_usage' AS table_name,
       count(*) AS rows_last_30_days
FROM system.serving.endpoint_usage
WHERE request_time >= date_sub(current_date(), 30);

/* 2.7 system.serving.served_entities (feature 2) */
SELECT 'system.serving.served_entities' AS table_name, count(*) AS all_rows
FROM system.serving.served_entities;

/* 2.8 system.data_classification.results (feature 3) */
SELECT 'system.data_classification.results' AS table_name,
       count(*) AS detections,
       count(DISTINCT catalog_name, schema_name, table_name) AS tables
FROM system.data_classification.results;

/* 2.9 system.lakeflow.job_run_timeline (feature 5) */
SELECT 'system.lakeflow.job_run_timeline' AS table_name,
       count(*) AS rows_last_7_days,
       count_if(result_state IS NOT NULL) AS finished_run_rows
FROM system.lakeflow.job_run_timeline
WHERE period_start_time >= date_sub(current_date(), 7);

/* 2.10 system.lakeflow.job_task_run_timeline (feature 5) */
SELECT 'system.lakeflow.job_task_run_timeline' AS table_name,
       count(*) AS rows_last_7_days
FROM system.lakeflow.job_task_run_timeline
WHERE period_start_time >= date_sub(current_date(), 7);

/* 2.11 system.query.history (feature 5) */
SELECT 'system.query.history' AS table_name, count(*) AS all_rows
FROM system.query.history;

/* 2.12 system.compute.clusters (feature 7): rows and the access modes in use */
SELECT data_security_mode, count(DISTINCT cluster_id) AS clusters
FROM system.compute.clusters
GROUP BY data_security_mode
ORDER BY clusters DESC;
