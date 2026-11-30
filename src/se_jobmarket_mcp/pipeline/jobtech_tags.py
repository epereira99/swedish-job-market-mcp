"""Layer 1 input: tag every ad with JobTech's JobAd Enrichments API (DECISIONS P7).

All ads go through the same tagger, so layer 1 has no break at the archive/API boundary. Every competency candidate is
stored with its prediction score; the threshold is applied when tags are used, so it can change without re-tagging.
Resumable: ads already in data/interim/jobtech_tags/ are skipped, so a weekly run only tags new ads.

Run: uv run python -m se_jobmarket_mcp.pipeline.jobtech_tags
"""

import time
from concurrent.futures import ThreadPoolExecutor

import duckdb
import httpx

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import TIMEOUT, _retry, write_parquet

BATCH = 100  # API maximum per request
PART = 2_000  # ads per Parquet part: losing an interrupted run costs at most one part
WORKERS = 4  # 8 s per batch; 4 in parallel keeps a full re-tag at ~2.5 h without hammering a public API

COLUMNS = {
    "source_id": "VARCHAR",
    "competencies": "STRUCT(label VARCHAR, term VARCHAR, prediction DOUBLE)[]",
}


def to_tag_rows(response: list[dict]) -> list[dict]:
    """One row per ad; ads with no competencies get an empty list so they are not requested again."""
    return [
        {
            "source_id": doc["doc_id"],
            "competencies": [
                {"label": c["concept_label"], "term": c["term"], "prediction": c["prediction"]}
                for c in doc["enriched_candidates"]["competencies"]
            ],
        }
        for doc in response
    ]


def _enrich(batch: list[tuple]) -> list[dict]:
    docs = [{"doc_id": s, "doc_headline": h or "", "doc_text": d or ""} for s, h, d in batch]
    payload = {"documents_input": docs, "include_terms_info": False, "include_sentences": False}
    response = _retry(lambda: httpx.post(config.ENRICHMENTS_API, json=payload, timeout=TIMEOUT).raise_for_status())
    return to_tag_rows(response.json())


def todo(con: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Ads not tagged yet, in hash order so a partial run is a random sample of all years."""
    done = ""
    if any(config.TAGS_DIR.glob("*.parquet")):
        done = f"where source_id not in (select source_id from read_parquet('{config.TAGS_DIR}/*.parquet'))"
    return con.sql(f"""select source_id, headline, description from read_parquet('{config.ADS_PARQUET}') {done}
                       order by hash(source_id)""").fetchall()


def main() -> None:
    ads = todo(duckdb.connect())
    print(f"{len(ads)} ads to tag")
    run = time.strftime("%Y%m%dT%H%M%S")
    with ThreadPoolExecutor(WORKERS) as pool:
        for n, start in enumerate(range(0, len(ads), PART)):
            part = ads[start : start + PART]
            batches = [part[i : i + BATCH] for i in range(0, len(part), BATCH)]
            rows = [row for result in pool.map(_enrich, batches) for row in result]
            write_parquet(rows, config.TAGS_DIR / f"{run}_{n:04}.parquet", COLUMNS)
            print(f"tagged {start + len(part)}/{len(ads)}", flush=True)


if __name__ == "__main__":
    main()
