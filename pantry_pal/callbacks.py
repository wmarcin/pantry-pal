"""ADK tool callbacks for structured intent/outcome logging and domain guardrails."""

from __future__ import annotations

import time
from typing import Any

from pantry_pal.catalog import CATALOG_BY_SKU
from pantry_pal.db import get_repository
from pantry_pal.logging_utils import get_logger

logger = get_logger("pantry_pal.callbacks")

# Maps common allergen labels to ingredient keywords for lightweight safety checks.
ALLERGEN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut", "peanuts", "peanut butter"),
    "dairy": ("milk", "cheese", "cheddar", "yogurt", "butter", "cream"),
    "eggs": ("egg", "eggs"),
    "gluten": ("pasta", "bread", "wheat", "flour", "noodles"),
    "fish": ("salmon", "tuna", "cod", "fish"),
    "sesame": ("sesame", "tahini"),
}

_TIMER_STATE_KEY = "_tool_start_monotonic"


def _matches_allergen(ingredient: str, allergens: list[str]) -> str | None:
    """Return the matched allergen name if an ingredient conflicts with household allergens."""
    normalized = ingredient.strip().lower()
    for allergen in allergens:
        keywords = ALLERGEN_KEYWORDS.get(allergen, (allergen,))
        if any(keyword in normalized for keyword in keywords):
            return allergen
    return None


def _check_meal_plan_guardrail(args: dict[str, Any], allergens: list[str]) -> dict[str, Any] | None:
    """Block saving any meal plan containing a household allergen."""
    if not allergens:
        return None
    meals = args.get("meals")
    if not isinstance(meals, list):
        return None

    violations: list[str] = []
    for meal in meals:
        if not isinstance(meal, dict):
            continue
        meal_name = str(meal.get("meal_name", "unnamed meal"))
        ingredients = meal.get("ingredients", [])
        if not isinstance(ingredients, list):
            continue
        for ingredient in ingredients:
            matched = _matches_allergen(str(ingredient), allergens)
            if matched:
                violations.append(f"{meal_name} contains '{ingredient}' (allergen: {matched})")

    if violations:
        return {
            "status": "blocked",
            "error_code": "ALLERGEN_POLICY_VIOLATION",
            "message": "Meal plan blocked by household allergen safety policy: " + "; ".join(violations),
            "recovery_hint": (
                "Remove or replace the flagged meals/ingredients using find_matching_recipes() "
                "which filters against the household dietary profile."
            ),
        }
    return None


def _check_grocery_order_guardrail(
    args: dict[str, Any],
    allergens: list[str],
    weekly_budget_usd: float,
) -> dict[str, Any] | None:
    """Block grocery orders that contain household allergens or exceed weekly budget."""
    items = args.get("items")
    if not isinstance(items, list):
        return None

    allergen_hits: list[str] = []
    estimated_total = 0.0

    for entry in items:
        if not isinstance(entry, dict):
            continue
        sku = str(entry.get("sku", "")).strip().upper()
        raw_qty = entry.get("quantity", 1)
        qty = int(raw_qty) if isinstance(raw_qty, (int, float)) and raw_qty > 0 else 1

        catalog_item = CATALOG_BY_SKU.get(sku)
        if catalog_item is None:
            continue

        estimated_total += catalog_item.price_usd * qty

        for item_allergen in catalog_item.allergens:
            if item_allergen in allergens:
                allergen_hits.append(f"{catalog_item.name} ({sku}, allergen: {item_allergen})")
        matched_by_name = _matches_allergen(catalog_item.name, allergens)
        if matched_by_name and not any(sku in hit for hit in allergen_hits):
            allergen_hits.append(f"{catalog_item.name} ({sku}, allergen: {matched_by_name})")

    if allergen_hits:
        return {
            "status": "blocked",
            "error_code": "ALLERGEN_POLICY_VIOLATION",
            "message": "Grocery order blocked due to household allergen conflict: " + "; ".join(allergen_hits),
            "recovery_hint": "Remove the flagged SKU(s) and suggest allergen-free alternatives.",
        }

    if estimated_total > weekly_budget_usd:
        return {
            "status": "blocked",
            "error_code": "BUDGET_CAP_EXCEEDED",
            "message": (
                f"Estimated order total (${estimated_total:.2f}) exceeds household weekly budget "
                f"(${weekly_budget_usd:.2f})."
            ),
            "recovery_hint": (
                "Reduce quantities or swap higher-cost items via search_grocery_catalog_by_budget(), "
                "or ask the user if they want to raise their weekly budget first."
            ),
        }

    return None


def before_tool_callback(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
) -> dict[str, Any] | None:
    """Log intended tool invocation and enforce allergen/budget policies before execution."""
    tool_name = getattr(tool, "name", str(tool))
    agent_name = getattr(tool_context, "agent_name", "unknown")

    if hasattr(tool_context, "state") and isinstance(tool_context.state, dict):
        tool_context.state[_TIMER_STATE_KEY] = time.monotonic()

    logger.info(
        "Tool call intended",
        extra={
            "event": "tool_intent",
            "agent_name": agent_name,
            "tool_name": tool_name,
            "arg_keys": sorted(args.keys()),
            "args_preview": _summarize_args(args),
        },
    )

    if tool_name in ("save_weekly_meal_plan", "place_mock_grocery_order"):
        profile = get_repository().get_dietary_profile()
        allergens = profile.get("allergens", [])
        weekly_budget = float(profile.get("weekly_budget_usd", 100.0))

        blocked: dict[str, Any] | None = None
        if tool_name == "save_weekly_meal_plan":
            blocked = _check_meal_plan_guardrail(args, allergens)
        elif tool_name == "place_mock_grocery_order":
            blocked = _check_grocery_order_guardrail(args, allergens, weekly_budget)

        if blocked is not None:
            logger.warning(
                "Tool call blocked by guardrail",
                extra={
                    "event": "tool_outcome",
                    "agent_name": agent_name,
                    "tool_name": tool_name,
                    "outcome_status": "blocked",
                    "error_code": blocked.get("error_code"),
                },
            )
            return blocked

    return None


def after_tool_callback(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    """Log actual tool outcome and execution latency after completion."""
    tool_name = getattr(tool, "name", str(tool))
    agent_name = getattr(tool_context, "agent_name", "unknown")

    duration_ms: float | None = None
    if hasattr(tool_context, "state") and isinstance(tool_context.state, dict):
        started = tool_context.state.pop(_TIMER_STATE_KEY, None)
        if isinstance(started, (int, float)):
            duration_ms = round((time.monotonic() - started) * 1000.0, 2)

    outcome_status = (
        tool_response.get("status", "unknown")
        if isinstance(tool_response, dict)
        else "ok"
    )
    error_code = (
        tool_response.get("error_code")
        if isinstance(tool_response, dict)
        else None
    )

    log_fn = logger.warning if outcome_status in ("error", "blocked") else logger.info
    log_fn(
        "Tool call completed",
        extra={
            "event": "tool_outcome",
            "agent_name": agent_name,
            "tool_name": tool_name,
            "outcome_status": outcome_status,
            "error_code": error_code,
            "duration_ms": duration_ms,
        },
    )
    return None


def _summarize_args(args: dict[str, Any]) -> dict[str, Any]:
    """Produce a compact log-safe summary of tool arguments."""
    summary: dict[str, Any] = {}
    for key, value in args.items():
        if isinstance(value, list):
            summary[key] = f"list(len={len(value)})"
        elif isinstance(value, str) and len(value) > 80:
            summary[key] = value[:77] + "..."
        else:
            summary[key] = value
    return summary
