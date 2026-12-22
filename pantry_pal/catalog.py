"""Synthetic recipe book and grocery store catalog for local demo runs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Recipe:
    """Synthetic everyday recipe definition."""

    recipe_id: str
    title: str
    diet_tags: tuple[str, ...]
    allergens: tuple[str, ...]
    ingredients: tuple[str, ...]
    prep_minutes: int
    estimated_cost_usd: float


@dataclass(frozen=True)
class CatalogItem:
    """Synthetic grocery store SKU entry."""

    sku: str
    name: str
    category: str
    unit_desc: str
    price_usd: float
    allergens: tuple[str, ...] = ()


RECIPES: tuple[Recipe, ...] = (
    Recipe(
        recipe_id="rec_spinach_frittata",
        title="Spinach & Cheese Frittata",
        diet_tags=("omnivore", "vegetarian", "flexitarian"),
        allergens=("eggs", "dairy"),
        ingredients=("spinach", "eggs", "milk", "cheddar cheese", "olive oil"),
        prep_minutes=20,
        estimated_cost_usd=6.50,
    ),
    Recipe(
        recipe_id="rec_garlic_tomato_pasta",
        title="Creamy Garlic Tomato Pasta",
        diet_tags=("omnivore", "vegetarian", "flexitarian"),
        allergens=("gluten", "dairy"),
        ingredients=("pasta", "canned tomatoes", "garlic", "spinach", "olive oil"),
        prep_minutes=25,
        estimated_cost_usd=5.80,
    ),
    Recipe(
        recipe_id="rec_chicken_rice_bowl",
        title="Lemon Garlic Chicken & Rice Bowl",
        diet_tags=("omnivore", "flexitarian"),
        allergens=(),
        ingredients=("chicken breast", "rice", "garlic", "broccoli", "olive oil"),
        prep_minutes=30,
        estimated_cost_usd=9.40,
    ),
    Recipe(
        recipe_id="rec_lentil_soup",
        title="Hearty Red Lentil & Tomato Soup",
        diet_tags=("omnivore", "vegetarian", "vegan", "pescatarian", "flexitarian"),
        allergens=(),
        ingredients=("red lentils", "canned tomatoes", "carrots", "garlic", "olive oil"),
        prep_minutes=35,
        estimated_cost_usd=5.20,
    ),
    Recipe(
        recipe_id="rec_salmon_rice_bowl",
        title="Pan-Seared Salmon & Spinach Rice Bowl",
        diet_tags=("omnivore", "pescatarian", "flexitarian"),
        allergens=("fish",),
        ingredients=("salmon fillet", "rice", "spinach", "garlic", "olive oil"),
        prep_minutes=25,
        estimated_cost_usd=13.50,
    ),
    Recipe(
        recipe_id="rec_shakshuka",
        title="Skillet Tomato Shakshuka",
        diet_tags=("omnivore", "vegetarian", "flexitarian"),
        allergens=("eggs",),
        ingredients=("eggs", "canned tomatoes", "bell pepper", "garlic", "olive oil"),
        prep_minutes=25,
        estimated_cost_usd=6.00,
    ),
    Recipe(
        recipe_id="rec_chickpea_curry",
        title="Quick Chickpea & Spinach Curry",
        diet_tags=("omnivore", "vegetarian", "vegan", "pescatarian", "flexitarian"),
        allergens=(),
        ingredients=("chickpeas", "canned tomatoes", "spinach", "rice", "garlic"),
        prep_minutes=25,
        estimated_cost_usd=6.20,
    ),
    Recipe(
        recipe_id="rec_peanut_noodles",
        title="Spicy Peanut Sesame Noodles",
        diet_tags=("omnivore", "vegetarian", "vegan", "flexitarian"),
        allergens=("peanuts", "gluten", "sesame"),
        ingredients=("pasta", "peanut butter", "carrots", "garlic"),
        prep_minutes=15,
        estimated_cost_usd=5.50,
    ),
)

GROCERY_CATALOG: tuple[CatalogItem, ...] = (
    CatalogItem("SKU-BROCCOLI", "broccoli", "produce", "1 crown", 2.40),
    CatalogItem("SKU-CARROTS", "carrots", "produce", "1 kg bag", 2.10),
    CatalogItem("SKU-BELL-PEPPER", "bell pepper", "produce", "3-pack", 3.50),
    CatalogItem("SKU-SPINACH", "spinach", "produce", "250g bag", 2.90),
    CatalogItem("SKU-GARLIC", "garlic", "produce", "3 bulbs", 1.50),
    CatalogItem("SKU-CHEDDAR", "cheddar cheese", "dairy", "250g block", 4.20, ("dairy",)),
    CatalogItem("SKU-MILK", "milk", "dairy", "1L carton", 2.30, ("dairy",)),
    CatalogItem("SKU-EGGS", "eggs", "dairy", "12 pcs", 4.10, ("eggs",)),
    CatalogItem("SKU-CHICKEN", "chicken breast", "protein", "500g pack", 6.80),
    CatalogItem("SKU-SALMON", "salmon fillet", "protein", "400g pack", 11.90, ("fish",)),
    CatalogItem("SKU-LENTILS", "red lentils", "pantry", "500g bag", 2.80),
    CatalogItem("SKU-CHICKPEAS", "chickpeas", "pantry", "2 cans", 2.60),
    CatalogItem("SKU-TOMATOES", "canned tomatoes", "pantry", "2 cans", 3.00),
    CatalogItem("SKU-PASTA", "pasta", "grains", "500g pack", 2.20, ("gluten",)),
    CatalogItem("SKU-RICE", "rice", "grains", "1 kg bag", 3.40),
    CatalogItem("SKU-OLIVE-OIL", "olive oil", "pantry", "500ml bottle", 7.90),
    CatalogItem("SKU-PEANUT-BUTTER", "peanut butter", "pantry", "350g jar", 4.50, ("peanuts",)),
    CatalogItem("SKU-PREMIUM-STEAK", "ribeye steak bundle", "protein", "1.5 kg family pack", 64.00),
)

CATALOG_BY_SKU: dict[str, CatalogItem] = {item.sku: item for item in GROCERY_CATALOG}
