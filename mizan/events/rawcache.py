"""The raw response cache: paths derived only from validated local ids, never remote content.

Implements PHASE_1_SPEC.md "mizan/events/rawcache.py".
"""

from __future__ import annotations

import gzip
import os
from pathlib import Path

from mizan.events.register import SOURCE_IDS

_ALLOWED_EXTS = {"zip", "txt.gz", "xml.gz", "json.gz"}


class UnsafeCachePathError(ValueError):
    """Raised when a raw-cache path would escape the raw root, or its inputs are invalid."""


def safe_raw_path(raw_root: Path, source_id: str, fetch_id: int, ext: str) -> Path:
    """Builds ``<raw_root>/<source_id>/<fetch_id>.<ext>``, validating every component.

    ``source_id`` must be registered, ``ext`` must be one of the known extensions, and
    ``fetch_id`` must be a positive int. The resolved result must lie inside the resolved
    ``raw_root``; otherwise raises ``UnsafeCachePathError``.
    """
    if source_id not in SOURCE_IDS:
        raise UnsafeCachePathError(f"unregistered source_id: {source_id!r}")
    if ext not in _ALLOWED_EXTS:
        raise UnsafeCachePathError(f"unknown extension: {ext!r}")
    if not isinstance(fetch_id, int) or isinstance(fetch_id, bool) or fetch_id <= 0:
        raise UnsafeCachePathError(f"fetch_id must be a positive int, got {fetch_id!r}")

    resolved_root = raw_root.resolve()
    candidate = (raw_root / source_id / f"{fetch_id}.{ext}").resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        raise UnsafeCachePathError(
            f"resolved path {candidate} escapes raw_root {resolved_root}"
        ) from None
    return candidate


def write_raw(path: Path, payload: bytes, *, gzip_compress: bool) -> None:
    """Writes ``payload`` to ``path`` atomically (temp file then ``os.replace``).

    Gzip-compresses the payload first when ``gzip_compress`` is ``True``. Creates parent
    directories as needed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(payload) if gzip_compress else payload
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)
