"""Keep only Data/IT ads and flatten them to the fields this project uses.

Data/IT is the Data/IT occupation field, plus a few Data/IT occupations the taxonomy files elsewhere, plus ads in other
fields whose title names a Data/IT role (DECISIONS C29); `included_by` records which.

Works on records from the archive and from both APIs, whose schemas differ (e.g. `occupation_field` is a list in the
archive and an object in the APIs). Output fields are a whitelist, so contact data (`application_contacts`, employer
e-mail and phone) never leaves this step.
"""

import re

from se_jobmarket_mcp.config import DATA_IT_FIELD

# Output schema; DuckDB reads the rows with exactly these types.
COLUMNS = {
    "source_id": "VARCHAR",  # original_id, or the API id when JobSearch has no original_id
    "original_id": "VARCHAR",
    "source": "VARCHAR",  # archive:<period> | historical_api | jobsearch
    "source_type": "VARCHAR",
    "version_ts": "BIGINT",
    "published_at": "TIMESTAMP",
    "headline": "VARCHAR",
    "description": "VARCHAR",  # full text: build-time only, never served
    "occupation_id": "VARCHAR",
    "occupation_group_id": "VARCHAR",
    "employer_name": "VARCHAR",
    "employer_org_nr": "VARCHAR",
    "region_code": "VARCHAR",
    "region": "VARCHAR",
    "municipality_code": "VARCHAR",
    "experience_required": "BOOLEAN",
    "vacancies": "INTEGER",  # number_of_vacancies: how many people the one ad hires
    "working_hours": "VARCHAR",  # full_time | part_time | both (DECISIONS C10)
    "language": "VARCHAR",  # ours, same method for every source
    "jobtech_language": "VARCHAR",  # archive only; kept to check our detector against
    "included_by": "VARCHAR",  # field | occupation | title (C29)
}


def _as_list(value) -> list[dict]:
    """Taxonomy fields are a list in the archive and a single object in the APIs."""
    if isinstance(value, list):
        return [v or {} for v in value] or [{}]
    return [value or {}]


def is_data_it(ad: dict) -> bool:
    return any(f.get("concept_id") == DATA_IT_FIELD for f in _as_list(ad.get("occupation_field")))


# Data/IT jobs the taxonomy files under another field (DECISIONS C29): included whatever the title says
DATA_IT_OCCUPATIONS = {
    "9U5Y_9Ji_uJq": "Dataingenjör",  # SSYK 3113, engineering
    "eTVL_hfE_Lyh": "Dataanalytiker",  # SSYK 2431, marketing
    "cEY1_Bh8_URP": "CIO/IT-chef",
    "yYHo_Ss4_Rw8": "Driftchef, data",
    "uXRf_emU_Fou": "GIS-ingenjör",
}
# Outside the Data/IT field: a title that names a Data/IT role. Tech management, sales, PhD and thesis ads count
# (Eduardo, C29); "Business Developer", "systemingenjör" (systems engineering) and a bare "programmering" do not.
_DEV = (
    r"software|mjukvaru|system|web|webb|app|mobil|mobile|front[- ]?end|back[- ]?end|full[- ]?stack|java|python|"
    r"\.net|c#|c\+\+|php|ios|android|react|game|spel|embedded|cloud|devops|bi|data|databas|sql|ai|ml|salesforce|applikations?|"
    r"sap|abap|unity|integration|plattforms?|platform"
)
_ROLE = r"software|mjukvaru|front[- ]?end|back[- ]?end|full[- ]?stack|cloud|devops|platform|data|ml|ai|embedded|qa"
TECH_TITLE = re.compile(
    r"(?<![\w-])(?:"
    rf"(?:{_DEV})[- ]?(?:developer|utvecklare)s?|(?:{_ROLE})[- ]?(?:engineer|ingenjör)(?:s|er)?|"
    r"software\w*|mjukvaru\w*|programmerare|programmers?|devops\w*|site reliability|sre|mlops|"
    r"backend\w*|back-end\w*|frontend\w*|front-end\w*|full[ -]?stack\w*|embedded\w*|inbyggda system|"
    r"data[ -]?scien\w*|data[ -]?analy\w*|dataanalys\w*|analytics engineer\w*|data[ -]?architect\w*|dataarkitekt\w*|"
    r"data warehouse|datalager\w*|business intelligence|bi[- ](?:analytiker|analyst|konsult|consultant|specialist)|"
    r"machine learning|maskininlärning\w*|deep learning|artificiell intelligens|artificial intelligence|"
    r"cloud[- ](?:architect|arkitekt|consultant|konsult|specialist|solutions?|tekniker|technician|sales|säljare)\w*|"
    r"ai[- ](?:specialist|researcher|forskare|arkitekt|architect)\w*|computer science|datavetenskap\w*|datateknik\w*|"
    r"it[- ](?:tekniker|support|konsult|consultant|arkitekt|architect|säkerhet|security|specialist|administratör|"
    r"administrator|projektledare|project manager|chef|manager|strateg|samordnare|ansvarig|drift|operations)\w*|"
    r"head of it|cyber ?security|cybersäkerhet\w*|informationssäkerhet\w*|"
    r"security (?:engineer|analyst|architect|specialist)s?|penetrationstest\w*|penetration test\w*|"
    r"testautomat\w*|test automation|system(?:administratör|förvaltare|arkitekt|vetare)\w*|"
    r"databas\w*|database\w*|gis[- ]\w+|nätverks(?:tekniker|ingenjör|arkitekt)\w*|network (?:engineer|architect)s?"
    r")(?![\w])",
    re.IGNORECASE,
)
NOT_TECH_TITLE = re.compile(  # teaching or machining jobs
    r"cnc|lärare|teacher|pedagog|utbildare|kursledare|kursansvarig|instruktör|instructor|trainer", re.IGNORECASE
)
# a bare "AI" only in research titles ("PhD student position in Neuro-symbolic AI"); elsewhere it is mostly
# "AI-fokus" in marketing or communication jobs
ACADEMIC_AI = re.compile(
    r"(?=.*\b(?:doktorand\w*|phd|postdo\w*|exjobb\w*|examensarbete\w*|thesis|forskar\w*|researcher|amanuens|"
    r"lektor\w*|adjunkt\w*|professor\w*)\b)(?=.*(?<![\w-])ai(?![\w]))",
    re.IGNORECASE,
)


