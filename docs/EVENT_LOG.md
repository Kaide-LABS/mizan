# Mizan event log (Phase 1: `mizan events-collect`)

## 1. Purpose and non-goals

The event log is an append-only, point-in-time record of items from five approved public
sources: GDELT 2.0 Events 15-minute exports, US Federal Reserve press releases, US SEC press
releases, European Central Bank press releases, and US EIA "Today in Energy". Each item is
stored exactly as delivered, together with a local first-seen time and the time of the previous
successful check for that source, so a later evaluation can tell a late pickup from fresh news.

This build has **no model, signal, LLM, trading, backtest wiring, or gate change**. It does not
fetch article pages or any URL found inside an item. It does not use the GDELT DOC API or the
GDELT mentions/gkg files. It does not backfill past GDELT intervals or past feed items. It does
not prune or retain-limit stored data. It does not install, create or start any scheduled task,
service or daemon — `mizan events-collect` is a single pass that exits; scheduling it is the
operator's job and is documented, not automated, in Phase 2.

## 2. Source register

All five entries were checked on **2026-11-28**. Every entry's `open_questions` records that
none of the terms pages read on that date mention AI or model training.

| id | fetch URL | terms URL(s) | conditions | check date | open questions |
|---|---|---|---|---|---|
| gdelt | `https://data.gdeltproject.org/gdeltv2/lastupdate.txt` | `https://www.gdeltproject.org/about.html` | Unlimited use for academic, commercial or governmental use; redistribution allowed. Must cite the GDELT Project and link to https://www.gdeltproject.org/ | 2026-11-28 | No AI/training mention. |
| fed | `https://www.federalreserve.gov/feeds/press_all.xml` | `https://www.federalreserve.gov/disclaimer.htm` | Public domain; cite the Board of Governors of the Federal Reserve System. Commercial use not mentioned. Third-party copyrighted material excluded. | 2026-11-28 | No AI/training mention. |
| sec | `https://www.sec.gov/news/pressreleases.rss` | `https://www.sec.gov/privacy.htm`, `https://www.sec.gov/os/webmaster-faq` | Government content free to access and reuse; cite the SEC. Declare a user agent. At most 10 requests per second. | 2026-11-28 | No AI/training mention. **UNRESOLVED**: automated-access conflict — the webmaster FAQ allows scripted access with a declared user agent at no more than 10 requests per second, while the privacy page refuses "unclassified" bots. Recorded as unresolved; not decided by this build. |
| ecb | `https://www.ecb.europa.eu/rss/press.html` | `https://www.ecb.europa.eu/services/disclaimer/html/index.en.html` | Free use if the ECB is cited as source and reproduced accurately, with modifications stated. | 2026-11-28 | No AI/training mention. |
| eia | `https://www.eia.gov/rss/todayinenergy.xml` | `https://www.eia.gov/about/copyrights_reuse.php` | Use and distribution allowed. Acknowledge EIA with the publication date. Third-party items excluded. | 2026-11-28 | No AI/training mention. |

The in-code source of truth is `mizan/events/register.py`'s `SOURCE_REGISTER`. This table mirrors
it; if they ever disagree, the code wins and this table is stale and should be corrected.

## 3. Attribution requirements

Any later redistribution of stored items must follow each source's own terms:

- **GDELT**: cite the GDELT Project and link to https://www.gdeltproject.org/
- **Federal Reserve**: cite the Board of Governors of the Federal Reserve System.
- **SEC**: cite the SEC.
- **ECB**: cite as source, reproduce accurately, and state any modifications made.
- **EIA**: acknowledge EIA, together with the publication date.

Third-party copyrighted material embedded in Fed or EIA items, or in GDELT rows, is not detected
or filtered by this build (see §6). Anyone redistributing stored content must check for it
separately.

## 4. Rejected sources

These are never to be added to the register, for the reasons given:

