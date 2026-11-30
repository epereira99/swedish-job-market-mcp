"""Paths and source constants shared by the pipeline."""

from pathlib import Path

# shortcut: paths are relative to the repo root (where the pipeline runs); make them configurable when that changes
DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
ADS_PARQUET = DATA_DIR / "ads.parquet"
TAGS_DIR = INTERIM_DIR / "jobtech_tags"  # one Parquet part per tagging run, keyed by source_id
SKILLS_DIR = DATA_DIR / "ad_skills"  # one Parquet per extraction layer: layer1.parquet, layer2.parquet, ...
SKILLS_YAML = Path("skills.yaml")
SENIORITY_PARQUET = DATA_DIR / "seniority.parquet"  # one row per ad: seniority, method (rules), signal
INDUSTRY_PARQUET = DATA_DIR / "industry.parquet"  # one row per ad with a known employer industry (SNI)
SCB_ZIP = RAW_DIR / "scb_bulkfil.zip"
SCB_BULK_URL = "https://vardefulla-datamangder.bolagsverket.se/scb/scb_bulkfil.zip"  # SCB company register, weekly
TAXONOMY_JSON = RAW_DIR / "taxonomy.json"  # local copy of the JobTech Taxonomy names the served file needs
TAXONOMY_GRAPHQL = "https://taxonomy.api.jobtechdev.se/v1/taxonomy/graphql"
DB_PATH = DATA_DIR / "jobmarket.duckdb"  # built here by the pipeline; the server reads it via SE_JOBMARKET_DB

DATA_IT_FIELD = "apaJ_2ja_LuF"  # JobTech taxonomy concept id of the Data/IT occupation field
FIRST_YEAR = 2016

_ARCHIVE = "https://data.jobtechdev.se/annonser/historiska/berikade/kompletta"
ARCHIVE_INDEX_URL = f"{_ARCHIVE}/index.html"
ARCHIVE_FILE_URL = _ARCHIVE + "/{period}_beta1_jsonl.zip"
HISTORICAL_API = "https://historical.api.jobtechdev.se/search"  # closed ads, updated continuously
JOBSEARCH_API = "https://jobsearch.api.jobtechdev.se/search"  # open ads only
ENRICHMENTS_API = "https://jobad-enrichments-api.jobtechdev.se/enrichtextdocuments"  # JobTech's skill tagger
