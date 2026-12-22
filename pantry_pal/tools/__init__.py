"""Tool registry for PantryPal agents."""

from pantry_pal.tools.grocery_tools import (
    place_mock_grocery_order,
    search_grocery_catalog_by_budget,
)
from pantry_pal.tools.meal_tools import find_matching_recipes, save_weekly_meal_plan
from pantry_pal.tools.pantry_tools import (
    consume_pantry_ingredient,
    get_household_dietary_profile,
    list_expiring_pantry_items,
    save_household_dietary_profile,
    upsert_pantry_item,
)

__all__ = [
    "consume_pantry_ingredient",
    "find_matching_recipes",
    "get_household_dietary_profile",
    "list_expiring_pantry_items",
    "place_mock_grocery_order",
    "save_household_dietary_profile",
    "save_weekly_meal_plan",
    "search_grocery_catalog_by_budget",
    "upsert_pantry_item",
]
