"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Application settings with strategic model routing defaults."""

    app_name: str = "pantry_pal"
    fast_model: str = os.getenv("PANTRY_FAST_MODEL", "gemini-2.5-flash")
    reasoning_model: str = os.getenv("PANTRY_REASONING_MODEL", "gemini-2.5-pro")
    pantry_db_path: Path = Path(os.getenv("PANTRY_DB_PATH", "data/pantry.db"))
    session_db_url: str = os.getenv(
        "PANTRY_SESSION_DB_URL",
        "sqlite+aiosqlite:///data/pantry_sessions.db",
    )
    log_level: str = os.getenv("PANTRY_LOG_LEVEL", "INFO")
    compaction_interval: int = int(os.getenv("PANTRY_COMPACTION_INTERVAL", "6"))
    compaction_overlap: int = int(os.getenv("PANTRY_COMPACTION_OVERLAP", "2"))

    def ensure_data_dir(self) -> None:
        """Create local data directory for SQLite files if needed."""
        self.pantry_db_path.parent.mkdir(parents=True, exist_ok=True)


def validate_runtime_credentials() -> None:
    """Fail fast with a clear message if no Gemini credentials are configured."""
    use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "FALSE").strip().upper() == "TRUE"
    if use_vertex:
        missing = [
            var
            for var in ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")
            if not os.getenv(var)
        ]
        if missing:
            raise EnvironmentError(
                f"Vertex AI mode is enabled, but missing environment variables: {', '.join(missing)}. "
                "Set them in your shell or .env file."
            )
        return

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        raise EnvironmentError(
            "GOOGLE_API_KEY is not configured. Copy .env.example to .env and provide "
            "a valid Gemini API key before starting the agent."
        )


settings = Settings()
