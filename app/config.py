"""Runtime configuration, read from the environment.

We deliberately avoid a hard dependency on a ``.env`` file or pydantic-settings:
the values are plain env vars (optionally loaded from ``.env`` by python-dotenv
if it happens to be installed). This keeps the app runnable in CI and offline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Optional convenience: load UIPATH_* from a local .env if python-dotenv exists.
try:  # pragma: no cover - trivial import guard
    from dotenv import load_dotenv

    load_dotenv()
except ModuleNotFoundError:  # pragma: no cover
    pass


# Default LLM Gateway model. Mirrors examples/uipath_sdk_quickstart.py.
DEFAULT_MODEL = "gpt-4o-mini-2024-07-18"


@dataclass(frozen=True)
class Settings:
    uipath_url: str | None
    uipath_access_token: str | None
    model: str
    default_index: str | None
    max_questions: int

    @property
    def has_credentials(self) -> bool:
        return bool(self.uipath_url and self.uipath_access_token)


def get_settings() -> Settings:
    """Build a Settings snapshot from the current environment."""
    try:
        max_q = int(os.getenv("TRIVIA_MAX_QUESTIONS", "20"))
    except ValueError:
        max_q = 20
    return Settings(
        uipath_url=os.getenv("UIPATH_URL"),
        uipath_access_token=os.getenv("UIPATH_ACCESS_TOKEN"),
        model=os.getenv("TRIVIA_MODEL", DEFAULT_MODEL),
        default_index=os.getenv("UIPATH_CG_INDEX"),
        max_questions=max(1, max_q),
    )
