"""Tools for managing household pantry stock and dietary preferences."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from pantry_pal.db import InsufficientStockError, ItemNotFoundError, get_repository
from pantry_pal.schemas import (
    CategoryType,
    ConsumeIngredientInput,
    DietaryProfileInput,
    DietStyleType,
    PantryItemInput,
    UnitType,
    error_response,
    ok_response,
    validation_error_response,
)


def list_expiring_pantry_items(within_days: int = 7) -> dict[str, Any]:
    """List pantry ingredients expiring within a given number of days, ordered soonest first.

    Use this tool to inspect current stock and identify ingredients that should be cooked
    soon to avoid food waste. Pass a large value (e.g., 365) to view the full pantry.

    Args:
        within_days: Maximum days until expiration to include (between 0 and 3650).
            Defaults to 7 days.

    Returns:
        A structured response containing matching pantry items (name, quantity, unit,
        category, expires_on, days_left) and the total count.
    """
    if not isinstance(within_days, int) or within_days < 0 or within_days > 3650:
        return error_response(
            error_code="INVALID_DAYS_RANGE",
            message=f"within_days must be an integer between 0 and 3650, got {within_days!r}.",
            recovery_hint="Retry with an integer such as 5 for urgent items or 365 for full inventory.",
        )

    items = get_repository().list_expiring_items(within_days=within_days)
    return ok_response(
        data={
            "within_days": within_days,
            "count": len(items),
            "items": items,
        }
    )


def upsert_pantry_item(
    name: str,
    quantity: float,
    unit: UnitType,
    expires_in_days: int,
    category: CategoryType = "other",
) -> dict[str, Any]:
    """Add a new ingredient to the household pantry or replace its current quantity and expiry.

    Args:
        name: Common ingredient name (e.g., 'spinach', 'milk', 'chicken breast').
        quantity: Positive numeric quantity on hand.
        unit: Standard unit, one of: g, kg, ml, l, pcs, pack, can, bunch.
        expires_in_days: Whole days remaining until the item expires (0 to 3650).
        category: Storage category, one of: produce, dairy, protein, grains, pantry, frozen, other.

    Returns:
        Structured confirmation with the stored pantry item record, or a guided validation error.
    """
    try:
        validated = PantryItemInput(
            name=name,
            quantity=quantity,
            unit=unit,  # type: ignore[arg-type]
            expires_in_days=expires_in_days,
            category=category,  # type: ignore[arg-type]
        )
    except ValidationError as exc:
        return validation_error_response(
            exc,
            recovery_hint=(
                "Use a positive quantity, expires_in_days >= 0, unit in "
                "[g, kg, ml, l, pcs, pack, can, bunch], and category in "
                "[produce, dairy, protein, grains, pantry, frozen, other]."
            ),
        )

    saved = get_repository().upsert_item(
        name=validated.name,
        quantity=validated.quantity,
        unit=validated.unit,
        category=validated.category,
        expires_in_days=validated.expires_in_days,
    )
    return ok_response(data={"item": saved}, message=f"Saved '{validated.name}' to pantry.")


def consume_pantry_ingredient(name: str, quantity: float) -> dict[str, Any]:
    """Deduct a used or cooked amount of an ingredient from household pantry stock.

    Automatically removes the item if remaining stock reaches zero.

    Args:
        name: Exact ingredient name currently stored in the pantry.
        quantity: Positive quantity consumed (using the item's existing unit).

    Returns:
        Remaining stock details, or a guided error listing available pantry items or stock limits.
    """
    try:
        validated = ConsumeIngredientInput(name=name, quantity=quantity)
    except ValidationError as exc:
        return validation_error_response(
            exc,
            recovery_hint="Provide a valid ingredient name and a positive numeric quantity.",
        )

    repo = get_repository()
    try:
        result = repo.consume_item(validated.name, validated.quantity)
    except ItemNotFoundError as exc:
        available_names = repo.list_all_item_names()
        return error_response(
            error_code="ITEM_NOT_FOUND",
            message=str(exc),
            recovery_hint=(
                f"Pick one of the existing pantry items ({', '.join(available_names) or 'none'}) "
                "or call list_expiring_pantry_items(within_days=365) first."
            ),
        )
    except InsufficientStockError as exc:
        return error_response(
            error_code="INSUFFICIENT_STOCK",
            message=str(exc),
            recovery_hint=(
                f"Retry consume_pantry_ingredient with quantity <= {exc.available} {exc.unit}, "
                "or confirm with the user if the entire remaining stock was used."
            ),
            data={"available": exc.available, "unit": exc.unit},
        )

    return ok_response(data=result, message=f"Deducted {validated.quantity} of '{validated.name}'.")


def get_household_dietary_profile() -> dict[str, Any]:
    """Retrieve the household's saved dietary style, allergens, disliked foods, and weekly budget.

    Call this before recommending recipes, creating meal plans, or estimating grocery costs.

    Returns:
        Structured dictionary containing household_size, weekly_budget_usd, diet_style,
        allergens, and disliked_ingredients.
    """
    profile = get_repository().get_dietary_profile()
    return ok_response(data={"profile": profile})


def save_household_dietary_profile(
    household_size: int,
    weekly_budget_usd: float,
    diet_style: DietStyleType = "omnivore",
    allergens: list[str] | None = None,
    disliked_ingredients: list[str] | None = None,
) -> dict[str, Any]:
    """Update and persist the household's dietary constraints and weekly grocery budget.

    Args:
        household_size: Number of people eating at home (1 to 12).
        weekly_budget_usd: Maximum weekly grocery spend in USD (positive, up to 2000).
        diet_style: Dietary preference, one of: omnivore, vegetarian, vegan, pescatarian, flexitarian.
        allergens: Optional list of allergens to strictly avoid (e.g., ['peanuts', 'dairy']).
        disliked_ingredients: Optional list of ingredients to exclude from meal ideas.

    Returns:
        The persisted dietary profile or a guided schema validation error.
    """
    try:
        validated = DietaryProfileInput(
            household_size=household_size,
            weekly_budget_usd=weekly_budget_usd,
            diet_style=diet_style,  # type: ignore[arg-type]
            allergens=allergens or [],
            disliked_ingredients=disliked_ingredients or [],
        )
    except ValidationError as exc:
        return validation_error_response(
            exc,
            recovery_hint=(
                "Ensure household_size is 1..12, weekly_budget_usd > 0, and diet_style is one of "
                "[omnivore, vegetarian, vegan, pescatarian, flexitarian]."
            ),
        )

    saved = get_repository().save_dietary_profile(
        household_size=validated.household_size,
        weekly_budget_usd=validated.weekly_budget_usd,
        diet_style=validated.diet_style,
        allergens=validated.allergens,
        disliked_ingredients=validated.disliked_ingredients,
    )
    return ok_response(data={"profile": saved}, message="Household dietary profile updated.")
