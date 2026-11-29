"""Event-log settings: paths, limits and the HTTP User-Agent.

Implements PHASE_1_SPEC.md "mizan/events/settings.py".
"""

from __future__ import annotations

from collections.abc import Mapping
from importlib import metadata
from pathlib import Path

from pydantic import Field

from mizan.core.base import MizanBaseModel

DEFAULT_EVENTS_DB_PATH = Path("data/events/events.duckdb")
USER_AGENT_ENV_VAR = "MIZAN_EVENTS_USER_AGENT"


def default_user_agent() -> str:
    """Returns ``mizan-events/<version>``, falling back to version ``0`` if unresolvable."""
    try:
        version = metadata.version("mizan")
    except metadata.PackageNotFoundError:
        version = "0"
    return f"mizan-events/{version}"


def validate_user_agent(ua: str) -> str:
    """Validates a User-Agent string: non-empty, printable ASCII, no CR or LF.

    Raises ``ValueError`` otherwise.
    """
    if not ua:
        raise ValueError("User-Agent must not be empty")
    if "\r" in ua or "\n" in ua:
        raise ValueError("User-Agent must not contain CR or LF")
    if not ua.isascii() or not ua.isprintable():
        raise ValueError("User-Agent must be printable ASCII")
    return ua


def resolve_user_agent(cli_value: str | None, environ: Mapping[str, str]) -> str:
    """Resolves the User-Agent: CLI option, then environment variable, then the default."""
    if cli_value is not None:
        return validate_user_agent(cli_value)
    env_value = environ.get(USER_AGENT_ENV_VAR)
    if env_value is not None:
        return validate_user_agent(env_value)
    return validate_user_agent(default_user_agent())


class EventsSettings(MizanBaseModel):
    """Runtime configuration for the event-log collector."""

    db_path: Path = DEFAULT_EVENTS_DB_PATH
    user_agent: str = Field(default_factory=default_user_agent)
    max_response_bytes: int = 20_000_000
    max_decompressed_bytes: int = 200_000_000
    request_timeout_seconds: float = 15.0
    fetch_deadline_seconds: float = 60.0
    max_xml_depth: int = 64

    @property
    def raw_root(self) -> Path:
        """Raw response cache directory, alongside the DB file."""
        return self.db_path.parent / "raw"
