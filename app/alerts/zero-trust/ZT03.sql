/*
  Rule ID:  ZT03
  Name:     Personal token created
  Checks:   A personal access token was made.
  Why:      Personal tokens are long-lived keys to the workspace.
  Severity: Medium
  Fix:      Use a service principal with OAuth for automation. Set a maximum token lifetime.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT03 Personal token created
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
  AND action_name = 'generateDbToken'
  AND coalesce(response.status_code, 200) < 400;
