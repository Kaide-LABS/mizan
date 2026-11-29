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

## 9. Phase 2 placeholders

The following are **not implemented in Phase 1** and are documented here only as placeholders:

### Staleness semantics (added in Phase 2)

### `events-status` (added in Phase 2)

### Scheduling (added in Phase 2)
