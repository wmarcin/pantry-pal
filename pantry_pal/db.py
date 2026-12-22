"""SQLite persistence layer for pantry stock, dietary preferences, meal plans, and orders."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from pantry_pal.config import settings


class PantryError(Exception):
    """Base domain exception for pantry repository operations."""


class ItemNotFoundError(PantryError):
    """Raised when an expected pantry item does not exist."""


class InsufficientStockError(PantryError):
    """Raised when attempting to consume more than currently in stock."""

    def __init__(self, name: str, available: float, requested: float, unit: str) -> None:
        self.name = name
        self.available = available
        self.requested = requested
        self.unit = unit
        super().__init__(
            f"Requested {requested} {unit} of '{name}', but only {available} {unit} available."
        )


class PantryRepository:
    """Thread-safe-per-call SQLite store for household pantry and meal state."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create required SQLite tables if they do not exist."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pantry_items (
                    name TEXT PRIMARY KEY,
                    quantity REAL NOT NULL,
                    unit TEXT NOT NULL,
                    category TEXT NOT NULL,
                    expires_on TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dietary_profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    household_size INTEGER NOT NULL,
                    weekly_budget_usd REAL NOT NULL,
                    diet_style TEXT NOT NULL,
                    allergens_json TEXT NOT NULL,
                    disliked_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS meal_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    week_label TEXT NOT NULL,
                    meals_json TEXT NOT NULL,
                    estimated_extra_cost_usd REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS grocery_orders (
                    order_id TEXT PRIMARY KEY,
                    items_json TEXT NOT NULL,
                    total_usd REAL NOT NULL,
                    notes TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def seed_sample_data_if_empty(self) -> None:
        """Populate realistic synthetic demo data on first run."""
        with self._connect() as conn:
            item_count = conn.execute("SELECT COUNT(*) FROM pantry_items").fetchone()[0]
            if item_count == 0:
                today = date.today()
                now_iso = _utc_now_iso()
                sample_items = [
                    ("spinach", 250.0, "g", "produce", (today + timedelta(days=2)).isoformat(), now_iso),
                    ("chicken breast", 500.0, "g", "protein", (today + timedelta(days=2)).isoformat(), now_iso),
                    ("milk", 1.0, "l", "dairy", (today + timedelta(days=3)).isoformat(), now_iso),
                    ("eggs", 8.0, "pcs", "dairy", (today + timedelta(days=10)).isoformat(), now_iso),
                    ("canned tomatoes", 2.0, "can", "pantry", (today + timedelta(days=180)).isoformat(), now_iso),
                    ("pasta", 500.0, "g", "grains", (today + timedelta(days=240)).isoformat(), now_iso),
                    ("rice", 1.0, "kg", "grains", (today + timedelta(days=300)).isoformat(), now_iso),
                    ("garlic", 4.0, "pcs", "produce", (today + timedelta(days=14)).isoformat(), now_iso),
                    ("olive oil", 500.0, "ml", "pantry", (today + timedelta(days=200)).isoformat(), now_iso),
                ]
                conn.executemany(
                    """
                    INSERT INTO pantry_items (name, quantity, unit, category, expires_on, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    sample_items,
                )

            profile_count = conn.execute("SELECT COUNT(*) FROM dietary_profile").fetchone()[0]
            if profile_count == 0:
                conn.execute(
                    """
                    INSERT INTO dietary_profile
                        (id, household_size, weekly_budget_usd, diet_style, allergens_json, disliked_json, updated_at)
                    VALUES (1, ?, ?, ?, ?, ?, ?)
                    """,
                    (2, 95.0, "omnivore", json.dumps(["peanuts"]), json.dumps([]), _utc_now_iso()),
                )

    def list_expiring_items(self, within_days: int = 7) -> list[dict[str, Any]]:
        """Return pantry items expiring within the specified number of days, soonest first."""
        cutoff = (date.today() + timedelta(days=within_days)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT name, quantity, unit, category, expires_on
                FROM pantry_items
                WHERE expires_on <= ?
                ORDER BY expires_on ASC, name ASC
                """,
                (cutoff,),
            ).fetchall()

        today = date.today()
        items: list[dict[str, Any]] = []
        for row in rows:
            exp_date = date.fromisoformat(row["expires_on"])
            items.append(
                {
                    "name": row["name"],
                    "quantity": row["quantity"],
                    "unit": row["unit"],
                    "category": row["category"],
                    "expires_on": row["expires_on"],
                    "days_left": (exp_date - today).days,
                }
            )
        return items

    def list_all_item_names(self) -> list[str]:
        """Return sorted list of all ingredient names currently in stock."""
        with self._connect() as conn:
            rows = conn.execute("SELECT name FROM pantry_items ORDER BY name ASC").fetchall()
        return [row["name"] for row in rows]

    def upsert_item(
        self,
        name: str,
        quantity: float,
        unit: str,
        category: str,
        expires_in_days: int,
    ) -> dict[str, Any]:
        """Insert a new pantry item or update an existing one."""
        expires_on = (date.today() + timedelta(days=expires_in_days)).isoformat()
        now_iso = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pantry_items (name, quantity, unit, category, expires_on, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    quantity = excluded.quantity,
                    unit = excluded.unit,
                    category = excluded.category,
                    expires_on = excluded.expires_on,
                    updated_at = excluded.updated_at
                """,
                (name, quantity, unit, category, expires_on, now_iso),
            )
        return {
            "name": name,
            "quantity": quantity,
            "unit": unit,
            "category": category,
            "expires_on": expires_on,
            "days_left": expires_in_days,
        }

    def consume_item(self, name: str, quantity: float) -> dict[str, Any]:
        """Deduct quantity from a pantry item, deleting it when depleted."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT name, quantity, unit, category, expires_on FROM pantry_items WHERE name = ?",
                (name,),
            ).fetchone()
            if row is None:
                raise ItemNotFoundError(f"Ingredient '{name}' is not in the pantry.")

            available = float(row["quantity"])
            if quantity > available:
                raise InsufficientStockError(name, available, quantity, row["unit"])

            remaining = round(available - quantity, 3)
            if remaining <= 0:
                conn.execute("DELETE FROM pantry_items WHERE name = ?", (name,))
            else:
                conn.execute(
                    "UPDATE pantry_items SET quantity = ?, updated_at = ? WHERE name = ?",
                    (remaining, _utc_now_iso(), name),
                )

        return {
            "name": name,
            "consumed": quantity,
            "remaining": remaining,
            "unit": row["unit"],
            "removed_from_pantry": remaining <= 0,
        }

    def get_dietary_profile(self) -> dict[str, Any]:
        """Fetch household dietary preferences and weekly budget."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT household_size, weekly_budget_usd, diet_style, allergens_json, disliked_json
                FROM dietary_profile
                WHERE id = 1
                """
            ).fetchone()
        if row is None:
            return {
                "household_size": 2,
                "weekly_budget_usd": 100.0,
                "diet_style": "omnivore",
                "allergens": [],
                "disliked_ingredients": [],
            }
        return {
            "household_size": row["household_size"],
            "weekly_budget_usd": row["weekly_budget_usd"],
            "diet_style": row["diet_style"],
            "allergens": json.loads(row["allergens_json"]),
            "disliked_ingredients": json.loads(row["disliked_json"]),
        }

    def save_dietary_profile(
        self,
        household_size: int,
        weekly_budget_usd: float,
        diet_style: str,
        allergens: list[str],
        disliked_ingredients: list[str],
    ) -> dict[str, Any]:
        """Persist updated household dietary constraints and budget."""
        now_iso = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO dietary_profile
                    (id, household_size, weekly_budget_usd, diet_style, allergens_json, disliked_json, updated_at)
                VALUES (1, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    household_size = excluded.household_size,
                    weekly_budget_usd = excluded.weekly_budget_usd,
                    diet_style = excluded.diet_style,
                    allergens_json = excluded.allergens_json,
                    disliked_json = excluded.disliked_json,
                    updated_at = excluded.updated_at
                """,
                (
                    household_size,
                    weekly_budget_usd,
                    diet_style,
                    json.dumps(allergens),
                    json.dumps(disliked_ingredients),
                    now_iso,
                ),
            )
        return self.get_dietary_profile()

    def save_meal_plan(
        self,
        week_label: str,
        meals: list[dict[str, Any]],
        estimated_extra_cost_usd: float,
    ) -> dict[str, Any]:
        """Store a confirmed weekly meal plan."""
        created_at = _utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO meal_plans (week_label, meals_json, estimated_extra_cost_usd, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (week_label, json.dumps(meals), estimated_extra_cost_usd, created_at),
            )
            plan_id = cursor.lastrowid
        return {
            "plan_id": plan_id,
            "week_label": week_label,
            "meal_count": len(meals),
            "estimated_extra_cost_usd": estimated_extra_cost_usd,
            "created_at": created_at,
        }

    def create_grocery_order(
        self,
        order_id: str,
        items: list[dict[str, Any]],
        total_usd: float,
        notes: str,
    ) -> dict[str, Any]:
        """Record a confirmed synthetic grocery order."""
        created_at = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO grocery_orders (order_id, items_json, total_usd, notes, status, created_at)
                VALUES (?, ?, ?, ?, 'confirmed', ?)
                """,
                (order_id, json.dumps(items), total_usd, notes, created_at),
            )
        return {
            "order_id": order_id,
            "items": items,
            "total_usd": total_usd,
            "notes": notes,
            "status": "confirmed",
            "created_at": created_at,
        }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


_repository: PantryRepository | None = None


def get_repository() -> PantryRepository:
    """Return the active PantryRepository singleton, initializing sample data on first use."""
    global _repository
    if _repository is None:
        settings.ensure_data_dir()
        _repository = PantryRepository(settings.pantry_db_path)
        _repository.seed_sample_data_if_empty()
    return _repository


def set_repository(repo: PantryRepository | None) -> None:
    """Override the active repository (primarily for isolated unit tests)."""
    global _repository
    _repository = repo