- **CoinDesk** and **Cointelegraph** — terms prohibit the kind of automated reuse this build does.
- **Binance announcements** and **UN News** — terms were not read; not approved without that read.
- **Central Bank of Nigeria** and **SEC Nigeria** — no usable feed was found for either.
- **Agent-Reach** — rejected; not an approved source.

None of these names or their hosts appear anywhere under `mizan/`. The pre-existing
`mizan/crypto/` candle-ingestion code talks to Binance market-data hosts (`binance.vision`) for
candle data; that is unrelated, pre-existing, out of scope for this build, and is not the
rejected "Binance announcements" source.

## 5. Storage layout

- **Database file**: `data/events/events.duckdb` by default (`--events-db-path` overrides it).
  Two append-only tables: `fetch_attempts` (one row per HTTP request) and `event_items` (one row
  per new revision, `UNIQUE(source_id, item_id, revision)`).
- **Raw cache**: `<db parent>/raw/<source_id>/<fetch_id>.<ext>` — `zip` for a GDELT export
  (stored exactly as received), `txt.gz` for a GDELT listing, `xml.gz` for a feed body (gzip of
  the exact bytes). A body is cached whenever it was fully read within the byte cap, including
  failure and validation-error bodies; an oversized body is not cached.
- **Append-only, forever**: there is no `UPDATE` or `DELETE` statement anywhere in
  `mizan/events/store.py`. Nothing is pruned. Disk usage only grows.
- **Never committed**: both paths are already covered by the repository's existing `data/` and
  `*.duckdb` `.gitignore` lines (`.gitignore` is not edited by this build). If
  `--events-db-path` points somewhere else, `events-collect` checks with `git check-ignore`
  that the resolved DB path and raw root are still covered by some `.gitignore`, whenever that
  path sits inside a git working tree; if not, it halts before making any request rather than
  risk a later `git add -A` committing fetched content. Paths outside any git working tree are
  accepted without this check.

### Storage growth estimates

Two separate figures, because they come from different mechanisms and grow differently:

- **(a) Raw cache growth**: roughly 40 KB compressed per GDELT 15-minute interval
  (the `.export.CSV.zip`, stored as received), **plus** a gzipped copy of all four agency feed
  bodies on *every* pass, whether or not anything in them changed — each feed body is small
  (tens of KB), but it is written every 15 minutes regardless. Run continuously, the GDELT zips
  alone are roughly 4 MB/day; the four feed snapshots add a further, smaller but non-trivial,
  amount that scales with how large each agency's feed body is, not with how often it changes.
- **(b) DuckDB file growth**: every GDELT export row is stored **uncompressed** in `event_items`
  (`raw_content BLOB`), and a 15-minute GDELT export typically carries several hundred to
  roughly a thousand rows. That alone is likely to dwarf the raw-cache figure above over time,
  since the raw cache's GDELT zips are compressed and the DuckDB copy is not.
- **Real disk use will be several times the "about 4 MB/day" figure that counts only the
  compressed GDELT zips.** Nobody should rely on that figure alone for capacity planning.
  `events-status` (Phase 2) is the intended way to see the real, measured size on disk; until
  that lands, check the raw cache directory and the `.duckdb` file size directly.

## 6. Untrusted-content protections and default limits

- **XML safety**: `mizan/events/safe_xml.py` parses with stdlib `xml.parsers.expat`, with
  `SetParamEntityParsing(XML_PARAM_ENTITY_PARSING_NEVER)` and handlers that raise on *any*
  `DOCTYPE`, entity declaration, or external entity reference — so XXE and billion-laughs-style
  attacks are rejected outright, regardless of the installed Expat version's own defenses.
