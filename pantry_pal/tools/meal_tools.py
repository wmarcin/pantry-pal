"""Tools for zero-waste recipe matching and weekly meal plan persistence."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from pantry_pal.catalog import RECIPES
from pantry_pal.db import get_repository
from pantry_pal.schemas import (
    MealPlanInput,
    error_response,
    ok_response,
    validation_error_response,
)


def find_matching_recipes(
    max_prep_minutes: int = 45,
    prioritize_expiring_days: int = 4,
) -> dict[str, Any]:
    """Find safe recipes ranked by expiring pantry usage and current ingredient coverage.

    Automatically filters out recipes that conflict with the household's diet style,
    allergens, or disliked ingredients stored in SQLite.

    Args:
        max_prep_minutes: Upper limit on recipe preparation time in minutes (5 to 240).
        prioritize_expiring_days: Ingredients expiring within this many days receive
            priority weighting in ranking (0 to 30).

    Returns:
        Ranked list of safe recipes showing expiring ingredients used, pantry matches,
        missing ingredients to buy, prep time, and estimated cost.
    """
    if not isinstance(max_prep_minutes, int) or max_prep_minutes < 5 or max_prep_minutes > 240:
        return error_response(
            error_code="INVALID_PREP_TIME",
            message=f"max_prep_minutes must be between 5 and 240, got {max_prep_minutes!r}.",
            recovery_hint="Retry with a realistic cooking window such as 30 or 45 minutes.",
        )

    if (
        not isinstance(prioritize_expiring_days, int)
        or prioritize_expiring_days < 0
        or prioritize_expiring_days > 30
    ):
        return error_response(
            error_code="INVALID_EXPIRY_WINDOW",
            message=f"prioritize_expiring_days must be between 0 and 30, got {prioritize_expiring_days!r}.",
            recovery_hint="Retry with an integer between 1 and 7 days.",
        )

    repo = get_repository()
    profile = repo.get_dietary_profile()
    diet_style = profile["diet_style"]
    allergens = set(profile["allergens"])
    disliked = set(profile["disliked_ingredients"])

    all_pantry = {item["name"] for item in repo.list_expiring_items(within_days=3650)}
    expiring_soon = {
        item["name"] for item in repo.list_expiring_items(within_days=prioritize_expiring_days)
    }

    matches: list[dict[str, Any]] = []
    for recipe in RECIPES:
        if recipe.prep_minutes > max_prep_minutes:
            continue
        if diet_style not in recipe.diet_tags:
            continue
        if allergens.intersection(recipe.allergens):
            continue
        if disliked.intersection(recipe.ingredients):
            continue

        ingredients = set(recipe.ingredients)
        in_pantry = sorted(ingredients.intersection(all_pantry))
        expiring_used = sorted(ingredients.intersection(expiring_soon))
        missing = sorted(ingredients.difference(all_pantry))
        coverage_pct = round((len(in_pantry) / len(ingredients)) * 100)

        matches.append(
            {
                "recipe_id": recipe.recipe_id,
                "title": recipe.title,
                "prep_minutes": recipe.prep_minutes,
                "estimated_cost_usd": recipe.estimated_cost_usd,
                "expiring_ingredients_used": expiring_used,
                "pantry_ingredients_used": in_pantry,
                "missing_ingredients": missing,
                "pantry_coverage_pct": coverage_pct,
            }
        )

    matches.sort(
        key=lambda item: (
            len(item["expiring_ingredients_used"]),
            item["pantry_coverage_pct"],
            -item["estimated_cost_usd"],
        ),
        reverse=True,
    )

    if not matches:
        return error_response(
            error_code="NO_MATCHING_RECIPES",
            message="No recipes matched the current prep time and dietary constraints.",
            recovery_hint=(
                "Try increasing max_prep_minutes (e.g. 45) or checking "
                "get_household_dietary_profile() to verify dietary restrictions."
            ),
        )

    return ok_response(
        data={
            "diet_style": diet_style,
            "excluded_allergens": sorted(allergens),
            "expiring_soon": sorted(expiring_soon),
            "recipes": matches,
        }
    )


def save_weekly_meal_plan(
    week_label: str,
    meals: list[dict[str, Any]],
    estimated_extra_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Persist a structured weekly meal plan to SQLite after reviewing constraints.

    Args:
        week_label: Short identifier for the week (e.g., '2026-W52' or 'Next Week').
        meals: List of meal objects, each containing 'day', 'meal_name', and
            non-empty list of 'ingredients'.
        estimated_extra_cost_usd: Estimated grocery spend required for missing ingredients.

    Returns:
        Saved plan metadata (plan_id, meal_count, week_label) or a guided validation error.
    """
    try:
        validated = MealPlanInput(
            week_label=week_label,
            meals=meals,  # type: ignore[arg-type]
            estimated_extra_cost_usd=estimated_extra_cost_usd,
        )
    except ValidationError as exc:
        return validation_error_response(
            exc,
            recovery_hint=(
                "Pass a non-empty meals list where each item has 'day' (str), "
                "'meal_name' (str), and 'ingredients' (non-empty list of strings)."
            ),
        )

    saved = get_repository().save_meal_plan(
        week_label=validated.week_label,
        meals=[meal.model_dump() for meal in validated.meals],
        estimated_extra_cost_usd=validated.estimated_extra_cost_usd,
    )
    return ok_response(data={"meal_plan": saved}, message=f"Saved meal plan for '{validated.week_label}'.")
