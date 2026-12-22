"""Integration wiring tests for ADK multi-agent setup, model routing, and session service."""

from __future__ import annotations

from pathlib import Path

from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.adk.tools import FunctionTool

from pantry_pal.agent import app, grocery_shopper_agent, meal_planner_agent, root_agent


def test_multi_agent_routing_and_app_config() -> None:
    assert app.name == "pantry_pal"
    assert app.root_agent is root_agent
    assert app.resumability_config is not None
    assert app.resumability_config.is_resumable is True
    assert app.events_compaction_config is not None

    # Strategic model routing: Pro for meal planning reasoning, Flash for routing & shopping.
    assert "pro" in str(meal_planner_agent.model).lower()
    assert "flash" in str(root_agent.model).lower()
    assert "flash" in str(grocery_shopper_agent.model).lower()

    sub_names = {agent.name for agent in root_agent.sub_agents}
    assert sub_names == {"meal_planner_agent", "grocery_shopper_agent"}


def test_all_tools_generate_valid_json_schemas() -> None:
    declarations_by_name = {}
    for agent in (root_agent, meal_planner_agent, grocery_shopper_agent):
        for tool in agent.tools:
            fn_tool = tool if isinstance(tool, FunctionTool) else FunctionTool(tool)
            declaration = fn_tool._get_declaration()
            assert declaration is not None
            assert declaration.name
            assert declaration.description
            schema = declaration.parameters_json_schema
            if schema is not None:
                assert isinstance(schema, dict)
                # ToolContext must never be exposed in LLM parameter schemas.
                assert "tool_context" not in schema.get("properties", {})
            declarations_by_name[declaration.name] = declaration

    upsert_props = declarations_by_name["upsert_pantry_item"].parameters_json_schema["properties"]
    assert "enum" in upsert_props["unit"]
    assert "enum" in upsert_props["category"]


def test_runner_initializes_with_sqlite_database_session_service(tmp_path: Path) -> None:
    session_db = tmp_path / "sessions.db"
    session_service = DatabaseSessionService(db_url=f"sqlite+aiosqlite:///{session_db}")
    runner = Runner(
        app=app,
        session_service=session_service,
        auto_create_session=True,
    )
    assert runner.app_name == "pantry_pal"
