/*
  Rule ID:  ZT08
  Name:     IP access list changed
  Checks:   An IP access list was made, changed or deleted.
  Why:      IP access lists control the networks that can reach the workspace.
  Severity: High
  Fix:      Confirm that the change was approved.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT08 IP access list changed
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
  AND action_name IN ('createIpAccessList', 'updateIpAccessList', 'deleteIpAccessList')
  AND coalesce(response.status_code, 200) < 400;
