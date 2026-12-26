import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine as e

c = sqlite3.connect("file:db/research.sqlite?mode=ro", uri=True)
clone = e.connect(":memory:")
c.backup(clone)
assert not c.execute("pragma foreign_key_check").fetchall()
assert c.execute("select count(*) from ft where ft match 'nailfold'").fetchone()[0] > 0
for (p,) in c.execute("select metadata from docs"):
    assert not e.ingest(clone, json.loads(p))
for n, url in c.execute(
    "select distinct doc,source from edges where source like 'https://www.ebi.ac.uk/europepmc/webservices/rest/%'"
):
    refs = e.get(url)["referenceList"]["reference"]
    expected = {
        "PMID:" + str(r["id"]) for r in refs if r.get("source") == "MED" and r.get("id")
    }
    stored = {r[0] for r in c.execute("select target from edges where doc=?", (n,))}
    assert expected <= stored
    assert {
        r[0]
        for r in c.execute(
            "select target from edges where doc=? and source=?", (n, url)
        )
    } <= expected
    print("Citation page verified", n, len(expected))
print(e.status(clone))
