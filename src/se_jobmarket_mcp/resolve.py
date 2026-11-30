"""Free text -> canonical ids (skills, counties, occupations, industries, employers), for the MCP tools.

A term resolves on an exact match of an id, name or alias, ignoring case. Otherwise the caller gets candidates: entries
containing the term, then close spellings ("kuberentes" -> Kubernetes). For counties, occupations and industries a
term that starts a word in exactly one name resolves too ("Stockholm" -> Stockholms län); for skills it never does,
because "machine" is not "machine learning".
"""

import difflib
from dataclasses import dataclass, field

import duckdb

from se_jobmarket_mcp import query

KINDS = ("skill", "category", "region", "occupation", "industry", "employer", "seniority")
# the big cities, whose names differ from their county's ("Göteborg" is in Västra Götalands län)
CITY_COUNTIES = {"göteborg": "14", "gothenburg": "14", "malmö": "12", "malmo": "12"}
MAX_EMPLOYER_NAMES = 50
# English search terms for the Swedish taxonomy names (Claude's translations, not official labels; DECISIONS C32):
# assistants ask for "IT consultancies", "staffing agencies" or "software developers"
EN_OCCUPATION_GROUPS = {  # by SSYK 2012 code
    "2511": ["systems analysts", "it architects", "solution architects"],
    "2512": ["software developers", "software and systems developers", "software engineers", "system developers"],
    "2513": ["game developers", "games and digital media developers"],
    "2514": ["software testers", "testers", "test managers", "qa engineers"],
    "2515": ["system managers", "application managers"],
    "2516": ["it security specialists", "security specialists", "cybersecurity specialists"],
    "2519": ["other it specialists"],
    "3511": ["it operations technicians"],
    "3512": ["it support technicians", "support technicians", "helpdesk"],
    "3513": ["system administrators", "sysadmins"],
    "3514": ["network technicians", "network and systems technicians"],
    "3515": ["web administrators", "webmasters"],
}
SENIORITY_TERMS = {  # everyday words for the levels (seniority.py sets them by rules on the title and text)
    "student": [
        "students",
        "thesis",
        "master thesis",
        "exjobb",
        "examensarbete",
        "internship",
        "intern",
        "praktik",
        "summer job",
        "sommarjobb",
        "student job",
    ],
    "junior": ["entry level", "entry-level", "graduate", "graduates", "new graduate", "nyexaminerad", "trainee"],
    "mid": ["mid-level", "mid level", "medior", "intermediate", "experienced"],
    "senior": ["lead", "principal", "expert", "seniors"],
    "unknown": ["not labelled", "unlabelled"],
}
EN_INDUSTRIES = {  # by 2-digit SNI 2007 division
    "62": [
        "it consultancies",
        "it consultancy",
        "it consulting",
        "it services",
        "computer programming",
        "software companies",
    ],
    "78": ["staffing agencies", "staffing", "recruitment agencies", "recruitment", "employment agencies"],
    "70": ["management consultancies", "management consulting", "head offices"],
    "71": ["engineering consultancies", "engineering consulting", "architecture"],
    "84": ["public administration", "public sector", "government", "authorities"],
    "64": ["banks", "banking", "financial services", "finance"],
    "65": ["insurance"],
    "85": ["education", "universities", "schools"],
    "86": ["health care", "healthcare", "hospitals"],
    "46": ["wholesale"],
    "47": ["retail"],
    "58": ["publishing", "software publishing"],
    "61": ["telecommunications", "telecom"],
    "63": ["information services", "data processing", "hosting"],
    "72": ["research and development", "research", "r&d"],
    "29": ["automotive", "motor vehicles", "car manufacturers"],
    "30": ["aerospace", "defence", "defense", "other transport equipment"],
    "26": ["electronics", "computers and electronics"],
}


@dataclass
class Entry:
    id: str
    name: str
    ads: int
    terms: list[str]  # casefolded
    extra: dict = field(default_factory=dict)  # shown to the caller: category, kind, ...

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, **self.extra, "ads": self.ads}


