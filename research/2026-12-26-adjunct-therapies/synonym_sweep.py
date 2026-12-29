#!/usr/bin/env python3
"""Re-run adjunct therapy searches with compound, device, and brand synonyms.

Addresses known issue `lay-term-search-misses-compound-trials`: searching only
lay names misses trials titled by chemical/generic/brand/device name.
Outputs `counts_synonyms.json` and `rcts_synonyms.json` alongside the original
`counts.json` / `rcts.json` so both the baseline and synonym-expanded runs stay
reproducible.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SSC = '(TITLE_ABS:"systemic sclerosis" OR TITLE_ABS:scleroderma)'
UA = {"User-Agent": "SCLERO37-research-workbench/1.0"}

MOD_SYNONYMS = {
    "Hyperbaric oxygen": (
        '(TITLE_ABS:"hyperbaric oxygen" OR TITLE_ABS:"hyperbaric oxygenation" '
        'OR TITLE_ABS:HBOT)'
    ),
    "Red light / photobiomodulation / low-level laser": (
        '(TITLE_ABS:photobiomodulation OR TITLE_ABS:"low-level laser" '
        'OR TITLE_ABS:"low level laser" OR TITLE_ABS:"red light" '
        'OR TITLE_ABS:"laser therapy" OR TITLE_ABS:LLLT '
        'OR TITLE_ABS:"water-filtered infrared" OR TITLE_ABS:wIRA '
        'OR TITLE_ABS:"light-emitting diode")'
    ),
    "UVA1 phototherapy": (
        '(TITLE_ABS:UVA1 OR TITLE_ABS:"UVA-1" OR TITLE_ABS:"ultraviolet A1" '
        'OR TITLE_ABS:"ultraviolet A-1" OR TITLE_ABS:"UVA phototherapy")'
    ),
    "Extracorporeal photopheresis": (
        '(TITLE_ABS:photopheresis OR TITLE_ABS:photochemotherapy '
        'OR TITLE_ABS:methoxsalen OR TITLE_ABS:"8-methoxypsoralen" '
        'OR TITLE_ABS:"8-MOP" OR TITLE_ABS:Therakos OR TITLE_ABS:Uvadex)'
    ),
    "Vagus nerve stimulation": (
        '(TITLE_ABS:"vagus nerve stimulation" OR TITLE_ABS:"vagal nerve stimulation" '
        'OR TITLE_ABS:"vagal stimulation" OR TITLE_ABS:taVNS OR TITLE_ABS:tVNS '
        'OR TITLE_ABS:"auricular vagus" OR TITLE_ABS:gammaCore OR TITLE_ABS:Nurosym)'
    ),
    "Psilocybin / psychedelics": (
        '(TITLE_ABS:psilocybin OR TITLE_ABS:psilocin OR TITLE_ABS:psychedelic* '
        'OR TITLE_ABS:lysergide OR TITLE_ABS:MDMA OR TITLE_ABS:ayahuasca '
        'OR TITLE_ABS:dimethyltryptamine OR TITLE_ABS:mescaline)'
    ),
    "Medicinal mushrooms": (
        '(TITLE_ABS:Ganoderma OR TITLE_ABS:reishi OR TITLE_ABS:Hericium '
        'OR TITLE_ABS:"lion\'s mane" OR TITLE_ABS:Cordyceps OR TITLE_ABS:Ophiocordyceps '
        'OR TITLE_ABS:"turkey tail" OR TITLE_ABS:Trametes OR TITLE_ABS:chaga '
        'OR TITLE_ABS:Inonotus OR TITLE_ABS:Lentinula OR TITLE_ABS:shiitake '
        'OR TITLE_ABS:lentinan OR TITLE_ABS:Grifola OR TITLE_ABS:maitake '
        'OR TITLE_ABS:krestin OR TITLE_ABS:ganoderic OR TITLE_ABS:"medicinal mushroom*")'
    ),
    "Vitamin D": (
        '(TITLE_ABS:"vitamin D" OR TITLE_ABS:"vitamin D3" OR TITLE_ABS:"vitamin D2" '
        'OR TITLE_ABS:cholecalciferol OR TITLE_ABS:colecalciferol '
        'OR TITLE_ABS:ergocalciferol OR TITLE_ABS:calcitriol OR TITLE_ABS:calcidiol '
        'OR TITLE_ABS:calcifediol OR TITLE_ABS:paricalcitol OR TITLE_ABS:alfacalcidol '
        'OR TITLE_ABS:doxercalciferol OR TITLE_ABS:"25-hydroxyvitamin D" '
        'OR TITLE_ABS:"1,25-dihydroxyvitamin D")'
    ),
    "Fish oil / omega-3": (
        '(TITLE_ABS:"fish oil" OR TITLE_ABS:"omega-3" OR TITLE_ABS:"n-3 fatty" '
        'OR TITLE_ABS:"n-3 PUFA" OR TITLE_ABS:"eicosapentaenoic acid" '
        'OR TITLE_ABS:"docosahexaenoic acid" OR TITLE_ABS:"icosapent ethyl" '
        'OR TITLE_ABS:Vascepa OR TITLE_ABS:Lovaza OR TITLE_ABS:Omacor)'
    ),
    "N-acetylcysteine": (
        '(TITLE_ABS:acetylcysteine OR TITLE_ABS:"N-acetyl cysteine" '
        'OR TITLE_ABS:"N-acetylcysteine" OR TITLE_ABS:"N-acetyl-L-cysteine" '
        'OR TITLE_ABS:Fluimucil OR TITLE_ABS:Mucomyst OR TITLE_ABS:Acetadote)'
    ),
    "Probiotics": (
        '(TITLE_ABS:probiotic* OR TITLE_ABS:synbiotic* OR TITLE_ABS:postbiotic* '
        'OR TITLE_ABS:Lactobacillus OR TITLE_ABS:Lacticaseibacillus '
        'OR TITLE_ABS:Lactiplantibacillus OR TITLE_ABS:Bifidobacterium '
        'OR TITLE_ABS:"VSL#3" OR TITLE_ABS:Vivomixx)'
    ),
    "Curcumin / turmeric": (
        '(TITLE_ABS:curcumin OR TITLE_ABS:turmeric OR TITLE_ABS:curcuminoid* '
        'OR TITLE_ABS:"Curcuma longa" OR TITLE_ABS:diferuloylmethane '
        'OR TITLE_ABS:Theracurmin OR TITLE_ABS:Meriva OR TITLE_ABS:Longvida '
        'OR TITLE_ABS:tetrahydrocurcumin)'
    ),
    "Ginkgo": (
        '(TITLE_ABS:ginkgo OR TITLE_ABS:"Ginkgo biloba" OR TITLE_ABS:EGb761 '
        'OR TITLE_ABS:"EGb 761" OR TITLE_ABS:ginkgolide* OR TITLE_ABS:bilobalide '
        'OR TITLE_ABS:Tanakan OR TITLE_ABS:Tebonin)'
    ),
    "L-arginine": (
        '(TITLE_ABS:"L-arginine" OR TITLE_ABS:"L arginine")'
    ),
    "Diet protocols": (
        '(TITLE_ABS:"elimination diet" OR TITLE_ABS:"autoimmune protocol" '
        'OR TITLE_ABS:"anti-inflammatory diet" OR TITLE_ABS:"gluten-free" '
        'OR TITLE_ABS:"low FODMAP" OR TITLE_ABS:"low-FODMAP" OR TITLE_ABS:FODMAP '
        'OR TITLE_ABS:"Mediterranean diet" OR TITLE_ABS:"ketogenic diet" '
        'OR TITLE_ABS:"plant-based diet" OR TITLE_ABS:"vegan diet" '
        'OR TITLE_ABS:"dietary intervention")'
    ),
}

TYPES = {
    "all": "",
    "rct": ' AND PUB_TYPE:"randomized controlled trial"',
    "sysrev": ' AND (PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis")',
    "case": ' AND PUB_TYPE:"case reports"',
}


def fetch_json(url, timeout=35):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def hits(q):
    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
        "format=json&resultType=idlist&pageSize=1&query=" + urllib.parse.quote(q)
    )
    return fetch_json(url, timeout=30).get("hitCount", 0)


def get_core(q, page_size=25):
    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
        f"format=json&resultType=core&pageSize={page_size}&query=" + urllib.parse.quote(q)
    )
    return fetch_json(url, timeout=45).get("resultList", {}).get("result", [])


def main():
    baseline = json.loads((HERE / "counts.json").read_text())
    old_rcts = json.loads((HERE / "rcts.json").read_text())
    old_pmids = {
        mod: {str(r.get("pmid")) for r in recs if r.get("pmid")}
        for mod, recs in old_rcts.items()
    }

    counts_out = {}
    rcts_out = {}

    for name, expr in MOD_SYNONYMS.items():
        row = {}
        for t, suffix in TYPES.items():
            row[t] = hits(f"{SSC} AND {expr}{suffix}")
            time.sleep(0.2)
        counts_out[name] = row
        prev = baseline.get(name, {})
        delta_all = row["all"] - prev.get("all", 0)
        delta_rct = row["rct"] - prev.get("rct", 0)
        print(
            f"{name:<50} all={row['all']:>4} ({delta_all:+d})  "
            f"RCT={row['rct']:>3} ({delta_rct:+d})  "
            f"SR/MA={row['sysrev']:>3}  case={row['case']:>3}",
            flush=True,
        )
        if row["rct"] > 0:
            recs = get_core(f"{SSC} AND {expr}{TYPES['rct']}", page_size=25)
            cleaned = []
            for r in recs:
                pmid = str(r.get("pmid") or "")
                title = r.get("title") or ""
                abstract = re.sub(r"<[^>]+>", "", r.get("abstractText") or "")
                ssc_hit = bool(re.search(r"systemic sclerosis", title + " " + abstract, re.I))
                cleaned.append({
                    "pmid": pmid,
                    "year": r.get("pubYear"),
                    "title": title,
                    "journal": (r.get("journalInfo") or {}).get("journal", {}).get("title"),
                    "abstract": abstract,
                    "mentions_systemic_sclerosis": ssc_hit,
                    "new_vs_baseline_rcts": pmid not in old_pmids.get(name, set()),
                })
            rcts_out[name] = cleaned
            time.sleep(0.25)

    (HERE / "counts_synonyms.json").write_text(json.dumps(counts_out, indent=1) + "\n")
    (HERE / "rcts_synonyms.json").write_text(json.dumps(rcts_out, indent=1) + "\n")

    print("\n=== NEW OR PREVIOUSLY UNLISTED RCT RECORDS ===")
    for name, recs in rcts_out.items():
        new_recs = [r for r in recs if r["new_vs_baseline_rcts"]]
        if new_recs:
            print(f"\n### {name} ({len(new_recs)} newly listed RCTs)")
            for r in new_recs:
                tag = "SSc" if r["mentions_systemic_sclerosis"] else "check: morphea/other"
                print(f"  [{r['year']}] PMID {r['pmid']} [{tag}] {r['title'][:120]}")


if __name__ == "__main__":
    main()
