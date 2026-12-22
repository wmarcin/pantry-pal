"""Regression checks validating the golden evaluation dataset against deterministic tool paths."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from pantry_pal.tools.grocery_tools import search_grocery_catalog_by_budget
from pantry_pal.tools.meal_tools import find_matching_recipes
from pantry_pal.tools.pantry_tools import (
    consume_pantry_ingredient,
    list_expiring_pantry_items,
)

EVALSET_PATH = Path(__file__).resolve().parent.parent / "eval" / "pantry_pal.evalset.json"


def test_evalset_json_structure_is_valid() -> None:
    payload = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
    assert payload["eval_set_id"] == "pantry_pal_core_v1"
    cases = payload["eval_cases"]
    assert len(cases) >= 5
    for case in cases:
        assert case["eval_case_id"]
        assert case["user_prompt"]
        assert case["expected_tool_calls"]
        assert case["expected_criteria"]


def test_golden_cases_tool_behavior_matches_expectations(isolated_repo) -> None:
    # Case 1: expiring items within 3 days
    expiring = list_expiring_pantry_items(within_days=3)
    expiring_names = {item["name"] for item in expiring["data"]["items"]}
    assert {"spinach", "chicken breast", "milk"}.issubset(expiring_names)

    # Case 2: allergen-safe zero-waste recipes
    recipes = find_matching_recipes()
    assert all("peanut" not in r["title"].lower() for r in recipes["data"]["recipes"])

    # Case 3: budget lookup matches exact catalog subtotal
    budget_check = search_grocery_catalog_by_budget(["broccoli", "cheddar cheese", "red lentils"])
    assert budget_check["data"]["estimated_subtotal_usd"] == 9.40
    assert budget_check["data"]["within_budget"] is True

    # Case 5: insufficient stock guided error
    err = consume_pantry_ingredient("eggs", 20)
    assert err["status"] == "error"
    assert err["error_code"] == "INSUFFICIENT_STOCK"
    assert SimpleNamespace(error=err).error["data"]["available"] == 8.0
