"""Shared fixtures for event-log tests: an autouse network guard plus a settings fixture."""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest

from mizan.events.settings import EventsSettings


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked_transport(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("real network I/O in event-log test")

    def _blocked_socket(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("real network I/O in event-log test")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _blocked_transport)
    monkeypatch.setattr(socket.socket, "connect", _blocked_socket)


@pytest.fixture
def settings(tmp_path: Path) -> EventsSettings:
    return EventsSettings(db_path=tmp_path / "events" / "events.duckdb")
