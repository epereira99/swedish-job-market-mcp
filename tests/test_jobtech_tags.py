import duckdb

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import write_parquet
from se_jobmarket_mcp.pipeline.filter import COLUMNS as AD_COLUMNS
from se_jobmarket_mcp.pipeline.jobtech_tags import COLUMNS, to_tag_rows, todo


def test_to_tag_rows_keeps_all_candidates_and_empty_ads():
    response = [
        {
            "doc_id": "1",
            "enriched_candidates": {
                "competencies": [
                    {"concept_label": "Dbt", "term": "dbt", "term_misspelled": False, "prediction": 0.97},
                    {"concept_label": "Java", "term": "java", "term_misspelled": False, "prediction": 0.2},
                ],
                "traits": [{"concept_label": "Driven", "term": "driven", "prediction": 0.9}],
            },
        },
        {"doc_id": "2", "enriched_candidates": {"competencies": [], "traits": []}},
    ]
    assert to_tag_rows(response) == [
        {
            "source_id": "1",
            "competencies": [
                {"label": "Dbt", "term": "dbt", "prediction": 0.97},
                {"label": "Java", "term": "java", "prediction": 0.2},
            ],
        },
        {"source_id": "2", "competencies": []},
    ]


def test_todo_skips_ads_already_tagged(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ADS_PARQUET", tmp_path / "ads.parquet")
    monkeypatch.setattr(config, "TAGS_DIR", tmp_path / "tags")
    write_parquet([dict.fromkeys(AD_COLUMNS) | {"source_id": i} for i in ("1", "2", "3")], config.ADS_PARQUET)
    assert sorted(r[0] for r in todo(duckdb.connect())) == ["1", "2", "3"]  # first run: nothing tagged yet
    write_parquet([{"source_id": "2", "competencies": []}], config.TAGS_DIR / "run_0000.parquet", COLUMNS)
    assert sorted(r[0] for r in todo(duckdb.connect())) == ["1", "3"]
