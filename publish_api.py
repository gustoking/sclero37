#!/usr/bin/env python3
"""
Publish SCLERO37's research data as static JSON under docs/api/.

Why this exists
---------------
The corpus was only ever published inside docs/index.html, as a 900KB inline
<script>. Anything that wanted the data -- another researcher, an agent, a
future remote MCP endpoint, a citation -- had to scrape HTML for it. Static
JSON on GitHub Pages costs nothing to host, needs no server, and gives every
consumer one address.

Two rules this file exists to enforce
-------------------------------------
1. ONE SOURCE OF TRUTH. Everything here is sliced from the same
   build_workbench_data() payload the page renders from. Earlier today the
   PRISMA dual-review count and the agreement block were computed by two
   separate queries and published 7 beside 6. A second extraction path is how
   that happens, so there is not one.

2. THE LABEL TRAVELS. Published claims face the same problem as MCP output: an
   assistant that reads papers.json will paraphrase it, and a status token
   sitting beside a finding is dropped before the finding is. Every record that
   carries a finding carries its adjudication status as a sentence, and the
   manifest states the reporting rule. Imported from mcp_server so the website,
   the API and the MCP server cannot drift apart.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "api"
LICENCE = "CC-BY-4.0"
REPO = "https://github.com/gustoking/sclero37"
BASE = "https://gustoking.github.io/sclero37/api"


def _adjudication(pmid, verified_pmids):
    from mcp_server import UNVERIFIED_PROSE
    return ("CLINICIAN-ADJUDICATED. Still research synthesis, not clinical advice."
            if str(pmid) in verified_pmids else UNVERIFIED_PROSE)


def build(c, g):
    import engine
    import workbench
    from mcp_server import REPORTING_RULE

    data = workbench.build_workbench_data(c, g)
    verified = {str(r[0]) for r in
                c.execute("select distinct d.pmid from verdict v join docs d on d.id=v.doc")}

    papers = []
    for p in data["papers"]:
        rec = dict(p)
        rec["adjudication"] = _adjudication(p.get("pmid"), verified)
        papers.append(rec)

    claims = []
    for s in data.get("numeric_studies", []):
        rec = dict(s)
        rec["adjudication"] = _adjudication(s.get("pmid"), verified)
        claims.append(rec)

    cols = [r[1] for r in c.execute("pragma table_info(tm_interactions)")]
    interactions = [dict(zip(cols, r)) for r in c.execute("select * from tm_interactions")]
    for i in interactions:
        i["adjudication"] = (
            "UNVERIFIED AI DRAFT - assembled from published pharmacology by a model and "
            "checked by no clinician or pharmacist. A missing row is NOT evidence of "
            "safety: only 6 agents have been screened."
        )

    resources = {
        "papers.json": {
            "what": f"The curated corpus: {len(papers)} systemic sclerosis papers with "
                    "identifiers, tracks, citation counts and adjudication status.",
            "payload": {"generated": data["generated"], "count": len(papers), "papers": papers},
        },
        "claims.json": {
            "what": f"{len(claims)} model-extracted numeric claims with their study metrics. "
                    "These are the extractions, not conclusions.",
            "payload": {"generated": data["generated"], "count": len(claims), "claims": claims},
        },
        "agreement.json": {
            "what": "Inter-model agreement, including how raters are paired and which "
                    "reviews were excluded from pairing and why.",
            "payload": {"generated": data["generated"], **data["agreement"]},
        },
        "prisma.json": {
            "what": "PRISMA 2020 flow counts for the review.",
            "payload": {"generated": data["generated"], **data["prisma"]},
        },
        "interactions.json": {
            "what": f"{len(interactions)} traditional-medicine agents screened against SSc "
                    "vasoactive therapy, with mechanism, direction and severity.",
            "payload": {"generated": data["generated"], "count": len(interactions),
                        "screened_agents_only": True, "interactions": interactions},
        },
        "question.json": {
            "what": "The review question and the tracks the corpus is organised by.",
            "payload": {"generated": data["generated"], "question": data["question"],
                        "tracks": data["tracks"], "stats": data["stats"]},
        },
    }

    for name, r in resources.items():
        r["payload"]["how_to_report_this"] = REPORTING_RULE
    return resources, data["generated"]


def write(resources, generated):
    OUT.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, r in resources.items():
        blob = json.dumps(r["payload"], indent=1, sort_keys=True, default=str)
        (OUT / name).write_text(blob)
        files[name] = {
            "url": f"{BASE}/{name}",
            "what": r["what"],
            "bytes": len(blob.encode()),
            "sha256": hashlib.sha256(blob.encode()).hexdigest(),
        }

    from mcp_server import REPORTING_RULE
    manifest = {
        "generated": generated,
        "name": "SCLERO37 research data",
        "description": "Static JSON for an independent systemic sclerosis research "
                       "workbench. No server, no key, no rate limit.",
        "licence": LICENCE,
        "repository": REPO,
        "how_to_report_this": REPORTING_RULE,
        "standing": (
            "A patient-initiated resource, built independently by someone living with "
            "systemic sclerosis. It is NOT accredited, NOT validated, NOT a clinical tool "
            "and NOT a medical device. There is no institution, no ethics approval and no "
            "funding behind it, and nothing here carries regulatory standing of any kind. "
            "What it does carry is a source for every claim, so anyone can check it rather "
            "than trust it."
        ),
        "adjudication": (
            "Every record states its own adjudication status in prose rather than as a "
            "code, because a status code beside a finding is dropped when a model "
            "summarises it and the finding is not."
        ),
        "how_to_cite": (
            "No DOI yet. Cite the repository and the generated date above. A Zenodo "
            "deposit is planned and is not in place; do not imply one exists."
        ),
        "resources": files,
        "also_published": {
            "governance.json": {
                "url": "https://gustoking.github.io/sclero37/governance.json",
                "what": "Tamper-evident audit chain, provenance audit and the "
                        "recomputation recipe, so a third party can re-verify it.",
            },
            "known-issues.json": {
                "url": "https://gustoking.github.io/sclero37/known-issues.json",
                "what": "Failures already found in this project, generalised into "
                        "transferable classes.",
            },
        },
    }
    blob = json.dumps(manifest, indent=1, sort_keys=True)
    (OUT / "index.json").write_text(blob)
    files["index.json"] = {"bytes": len(blob.encode())}
    return files


def main():
    import engine
    g = json.loads((ROOT / "goals" / "sclero.json").read_text())
    c = engine.connect(str(ROOT / "db" / "research.sqlite"))
    try:
        resources, generated = build(c, g)
        files = write(resources, generated)
    finally:
        c.close()
    print(json.dumps({"generated": generated, "written": len(files),
                      "total_bytes": sum(f["bytes"] for f in files.values()),
                      "files": {k: v["bytes"] for k, v in files.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
