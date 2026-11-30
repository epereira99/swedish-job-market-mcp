import json, sys, glob, os, collections
DATAIT = "apaJ_2ja_LuF"
print(f"{'file':8} {'n':>6} {'dataIT':>6} {'%':>5} {'orgnr%':>6} {'orgDIT%':>7} {'sv%':>4} {'enrSk':>5} {'mhSk':>5} {'muni%':>5} {'txtlen':>6} {'contacts%':>8} {'empMail%':>8}")
for f in sorted(glob.glob(sys.argv[1] + "/*.sample.jsonl")):
    c = collections.Counter(); txt = []
    for line in open(f):
        d = json.loads(line); c["n"] += 1
        fields = [x.get("concept_id") for x in (d.get("occupation_field") or [])]
        dit = DATAIT in fields
        org = bool((d.get("employer") or {}).get("organization_number"))
        c["dit"] += dit; c["org"] += org; c["orgdit"] += org and dit
        c["sv"] += d.get("detected_language") == "sv"
        c["muni"] += bool((d.get("workplace_address") or {}).get("municipality_code"))
        c["contacts"] += bool(d.get("application_contacts"))
        c["empmail"] += bool((d.get("employer") or {}).get("email") or (d.get("employer") or {}).get("phone_number"))
        if dit:
            c["enr"] += len(((d.get("keywords") or {}).get("enriched") or {}).get("skill") or [])
            c["mh"] += len((d.get("must_have") or {}).get("skills") or []) + len((d.get("nice_to_have") or {}).get("skills") or [])
            txt.append(len((d.get("description") or {}).get("text") or ""))
    n, k = c["n"], max(c["dit"], 1)
    print(f"{os.path.basename(f)[:7]:8} {n:6} {c['dit']:6} {100*c['dit']/n:5.1f} {100*c['org']/n:6.1f} {100*c['orgdit']/k:7.1f} {100*c['sv']/n:4.0f} {c['enr']/k:5.1f} {c['mh']/k:5.1f} {100*c['muni']/n:5.1f} {sorted(txt)[len(txt)//2] if txt else 0:6} {100*c['contacts']/n:8.1f} {100*c['empmail']/n:8.1f}")
