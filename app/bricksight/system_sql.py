"""SQL for the Zero Trust and Cost tabs. They read system tables as the logged-in user.

All values are parameters (:ws, :k0, :k1, :k2). The SQL text has no values from the page or the config.
Audit action names come from the Databricks audit log reference. A 401 or 403 status code is a failed login.
"""

from __future__ import annotations

# Events of the last 30 days for the rules ZT01 to ZT08, at most 200 for each rule.
# The "new IP address" rules look back 120 days: an IP address is new for a user when the
# first successful login from it is in the last 30 days.
ZERO_TRUST_EVENTS = """
WITH a AS (
  SELECT event_time, action_name, source_ip_address AS ip,
         coalesce(user_identity.email, request_params['user']) AS who,
         coalesce(response.status_code, 200) AS status,
         request_params AS rp
  FROM system.access.audit
  WHERE event_date >= date_sub(current_date(), 120)
    AND (workspace_id = :ws OR request_params['workspace_id'] = :ws)
    AND action_name IN (
      'aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin', 'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin',
      'generateDbToken', 'setAdmin', 'addPrincipalToGroup', 'updatePermissions',
      'downloadPreviewResults', 'downloadLargeResults', 'downloadQueryResult',
      'createIpAccessList', 'updateIpAccessList', 'deleteIpAccessList')
),
recent AS (
  SELECT * FROM a
  WHERE event_time >= current_timestamp() - INTERVAL 30 DAYS AND coalesce(who, '') <> 'System-User'
),
ok_login AS (
  SELECT event_time, action_name, ip, who,
         min(event_time) OVER (PARTITION BY lower(who), ip) AS first_seen
  FROM a
  WHERE action_name IN ('aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin',
                        'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin')
    AND status < 400 AND ip IS NOT NULL
),
ev AS (
  SELECT 'ZT01' AS rule, event_time, who, ip, action_name AS action, CAST(status AS STRING) AS detail
  FROM recent
  WHERE action_name IN ('aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin',
                        'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin')
    AND status IN (401, 403)
  UNION ALL
  SELECT CASE WHEN action_name IN ('tokenLogin', 'aadTokenLogin', 'jwtLogin') THEN 'ZT07' ELSE 'ZT02' END,
         event_time, who, ip, action_name, NULL
  FROM ok_login
  WHERE event_time = first_seen AND event_time >= current_timestamp() - INTERVAL 30 DAYS
  UNION ALL
  SELECT 'ZT03', event_time, who, ip, action_name, rp['tokenExpirationTime']
  FROM recent WHERE action_name = 'generateDbToken' AND status < 400
  UNION ALL
  SELECT 'ZT04', event_time, who, ip, action_name, coalesce(rp['targetUserName'], rp['targetUserId'], rp['targetGroupName'])
  FROM recent
  WHERE status < 400
    AND (action_name = 'setAdmin' OR (action_name = 'addPrincipalToGroup' AND rp['targetGroupName'] = 'admins'))
  UNION ALL
  SELECT 'ZT05', event_time, who, ip, action_name,
         coalesce(rp['securable_full_name'], rp['full_name_arg'], rp['securable_type'])
  FROM recent WHERE action_name = 'updatePermissions' AND status < 400
  UNION ALL
  SELECT 'ZT06', event_time, who, ip, action_name, rp['fileType']
  FROM recent
  WHERE status < 400
    AND (action_name IN ('downloadPreviewResults', 'downloadLargeResults')
         OR (action_name = 'downloadQueryResult' AND coalesce(rp['fileType'], '') <> 'arrows'))
  UNION ALL
  SELECT 'ZT08', event_time, who, ip, action_name, NULL
  FROM recent WHERE action_name IN ('createIpAccessList', 'updateIpAccessList', 'deleteIpAccessList') AND status < 400
)
SELECT rule, CAST(unix_millis(event_time) AS STRING) AS event_time, who, ip, action, detail
FROM (SELECT *, row_number() OVER (PARTITION BY rule ORDER BY event_time DESC) AS n FROM ev)
WHERE n <= 200
ORDER BY rule, event_time DESC
"""

# The last successful login of each user in the last 90 days (rule ZT09).
ZERO_TRUST_LOGINS = """
SELECT lower(coalesce(user_identity.email, request_params['user'])) AS who,
       CAST(unix_millis(max(event_time)) AS STRING) AS last_login
FROM system.access.audit
WHERE event_date >= date_sub(current_date(), 90)
  AND workspace_id = :ws
  AND action_name IN ('aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin',
                        'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin')
  AND coalesce(response.status_code, 200) < 400
GROUP BY 1
"""

# Cost of this workspace for this month and last month, at list price.
# The price join follows the Databricks docs: the price that was valid at the end of the usage.
# usage_metadata and identity_metadata become maps, so a field that is not in the table gives NULL, not an error.
COST_ROWS = """
WITH u AS (
  SELECT date_format(usage_date, 'yyyy-MM') AS month,
         billing_origin_product AS product,
         custom_tags[:k0] AS tag_0, custom_tags[:k1] AS tag_1, custom_tags[:k2] AS tag_2,
         from_json(to_json(usage_metadata), 'map<string,string>') AS m,
         from_json(to_json(identity_metadata), 'map<string,string>') AS who,
         sku_name, usage_quantity, usage_end_time
  FROM system.billing.usage
  WHERE workspace_id = :ws AND usage_date >= trunc(add_months(current_date(), -1), 'MM')
),
k AS (
  SELECT month, product, tag_0, tag_1, tag_2,
         CASE
           WHEN m['job_id'] IS NOT NULL THEN 'Job'
           WHEN m['dlt_pipeline_id'] IS NOT NULL THEN 'Pipeline'
           WHEN m['warehouse_id'] IS NOT NULL THEN 'SQL warehouse'
           WHEN m['endpoint_name'] IS NOT NULL THEN 'Serving endpoint'
           WHEN m['app_name'] IS NOT NULL OR m['app_id'] IS NOT NULL THEN 'App'
           WHEN m['cluster_id'] IS NOT NULL THEN 'Cluster'
           WHEN m['notebook_path'] IS NOT NULL OR m['notebook_id'] IS NOT NULL THEN 'Notebook'
           ELSE 'Other'
         END AS kind,
         coalesce(m['job_name'], m['job_id'], m['dlt_pipeline_id'], m['warehouse_id'], m['endpoint_name'],
                  m['app_name'], m['app_id'], m['cluster_id'], m['notebook_path'], m['notebook_id']) AS item,
         coalesce(who['run_as'], who['owned_by'], who['created_by']) AS owner,
         sku_name, usage_quantity, usage_end_time
  FROM u
)
SELECT k.month, k.product, k.tag_0, k.tag_1, k.tag_2, k.kind, k.item, k.owner,
       CAST(sum(k.usage_quantity * p.pricing.effective_list.default) AS DOUBLE) AS cost,
       max(p.currency_code) AS currency
FROM k
LEFT JOIN system.billing.list_prices p
  ON p.sku_name = k.sku_name
 AND k.usage_end_time >= p.price_start_time
 AND (p.price_end_time IS NULL OR k.usage_end_time < p.price_end_time)
GROUP BY k.month, k.product, k.tag_0, k.tag_1, k.tag_2, k.kind, k.item, k.owner
"""
