import json, time, urllib.parse, urllib.request, re
SSC = '(TITLE_ABS:"systemic sclerosis" OR TITLE_ABS:scleroderma)'
MOD = json.load(open("counts.json"))
Q = {
 "UVA1 phototherapy": '(TITLE_ABS:UVA1 OR TITLE_ABS:"UVA-1" OR TITLE_ABS:"ultraviolet A1")',
 "Extracorporeal photopheresis": 'TITLE_ABS:photopheresis',
 "Vagus nerve stimulation": '(TITLE_ABS:"vagus nerve stimulation" OR TITLE_ABS:"vagal nerve stimulation" OR TITLE_ABS:"vagal stimulation" OR TITLE_ABS:taVNS)',
 "N-acetylcysteine": '(TITLE_ABS:acetylcysteine OR TITLE_ABS:"N-acetyl cysteine")',
 "Probiotics": 'TITLE_ABS:probiotic*',
 "Ginkgo": 'TITLE_ABS:ginkgo',
 "L-arginine": '(TITLE_ABS:"L-arginine" AND TITLE_ABS:supplement*)',
}
def get(q):
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&pageSize=10&query="
           + urllib.parse.quote(q))
    req = urllib.request.Request(url, headers={"User-Agent": "SCLERO37-research-workbench/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r).get("resultList", {}).get("result", [])
out = {}
for name, m in Q.items():
    recs = get(f'{SSC} AND {m} AND PUB_TYPE:"randomized controlled trial"')
    out[name] = [{"pmid": r.get("pmid"), "year": r.get("pubYear"), "title": r.get("title"),
                  "journal": (r.get("journalInfo") or {}).get("journal", {}).get("title"),
                  "abstract": re.sub(r"<[^>]+>", "", r.get("abstractText") or "")} for r in recs]
    time.sleep(0.3)
json.dump(out, open("rcts.json", "w"), indent=1)
for name, recs in out.items():
    print(f"\n### {name}")
    for r in recs:
        tag = "SSc" if re.search(r"systemic sclerosis", (r['title'] or '') + r['abstract'], re.I) else "?? (check: may be localised/morphea)"
        print(f"  [{r['year']}] PMID {r['pmid']} [{tag}] {r['title'][:120]}")
