import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine as e
import evals as ev
import reviewer as rev

# 1. Ingestion, dedup, FTS5, integrity, backup retention
c = e.connect(":memory:")
p = dict(
    pmid="1",
    doi="10.1/TEST",
    title="Longitudinal nailfold capillaroscopy in limited systemic sclerosis",
    abstractText=(
        "This prospective cohort followed 120 limited SSc patients for 24 months with serial NVC. "
        "Capillary loss remained associated with incident digital ulcers after adjustment for baseline ulcer history (HR 2.1, p = 0.01)."
    ),
)
assert e.ingest(c, p)
assert not e.ingest(c, dict(p, pmid="", doi="10.1/test"))
assert not e.ingest(c, dict(p, doi=""))
assert c.execute("select count(*) from ft where ft match 'capillary'").fetchone()[0] == 1

p2 = dict(
    pmid="2",
    doi="10.1/TEST2",
    title="Nailfold changes in diffuse SSc",
    abstractText="Retrospective study of 60 SSc patients found no association between NVC change and digital ulcers (p = 0.42).",
)
assert e.ingest(c, p2)

# Attach synthetic JATS XML to paper 1 to verify full-text extraction path
sample_xml = """<article><body>
<sec><title>Methods</title><p>Serial nailfold videocapillaroscopy was performed at baseline, 12 months, and 24 months in 120 limited SSc patients.</p></sec>
<sec><title>Results</title><p>After multivariable adjustment for prior digital ulcer history, progressive capillary loss predicted new digital ulcers (HR = 2.10, 95% CI 1.20-3.68, p = 0.01).</p></sec>
<sec><title>Limitations</title><p>Single-center recruitment and 10% attrition over 24 months.</p></sec>
</body></article>"""
with c:
    c.execute("update docs set body=? where pmid='1'", (sample_xml,))

# 2. Mocked review pipeline + token/cost ledger + grounding audit + daily cap
g = {"question": "In limited SSc, do serial nailfold changes predict digital ulcers beyond prior ulcer history?"}
mock_cfg = {
    "enabled": True,
    "provider": "mock:local",
    "model": "Qwen3-4B-Q4_K_M.gguf",
    "max_chars": 3200,
    "max_tokens": 240,
    "input_cost_per_1m": 0.0,
    "output_cost_per_1m": 0.0,
}

def mock_gen(prompt):
    if "Reader task:" in prompt:
        txt = (
            'Prospective cohort of 120 limited SSc patients followed 24 months with serial NVC. '
            'Adjusted for baseline ulcer history, capillary loss predicted digital ulcers (HR = 2.10, p = 0.01). '
            'Limitations: single-center, 10% attrition. '
            '"Capillary loss remained associated with incident digital ulcers after adjustment for baseline ulcer history"'
        )
    elif "Critic task:" in prompt:
        txt = "Single-center limited SSc cohort with 10% attrition; external validation and blinding details unknown."
    elif "Synthesis task:" in prompt:
        txt = "No prior comparator. PMID 1 provides preliminary prospective evidence for incremental DU prediction."
    elif "Evidence auditor task:" in prompt:
        txt = "Statistics and quote match excerpt. Cohort overlap unknown; retraction status unknown."
    else:
        txt = "Q1: Was external validation performed? Q2: Were assessors blinded? Next search: serial NVC digital ulcer validation."
    return {
        "text": txt,
        "prompt_tokens": 420,
        "completion_tokens": 65,
        "cached_tokens": 100,
        "total_tokens": 485,
        "seconds": 1.2,
        "tokens_per_sec": 54.1,
        "cost_usd": 0.0,
        "stop_type": "eos",
        "loop_detected": False,
        "loop_reason": "",
        "retries": 0,
        "provider": "mock:local",
        "model": "Qwen3-4B-Q4_K_M.gguf",
    }

out = rev.review(c, g, run_id=1, cfg=mock_cfg, generator_fn=mock_gen)
assert out is not None
assert out["pmid"] == "1"
assert out["source_kind"] == "abstract+xml"
assert out["audit"]["status"] == "pass", out["audit"]
assert out["usage"]["total_tokens"] == 485 * 5
assert out["usage"]["cost_usd"] == 0.0
assert c.execute("select count(*) from usage_ledger").fetchone()[0] == 5
assert c.execute("select status from queue where doc=1").fetchone()[0] == "human review"
# Daily cap enforced on second call
assert rev.review(c, g, run_id=2, cfg=mock_cfg, generator_fn=mock_gen) is None

# 3. Human adjudication CLI functions: verdict, contradict, queue, inspect, costs
v = e.record_verdict(
    c,
    pmid="1",
    reviewer="Gustoking",
    decision="Preliminary positive signal; requires external validation",
    claim_status="preliminary",
)
assert v["queue_status"] == "approved"
assert c.execute("select status from claims where doc=1").fetchone()[0] == "preliminary"
assert c.execute("select count(*) from verdict where doc=1").fetchone()[0] == 1

con = e.log_contradiction(
    c,
    pmid_a="1",
    pmid_b="2",
    topic="Serial NVC prediction of digital ulcers",
    summary="Prospective lcSSc cohort shows adjusted HR 2.1 vs retrospective null p=0.42",
    quote_a="Capillary loss remained associated with incident digital ulcers",
    quote_b="found no association between NVC change and digital ulcers",
    reviewer="Gustoking",
)
assert con["id"] == 1

q_up = e.set_queue_status(c, "2", "archived")
assert q_up["status"] == "archived"
assert len(e.list_queue(c, filter_status="archived")) == 1

dossier = e.inspect_paper(c, "1")
assert dossier["has_xml"] is True
assert len(dossier["verdicts"]) == 1
assert len(dossier["contradictions"]) == 1

cost_rep = e.usage_summary(c)
assert cost_rep["total_tokens"] == 485 * 5
assert cost_rep["cost_usd"] == 0.0
assert cost_rep["loops"] == 0

# 4. Offline deterministic eval suite passes 100%
off = ev.run_offline_evals()
assert off["passed"] == off["total"], json.dumps(off, indent=2)

# 5. Integrity + 7-day backup retention
assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
c.commit()
with tempfile.TemporaryDirectory() as tmp:
    for i in range(1, 10):
        e.backup(c, Path(tmp), f"2026-12-{i:02}")
    files = sorted(Path(tmp).glob("*.sqlite"))
    assert (
        len(files) == 7
        and sqlite3.connect(files[-1])
        .execute("select count(*) from docs")
        .fetchone()[0]
        == 2
    )

print(
    f"All checks passed: dedup, FTS5, XML extraction, anti-loop, usage ledger, adjudication, contradictions, {off['passed']}/{off['total']} offline evals, backup retention"
)
