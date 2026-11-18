/*
  Rule ID:  ZT01
  Name:     Failed logins
  Checks:   Logins that failed with status 401 or 403.
  Why:      Many failed logins can show a password attack.
  Severity: High
  Fix:      Check with the user. If the user did not try to log in, block the account and review the IP address.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT01 Failed logins
    Query:     this file. Replace <workspace_id> with the ID of this workspace.
    Condition: hits > 0
    Schedule:  every hour
  The query counts the events of the last hour, as the owner of the alert (or its run-as identity).
*/
SELECT count(*) AS hits
FROM system.access.audit
WHERE event_date >= date_sub(current_date(), 1)
  AND event_time >= current_timestamp() - INTERVAL 1 HOUR
  AND (workspace_id = '<workspace_id>' OR request_params['workspace_id'] = '<workspace_id>')
  AND coalesce(user_identity.email, '') <> 'System-User'
  AND action_name IN ('aadBrowserLogin', 'aadTokenLogin', 'certLogin', 'jwtLogin', 'login', 'oidcBrowserLogin', 'samlLogin', 'tokenLogin')
  AND response.status_code IN (401, 403);
