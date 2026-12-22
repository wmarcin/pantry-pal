"""Tools for budget-aware grocery lookup and Human-in-the-Loop mock order placement."""

from __future__ import annotations

import uuid
from typing import Any

from google.adk.tools import ToolContext
from pydantic import ValidationError

from pantry_pal.catalog import CATALOG_BY_SKU, GROCERY_CATALOG
from pantry_pal.db import get_repository
from pantry_pal.schemas import (
    GroceryOrderInput,
    error_response,
    ok_response,
    validation_error_response,
)


def search_grocery_catalog_by_budget(
    ingredient_queries: list[str],
    max_total_usd: float | None = None,
) -> dict[str, Any]:
    """Look up prices and SKUs in the synthetic grocery store and check weekly budget fit.

    Automatically flags any matching item that conflicts with household allergens.

    Args:
        ingredient_queries: List of ingredient names to look up (e.g., ['broccoli', 'cheddar cheese']).
        max_total_usd: Optional custom budget cap in USD. If omitted, uses the household's
            saved weekly_budget_usd from SQLite.

    Returns:
        Matched catalog SKUs with unit prices, missing queries, allergen warnings, and
        estimated subtotal vs. budget headroom.
    """
    if not isinstance(ingredient_queries, list) or not ingredient_queries:
        return error_response(
            error_code="EMPTY_SEARCH_QUERY",
            message="ingredient_queries must be a non-empty list of ingredient names.",
            recovery_hint="Pass at least one missing ingredient name, e.g. ['broccoli', 'red lentils'].",
        )

    profile = get_repository().get_dietary_profile()
    budget_cap = float(max_total_usd) if max_total_usd is not None else float(profile["weekly_budget_usd"])
    if budget_cap <= 0:
        return error_response(
            error_code="INVALID_BUDGET",
            message=f"max_total_usd must be positive, got {budget_cap}.",
            recovery_hint="Pass a positive budget limit or omit max_total_usd to use the household profile budget.",
        )

    allergens = set(profile["allergens"])
    matched: list[dict[str, Any]] = []
    unmatched: list[str] = []
    allergen_warnings: list[str] = []
    subtotal = 0.0

    for raw_query in ingredient_queries:
        query = str(raw_query).strip().lower()
        if not query:
            continue
        found = next(
            (item for item in GROCERY_CATALOG if query in item.name or item.name in query),
            None,
        )
        if found is None:
            unmatched.append(query)
            continue

        item_conflicts = sorted(allergens.intersection(found.allergens))
        if item_conflicts:
            allergen_warnings.append(
                f"{found.name} ({found.sku}) contains household allergen(s): {', '.join(item_conflicts)}"
            )

        subtotal += found.price_usd
        matched.append(
            {
                "sku": found.sku,
                "name": found.name,
                "unit_desc": found.unit_desc,
                "price_usd": found.price_usd,
                "allergens": list(found.allergens),
            }
        )

    subtotal = round(subtotal, 2)
    within_budget = subtotal <= budget_cap

    return ok_response(
        data={
            "matched_items": matched,
            "unmatched_queries": unmatched,
            "allergen_warnings": allergen_warnings,
            "estimated_subtotal_usd": subtotal,
            "budget_cap_usd": budget_cap,
            "within_budget": within_budget,
            "remaining_budget_usd": round(budget_cap - subtotal, 2),
        }
    )


def place_mock_grocery_order(
    items: list[dict[str, Any]],
    tool_context: ToolContext,
    notes: str = "",
) -> dict[str, Any]:
    """Submit a synthetic grocery order after explicit human confirmation (Human-in-the-Loop).

    This is a high-stakes mock checkout action. On first call without user approval,
    execution pauses via ADK ToolContext.request_confirmation() so the user can review
    the exact items and total cost before confirming.

    Args:
        items: Non-empty list of objects with 'sku' (e.g. 'SKU-BROCCOLI') and 'quantity' (1..20).
        tool_context: ADK runtime tool context used to request and verify human approval.
        notes: Optional short delivery or substitution note (max 200 chars).

    Returns:
        Either an 'awaiting_confirmation' pause envelope, a cancellation notice,
        a confirmed mock order receipt, or a guided validation error.
    """
    try:
        validated = GroceryOrderInput(items=items, notes=notes)  # type: ignore[arg-type]
    except ValidationError as exc:
        return validation_error_response(
            exc,
            recovery_hint=(
                "Provide items as [{'sku': 'SKU-...', 'quantity': 1}]. "
                "Call search_grocery_catalog_by_budget() first to obtain valid SKUs."
            ),
        )

    resolved_items: list[dict[str, Any]] = []
    unknown_skus: list[str] = []
    total_usd = 0.0

    for entry in validated.items:
        catalog_item = CATALOG_BY_SKU.get(entry.sku)
        if catalog_item is None:
            unknown_skus.append(entry.sku)
            continue
        line_total = round(catalog_item.price_usd * entry.quantity, 2)
        total_usd += line_total
        resolved_items.append(
            {
                "sku": catalog_item.sku,
                "name": catalog_item.name,
                "unit_desc": catalog_item.unit_desc,
                "quantity": entry.quantity,
                "unit_price_usd": catalog_item.price_usd,
                "line_total_usd": line_total,
            }
        )

    if unknown_skus:
        return error_response(
            error_code="UNKNOWN_SKU",
            message=f"Unknown catalog SKU(s): {', '.join(unknown_skus)}.",
            recovery_hint="Call search_grocery_catalog_by_budget() to look up valid SKU codes before ordering.",
        )

    total_usd = round(total_usd, 2)
    confirmation = getattr(tool_context, "tool_confirmation", None)

    if confirmation is None:
        item_summary = ", ".join(
            f"{item['quantity']}x {item['name']} (${item['line_total_usd']:.2f})"
            for item in resolved_items
        )
        tool_context.request_confirmation(
            hint=(
                f"Confirm mock grocery order totaling ${total_usd:.2f}: {item_summary}. "
                "Approve to place order or reject to cancel."
            ),
            payload={
                "items": resolved_items,
                "total_usd": total_usd,
                "notes": validated.notes,
            },
        )
        return {
            "status": "awaiting_confirmation",
            "message": f"Human confirmation required before placing mock grocery order (${total_usd:.2f}).",
            "data": {
                "items": resolved_items,
                "total_usd": total_usd,
                "notes": validated.notes,
            },
        }

    if not getattr(confirmation, "confirmed", False):
        return ok_response(
            data={"order_cancelled": True, "total_usd": total_usd},
            message="Mock grocery order was cancelled by the user.",
        )

    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    receipt = get_repository().create_grocery_order(
        order_id=order_id,
        items=resolved_items,
        total_usd=total_usd,
        notes=validated.notes,
    )
    return ok_response(
        data={"order": receipt},
        message=f"Mock grocery order {order_id} confirmed for ${total_usd:.2f}.",
    )
