"""Tests for mizan/events/settings.py (AC 21)."""

from __future__ import annotations

import re

import pytest

from mizan.events.settings import USER_AGENT_ENV_VAR, default_user_agent, resolve_user_agent


def test_default_user_agent_has_no_at_and_matches_pattern() -> None:
    ua = default_user_agent()
    assert "@" not in ua
    assert re.match(r"^mizan-events/\S+$", ua)


def test_resolve_user_agent_precedence_cli_over_env_over_default() -> None:
    assert resolve_user_agent("cli-agent/1", {USER_AGENT_ENV_VAR: "env-agent/2"}) == "cli-agent/1"
    assert resolve_user_agent(None, {USER_AGENT_ENV_VAR: "env-agent/2"}) == "env-agent/2"
    resolved = resolve_user_agent(None, {})
    assert resolved == default_user_agent()


def test_resolve_user_agent_rejects_invalid_value() -> None:
    with pytest.raises(ValueError, match="CR or LF"):
        resolve_user_agent("bad\nagent", {})
