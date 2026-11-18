/*
  Rule ID:  ZT07
  Name:     Token used from a new IP address
  Checks:   A token login from an IP address that the user did not use in the 90 days before.
  Why:      A token used from a new place can show a leaked token.
  Severity: High
  Fix:      Confirm that the token is still needed and safe. Revoke it if the IP address is not known.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT07 Token used from a new IP address
    Query:     this file. Replace <workspace_id> with the ID of this workspace.
    Condition: hits > 0
    Schedule:  every hour
  The query counts the events of the last hour, as the owner of the alert (or its run-as identity).
*/
WITH ok AS (
  SELECT event_time, action_name, source_ip_address AS ip,
         lower(coalesce(user_identity.email, request_params['user'])) AS who
  FROM system.access.audit
  WHERE event_date >= date_sub(current_date(), 91)
    AND workspace_id = '<workspace_id>'
    AND action_name IN ('aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin', 'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin')
    AND coalesce(response.status_code, 200) < 400
    AND source_ip_address IS NOT NULL
),
firsts AS (
  SELECT who, ip, min_by(action_name, event_time) AS first_action, min(event_time) AS first_seen
  FROM ok GROUP BY who, ip
)
SELECT count(*) AS hits
FROM firsts
WHERE first_seen >= current_timestamp() - INTERVAL 1 HOUR
  AND first_action IN ('tokenLogin', 'aadTokenLogin', 'jwtLogin');
