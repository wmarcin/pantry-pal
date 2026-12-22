"""Shared pytest fixtures for isolated SQLite testing."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from pantry_pal.db import PantryRepository, set_repository


@pytest.fixture()
def isolated_repo(tmp_path: Path) -> Iterator[PantryRepository]:
    """Provide a freshly seeded SQLite repository isolated per test."""
    repo = PantryRepository(tmp_path / "test_pantry.db")
    repo.seed_sample_data_if_empty()
    set_repository(repo)
    try:
        yield repo
    finally:
        set_repository(None)
