"""Unit tests for the AI and apps reader (no network)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from databricks.sdk.service import apps, dashboards, serving

from bricksight.readers import ai


@pytest.fixture()
def ctx():
    from bricksight.progress import ReadContext, RefreshRun

    run = RefreshRun(user_key="t", force=True, plan_hint={})
    return lambda section: ReadContext(run, section, lambda fn, items: [fn(i) for i in items])


def test_endpoints_and_apps_never_copy_keys(monkeypatch, ctx):
    w = MagicMock()
    external = serving.ServingEndpoint(
        name="agency-a-chat",
        id="e1",
        state=serving.EndpointState(ready=serving.EndpointStateReady.READY),
        config=serving.EndpointCoreConfigSummary(
            served_entities=[
                serving.ServedEntitySpec(
                    external_model=serving.ExternalModel(
                        name="gpt-5",
                        provider=serving.ExternalModelProvider.OPENAI,
                        task="llm/v1/chat",
                        openai_config=serving.OpenAiConfig(openai_api_key_plaintext="sk-TOP-SECRET"),
                    )
                )
            ]
        ),
    )
    w.knowledge_assistants.list_knowledge_assistants.return_value = iter([])
    w.supervisor_agents.list_supervisor_agents.return_value = iter([])
    w.serving_endpoints.list.return_value = iter([external])
    w.serving_endpoints.get_permissions.return_value = serving.ServingEndpointPermissions(
        access_control_list=[
            serving.ServingEndpointAccessControlResponse(
                group_name="users",
                all_permissions=[
                    serving.ServingEndpointPermission(permission_level=serving.ServingEndpointPermissionLevel.CAN_QUERY)
                ],
            )
        ]
    )
    w.apps.list.return_value = iter([apps.App(name="agency-a-chatbot")])
    w.apps.get.return_value = apps.App(
        name="agency-a-chatbot",
        user_api_scopes=["sql"],
        resources=[
            apps.AppResource(
                name="api",
                secret=apps.AppResourceSecret(
                    scope="agency-a", key="chatbot-key", permission=apps.AppResourceSecretSecretPermission.READ
                ),
            )
        ],
    )
    w.apps.get_permissions.return_value = MagicMock(access_control_list=[])
    w.genie.list_spaces.return_value = dashboards.GenieListSpacesResponse(spaces=[])
    w.vector_search_endpoints.list_endpoints.return_value = iter([])
    w.database.list_database_instances.return_value = iter([])
    w.postgres.list_projects.return_value = iter([])
    monkeypatch.setattr(ai, "get_client", lambda: w)

    out = ai.read_ai(ctx("ai"), None)
    assert "TOP-SECRET" not in str(out)
    e = out["endpoints"][0]
    assert (e["kind"], e["provider"], e["serves"], e["key"]) == ("external", "openai", "gpt-5", "plain")
    assert e["permissions"] == [{"principal": "users", "type": "group", "level": "CAN_QUERY", "inherited": False}]
    a = out["apps"][0]
    assert a["user_scopes"] == ["sql"] and a["resources"][0]["target"] == "agency-a / chatbot-key"
    assert out["notes"] == {}


def test_one_failed_part_does_not_hide_the_others(monkeypatch, ctx):
    from databricks.sdk.errors import PermissionDenied

    w = MagicMock()
    w.serving_endpoints.list.side_effect = PermissionDenied("no")
    for api, fn in [
        ("knowledge_assistants", "list_knowledge_assistants"),
        ("supervisor_agents", "list_supervisor_agents"),
        ("apps", "list"),
        ("vector_search_endpoints", "list_endpoints"),
        ("database", "list_database_instances"),
        ("postgres", "list_projects"),
    ]:
        getattr(getattr(w, api), fn).return_value = iter([])
    w.genie.list_spaces.return_value = dashboards.GenieListSpacesResponse(spaces=[])
    monkeypatch.setattr(ai, "get_client", lambda: w)
    out = ai.read_ai(ctx("ai"), None)
    assert out["endpoints"] is None and "endpoints" in out["notes"] and out["apps"] == []


def test_ai_search_indexes_are_read_as_the_user(monkeypatch, ctx):
    from databricks.sdk.service import vectorsearch as vs

    w = MagicMock()
    for api, fn in [
        ("serving_endpoints", "list"),
        ("knowledge_assistants", "list_knowledge_assistants"),
        ("supervisor_agents", "list_supervisor_agents"),
        ("apps", "list"),
        ("database", "list_database_instances"),
        ("postgres", "list_projects"),
    ]:
        getattr(getattr(w, api), fn).return_value = iter([])
    w.genie.list_spaces.return_value = dashboards.GenieListSpacesResponse(spaces=[])
    w.vector_search_endpoints.list_endpoints.return_value = iter([vs.EndpointInfo(name="agency-a-vs", num_indexes=1)])
    w.vector_search_indexes.list_indexes.return_value = iter([])  # The app sees no index because it has no Unity Catalog rights.
    u = MagicMock()
    u.vector_search_indexes.list_indexes.return_value = iter(
        [vs.MiniVectorIndex(name="agency_a_prod.ai.faq_index", endpoint_name="agency-a-vs", primary_key="id")]
    )
    monkeypatch.setattr(ai, "get_client", lambda: w)
    monkeypatch.setattr(ai, "user_client", lambda token: u)
    c = ctx("ai")
    c.run.user_token = "user-token"
    out = ai.read_ai(c, None)
    assert [i["name"] for i in out["vector"]["indexes"]] == ["agency_a_prod.ai.faq_index"]
    assert out["vector"]["indexes_as"] == "user"
    w.vector_search_indexes.list_indexes.assert_not_called()
