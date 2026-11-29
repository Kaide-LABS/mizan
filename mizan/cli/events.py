"""mizan/cli/events.py — the `events-collect` subcommand.

Implements PHASE_1_SPEC.md "mizan/cli/events.py".
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping
from pathlib import Path

import httpx

from mizan.events.clock import Clock, Monotonic, Sleeper
from mizan.events.collect import collect_once
from mizan.events.register import SOURCE_IDS
from mizan.events.settings import EventsSettings, resolve_user_agent
from mizan.events.store import EventStoreError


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
    for outcome in report.outcomes:
        if outcome.ok:
            ok_count += 1
            print(f"events-collect: {outcome.source_id} ok new_rows={outcome.new_rows}")
        else:
            failed_count += 1
            print(
                f"events-collect: FAILED source={outcome.source_id} error={outcome.error}",
                file=sys.stderr,
            )

    print(f"events-collect: done ok={ok_count} failed={failed_count}")
    return 0 if report.all_ok else 1
