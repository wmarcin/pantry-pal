"""Unit tests for pantry stock and household dietary profile tools."""

from __future__ import annotations

from pantry_pal.tools.pantry_tools import (
    consume_pantry_ingredient,
    get_household_dietary_profile,
    list_expiring_pantry_items,
    save_household_dietary_profile,
    upsert_pantry_item,
)


def test_list_expiring_pantry_items_returns_soonest_first(isolated_repo) -> None:
    result = list_expiring_pantry_items(within_days=3)
    assert result["status"] == "ok"
    names = [item["name"] for item in result["data"]["items"]]
    assert "spinach" in names
    assert "chicken breast" in names
    assert "milk" in names
    assert "rice" not in names


def test_list_expiring_pantry_items_guided_error_on_negative_days(isolated_repo) -> None:
    result = list_expiring_pantry_items(within_days=-2)
    assert result["status"] == "error"
    assert result["error_code"] == "INVALID_DAYS_RANGE"
    assert "recovery_hint" in result


def test_upsert_pantry_item_validates_schema_and_persists(isolated_repo) -> None:
    saved = upsert_pantry_item(
        name="  Greek Yogurt ",
        quantity=400,
        unit="g",
        expires_in_days=5,
        category="dairy",
    )
    assert saved["status"] == "ok"
    assert saved["data"]["item"]["name"] == "greek yogurt"

    bad = upsert_pantry_item(
        name="apple",
        quantity=-5,
        unit="buckets",
        expires_in_days=4,
    )
    assert bad["status"] == "error"
    assert bad["error_code"] == "INVALID_INPUT_SCHEMA"
    assert "unit" in bad["recovery_hint"]


def test_consume_pantry_ingredient_success_and_guided_errors(isolated_repo) -> None:
    partial = consume_pantry_ingredient(name="eggs", quantity=3)
    assert partial["status"] == "ok"
    assert partial["data"]["remaining"] == 5.0
    assert partial["data"]["removed_from_pantry"] is False

    too_many = consume_pantry_ingredient(name="eggs", quantity=20)
    assert too_many["status"] == "error"
    assert too_many["error_code"] == "INSUFFICIENT_STOCK"
    assert "5.0" in too_many["recovery_hint"]

    missing = consume_pantry_ingredient(name="truffle oil", quantity=1)
    assert missing["status"] == "error"
    assert missing["error_code"] == "ITEM_NOT_FOUND"
    assert "list_expiring_pantry_items" in missing["recovery_hint"]


def test_dietary_profile_roundtrip_and_validation(isolated_repo) -> None:
    initial = get_household_dietary_profile()
    assert initial["status"] == "ok"
    assert "peanuts" in initial["data"]["profile"]["allergens"]

    updated = save_household_dietary_profile(
        household_size=3,
        weekly_budget_usd=120.0,
        diet_style="vegetarian",
        allergens=["Peanuts", "Fish"],
        disliked_ingredients=["mushrooms"],
    )
    assert updated["status"] == "ok"
    profile = updated["data"]["profile"]
    assert profile["diet_style"] == "vegetarian"
    assert profile["allergens"] == ["fish", "peanuts"]

    bad = save_household_dietary_profile(
        household_size=0,
        weekly_budget_usd=-10,
        diet_style="unknown_diet",
    )
    assert bad["status"] == "error"
    assert bad["error_code"] == "INVALID_INPUT_SCHEMA"
