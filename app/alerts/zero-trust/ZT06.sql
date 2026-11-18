/*
  Rule ID:  ZT06
  Name:     Results downloaded
  Checks:   Query or notebook results were downloaded.
  Why:      A download takes data out of the platform.
  Severity: Low
  Fix:      Turn off result downloads in the workspace settings if data must stay in the platform.

  SQL alert set-up (see docs/setup.md):
    Name:      ZT06 Results downloaded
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
  AND (action_name IN ('downloadPreviewResults', 'downloadLargeResults')
       OR (action_name = 'downloadQueryResult' AND coalesce(request_params['fileType'], '') <> 'arrows'));
