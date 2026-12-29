"""Step 5: the employer's industry (SNI code) from SCB's company register, joined on the org number.

Source: SCB's weekly bulk file of the register, an EU high-value dataset (docs/data-report.md §4). Only
`org nr -> SNI` is used; no names or addresses leave this step. Ads before 2021 have no org number, so the industry
covers 2021+ only. The SNI is the advertiser's industry: staffing firms (SNI 78) post for their clients.

Run: uv run python -m se_jobmarket_mcp.pipeline.industry
"""

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import duckdb
import httpx

from se_jobmarket_mcp import config
from se_jobmarket_mcp.pipeline.download import TIMEOUT, _retry, write_parquet

REGISTER_COLUMNS = {"org_nr": "VARCHAR", "sni": "VARCHAR"}


def download_register(out: Path = config.SCB_ZIP) -> Path:
    """shortcut: downloaded once and reused; the weekly refresh (Checkpoint 6) deletes it to get a newer one."""
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        response = _retry(lambda: httpx.get(config.SCB_BULK_URL, timeout=TIMEOUT).raise_for_status())
        if not zipfile.is_zipfile(io.BytesIO(response.content)):  # the server has answered 200 with an error page
            raise zipfile.BadZipFile(f"{config.SCB_BULK_URL} returned {len(response.content)} bytes that are not a zip")
        out.write_bytes(response.content)
    return out


def register_rows(lines: Iterator[str]) -> Iterator[dict]:
    """Tab-separated register lines -> {org_nr (10 digits), sni (5 digits)}; units without an SNI are skipped."""
    header = next(lines).rstrip("\r\n").split("\t")
    org, sni = header.index("PeOrgNr"), header.index("Ng1")
    for line in lines:
        fields = line.rstrip("\r\n").split("\t")
        code = fields[sni].strip()
        if code.isdigit() and code != "00000" and len(fields[org]) == 12:  # PeOrgNr is "16" + the 10-digit org nr
            yield {"org_nr": fields[org][2:], "sni": code}


def read_register(zip_path: Path) -> tuple[Iterator[dict], str]:
    """The register's rows and the name of the file inside the zip (it carries the register date)."""
    archive = zipfile.ZipFile(zip_path)
    member = next(n for n in archive.namelist() if n.endswith(".txt"))
    text = io.TextIOWrapper(archive.open(member), encoding="cp1252", errors="replace")  # names aren't used
    return register_rows(iter(text)), member


def refresh_register(register: Path, download=download_register) -> str:
    """Parse a fresh register into `register` and return its file name. If SCB's server is down, keep last week's
    register (restored from the build bucket) with a warning: an industry a week old beats a failed refresh."""
    source = register.with_suffix(".source")  # the register's file name, which carries its date
    try:
        rows, member = read_register(download())
    except (httpx.HTTPError, zipfile.BadZipFile) as e:
        if not (register.exists() and source.exists()):
            raise
        print(f"::warning::SCB register download failed ({e}); reusing the previous register {source.read_text()}")
        return source.read_text()
    write_parquet(rows, register, REGISTER_COLUMNS)
    source.write_text(member)
    return member


def join(con: duckdb.DuckDBPyConnection, register: Path, ads: Path, register_file: str, out: Path) -> None:
    """One row per ad whose employer's org nr is in the register."""
    con.sql(f"""copy (
        select a.source_id, any_value(r.sni) industry_sni, '{register_file}' register_file
        from read_parquet('{ads}') a join read_parquet('{register}') r on a.employer_org_nr = r.org_nr
        group by a.source_id
    ) to '{out}' (format parquet, compression zstd)""")


def main() -> None:
    register = config.INTERIM_DIR / "scb_sni.parquet"
    member = refresh_register(register)
    con = duckdb.connect()
    join(con, register, config.ADS_PARQUET, member, config.INDUSTRY_PARQUET)
    con.sql(f"""select year(a.published_at) y, count(*) ads, count(a.employer_org_nr) with_org_nr,
                       count(i.industry_sni) with_sni, round(100 * count(i.industry_sni) / count(*), 1) pct
                from read_parquet('{config.ADS_PARQUET}') a
                left join read_parquet('{config.INDUSTRY_PARQUET}') i using (source_id)
                group by 1 order by 1""").show()


if __name__ == "__main__":
    main()