- **Zip safety**: `mizan/events/gdelt.py` requires exactly one zip member, rejects encrypted
  members, rejects any member name containing `/`, `\`, `:` or `..`, requires a `.CSV`
  (case-insensitive) name, and decompresses in 64 KiB chunks against a running cap — the
  attacker-controlled `ZipInfo.file_size` header is never trusted as the limit.
- **Path safety**: `mizan/events/rawcache.py`'s `safe_raw_path` builds every cache path from a
  validated registered `source_id` and a local sequence-allocated integer only, never from
  remote content, and asserts the resolved result stays inside the resolved raw root.
- **Identifier length**: an item identifier longer than 2048 characters is replaced by
  `"sha256:" + sha256(identifier)` before it is used as `item_id` or any path component.
- **Byte caps**: responses are capped at `max_response_bytes` (default 20,000,000 bytes, checked
  against `Content-Length` before reading and against the running total while streaming);
  decompressed GDELT content is capped at `max_decompressed_bytes` (default 200,000,000 bytes).
- **No redirects**: `follow_redirects=False`; any 3xx response is recorded as a failed attempt,
  never followed.
- **XML nesting depth**: capped at `max_xml_depth` (default 64).
- **Request timeout**: `request_timeout_seconds` (default 15.0), applied per httpx operation —
  see the `trust_env=False` limitation note in §7 for what this does *not* cover.
- **Fetch deadline**: `fetch_deadline_seconds` (default 60.0), a total wall-clock limit on each
  request, so a server that trickles its response cannot stall a run. When exceeded, the attempt
  is recorded as a failure, the body is discarded and the remaining sources continue. It is
  checked when the response headers arrive and on every read of the body, so a read already
  waiting can overrun it by up to the request timeout. It **cannot interrupt** a server that
  trickles the headers themselves; the scheduled task's run-time limit (§9) is the backstop.

## 7. `events-collect` usage

```
mizan events-collect [--events-db-path PATH] [--user-agent TEXT] [--source ID ...]
```

- `--events-db-path PATH` — path to the events DuckDB file. Default: `data/events/events.duckdb`,
  relative to the current working directory.
- `--user-agent TEXT` — HTTP User-Agent to send. Must be non-empty, printable ASCII, with no CR
  or LF. Precedence: this option, then the `MIZAN_EVENTS_USER_AGENT` environment variable, then
  the built-in default `mizan-events/<version>`.
- `--source ID` — repeatable; restricts the pass to the given source id(s) (choices: `gdelt`,
  `fed`, `sec`, `ecb`, `eia`). Default: all five, in that fixed register order.

One run makes exactly one pass over the selected sources, then exits.

**Exit codes**: `0` if every selected source succeeded; `1` if any source failed, or if the
User-Agent was invalid, the database could not be opened, or the resolved paths were not
git-ignored where that check applies. A HALT condition (invalid User-Agent, unopenable database,
unignored path) prints `HALT: <ErrorName>: <message>` to stderr and makes **zero** HTTP
requests. A per-source failure during the pass prints `events-collect: FAILED source=<id>
error=<text>` to stderr and still lets the remaining sources run.

**The `MIZAN_EVENTS_USER_AGENT` environment variable**: an alternative to `--user-agent` for
unattended runs (for example, a scheduled task in Phase 2) where passing a CLI flag is less
convenient than setting an environment variable once.

### SEC 403 risk

The default User-Agent, `mizan-events/<version>`, carries no contact details (no name, no email
address) by design. SEC's own fair-access guidance expects a contact in the User-Agent string for
automated access; without one, **the SEC feed may return HTTP 403 on every run**. That failure
is not silent: it appears as `events-collect: FAILED source=sec error=HTTP 403` on stderr, and
the whole run's exit code becomes non-zero even though the other four sources succeeded. If this
happens on a schedule, every scheduled run will exit 1, which can mask a real new failure among
unrelated noise. To avoid it, set a contact-bearing value yourself — for example:

```
mizan events-collect --user-agent "mizan-events/0 (contact: you@example.com)"
```

or via the environment:

```
MIZAN_EVENTS_USER_AGENT="mizan-events/0 (contact: you@example.com)" mizan events-collect
```

### The `trust_env=False` limitation

The HTTP client is built with `trust_env=False`, so environment proxy variables
(`HTTPS_PROXY`, etc.) are always ignored. This keeps behaviour deterministic and keeps tests from
ever reaching a real proxy, but it also means that on a network that requires a proxy to reach
the public internet, every fetch will fail with a connection error regardless of the
environment's proxy configuration. There is no flag to override this in Phase 1.

## 8. Not verified live

**No part of this build's network behaviour has been verified against the real, live sources.**
All HTTP responses, GDELT listings/zips and feed bodies used in testing are hand-written or
synthetically constructed fixtures served through `httpx.MockTransport`; the test suite's
`tests/events/conftest.py` actively fails any attempt at real network I/O (socket connect or a
real httpx transport). Real-world behaviour — actual response shapes, actual SEC 403 handling,
actual GDELT file sizes, actual feed update cadence — is unconfirmed until someone runs this
against the live sources and checks.

## 9. Staleness semantics, `events-status` and scheduling (Phase 2)

### Staleness semantics (filled in)

The availability window already recorded by every `event_items` row is `first_seen_at` minus
`previous_success_at`. `mizan events-status` never chooses a liveness threshold for the caller —
it only reports the raw window distribution unless `--live-window-threshold SECONDS` is given, in
which case it additionally reports how many windowed items fall at or under that caller-supplied
number. There is no built-in default threshold anywhere in this code.

Each revision's content may be used only together with that *same* revision's own
`first_seen_at`; joining an earlier revision's `first_seen_at` with a later revision's
`raw_content` is lookahead and must never be done. Items flagged `present_at_first_collection`
were never observed live, whatever their window turns out to be, because there is no prior
successful fetch to bound how long they had already existed before this collector first ran —
`window_seconds` always excludes them from the min/median/max figures and reports their count
separately.

Two different items can share a feed-level identity (the same `guid`, or the same link and
publisher timestamp) and are still stored as distinct items, keyed internally by content hash,
never as two revisions of one item (see Phase 1's authoritative identity correction and
§10 below).

### `events-status` (filled in)

```
mizan events-status [--events-db-path PATH] [--failure-limit N] [--live-window-threshold SECONDS]
```

- `--events-db-path PATH` — path to the events DuckDB file. Default: `data/events/events.duckdb`.
  If no database file exists at that path, `events-status` prints `HALT: EventStoreError: no
  events database at <path>; run events-collect first` to stderr and exits `1`, **without**
  creating a file there — `events-status` never has the side effect of starting a new history.
- `--failure-limit N` — maximum number of recent failures listed per source, newest first.
  Default `20`.
- `--live-window-threshold SECONDS` — optional. If given, each source's line additionally reports
  how many of its windowed items fall at or under that threshold. If omitted, only the raw
  min/median/max distribution is shown, with no live/not-live count.

The report always prints the staleness statement **first**, before any per-source table, count
line, or per-item listing — this is a fixed invariant, not something any flag can turn off or
reorder. After that, for every registered source it prints: the item count (every revision row,
not distinct items — stated inline so it is not misread as a distinct-item count), the last
successful fetch time and byte count (or `never`), the trailing gap to now in seconds, any GDELT
gaps, recent failures, and the window-seconds distribution.

`events-status` makes no HTTP request and never writes to the database — it opens the store
`read_only=True`.

**Trailing gap vs. internal gaps**: `trailing_gap_seconds` (now minus the last successful fetch)
and `gdelt_gaps` (holes strictly between two successfully ingested GDELT intervals) measure two
different failure shapes and neither stands in for the other. A collector that stopped running
entirely after one good GDELT pass has **zero** internal `gdelt_gaps` — there is no second
ingested interval to form a gap against — but a large and growing `trailing_gap_seconds`. That
figure is the only way such a fully-stopped collector becomes visible in this report.

Worked example, one all-green source and one source with a gap:

```
== fed ==
item_count=2 (counts every revision row, not distinct items)
last_success_at=2026-11-28T23:15:01 last_success_byte_count=611
trailing_gap_seconds=12.0
window_seconds=None present_at_first_collection_count=2

