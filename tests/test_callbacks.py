"""Unit tests for domain guardrails and structured JSON intent/outcome logging."""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace

from pantry_pal.callbacks import after_tool_callback, before_tool_callback
from pantry_pal.logging_utils import JsonLogFormatter


class _CaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.setFormatter(JsonLogFormatter())

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def _fake_context(agent_name: str = "grocery_shopper_agent") -> SimpleNamespace:
    return SimpleNamespace(agent_name=agent_name, state={})


def test_allergen_guardrail_blocks_peanut_meal_plan(isolated_repo) -> None:
    tool = SimpleNamespace(name="save_weekly_meal_plan")
    args = {
        "week_label": "2026-W52",
        "meals": [
            {
                "day": "Tuesday",
                "meal_name": "Spicy Peanut Noodles",
                "ingredients": ["pasta", "peanut butter", "garlic"],
            }
        ],
    }

    blocked = before_tool_callback(tool=tool, args=args, tool_context=_fake_context("meal_planner_agent"))
    assert blocked is not None
    assert blocked["status"] == "blocked"
    assert blocked["error_code"] == "ALLERGEN_POLICY_VIOLATION"
    assert "recovery_hint" in blocked


def test_allergen_guardrail_blocks_peanut_grocery_order(isolated_repo) -> None:
    tool = SimpleNamespace(name="place_mock_grocery_order")
    args = {"items": [{"sku": "SKU-PEANUT-BUTTER", "quantity": 1}]}

    blocked = before_tool_callback(tool=tool, args=args, tool_context=_fake_context())
    assert blocked is not None
    assert blocked["status"] == "blocked"
    assert blocked["error_code"] == "ALLERGEN_POLICY_VIOLATION"


def test_budget_guardrail_blocks_order_exceeding_weekly_cap(isolated_repo) -> None:
    tool = SimpleNamespace(name="place_mock_grocery_order")
    # Default seeded weekly budget is $95.00; 2x $64.00 = $128.00
    args = {"items": [{"sku": "SKU-PREMIUM-STEAK", "quantity": 2}]}

    blocked = before_tool_callback(tool=tool, args=args, tool_context=_fake_context())
    assert blocked is not None
    assert blocked["status"] == "blocked"
    assert blocked["error_code"] == "BUDGET_CAP_EXCEEDED"
    assert "$128.00" in blocked["message"]


def test_callbacks_emit_structured_json_intent_and_outcome_logs(isolated_repo) -> None:
    callback_logger = logging.getLogger("pantry_pal.callbacks")
    capture = _CaptureHandler()
    callback_logger.addHandler(capture)
    try:
        tool = SimpleNamespace(name="list_expiring_pantry_items")
        ctx = _fake_context("pantry_coordinator")
        args = {"within_days": 3}

        assert before_tool_callback(tool=tool, args=args, tool_context=ctx) is None
        assert (
            after_tool_callback(
                tool=tool,
                args=args,
                tool_context=ctx,
                tool_response={"status": "ok", "data": {"count": 3}},
            )
            is None
        )
    finally:
        callback_logger.removeHandler(capture)

    parsed = [json.loads(line) for line in capture.lines]
    events = [entry.get("event") for entry in parsed]
    assert "tool_intent" in events
    assert "tool_outcome" in events

    intent_log = next(entry for entry in parsed if entry.get("event") == "tool_intent")
    outcome_log = next(entry for entry in parsed if entry.get("event") == "tool_outcome")
    assert intent_log["tool_name"] == "list_expiring_pantry_items"
    assert outcome_log["outcome_status"] == "ok"
    assert isinstance(outcome_log["duration_ms"], float)
