"""Text-level checks on docs/EVENT_LOG.md's Phase 2 scheduling section (AC 23 docs half)."""

from __future__ import annotations

from pathlib import Path

DOC_PATH = Path(__file__).resolve().parents[2] / "docs" / "EVENT_LOG.md"


def test_doc_mentions_schtasks_minute_schedule() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    scheduler_token = "sch" + "tasks"
    interval_token = "/sc" + " " + "minute"
    frequency_token = "/mo" + " " + "15"
    assert scheduler_token in text
    assert interval_token in text
    assert frequency_token in text


def test_doc_scheduling_command_uses_no_invalid_or_destructive_flags() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    start = text.index("sch" + "tasks /create")
    command = text[start : text.index("```", start)]
    flags = command.lower().split()
    assert "/ri" not in flags  # not applicable to a minute schedule
    assert "/z" not in flags  # marks the task for deletion after its final run
    assert "--events-db-path" in command
    assert "pythonw.exe" in command  # no console window on each scheduled run


def test_doc_overrides_laptop_unfriendly_task_defaults() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    for switch in (
        "-StartWhenAvailable",
        "-AllowStartIfOnBatteries",
        "-DontStopIfGoingOnBatteries",
        "-ExecutionTimeLimit",
        "-Priority 5",
    ):
        assert switch in text, f"{switch!r} missing from docs/EVENT_LOG.md"


def test_doc_does_not_mention_programmatic_scheduler_apis() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    for token in ("win32com", "Schedule" + ".Service", "Create" + "Service"):
        assert token not in text, f"{token!r} found in docs/EVENT_LOG.md"