== gdelt ==
item_count=1 (counts every revision row, not distinct items)
last_success_at=2026-11-28T01:00:01 last_success_byte_count=412
trailing_gap_seconds=175000.0
gdelt_gap missing_from=20261128000000 missing_to=20261128010000 missing_count=2
window_seconds=None present_at_first_collection_count=1
```

### Scheduling (filled in)

This documentation does not create, install or start any scheduled task, service or daemon — it
only describes commands an operator may choose to run themselves to use Windows Task Scheduler.

**Step 1**: create the task, every 15 minutes, with an **absolute** `--events-db-path`
(Command Prompt syntax; replace `C:\Users\you\HMS` with your repository path):

```
schtasks /create /tn "Mizan events-collect" /sc minute /mo 15 ^
  /tr "C:\Users\you\HMS\.venv\Scripts\pythonw.exe -m mizan.cli.main events-collect --events-db-path C:\Users\you\HMS\data\events\events.duckdb"
```

**Step 2**: change the defaults that are wrong for a laptop (PowerShell):

```
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -Priority 5
Set-ScheduledTask -TaskName "Mizan events-collect" -Settings $settings
```

- `-StartWhenAvailable` is "run task as soon as possible after a scheduled start is missed", so
  runs missed while the laptop slept are not simply skipped. It cannot recover what the sources
  published and removed in the meantime.
- Without the two battery switches, Windows does not start the task on battery power and stops it
  when the laptop switches to battery.
- `-ExecutionTimeLimit` ends a run stuck for ten minutes, which covers the case the fetch
  deadline cannot (§6). `-MultipleInstances IgnoreNew` stops two runs overlapping.
- `-Priority 5` runs the task at normal priority; the Task Scheduler default (7) is below normal.
  On one laptop the first run took about five minutes at the default, and later runs at 5 took
  between half a minute and three and a half minutes. This was not a controlled comparison.

**No window, so no output**: `pythonw.exe` runs the collector without a console window, which
also means nothing it prints is kept. Check on it with `mizan events-status` (failed fetches are
recorded there) and with the task's last result, where anything but `0` means the run failed:

```
schtasks /query /tn "Mizan events-collect" /v /fo list
```

A run that stops before reaching the database shows only in that result. To see the message, run
the same command by hand with `python.exe`.

The task runs only while you are signed in.

**"Start in" / working directory**: Task Scheduler's default working directory for a scheduled
action is `%SystemRoot%\System32`, not the repository. A *relative* `--events-db-path` (or
relying on the default) combined with that default working directory can silently start a second,
disconnected event history under `System32` rather than appending to the real one. Always pass an
absolute `--events-db-path` in the scheduled command, as above, so the working directory the task
happens to start in cannot matter.

To remove the task: `schtasks /delete /tn "Mizan events-collect"`.

## 10. Phase-1 test-gap closure note

Phase 1's own identity correction (delivered after Phase 1's implementation turns) required a
hand-written EIA-shaped fixture proving that two different items sharing one feed-level identity
are stored as distinct items rather than as false revisions of one item, and fixtures proving
exact-slice handling of non-UTF-8 and BOM-prefixed feed bodies. `mizan/events/safe_xml.py`
already implemented the corrected logic, but Phase 1 itself did not add the fixtures or tests the
correction required. Phase 2's Part A (`tests/fixtures/events/eia_shared_link.xml`,
`eia_latin1.xml`, `fed_bom.xml` and `tests/events/test_identity_collisions.py`) closes that gap,
so a future reader does not need to rediscover it from git history.
