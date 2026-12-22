"""Google ADK multi-agent architecture and App configuration for PantryPal."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.apps.app import App, EventsCompactionConfig, ResumabilityConfig

from pantry_pal.callbacks import after_tool_callback, before_tool_callback
from pantry_pal.config import settings
from pantry_pal.prompts import (
    COORDINATOR_INSTRUCTION,
    GROCERY_SHOPPER_INSTRUCTION,
    MEAL_PLANNER_INSTRUCTION,
)
from pantry_pal.tools import (
    consume_pantry_ingredient,
    find_matching_recipes,
    get_household_dietary_profile,
    list_expiring_pantry_items,
    place_mock_grocery_order,
    save_household_dietary_profile,
    save_weekly_meal_plan,
    search_grocery_catalog_by_budget,
    upsert_pantry_item,
)

# Strategic model routing: use reasoning model (Pro) for multi-constraint meal planning.
meal_planner_agent = LlmAgent(
    name="meal_planner_agent",
    model=settings.reasoning_model,
    description=(
        "Plans zero-waste meals and weekly schedules based on expiring pantry stock, "
        "household allergens, diet style, and weekly budget."
    ),
    instruction=MEAL_PLANNER_INSTRUCTION,
    tools=[
        get_household_dietary_profile,
        list_expiring_pantry_items,
        find_matching_recipes,
        save_weekly_meal_plan,
    ],
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

# Fast model (Flash) for catalog search, budget calculation, and mock checkout confirmation.
grocery_shopper_agent = LlmAgent(
    name="grocery_shopper_agent",
    model=settings.fast_model,
    description=(
        "Checks synthetic grocery prices and SKUs against the household weekly budget "
        "and submits human-confirmed mock grocery orders."
    ),
    instruction=GROCERY_SHOPPER_INSTRUCTION,
    tools=[
        get_household_dietary_profile,
        search_grocery_catalog_by_budget,
        place_mock_grocery_order,
    ],
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

# Root Coordinator agent (Flash) handles pantry inventory directly and delegates complex flows.
root_agent = LlmAgent(
    name="pantry_coordinator",
    model=settings.fast_model,
    description="Household pantry, zero-waste meal planning, and grocery budget coordinator.",
    instruction=COORDINATOR_INSTRUCTION,
    tools=[
        list_expiring_pantry_items,
        upsert_pantry_item,
        consume_pantry_ingredient,
        get_household_dietary_profile,
        save_household_dietary_profile,
    ],
    sub_agents=[meal_planner_agent, grocery_shopper_agent],
    before_tool_callback=before_tool_callback,
    after_tool_callback=after_tool_callback,
)

# ADK App container adds sliding-window history compaction and HITL resumability.
app = App(
    name=settings.app_name,
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True),
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=settings.compaction_interval,
        overlap_size=settings.compaction_overlap,
    ),
)
