"""Checkpoint 0 spike: dedup rate, SNI match rate and served-DB size on the full 2025 Data/IT slice."""
import os, sys
import duckdb

ads_path, scb_path, out_db = sys.argv[1:4]
c = duckdb.connect()
c.sql(f"""create table raw as select id, original_id, headline, publication_date::timestamp pub, employer.name emp_name,
  employer.organization_number orgnr, workplace_address.region_code region, workplace_address.municipality_code muni,
  occupation[1].concept_id occ, detected_language lang, keywords.enriched.skill enr_skill, keywords.extracted.skill ext_skill,
  removed, source_type
  from read_json('{ads_path}', format='newline_delimited', maximum_object_size=50000000, sample_size=-1)""")
print(c.sql("select count(*) n, count(distinct id) ids, count(distinct original_id) orig_ids, min(pub) mn, max(pub) mx, count_if(removed) removed from raw").fetchall())
print("source_type", c.sql("select source_type, count(*) from raw group by 1 order by 2 desc").fetchall())

# Dedup rule from §5.1: same employer + headline + month
c.sql("""create table dedup as select * from raw qualify row_number() over (
  partition by coalesce(orgnr, lower(emp_name)), lower(trim(headline)), date_trunc('month', pub) order by pub) = 1""")
n_raw, n_dd = c.sql("select (select count(*) from raw), (select count(*) from dedup)").fetchall()[0]
print(f"dedup: {n_raw} -> {n_dd}  removed {100*(n_raw-n_dd)/n_raw:.1f}%")
# Looser variant: same employer + headline within any month (shows cross-month reposts)
n_loose = c.sql("select count(*) from (select distinct coalesce(orgnr, lower(emp_name)), lower(trim(headline)) from raw)").fetchall()[0][0]
print(f"dedup (employer+headline, ignoring month): {n_loose} ({100*(n_raw-n_loose)/n_raw:.1f}% removed)")

print("top regions", c.sql("select region, count(*) n, round(100*n/sum(n) over (),1) pct from dedup group by 1 order by 2 desc limit 5").fetchall())
print("lang", c.sql("select lang, count(*) from dedup group by 1 order by 2 desc limit 4").fetchall())

# SCB SNI join (PeOrgNr = '16' + 10-digit org nr)
c.sql(f"""create table scb as select right(PeOrgNr::varchar, 10) orgnr, Ng1 sni, JurForm::int jurform
  from read_csv('{scb_path}', delim='\t', header=true, all_varchar=true)""")
print("scb rows", c.sql("select count(*), count(distinct orgnr) from scb").fetchall())
print("SNI match (ads)", c.sql("""select count(*) ads, count_if(d.orgnr is not null) with_orgnr,
  count_if(s.orgnr is not null) matched, count_if(s.sni is not null and s.sni not in ('00000','')) with_sni
  from dedup d left join (select distinct on (orgnr) * from scb) s using (orgnr)""").fetchall())
print("SNI match (employers)", c.sql("""select count(distinct d.orgnr), count(distinct s.orgnr)
  from dedup d left join scb s using (orgnr)""").fetchall())
print("top SNI 2-digit", c.sql("""select left(s.sni,2) sni2, count(*) n from dedup d join (select distinct on (orgnr) * from scb) s using (orgnr)
  group by 1 order by 2 desc limit 8""").fetchall())
print("jurform of matched employers", c.sql("""select jurform, count(distinct d.orgnr) from dedup d join scb s using (orgnr) group by 1 order by 2 desc limit 6""").fetchall())
print("orgnr looks like personnummer (3rd digit < 2)", c.sql("select count(distinct orgnr) from dedup where substr(orgnr,3,1) < '2'").fetchall())

# Prototype served DB: ads + ad_skills (enriched tags as stand-in for all layers) + skills
if os.path.exists(out_db): os.remove(out_db)
c.sql(f"attach '{out_db}' as out")
c.sql("""create table out.skills as select row_number() over (order by name)::usmallint skill_id, name
  from (select distinct unnest(enr_skill) name from dedup)""")
c.sql("""create table out.ads as select row_number() over (order by pub)::uinteger ad_id, id source_id,
  date_trunc('month', pub)::date "month", region region_code, muni municipality_code, occ occupation_id,
  emp_name employer_name, orgnr employer_org_nr, null::varchar industry_sni, 'unknown' seniority, lang language from dedup""")
c.sql("""create table out.ad_skills as select a.ad_id, s.skill_id, 1::utinyint layer, 1.0::float confidence
  from (select id, unnest(enr_skill) name from dedup) t join out.ads a on a.source_id = t.id join out.skills s using (name)""")
c.sql("alter table out.ads drop column source_id")
c.sql("checkpoint out")
print("proto db rows", c.sql("select (select count(*) from out.ads), (select count(*) from out.ad_skills), (select count(*) from out.skills)").fetchall())
c.close()
print(f"proto db size: {os.path.getsize(out_db)/1e6:.1f} MB")
