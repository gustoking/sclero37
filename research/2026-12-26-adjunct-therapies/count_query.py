import json, sys, time, urllib.parse, urllib.request
SSC = '(TITLE_ABS:"systemic sclerosis" OR TITLE_ABS:scleroderma)'
MOD = {
 "Hyperbaric oxygen": 'TITLE_ABS:"hyperbaric oxygen"',
 "Red light / photobiomodulation / low-level laser": '(TITLE_ABS:photobiomodulation OR TITLE_ABS:"low-level laser" OR TITLE_ABS:"low level laser" OR TITLE_ABS:"red light" OR TITLE_ABS:"laser therapy")',
 "UVA1 phototherapy": '(TITLE_ABS:UVA1 OR TITLE_ABS:"UVA-1" OR TITLE_ABS:"ultraviolet A1")',
 "Extracorporeal photopheresis": 'TITLE_ABS:photopheresis',
 "Vagus nerve stimulation": '(TITLE_ABS:"vagus nerve stimulation" OR TITLE_ABS:"vagal nerve stimulation" OR TITLE_ABS:"vagal stimulation" OR TITLE_ABS:taVNS)',
 "Psilocybin / psychedelics": '(TITLE_ABS:psilocybin OR TITLE_ABS:psychedelic*)',
 "Medicinal mushrooms": '(TITLE_ABS:Ganoderma OR TITLE_ABS:reishi OR TITLE_ABS:Hericium OR TITLE_ABS:"lion\'s mane" OR TITLE_ABS:Cordyceps OR TITLE_ABS:"turkey tail" OR TITLE_ABS:Trametes OR TITLE_ABS:chaga OR TITLE_ABS:Inonotus OR TITLE_ABS:"medicinal mushroom*")',
 "Vitamin D": 'TITLE_ABS:"vitamin D"',
 "Fish oil / omega-3": '(TITLE_ABS:"fish oil" OR TITLE_ABS:"omega-3" OR TITLE_ABS:"n-3 fatty")',
 "N-acetylcysteine": '(TITLE_ABS:acetylcysteine OR TITLE_ABS:"N-acetyl cysteine")',
 "Probiotics": 'TITLE_ABS:probiotic*',
 "Curcumin / turmeric": '(TITLE_ABS:curcumin OR TITLE_ABS:turmeric)',
 "Ginkgo": 'TITLE_ABS:ginkgo',
 "L-arginine": '(TITLE_ABS:"L-arginine" AND TITLE_ABS:supplement*)',
 "Diet protocols": '(TITLE_ABS:"elimination diet" OR TITLE_ABS:"autoimmune protocol" OR TITLE_ABS:"anti-inflammatory diet" OR TITLE_ABS:"gluten-free" OR TITLE_ABS:"low FODMAP")',
}
TYPES = {"all": "", "rct": ' AND PUB_TYPE:"randomized controlled trial"',
         "sysrev": ' AND (PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis")',
         "case": ' AND PUB_TYPE:"case reports"'}
def hits(q):
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=idlist&pageSize=1&query="
           + urllib.parse.quote(q))
    req = urllib.request.Request(url, headers={"User-Agent": "SCLERO37-research-workbench/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("hitCount", 0)
out = {}
for name, m in MOD.items():
    row = {}
    for t, suffix in TYPES.items():
        row[t] = hits(f"{SSC} AND {m}{suffix}")
        time.sleep(0.25)
    out[name] = row
    print(f"{name:<50} all={row['all']:>4}  RCT={row['rct']:>3}  SR/MA={row['sysrev']:>3}  case={row['case']:>3}", flush=True)
json.dump(out, open("counts.json", "w"), indent=1)
