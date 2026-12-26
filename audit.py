import json
import time
import urllib.request as u

urls = {
    "Europe PMC": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=scleroderma&pageSize=1&format=json",
    "Crossref": "https://api.crossref.org/works?query=scleroderma&rows=1",
    "OpenAlex": "https://api.openalex.org/works?search=scleroderma&per_page=1",
    "ClinicalTrials.gov": "https://clinicaltrials.gov/api/v2/studies?query.term=scleroderma&pageSize=1",
    "UniProt": "https://rest.uniprot.org/uniprotkb/P02452.json",
    "AlphaFold DB": "https://alphafold.ebi.ac.uk/api/prediction/P69905",
    "Open Targets": "https://api.platform.opentargets.org/api/v4/graphql?query=%7Bmeta%7Bname%7D%7D",
    "ChEMBL": "https://www.ebi.ac.uk/chembl/api/data/status.json",
    "Semantic Scholar": "https://api.semanticscholar.org/graph/v1/paper/search?query=scleroderma&limit=1",
    "DataCite": "https://api.datacite.org/dois?query=scleroderma&page%5Bsize%5D=1",
    "PubMed": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=scleroderma&retmode=json&retmax=1",
}
for k, v in urls.items():
    try:
        if k == "Open Targets":
            v = u.Request(
                v.split("?")[0],
                json.dumps({"query": "{meta{apiVersion{x y z}}}"}).encode(),
                {"Content-Type": "application/json"},
            )
        with u.urlopen(v, timeout=15) as r:
            d = json.load(r)
            print(
                k,
                r.status,
                str(list(d)[:3] if isinstance(d, dict) else len(d)),
                r.headers.get("X-Rate-Limit-Limit", ""),
                flush=True,
            )
    except Exception as x:
        print(k, str(x)[:80], flush=True)
    time.sleep(1)
