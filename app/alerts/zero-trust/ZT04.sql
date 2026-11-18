/*
  Rule ID:  ZT04
  Name:     Admin rights given
  Checks:   A user or service principal was added to the admins group.
  Why:      Admins can change every part of the workspace.
  Severity: High
  Fix:      Confirm that the change was approved. Remove the admin right if it is not needed.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT04 Admin rights given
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
  AND coalesce(response.status_code, 200) < 400
  AND (action_name = 'setAdmin'
       OR (action_name = 'addPrincipalToGroup' AND request_params['targetGroupName'] = 'admins'));
