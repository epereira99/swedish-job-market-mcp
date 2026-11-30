"""Step 1: download Data/IT ads (filter.included_by, C29) into data/interim/*.parquet.

- Archive: JobTech's enriched historical files, one Parquet per period. Periods already converted are skipped.
- Tail: ads newer than the archive, from the Historical API (closed ads) and JobSearch (open ads), day by day.
  Re-fetched on every run, because open ads keep changing until they close.

Run: uv run python -m se_jobmarket_mcp.pipeline.download
"""

import json
import re
import tempfile
import time
import zipfile
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import httpx

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.filter import COLUMNS, included_by, to_row

PAGE = 100
MAX_OFFSET = 2000  # API limit
TIMEOUT = httpx.Timeout(300, connect=30)


def _retry(call):
    """Run an HTTP call, retrying transport errors, 429 and 5xx responses with backoff."""
    for attempt in range(4):
        try:
            return call()
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
            if attempt == 3 or not (status is None or status == 429 or status >= 500):
                raise
            time.sleep(5 * 2**attempt)


def _get(url: str, params: dict | None = None) -> httpx.Response:
    return _retry(lambda: httpx.get(url, params=params, timeout=TIMEOUT).raise_for_status())


def archive_periods(index_html: str) -> list[str]:
    """Periods from FIRST_YEAR on; a year's quarterly files are skipped once its full-year file exists."""
    periods = set(re.findall(r"(\d{4}(?:-Q\d)?)_beta1_jsonl\.zip", index_html))
    years = {p for p in periods if "-" not in p}
    return sorted(p for p in periods if int(p[:4]) >= config.FIRST_YEAR and (p in years or p[:4] not in years))


def write_parquet(rows: Iterable[dict], out: Path, columns: dict = COLUMNS) -> int:
    """Write rows to Parquet with the fixed schema; the target only appears once complete."""
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", dir=out.parent) as tmp:
        for row in rows:
            tmp.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
        tmp.flush()
        part = out.with_name(out.name + ".part")
        duckdb.sql(
            f"copy (select * from read_json('{tmp.name}', format='newline_delimited', columns={columns})) "
            f"to '{part}' (format parquet, compression zstd)"
        )
    part.rename(out)
    return n


def _download(url: str, path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")

    def stream():
        with httpx.stream("GET", url, timeout=TIMEOUT) as response, open(part, "wb") as f:
            response.raise_for_status()
            for chunk in response.iter_bytes(1 << 20):
                f.write(chunk)

    _retry(stream)
    part.rename(path)


def _archive_rows(zip_path: Path, source: str) -> Iterator[dict]:
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            with z.open(name) as lines:
                for line in lines:
                    ad = json.loads(line)
                    if included_by(ad):
                        yield to_row(ad, source)


def load_archive_period(period: str) -> None:
    out = config.INTERIM_DIR / f"archive_{period}.parquet"
    if out.exists():
        print(f"archive {period}: already converted")
        return
    zip_path = config.RAW_DIR / f"{period}_beta1_jsonl.zip"
    _download(config.ARCHIVE_FILE_URL.format(period=period), zip_path)
    print(f"archive {period}: {write_parquet(_archive_rows(zip_path, f'archive:{period}'), out)} Data/IT ads")


def fetch_window(api_url: str, start: datetime, end: datetime) -> list[dict]:
    """Every ad published in [start, end), all fields: the title rule (C29) can't be asked of the API, so it is
    applied here. A window with more ads than the API pages through is halved."""
    ads = []
    for offset in range(0, MAX_OFFSET + 1, PAGE):
        params = {"published-after": f"{start:%Y-%m-%dT%H:%M:%S}", "published-before": f"{end:%Y-%m-%dT%H:%M:%S}"}
        page = _get(api_url, params | {"limit": PAGE, "offset": offset}).json()
        if offset == 0 and page["total"]["value"] > MAX_OFFSET + PAGE:
            if end - start <= timedelta(seconds=1):
                raise RuntimeError(f"{api_url} {start}: over {MAX_OFFSET + PAGE} ads in one second")
            middle = start + (end - start) / 2
            return fetch_window(api_url, start, middle) + fetch_window(api_url, middle, end)
        ads += page["hits"]
        if len(page["hits"]) < PAGE:
            break
    return ads


def load_api_tail(since: date, until: date) -> None:
    days = [datetime.combine(since + timedelta(days=i), datetime.min.time()) for i in range((until - since).days + 1)]
    for name, api_url in (("historical_api", config.HISTORICAL_API), ("jobsearch", config.JOBSEARCH_API)):
        with ThreadPoolExecutor(4) as pool:  # a day per request stream, like the tagger: polite to a public API
            per_day = pool.map(lambda d, url=api_url: fetch_window(url, d, d + timedelta(days=1)), days)
            rows = [to_row(ad, name) for ads in per_day for ad in ads if included_by(ad)]
        print(f"{name} {since}..{until}: {write_parquet(rows, config.INTERIM_DIR / f'{name}.parquet')} Data/IT ads")


def main() -> None:
    for period in archive_periods(_get(config.ARCHIVE_INDEX_URL).text):
        load_archive_period(period)
    # Start on the archive's last day; ads in both are resolved by dedup.
    archive_end = duckdb.sql(
        f"select max(published_at)::date from read_parquet('{config.INTERIM_DIR}/archive_*.parquet')"
    ).fetchall()[0][0]
    load_api_tail(archive_end, date.today())


if __name__ == "__main__":
    main()
