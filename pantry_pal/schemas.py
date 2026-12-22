"""Explicit Pydantic schemas for tool input validation and structured responses."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

UnitType = Literal["g", "kg", "ml", "l", "pcs", "pack", "can", "bunch"]
CategoryType = Literal["produce", "dairy", "protein", "grains", "pantry", "frozen", "other"]
DietStyleType = Literal["omnivore", "vegetarian", "vegan", "pescatarian", "flexitarian"]
ToolStatus = Literal["ok", "error", "blocked", "awaiting_confirmation"]


class PantryItemInput(BaseModel):
    """Schema for adding or updating an item in the household pantry."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=80, description="Normalized ingredient name.")
    quantity: float = Field(..., gt=0, le=10000, description="Positive quantity amount.")
    unit: UnitType = Field(..., description="Standard measurement unit.")
    expires_in_days: int = Field(..., ge=0, le=3650, description="Days until expiration.")
    category: CategoryType = Field(default="other", description="Pantry storage category.")

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if len(cleaned) < 2:
            raise ValueError("Ingredient name must contain at least 2 non-whitespace characters.")
        return cleaned


class ConsumeIngredientInput(BaseModel):
    """Schema for deducting a cooked or used ingredient from pantry stock."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=80)
    quantity: float = Field(..., gt=0, le=10000)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip().lower()


class DietaryProfileInput(BaseModel):
    """Schema for household dietary preferences, allergens, and weekly grocery budget."""

    model_config = ConfigDict(extra="forbid")

    household_size: int = Field(..., ge=1, le=12)
    weekly_budget_usd: float = Field(..., gt=0, le=2000)
    diet_style: DietStyleType = Field(default="omnivore")
    allergens: list[str] = Field(default_factory=list, max_length=20)
    disliked_ingredients: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("allergens", "disliked_ingredients")
    @classmethod
    def normalize_list(cls, items: list[str]) -> list[str]:
        return sorted({item.strip().lower() for item in items if item and item.strip()})


class PlannedMeal(BaseModel):
    """Single meal entry inside a weekly meal plan."""

    model_config = ConfigDict(extra="forbid")

    day: str = Field(..., min_length=3, max_length=20)
    meal_name: str = Field(..., min_length=2, max_length=120)
    ingredients: list[str] = Field(..., min_length=1, max_length=30)

    @field_validator("ingredients")
    @classmethod
    def normalize_ingredients(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip().lower() for item in items if item and item.strip()]
        if not cleaned:
            raise ValueError("Each meal must list at least one non-empty ingredient.")
        return cleaned


class MealPlanInput(BaseModel):
    """Schema for persisting a generated weekly meal plan."""

    model_config = ConfigDict(extra="forbid")

    week_label: str = Field(..., min_length=3, max_length=40, description="e.g., 2026-W52")
    meals: list[PlannedMeal] = Field(..., min_length=1, max_length=21)
    estimated_extra_cost_usd: float = Field(default=0.0, ge=0, le=2000)


class GroceryOrderItemInput(BaseModel):
    """Single line item for a mock grocery checkout request."""

    model_config = ConfigDict(extra="forbid")

    sku: str = Field(..., min_length=3, max_length=40)
    quantity: int = Field(..., ge=1, le=20)

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        return value.strip().upper()


class GroceryOrderInput(BaseModel):
    """Schema for submitting a mock grocery order."""

    model_config = ConfigDict(extra="forbid")

    items: list[GroceryOrderItemInput] = Field(..., min_length=1, max_length=30)
    notes: str = Field(default="", max_length=200)


class ToolResponse(BaseModel):
    """Consistent structured envelope returned by all tools."""

    status: ToolStatus
    data: dict[str, Any] | None = None
    error_code: str | None = None
    message: str | None = None
    recovery_hint: str | None = None


def ok_response(data: dict[str, Any], message: str | None = None) -> dict[str, Any]:
    """Build a validated success response dictionary."""
    return ToolResponse(status="ok", data=data, message=message).model_dump(exclude_none=True)


def error_response(
    error_code: str,
    message: str,
    recovery_hint: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a guided error response instructing the LLM how to recover."""
    return ToolResponse(
        status="error",
        error_code=error_code,
        message=message,
        recovery_hint=recovery_hint,
        data=data,
    ).model_dump(exclude_none=True)


def validation_error_response(exc: ValidationError, recovery_hint: str) -> dict[str, Any]:
    """Convert Pydantic validation failures into actionable recovery feedback."""
    issues = [
        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
        for err in exc.errors()
    ]
    return error_response(
        error_code="INVALID_INPUT_SCHEMA",
        message="; ".join(issues),
        recovery_hint=recovery_hint,
    )
