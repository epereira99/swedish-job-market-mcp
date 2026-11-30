"""Finding and downloading the served file (data.py), against a fake bucket."""

import hashlib
import json
import os
import time

import httpx
import pytest

from se_jobmarket_mcp import data

FILE_V1, FILE_V2 = b"duckdb v1", b"duckdb v2"


def bucket(files: dict[str, bytes], requests: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/b/")
        requests.append(path)
        return httpx.Response(200, content=files[path]) if path in files else httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="https://x")


def version(name: str, content: bytes, sha: str | None = None) -> dict[str, bytes]:
    manifest = {"version": name, "sha256": sha or hashlib.sha256(content).hexdigest(), "size": len(content)}
    return {f"{name}/manifest.json": json.dumps(manifest).encode(), f"{name}/{data.FILE}": content}


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SE_JOBMARKET_CACHE", str(tmp_path))
    monkeypatch.setenv("SE_JOBMARKET_DATA_URL", "https://x/b")
    for name in ("SE_JOBMARKET_DB", "SE_JOBMARKET_DATA_VERSION", "SE_JOBMARKET_NO_UPDATE"):
        monkeypatch.delenv(name, raising=False)


def test_latest_downloads_then_checks_once_a_day_and_drops_old_versions(tmp_path):
    files, requests = {"latest.json": b'{"version": "v1"}', **version("v1", FILE_V1)}, []
    path = data.latest(bucket(files, requests))
    assert path.read_bytes() == FILE_V1 and requests == ["latest.json", "v1/manifest.json", f"v1/{data.FILE}"]

    files |= {"latest.json": b'{"version": "v2"}', **version("v2", FILE_V2)}
    requests.clear()
    assert data.latest(bucket(files, requests)) == path and requests == []  # checked less than a day ago
    assert data.latest(bucket(files, requests), no_update=True, now=time.time() + 2 * 86400) == path

    new = data.latest(bucket(files, requests), now=time.time() + 2 * 86400)
    assert new.read_bytes() == FILE_V2 and not (tmp_path / "v1").exists()


def test_bad_checksum_is_discarded_and_offline_falls_back_to_the_cache(tmp_path):
    files = {"latest.json": b'{"version": "v1"}', **version("v1", FILE_V1, sha="0" * 64)}
    with pytest.raises(SystemExit, match="checksum mismatch"):
        data.latest(bucket(files, []))
    assert list(tmp_path.glob("v1/*")) == []  # no .part file left behind

    files |= version("v1", FILE_V1)
    path = data.latest(bucket(files, []))
    stamp = tmp_path / "latest.json"
    os.utime(stamp, (0, 0))  # last checked long ago, and the bucket is now unreachable
    assert data.latest(bucket({}, [])) == path


def test_locate_prefers_a_local_file_then_a_pinned_version(tmp_path, monkeypatch):
    local = tmp_path / "local.duckdb"
    local.write_bytes(b"local")
    monkeypatch.setenv("SE_JOBMARKET_DB", str(local))
    assert data.locate(bucket({}, [])) == local

    monkeypatch.setenv("SE_JOBMARKET_DB", str(tmp_path / "missing.duckdb"))
    with pytest.raises(SystemExit, match="no such file"):
        data.locate(bucket({}, []))

    monkeypatch.delenv("SE_JOBMARKET_DB")
    monkeypatch.setenv("SE_JOBMARKET_DATA_VERSION", "v1")
    assert data.locate(bucket(version("v1", FILE_V1), [])).read_bytes() == FILE_V1  # no latest.json needed
