"""Unit tests for meal planning, grocery budget search, and HITL order confirmation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pantry_pal.tools.grocery_tools import (
    place_mock_grocery_order,
    search_grocery_catalog_by_budget,
)
from pantry_pal.tools.meal_tools import find_matching_recipes, save_weekly_meal_plan


@dataclass
class _StubConfirmation:
    confirmed: bool
    payload: dict[str, Any] | None = None


class _StubToolContext:
    """Minimal ToolContext stand-in to verify ADK confirmation flow deterministically."""

    def __init__(self, confirmation: _StubConfirmation | None = None) -> None:
        self.agent_name = "grocery_shopper_agent"
        self.state: dict[str, Any] = {}
        self.tool_confirmation = confirmation
        self.confirmation_requests: list[dict[str, Any]] = []

    def request_confirmation(
        self,
        hint: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.confirmation_requests.append({"hint": hint, "payload": payload})


def test_find_matching_recipes_excludes_allergens_and_ranks_expiring_items(isolated_repo) -> None:
    result = find_matching_recipes(max_prep_minutes=45, prioritize_expiring_days=3)
    assert result["status"] == "ok"
    recipes = result["data"]["recipes"]
    titles = [recipe["title"] for recipe in recipes]

    assert "Spicy Peanut Sesame Noodles" not in titles
    assert len(recipes[0]["expiring_ingredients_used"]) >= 1


def test_save_weekly_meal_plan_persists_valid_plan(isolated_repo) -> None:
    result = save_weekly_meal_plan(
        week_label="2026-W52",
        meals=[
            {
                "day": "Monday",
                "meal_name": "Spinach & Cheese Frittata",
                "ingredients": ["spinach", "eggs", "milk", "cheddar cheese"],
            }
        ],
        estimated_extra_cost_usd=4.20,
    )
    assert result["status"] == "ok"
    assert result["data"]["meal_plan"]["meal_count"] == 1


def test_search_grocery_catalog_flags_allergen_and_calculates_budget(isolated_repo) -> None:
    result = search_grocery_catalog_by_budget(
        ingredient_queries=["broccoli", "peanut butter", "dragonfruit"],
    )
    assert result["status"] == "ok"
    data = result["data"]
    assert len(data["matched_items"]) == 2
    assert data["unmatched_queries"] == ["dragonfruit"]
    assert any("peanuts" in warning for warning in data["allergen_warnings"])
    assert data["within_budget"] is True


def test_place_mock_grocery_order_hitl_pause_reject_and_approve(isolated_repo) -> None:
    order_items = [{"sku": "SKU-BROCCOLI", "quantity": 1}, {"sku": "SKU-LENTILS", "quantity": 1}]

    # Step 1: First invocation pauses and triggers request_confirmation.
    pause_ctx = _StubToolContext(confirmation=None)
    paused = place_mock_grocery_order(items=order_items, tool_context=pause_ctx)
    assert paused["status"] == "awaiting_confirmation"
    assert paused["data"]["total_usd"] == 5.20
    assert len(pause_ctx.confirmation_requests) == 1

    # Step 2: Rejection cancels cleanly.
    reject_ctx = _StubToolContext(confirmation=_StubConfirmation(confirmed=False))
    rejected = place_mock_grocery_order(items=order_items, tool_context=reject_ctx)
    assert rejected["status"] == "ok"
    assert rejected["data"]["order_cancelled"] is True

    # Step 3: Approval commits order and returns synthetic receipt.
    approve_ctx = _StubToolContext(confirmation=_StubConfirmation(confirmed=True))
    approved = place_mock_grocery_order(
        items=order_items,
        tool_context=approve_ctx,
        notes="Leave at front porch",
    )
    assert approved["status"] == "ok"
    assert approved["data"]["order"]["order_id"].startswith("ORD-")
    assert approved["data"]["order"]["total_usd"] == 5.20


def test_place_mock_grocery_order_unknown_sku_returns_guided_error(isolated_repo) -> None:
    ctx = _StubToolContext(confirmation=None)
    result = place_mock_grocery_order(
        items=[{"sku": "SKU-DOES-NOT-EXIST", "quantity": 1}],
        tool_context=ctx,
    )
    assert result["status"] == "error"
    assert result["error_code"] == "UNKNOWN_SKU"
    assert "search_grocery_catalog_by_budget" in result["recovery_hint"]
    assert len(ctx.confirmation_requests) == 0
