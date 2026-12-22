"""Interactive local CLI runner for PantryPal backed by SQLite session persistence."""

from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.genai import types

from pantry_pal.agent import app
from pantry_pal.config import settings, validate_runtime_credentials
from pantry_pal.db import get_repository
from pantry_pal.logging_utils import get_logger

logger = get_logger("pantry_pal.cli")


def _extract_confirmation_request(event: Any) -> dict[str, Any] | None:
    """Detect an ADK human-in-the-loop confirmation call inside a runner event."""
    content = getattr(event, "content", None)
    if not content or not getattr(content, "parts", None):
        return None
    for part in content.parts:
        fn_call = getattr(part, "function_call", None)
        if fn_call and fn_call.name == "adk_request_confirmation":
            return {
                "id": fn_call.id,
                "args": dict(fn_call.args or {}),
            }
    return None


def _extract_text(event: Any) -> str:
    """Extract concatenated text parts from a model response event."""
    content = getattr(event, "content", None)
    if not content or not getattr(content, "parts", None):
        return ""
    texts = [part.text for part in content.parts if getattr(part, "text", None)]
    return "\n".join(texts).strip()


async def _run_turn(
    runner: Runner,
    user_id: str,
    session_id: str,
    message: types.Content,
) -> dict[str, Any] | None:
    """Execute one runner turn, printing agent replies and returning any pending HITL request."""
    pending_confirmation: dict[str, Any] | None = None
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
    ):
        confirmation = _extract_confirmation_request(event)
        if confirmation is not None:
            pending_confirmation = confirmation

        text = _extract_text(event)
        if text and event.is_final_response():
            print(f"\nPantryPal> {text}\n")

    return pending_confirmation


async def run_chat_loop(user_id: str, session_id: str) -> None:
    """Start an interactive session with persistent SQLite session history and HITL prompts."""
    settings.ensure_data_dir()
    get_repository()

    session_service = DatabaseSessionService(db_url=settings.session_db_url)
    runner = Runner(
        app=app,
        session_service=session_service,
        auto_create_session=True,
    )

    logger.info(
        "CLI session initialized",
        extra={
            "event": "session_start",
            "user_id": user_id,
            "session_id": session_id,
            "fast_model": settings.fast_model,
            "reasoning_model": settings.reasoning_model,
        },
    )
    print(f"PantryPal CLI (session: {session_id}). Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            user_text = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit"}:
            print("Goodbye!")
            break

        message = types.Content(role="user", parts=[types.Part(text=user_text)])
        pending = await _run_turn(runner, user_id, session_id, message)

        while pending is not None:
            args = pending.get("args", {})
            tool_conf = args.get("toolConfirmation", args)
            print("\n[Human Confirmation Required]")
            print(json.dumps(tool_conf, indent=2, default=str))
            decision = input("Approve this action? [y/N]: ").strip().lower()
            confirmed = decision in {"y", "yes"}

            confirmation_msg = types.Content(
                role="user",
                parts=[
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=pending["id"],
                            name="adk_request_confirmation",
                            response={"confirmed": confirmed},
                        )
                    )
                ],
            )
            pending = await _run_turn(runner, user_id, session_id, confirmation_msg)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run PantryPal interactive CLI.")
    parser.add_argument("--user-id", default="home_user", help="Household user identifier.")
    parser.add_argument("--session-id", default="weekly_session", help="Persistent session ID.")
    parser.add_argument(
        "--seed-only",
        action="store_true",
        help="Initialize and seed the local SQLite pantry database without starting chat.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.seed_only:
        repo = get_repository()
        items = repo.list_expiring_items(within_days=3650)
        print(f"Initialized pantry database at {settings.pantry_db_path} with {len(items)} items.")
        return

    validate_runtime_credentials()
    asyncio.run(run_chat_loop(user_id=args.user_id, session_id=args.session_id))


if __name__ == "__main__":
    main()
