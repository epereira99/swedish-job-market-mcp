"""Step 2: deduplicate data/interim/*.parquet into data/ads.parquet and print the ingestion report.

Run: uv run python -m se_jobmarket_mcp.pipeline.dedup
"""

import duckdb

from se_jobmarket_mcp import config

DEDUP_SQL = r"""
-- 1. One row per ad: the same ad can come from the archive and an API, or as several API versions, and some 2016
--    archive ads appear once per workplace. Prefer the archive copy, then the newest version; archive copies have no
--    version_ts, so the later publication breaks the tie (an ad republished across a year boundary is in two
--    archive files), and finally the whole row, so a rebuild always picks the same one. Every county and the largest
--    vacancy count of all copies are kept, as in step 2.
create or replace table versions as
select * replace (max(vacancies) over ad as vacancies), list_distinct(list(region_code) over ad) as ad_regions
from interim
window ad as (partition by source_id)
qualify row_number() over (
    partition by source_id
    order by starts_with(source, 'archive') desc, version_ts desc nulls last, published_at desc, source desc,
             interim::varchar) = 1;

-- 2. Reposts: same employer + headline in the same month count once (CLAUDE.md §5.1). This also merges an ad seen
--    in both APIs, which share no id. The earliest copy is kept (a Data/IT-field copy first, C29, so a repost filed
--    under another occupation never replaces it), plus every county the group was posted in and its
--    largest vacancy count (copies each say "1", so summing would count the copies again).
create or replace table ads as
with keyed as (
    select *, coalesce(employer_org_nr, lower(trim(employer_name))) as k_employer,
              lower(regexp_replace(trim(headline), '\s+', ' ', 'g')) as k_headline,
              date_trunc('month', published_at) as k_month
    from versions)
select * exclude (k_employer, k_headline, k_month, ad_regions) replace (max(vacancies) over grp as vacancies),
       list_sort(list_distinct(flatten(list(ad_regions) over grp))) as region_codes
from keyed
window grp as (partition by k_employer, k_headline, k_month)
qualify row_number() over (
    partition by k_employer, k_headline, k_month
    order by coalesce(included_by = 'field', false) desc, published_at, source_id) = 1;
"""


def dedup(con: duckdb.DuckDBPyConnection) -> None:
    """Build `versions` and `ads` from a table named `interim`."""
    con.sql(DEDUP_SQL)


def report(con: duckdb.DuckDBPyConnection) -> None:
    print("\n## Ads per year (interim -> one per ad -> after repost dedup)")
    con.sql("""
        with i as (select year(published_at) y, count(*) n from interim group by 1),
             v as (select year(published_at) y, count(*) n from versions group by 1),
             a as (select year(published_at) y, count(*) n from ads group by 1)
        select y as year, i.n as interim, v.n as one_per_ad, a.n as ads,
               round(100 * (1 - a.n / i.n), 1) as pct_removed
        from i join v using (y) join a using (y)
        union all
        select null, (select count(*) from interim), (select count(*) from versions), (select count(*) from ads),
               round(100 * (1 - (select count(*) from ads) / (select count(*) from interim)), 1)
        order by year nulls last""").show(max_rows=30)
    print("## Ads per source")
    con.sql("select source, count(*) n from ads group by 1 order by 1").show(max_rows=30)
    print("## Ads per county (all years; an ad posted in several counties counts in each)")
    con.sql("""select region_code, count(*) n, round(100 * n / (select count(*) from ads), 1) pct_of_ads
               from (select unnest(if(len(region_codes) = 0, [null], region_codes)) region_code from ads)
               group by 1 order by n desc""").show(max_rows=30)
    con.sql("""select len(region_codes) counties, count(*) ads from ads group by 1 order by 1""").show(max_rows=30)
    print("## Vacancies per ad (number_of_vacancies; null = source has no value)")
    con.sql("""select source, count(*) ads, round(100 * count(vacancies) / count(*), 1) pct_filled,
                      sum(vacancies) vacancies, max(vacancies) max_per_ad
               from ads group by 1 order by 1""").show(max_rows=30)
    print("## Language (ours) and agreement with JobTech's label where the archive has one")
    con.sql("""select language, count(*) n, round(100 * n / sum(n) over (), 1) pct from ads group by 1
               order by n desc""").show()
    con.sql("""select count(*) compared, round(100 * count_if(language = jobtech_language) / count(*), 1) pct_agree
               from ads where jobtech_language in ('sv', 'en')""").show()
    print("## Columns in ads.parquet")
    print(", ".join(c[0] for c in con.sql("describe ads").fetchall()))


def main() -> None:
    con = duckdb.connect()
    ads = [f"{config.INTERIM_DIR}/{name}.parquet" for name in ("archive_*", "historical_api", "jobsearch")]
    con.sql(f"create table interim as select * from read_parquet({ads})")  # not the other interim files (SCB)
    dedup(con)
    part = config.ADS_PARQUET.with_name(config.ADS_PARQUET.name + ".part")
    con.sql(f"copy ads to '{part}' (format parquet, compression zstd)")
    part.rename(config.ADS_PARQUET)
    report(con)


if __name__ == "__main__":
    main()
