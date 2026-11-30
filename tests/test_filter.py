import json

from se_jobmarket_mcp.pipeline.download import archive_periods
from se_jobmarket_mcp.pipeline.filter import (
    COLUMNS,
    detect_language,
    included_by,
    is_data_it,
    normalize_org_nr,
    region_code,
    to_row,
    working_hours,
)

DATA_IT = {"concept_id": "apaJ_2ja_LuF", "label": "Data/IT"}
OTHER = {"concept_id": "NYW6_mP6_vwf", "label": "Hälso- och sjukvård"}


def ad(**overrides) -> dict:
    """Synthetic archive-shaped ad, including the contact fields that must be dropped."""
    base = {
        "id": "hash1",
        "original_id": "123",
        "headline": "Data Engineer",
        "description": {"text": "Vi söker en data engineer som kan Python och SQL. Du kommer att arbeta med oss."},
        "publication_date": "2025-03-12T08:26:51",
        "timestamp": 1741768011000,
        "occupation_field": [DATA_IT],
        "occupation": [{"concept_id": "occ1"}],
        "occupation_group": [{"concept_id": "grp1"}],
        "employer": {
            "name": "Acme AB",
            "organization_number": "556639-6387",
            "email": "hr@acme.se",
            "phone_number": "+46 70 123 45 67",
        },
        "application_contacts": [{"name": "Anna Andersson", "email": "anna@acme.se", "telephone": "070-1234567"}],
        "workplace_address": {"region_code": "01", "region": "Stockholms län", "municipality_code": "0180"},
        "detected_language": "sv",
    }
    return base | overrides


def test_is_data_it_archive_list_and_api_object():
    assert is_data_it(ad())
    assert is_data_it(ad(occupation_field=DATA_IT))  # API shape
    assert not is_data_it(ad(occupation_field=[OTHER]))
    assert not is_data_it(ad(occupation_field=OTHER))
    assert not is_data_it(ad(occupation_field=None))
    assert not is_data_it(ad(occupation_field=[]))
    assert not is_data_it(ad(occupation_field=[{"concept_id": None}]))  # unpatched 2018/2019 shape


def test_to_row_has_exactly_the_schema_and_no_contact_data():
    row = to_row(ad(), "archive:2025")
    assert set(row) == set(COLUMNS)
    dumped = json.dumps(row, ensure_ascii=False)
    for secret in ("Anna Andersson", "anna@acme.se", "070-1234567", "hr@acme.se", "+46 70 123 45 67"):
        assert secret not in dumped


def test_to_row_flattens_both_shapes():
    row = to_row(ad(), "archive:2025")
    api_row = to_row(ad(occupation={"concept_id": "occ1"}, occupation_group={"concept_id": "grp1"}), "historical_api")
    assert row["occupation_id"] == api_row["occupation_id"] == "occ1"
    assert api_row["occupation_group_id"] == "grp1"
    assert row["employer_org_nr"] == "5566396387"
    assert row["language"] == "sv"


def test_source_id_falls_back_to_id_when_original_id_missing():
    assert to_row(ad(original_id=None), "jobsearch")["source_id"] == "hash1"
    assert to_row(ad(original_id=22975215), "archive:2019")["source_id"] == "22975215"  # int in 2018-2019 files


def test_region_code_falls_back_to_municipality_prefix():
    assert region_code({"region_code": "14", "municipality_code": "1480"}) == "14"
    assert region_code({"region_code": None, "municipality_code": "0180"}) == "01"  # 2016-2017 shape
    assert region_code({"region_code": "90", "municipality_code": None}) is None  # unspecified workplace
    assert region_code({"region_code": None, "municipality_code": "ALLA"}) is None  # 2016-2017 "all municipalities"
    assert region_code({}) is None


def test_working_hours_normalizes_labels_from_every_year():
    assert working_hours({"label": "Heltid"}) == "full_time"  # API object
    assert working_hours([{"label": "HELTID"}]) == "full_time"  # 2019 archive casing
    assert working_hours({"label": "Deltid"}) == "part_time"
    assert working_hours({"label": "Heltid/Deltid"}) == "both"  # 2016 only
    assert working_hours({"label": ""}) is None
    assert working_hours(None) is None
    assert to_row(ad(working_hours_type={"label": "Deltid"}), "jobsearch")["working_hours"] == "part_time"


def test_normalize_org_nr():
    assert normalize_org_nr("556639-6387") == "5566396387"
    assert normalize_org_nr("165566396387") == "5566396387"
    assert normalize_org_nr(None) is None
    assert normalize_org_nr("123") is None


def test_detect_language():
    assert detect_language("Vi söker en utvecklare som vill arbeta med oss och ha kul på jobbet") == "sv"
    assert detect_language("We are looking for a developer who will work with our team on the platform") == "en"
    assert detect_language("Python SQL Kubernetes") is None


def test_archive_periods_skips_old_years_and_superseded_quarters():
    html = " ".join(f"{p}_beta1_jsonl.zip" for p in ["2015", "2016", "2025", "2025-Q4", "2026-Q1", "2026-Q2"])
    assert archive_periods(html) == ["2016", "2025", "2026-Q1", "2026-Q2"]


def _outside(headline, occupation="occ1"):
    return ad(headline=headline, occupation_field=[OTHER], occupation=[{"concept_id": occupation}])


def test_included_by_field_occupation_or_title():
    assert included_by(ad()) == "field"
    assert included_by(_outside("Dataingenjör", occupation="9U5Y_9Ji_uJq")) == "occupation"  # SSYK 3113
    assert included_by(_outside("IT-chef", occupation="cEY1_Bh8_URP")) == "occupation"
    for title in [
        "Senior Data Engineer",
        "Python-utvecklare",
        "Javautvecklare",
        "Embedded Software Engineer",
        "Account Manager - Software",  # tech sales count (C29)
        "Doktorand i datavetenskap med inriktning mot maskininlärning",  # so do PhD ads
        "PhD student position in Neuro-symbolic AI",
        "Exjobb: AI för prediktivt underhåll",
        "Cloud Architect",
        "Informationssäkerhetsspecialist",
    ]:
        assert included_by(_outside(title)) == "title", title
    for title in [
        "Business Developer",
        "Systemingenjör till Saab",  # systems engineering, not Data/IT
        "Lärare i programmering",
        "Kursledare i IT-säkerhet",
        "CNC PROGRAMMERARE",
        "Product developer assistant - apparel",
        "Kommunikatör till verksamhetsområde AI",  # a bare "AI" only counts in research titles
        "Billing Assistant to a Global Leader in Cloud Communications",
        "Ekonomiassistent",
    ]:
        assert included_by(_outside(title)) is None, title
