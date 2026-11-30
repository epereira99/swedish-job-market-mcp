"""The served data file: which one to use, and fetching it from the public bucket (CLAUDE.md §5.4).

In order:
1. `SE_JOBMARKET_DB`: a local file, e.g. a fresh pipeline build (`data/jobmarket.duckdb`).
2. `SE_JOBMARKET_DATA_VERSION`: one pinned version. Each Cloud Run revision pins one, so a rollback is a traffic switch.
3. The latest version, checked at most once a day; `SE_JOBMARKET_NO_UPDATE=1` skips the check if a copy is cached.

The bucket holds one folder per version, `<version>/jobmarket.duckdb` and `<version>/manifest.json` (sha256, size,
row counts), and a `latest.json` pointer naming the newest. A download is checked against its manifest, written next
to its target and renamed into place, so a broken download never replaces a good file. Older cached versions are
deleted once a newer one is in place.
"""

import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import httpx

DATA_URL = "https://storage.googleapis.com/se-jobmarket-mcp-data"
FILE = "jobmarket.duckdb"
CHECK_EVERY = 24 * 3600  # seconds between checks for a newer version
TIMEOUT = httpx.Timeout(60, connect=15)


def _log(message: str) -> None:
    print(f"se-jobmarket-mcp: {message}", file=sys.stderr)  # never stdout: in stdio mode that is the MCP channel


def _cache() -> Path:
    return Path(os.environ.get("SE_JOBMARKET_CACHE") or Path.home() / ".cache" / "se-jobmarket-mcp")


def _url() -> str:
    return os.environ.get("SE_JOBMARKET_DATA_URL", DATA_URL).rstrip("/")


def locate(client: httpx.Client | None = None) -> Path:
    if path := os.environ.get("SE_JOBMARKET_DB"):
        if not Path(path).exists():
            raise SystemExit(f"SE_JOBMARKET_DB={path}: no such file. Build it (pipeline/build_db.py) or unset it.")
        return Path(path)
    with client or httpx.Client(timeout=TIMEOUT, follow_redirects=True) as c:
        if version := os.environ.get("SE_JOBMARKET_DATA_VERSION"):
            return fetch(c, version)
        return latest(c, no_update=bool(os.environ.get("SE_JOBMARKET_NO_UPDATE")))


def latest(client: httpx.Client, no_update: bool = False, now: float | None = None) -> Path:
    """The newest version, from the cache while it was checked less than a day ago (or updates are off)."""
    stamp = _cache() / "latest.json"  # the last pointer seen; its mtime is the last check
    cached = json.loads(stamp.read_text()) if stamp.exists() else None
    cached_path = _cache() / cached["version"] / FILE if cached else None
    if cached_path and cached_path.exists():
        if no_update or (now or time.time()) - stamp.stat().st_mtime < CHECK_EVERY:
            return cached_path
    try:
        pointer = client.get(f"{_url()}/latest.json").raise_for_status().json()
        path = fetch(client, pointer["version"])
    except (httpx.HTTPError, ValueError) as e:  # offline, or the bucket is down: a cached copy is still fine
        if cached_path and cached_path.exists():
            _log(f"could not check for newer data ({e}); using the cached version {cached['version']}")
            return cached_path
        raise SystemExit(f"Could not download the data file from {_url()}: {e}") from e
    stamp.write_text(json.dumps(pointer))
    for old in _cache().iterdir():
        if old.is_dir() and old.name != pointer["version"]:
            shutil.rmtree(old)
    return path


def fetch(client: httpx.Client, version: str) -> Path:
    """One version's file, downloaded once and checked against its manifest."""
    path = _cache() / version / FILE
    if path.exists():
        return path
    manifest = client.get(f"{_url()}/{version}/manifest.json").raise_for_status().json()
    _log(f"downloading data version {version} ({manifest['size'] / 1e6:.0f} MB) to {path.parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    part, digest = path.with_suffix(".part"), hashlib.sha256()
    with client.stream("GET", f"{_url()}/{version}/{FILE}") as response, part.open("wb") as f:
        response.raise_for_status()
        for chunk in response.iter_bytes(1 << 20):
            digest.update(chunk)
            f.write(chunk)
    if digest.hexdigest() != manifest["sha256"]:
        part.unlink()
        raise ValueError(f"data version {version}: checksum mismatch, download discarded")
    part.rename(path)
    return path
