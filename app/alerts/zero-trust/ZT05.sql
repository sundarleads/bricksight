/*
  Rule ID:  ZT05
  Name:     Grants changed on data
  Checks:   Unity Catalog grants were changed.
  Why:      A grant gives a person or a group access to data.
  Severity: Medium
  Fix:      Confirm that the data owner approved the grant. Grant to groups, not to persons.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT05 Grants changed on data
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
  AND action_name = 'updatePermissions'
  AND coalesce(response.status_code, 200) < 400;
