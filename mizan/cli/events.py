"""mizan/cli/events.py — the `events-collect` subcommand.

Implements PHASE_1_SPEC.md "mizan/cli/events.py".
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import httpx

from mizan.events.clock import Clock, Monotonic, Sleeper, system_clock
from mizan.events.collect import collect_once
from mizan.events.register import SOURCE_IDS
from mizan.events.settings import EventsSettings, resolve_user_agent
from mizan.events.status import compute_status, format_status
from mizan.events.store import EventStore, EventStoreError


class UnignoredPathError(RuntimeError):
    """Raised when the resolved events DB path or raw cache is inside a git working tree but
    is not covered by that tree's ``.gitignore`` (R4): fetched content must never be committed,
    even when ``--events-db-path`` points somewhere other than the documented default."""


def _find_git_root(start: Path) -> Path | None:
    """Walks upward from ``start`` looking for a ``.git`` entry; returns its parent, or None."""
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def _check_gitignore_coverage(settings: EventsSettings) -> None:
    """Raises ``UnignoredPathError`` if the DB path or raw root sits in a git tree unignored.

    Paths outside any git working tree are accepted unconditionally. If the ``git`` executable
    is unavailable, the check is skipped (nothing to verify against).
    """
    db_path = settings.db_path.resolve()
    git_root = _find_git_root(db_path.parent)
    if git_root is None:
        return
    git_exe = shutil.which("git")
    if git_exe is None:
        return
    raw_root = settings.raw_root.resolve()
    for path in (db_path, raw_root):
        result = subprocess.run(
            [git_exe, "check-ignore", "-q", str(path)],
            cwd=str(git_root),
            capture_output=True,
            check=False,
            # Without this, a caller with no console (pythonw.exe) gets a window per git call.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            raise UnignoredPathError(
                f"{path} is inside git working tree {git_root} but is not covered by "
                ".gitignore; refusing to write raw fetched content there"
            )


def add_subparser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Registers `events-collect [--events-db-path PATH] [--user-agent TEXT] [--source ID ...]`.

    One pass over all registered sources, then exit.
    """
    parser = subparsers.add_parser(
        "events-collect",
        help="Make one pass over all registered sources, then exit.",
        description="Make one pass over all registered event-log sources, then exit.",
    )
    parser.add_argument(
        "--events-db-path", type=str, default="data/events/events.duckdb",
        help="Path to the events DuckDB file.",
    )
    parser.add_argument("--user-agent", type=str, default=None, help="HTTP User-Agent to send.")
    parser.add_argument(
        "--source", action="append", default=None, choices=SOURCE_IDS,
        help="Source id to collect (repeatable); defaults to all registered sources.",
    )
    parser.set_defaults(handler=run_collect)

    status_parser = subparsers.add_parser(
        "events-status",
        help="Report per-source counts, gaps, failures and disk size; makes no network request.",
        description=(
            "Print a read-only status report: per-source counts, gaps, failures and disk size. "
            "Makes no network request."
        ),
    )
    status_parser.add_argument(
        "--events-db-path", type=str, default="data/events/events.duckdb",
        help="Path to the events DuckDB file.",
    )
    status_parser.add_argument(
        "--failure-limit", type=int, default=20,
        help="Maximum number of recent failures to list per source.",
    )
    status_parser.add_argument(
        "--live-window-threshold", type=float, default=None,
        help="Seconds; if given, reports how many windowed items fall at or under it.",
    )
    status_parser.set_defaults(handler=run_status)


def run_collect(
    args: argparse.Namespace,
    *,
    transport: httpx.BaseTransport | None = None,
    clock: Clock | None = None,
    monotonic: Monotonic | None = None,
    sleep: Sleeper | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Runs one `collect_once` pass and reports per-source outcomes."""
    env = environ if environ is not None else os.environ
    try:
        user_agent = resolve_user_agent(args.user_agent, env)
    except ValueError as exc:
        print(f"HALT: ValueError: {exc}", file=sys.stderr)
        return 1

    settings = EventsSettings(db_path=Path(args.events_db_path), user_agent=user_agent)

    try:
        _check_gitignore_coverage(settings)
    except UnignoredPathError as exc:
        print(f"HALT: UnignoredPathError: {exc}", file=sys.stderr)
        return 1

    kwargs: dict[str, object] = {
        "settings": settings, "transport": transport, "sources": args.source,
    }
    if clock is not None:
        kwargs["clock"] = clock
    if monotonic is not None:
        kwargs["monotonic"] = monotonic
    if sleep is not None:
        kwargs["sleep"] = sleep

    try:
        report = collect_once(**kwargs)  # type: ignore[arg-type]
    except EventStoreError as exc:
        print(f"HALT: EventStoreError: {exc}", file=sys.stderr)
        return 1

    ok_count = 0
    failed_count = 0
    limited_count = 0
    for outcome in report.outcomes:
        if outcome.rate_limited:
            limited_count += 1
            print(
                f"events-collect: {outcome.source_id} rate-limited, recorded; "
                "a later run covers the gap"
            )
        elif outcome.ok:
            ok_count += 1
            print(f"events-collect: {outcome.source_id} ok new_rows={outcome.new_rows}")
        else:
            failed_count += 1
            print(
                f"events-collect: FAILED source={outcome.source_id} error={outcome.error}",
                file=sys.stderr,
            )

    limited = f" rate_limited={limited_count}" if limited_count else ""
    print(f"events-collect: done ok={ok_count} failed={failed_count}{limited}")
    return 0 if report.all_ok else 1


def _raw_cache_size_bytes(raw_root: Path) -> int:
    if not raw_root.exists():
        return 0
    return sum(path.stat().st_size for path in raw_root.rglob("*") if path.is_file())


def run_status(
    args: argparse.Namespace,
    *,
    clock: Clock | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Prints a read-only events-status report; makes no network request."""
    db_path = Path(args.events_db_path)
    if not db_path.exists():
        print(
            f"HALT: EventStoreError: no events database at {db_path}; run events-collect first",
            file=sys.stderr,
        )
        return 1

    env = environ if environ is not None else os.environ
    settings = EventsSettings(db_path=db_path, user_agent=resolve_user_agent(None, env))
    effective_clock = clock if clock is not None else system_clock

    try:
        with EventStore(db_path, read_only=True) as store:
            report = compute_status(
                store, settings, clock=effective_clock, failure_limit=args.failure_limit
            )
    except EventStoreError as exc:
        print(f"HALT: EventStoreError: {exc}", file=sys.stderr)
        return 1

    report = report.model_copy(
        update={
            "db_size_bytes": db_path.stat().st_size,
            "raw_cache_size_bytes": _raw_cache_size_bytes(settings.raw_root),
        }
    )
    print(format_status(report, live_window_threshold_seconds=args.live_window_threshold))
    return 0
