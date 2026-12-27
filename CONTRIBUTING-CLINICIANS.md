# Contributing as a Verified Clinician or Methodologist (Tier-2 Peer Adjudication)

Thank you for auditing **SCLERO37**. This repository is an open-source living systematic-review and multi-omic research workbench for **systemic sclerosis (SSc)** — built with strict separation between **AI/engineering infrastructure** and **clinical authority**.

> **Zero Auto-Promotion Guarantee:** No AI model and no non-clinician maintainer can mark a clinical claim `verified`. Only attributable, ORCID-verified clinicians or biostatisticians can record Tier-2 verdicts.

---

## 1. Who Can Submit Tier-2 Adjudications?

- Rheumatologists, clinical pharmacologists, dermatologists, pulmonologists, or clinical epidemiologists / biostatisticians with an active **ORCID iD** (`0000-0000-0000-000X`) and institutional affiliation.
- Non-clinician contributors may still open Pull Requests for code, automated evals (`evals.py`), PRISMA search logging, or **Tier-1 Owner Provenance Triage** (`provenance_ok` / `provenance_failed` / `escalate_to_clinician`), which checks quote/number fidelity without blessing clinical conclusions.

---

## 2. Query SCLERO37 in Plain English First (30-Second MCP Setup)

You do not need to write SQL or Python to inspect the database. Connect the pure-stdlib read-only MCP server (`mcp_server.py`) to **Claude Desktop**, **Claude Code**, **Cursor**, or **Gemini CLI**:

```json
{
  "mcpServers": {
    "sclero37": {
      "command": "python3",
      "args": ["/path/to/SCLERO37/mcp_server.py"]
    }
  }
}
```

Once connected, ask your AI assistant in plain English:
- *"Show me the PRISMA 2020 flow, per-field Cohen's kappa, and all open Gemini-vs-Claude conflicts."*
- *"Inspect PMID 20805294 (RAPIDS-2) and PMID 25995322 (SEDUCE) — why did Pass 1 and Pass 2 disagree on RoB-2 Domain 5?"*
- *"Compare Bosentan, Sildenafil, Tadalafil, and Nifedipine PAH-stratified FAERS RORs vs the Tooth Fracture negative control."*
- *"Show live AlphaGenome Variant Impact scores for DNASE1L3 and IRF5 with clickable Atlas links."*

---

## 3. Current Phase-1 Priority Queue (9 Substantive Conflicts)

**Shortest route:** the three questions in [CLINICIAN-ASK.md](CLINICIAN-ASK.md), about twenty minutes. That document also explains how to set the next question for the project instead.

You do **not** need to review 260 papers. Comparing a first AI reading (Gemini) with a critical second reading (Claude Opus 5.5) isolated **2 high-priority RoB-2 disputes** and **7 `verdict_signal` disputes**:

1. **PMID 20805294 (RAPIDS-2, Bosentan RCT):** Should post-hoc subgroup prominence without multiplicity correction elevate an otherwise double-blind placebo RCT from `low` to `high` overall RoB-2 (Domain 5)?
2. **PMID 25995322 (SEDUCE, Sildenafil RCT):** Should concluding "confirming a sildenafil benefit" after missing the primary ITT healing endpoint (`HR 1.33, 95% CI 0.88–2.00, p=0.18`) elevate overall RoB-2 to `high` (Domain 5)?
3. **PMID 27111549 (CAP NVC Study):** Confirm `insufficient` vs `association_only` for primary-prevention NVC utility at the `4.1%` ulcer-naive base rate (`bootstrap AUC 0.633`).
4. **PMIDs 36278776, 42922009, 37335850, 41501497:** Resolve Pass-1 vs Pass-2 `verdict_signal` grading on incremental utility for limited SSc digital ulcers and hand disability.

---

## 4. How to Submit an Attributable Tier-2 Verdict

### Option A — Via MCP Draft Tool + GitHub Pull Request (Recommended)
Ask your MCP-connected assistant to call `sclero_draft_clinician_verdict` with your name, institution, ORCID iD, claim status, and rationale. It validates your ORCID format and outputs a clean CLI/JSON record you can paste into a GitHub Issue or PR under `adjudications/`.

### Option B — Direct CLI (Local Checkout)
```bash
python3 engine.py verdict 20805294 \
  --reviewer "Dr Jane Smith (University of Manchester; ORCID 0000-0002-1825-0097)" \
  --status preliminary \
  --decision "Double-blind RCT confirms -30% new DU reduction (p=0.04) in prior-DU SSc, but Domain 5 selective subgroup reporting and null healing/disability outcomes warrant high/some_concerns caution."
```

Every merged Tier-2 verdict automatically updates `Workbench.html`, `reports/SCLERO37-Clinician-Dossier.pdf`, and the PRISMA 2020 provenance ledger with your permanent attribution.