@dataclass
class Resolution:
    term: str
    match: dict | None = None
    candidates: list[dict] = field(default_factory=list)


def _occupation(cid: str, name: str, kind: str, ssyk_or_group: str | None, ads: int) -> Entry:
    if kind == "occupation_group":
        return Entry(cid, name, ads, [cid, name.casefold(), ssyk_or_group], {"kind": kind, "ssyk": ssyk_or_group})
    return Entry(cid, name, ads, [cid, name.casefold()], {"kind": kind, "group": ssyk_or_group})


class Resolver:
    def __init__(self, con: duckdb.DuckDBPyConnection):
        self.con = con
        self.entries = {
            "skill": [
                Entry(sid, name, ads, [sid, name.casefold(), *(a.casefold() for a in aliases)], {"category": cat})
                for sid, name, cat, aliases, ads in query.skills(con)
            ],
            "region": [
                Entry(code, name, ads, [code, name.casefold(), name.casefold().removesuffix(" län")])
                for code, name, ads in query.regions(con)
            ],
            "occupation": [_occupation(*row) for row in query.occupations(con)],
            "industry": [Entry(sni, name, ads, [sni, name.casefold()]) for sni, name, ads in query.industries(con)],
            "category": [
                Entry(cat, cat, ads, [cat, cat.replace("_", " ")], {"skills": names})
                for cat, _, names, ads in query.categories(con)
            ],
        }
        self.entries["seniority"] = [
            Entry(level, level, ads, [level, *SENIORITY_TERMS.get(level, [])])
            for level, ads in query.seniority_levels(con)
        ]
        self.members = {cat: ids for cat, ids, _, _ in query.categories(con)}  # category -> its skill ids
        for e in self.entries["occupation"]:
            e.terms += EN_OCCUPATION_GROUPS.get(e.extra.get("ssyk") or "", [])
        for e in self.entries["industry"]:
            e.terms += EN_INDUSTRIES.get(e.id, [])
        for city, code in CITY_COUNTIES.items():
            for e in self.entries["region"]:
                if e.id == code:
                    e.terms.append(city)

    def resolve(self, term: str, kind: str) -> Resolution:
        if kind == "employer":
            return self._employer(term)
        entries, text = self.entries[kind], term.strip().casefold()
        exact = [e for e in entries if text in e.terms]
        if exact:
            return Resolution(term, exact[0].public())
        containing = [e for e in entries if len(text) >= 3 and any(text in t for t in e.terms)]
        # a word start, not any substring: "Norrland" is not Västernorrlands län
        starting = [e for e in containing if any(t.startswith(text) or f" {text}" in t for t in e.terms)]
        if len(starting) == 1 and kind not in ("skill", "category"):
            return Resolution(term, starting[0].public())
        close = difflib.get_close_matches(text, [t for e in entries for t in e.terms], n=5, cutoff=0.75)
        similar = [e for e in entries if any(t in close for t in e.terms)]
        ranked = sorted(containing, key=lambda e: -e.ads)[:10] + [e for e in similar if e not in containing]
        return Resolution(term, None, [e.public() for e in ranked[:10]])

    def _employer(self, term: str) -> Resolution:
        """Every employer name containing the term ("Spotify" -> "Spotify AB"), if there are few enough."""
        text = term.strip()
        names = query.employers(self.con.cursor(), text, MAX_EMPLOYER_NAMES + 1) if len(text) >= 3 else []
        found = [{"name": n, "ads": ads} for n, ads in names]
        if found and len(found) <= MAX_EMPLOYER_NAMES:
            return Resolution(term, {"names": [f["name"] for f in found], "ads": sum(f["ads"] for f in found)})
        return Resolution(term, None, found[:10])

    def names(self, kind: str) -> dict[str, str]:
        return {e.id: e.name for e in self.entries[kind]}