def included_by(ad: dict) -> str | None:
    """Why an ad is in scope: 'field' (Data/IT), 'occupation' (a Data/IT occupation elsewhere), 'title', or None."""
    if is_data_it(ad):
        return "field"
    if _as_list(ad.get("occupation"))[0].get("concept_id") in DATA_IT_OCCUPATIONS:
        return "occupation"
    headline = ad.get("headline") or ""
    if (TECH_TITLE.search(headline) or ACADEMIC_AI.search(headline)) and not NOT_TECH_TITLE.search(headline):
        return "title"
    return None


_SV = frozenset("och att är för med som vi du på av ett det till har kommer inom eller din vår oss hos kan ska".split())
_EN = frozenset("and the to of you we with for is are our your will be on or this that have who us".split())
_WORD = re.compile(r"[a-zåäöé]+")


def detect_language(text: str) -> str | None:
    """'sv' or 'en' by stopword count; None when there is too little text to tell."""
    words = _WORD.findall(text.lower())
    sv = sum(w in _SV for w in words)
    en = sum(w in _EN for w in words)
    if sv + en < 5 or sv == en:
        return None
    return "sv" if sv > en else "en"


def normalize_org_nr(value) -> str | None:
    """10-digit org number; drops dashes and the '16' century prefix some sources use."""
    digits = re.sub(r"\D", "", str(value or ""))
    return digits[-10:] if len(digits) in (10, 12) else None


def region_code(address: dict) -> str | None:
    """County code; 2016-2017 ads only have a municipality, whose first two digits are the county."""
    code = address.get("region_code") or (address.get("municipality_code") or "")[:2]
    return code if code.isdigit() and code != "90" else None  # 90 = "Ospecificerad arbetsort"; 2016-17 also "ALLA"


_HOURS = {"heltid": "full_time", "deltid": "part_time", "heltid/deltid": "both"}


def working_hours(value) -> str | None:
    """Normalize `working_hours_type`, whose label casing changes by year ("Heltid", "HELTID")."""
    return _HOURS.get((_as_list(value)[0].get("label") or "").strip().lower())


def to_row(ad: dict, source: str) -> dict:
    occupation = _as_list(ad.get("occupation"))[0]
    group = _as_list(ad.get("occupation_group"))[0]
    employer = ad.get("employer") or {}
    address = ad.get("workplace_address") or {}
    headline = ad.get("headline") or ""
    description = (ad.get("description") or {}).get("text") or ""
    original_id = str(ad["original_id"]) if ad.get("original_id") else None
    return {
        "source_id": original_id or str(ad["id"]),
        "original_id": original_id,
        "source": source,
        "source_type": ad.get("source_type"),
        "version_ts": ad.get("timestamp"),
        "published_at": ad.get("publication_date"),
        "headline": headline,
        "description": description,
        "occupation_id": occupation.get("concept_id"),
        "occupation_group_id": group.get("concept_id"),
        "employer_name": employer.get("name"),
        "employer_org_nr": normalize_org_nr(employer.get("organization_number")),
        "region_code": region_code(address),
        "region": address.get("region"),
        "municipality_code": address.get("municipality_code"),
        "experience_required": ad.get("experience_required"),
        "vacancies": ad.get("number_of_vacancies"),
        "working_hours": working_hours(ad.get("working_hours_type")),
        "language": detect_language(f"{headline} {description}"),
        "jobtech_language": ad.get("detected_language"),
        "included_by": included_by(ad),
    }
