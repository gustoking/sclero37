# SCLERO37 — Open Living Evidence & Multi-Omic Workbench for Systemic Sclerosis

> **A patient-initiated resource.** Built independently by someone living with systemic
> sclerosis, because the evidence on this disease is scattered and hard to check.
> Research synthesis only · no personal clinical advice · no AI auto-promotion.
> Not accredited, not validated, not a clinical tool. Every claim carries its source
> so you can check it rather than trust it.
> Built with pure Python 3.14 stdlib + SQLite/FTS5, dual-model adversarial auditing, 30 deterministic scientific evals, a read-only MCP server, and an ORCID-verified clinician adjudication gate.

Read the methods, self-audit and limits in **[WHITEPAPER.md](WHITEPAPER.md)**, the systematic review protocol in **[PROTOCOL.md](PROTOCOL.md)**, or explore the **[Live Interactive Workbench (GitHub Pages)](https://gustoking.github.io/sclero37/)** and **[4-Page Clinician Methodology Dossier PDF](https://gustoking.github.io/sclero37/reports/SCLERO37-Clinician-Dossier.pdf)**.

Appointment notes covering Western care, Ayurveda and Chinese medicine are indexed in **[research/INDEX.md](research/INDEX.md)**. Start with the **[specialist pack](research/2026-12-27-specialist-pack.md)**. Those notes are unverified AI drafts for taking findings to a clinician or traditional-medicine practitioner.

---

## What SCLERO37 Combines in One Reproducible SQLite Engine

- **PRISMA 2020 Living Systematic Review (`engine.py`, `PROTOCOL.md`):** 260 papers (37 full-text CC-BY/CC0 JATS XMLs; 243 still awaiting screening), dated `search_log`, structured screening exclusion codes, and ClinicalTrials.gov publication-bias audit (`28/36` completed SSc trials >1 yr with zero posted results).
- **Computable Numeric Extraction + Formal Risk of Bias:** Numeric `study_metrics` (`events_n`, `n_at_risk`, `effect_value`, `ci_low`, `ci_high`, `p_numeric`, `auc_apparent`, `auc_corrected`) + domain-level **PROBAST / RoB-2 / ROBINS-I / AMSTAR-2 / COSMIN** with hard write-time math validation.
- **Dual-Model Agreement:** Strict **per-field Cohen's κ** and linearly-weighted ordinal $\kappa_w$ (never cross-field pooled), computed only between independent readings from different providers. On 6 paired papers the models agreed on the overall verdict 0 times (κ 0.00 against a 0.60 threshold). A first-reading versus critic comparison is kept as a directional check only; the critic sees the first reading, so it is not evidence of model optimism.
- **DerSimonian–Laird Random-Effects Meta-Analysis (`meta.py`):** Pooled estimates, 95% CIs, Cochran's $Q$, $I^2$, $\tau^2$, and leave-one-out sensitivity.
- **Base-Rate & Vickers Decision-Curve Net-Benefit Lab (`workbench.py`):** Interactive illustration of how a `4.1%` ulcer-naive base rate and a `22%` prior-DU base rate change predictive value and net benefit. Inputs are AI-extracted and unverified.
- **PAH-Stratified openFDA FAERS 2×2 ROR + Negative Control (`omniscience.py`):** Denominator-adjusted disproportionality across ~21M FDA reports (raw-count safety ranking permanently banned), separating PAH channelling from true hepatotoxicity and verified against `TOOTH FRACTURE`.
- **Multi-Omic, 3D Structural & Genomic Layers (`structures.py`, `genomics.py`, `chem_screen.py`):** Real WebGL RCSB PDB drug-in-protein co-crystals, AlphaFold DB pLDDT, Open Targets, Reactome, STRING PPI, RDKit PAINS/Brenk screening, and live **Google DeepMind AlphaGenome Variant Impact (AVI)** scoring across 10 GRCh38 SSc GWAS loci (`DNASE1L3` Phred `23.64`, `IRF5` `Splicing` `18.60`).
- **Read-Only MCP Server (`mcp_server.py`) & A4 Clinician Dossier PDF (`dossier.py`):** Natural-language clinician querying via Claude/ChatGPT/Gemini plus a 4-page print-ready methodology PDF.

---

## Quick Start

```bash
# 1. Run full unit checks & 30 deterministic scientific evals
python3 tests/check.py
python3 engine.py eval

# 2. Inspect PRISMA 2020 counts, per-field kappa, and meta-analyses
python3 engine.py prisma
python3 engine.py agreement
python3 engine.py meta

# 3. Render interactive Workbench.html + print-ready A4 Clinician Dossier PDF
python3 engine.py render
python3 engine.py dossier

# 4. Serve locally (loopback only)
python3 -m http.server 8737 --bind 127.0.0.1
```

### Connect Natural-Language Clinician Querying (`sclero37-mcp`)
Add to your MCP client config (Claude Desktop, Cursor, Gemini CLI):
```json
{
  "mcpServers": {
    "sclero37": {
      "command": "python3",
      "args": ["/absolute/path/to/SCLERO37/mcp_server.py"]
    }
  }
}
```
See **[CONTRIBUTING-CLINICIANS.md](CONTRIBUTING-CLINICIANS.md)** for the ORCID-verified Tier-2 adjudication workflow.

---

## Machine-Readable Data (`docs/api/`)

The corpus used to exist publicly only as a 900KB inline `<script>` inside the
workbench page, so anything that wanted the data had to scrape HTML. It is now
published as static JSON — no server, no key, no rate limit:

| File | Contents |
|---|---|
| [`api/index.json`](https://gustoking.github.io/sclero37/api/index.json) | Manifest: every resource, its size, its SHA-256, the licence and the standing disclaimer |
| `api/papers.json` | The curated corpus with identifiers, tracks and adjudication status |
| `api/claims.json` | Model-extracted numeric claims and their study metrics |
| `api/agreement.json` | Inter-model agreement, how raters are paired, what was excluded and why |
| `api/prisma.json` | PRISMA 2020 flow counts |
| `api/interactions.json` | Traditional-medicine agents screened against SSc vasoactive therapy |
| `api/question.json` | The review question and tracks |

Regenerate with `python3 publish_api.py`. Every file is sliced from the same
`build_workbench_data()` payload the page renders from, because computing a
published number twice is how the site came to show "7 dual-reviewed" beside a
corrected "6".

**Every record states its adjudication status as a sentence, not a code.** A
status token sitting beside a finding is the first thing an assistant drops when
it paraphrases for a clinician; the finding is the last. Verified: given the same
query, the enum version produced a clinician-facing summary with no caveat at
all, and the prose version carried "the supplied AI extraction remains unverified
by a clinician and may misstate the study". One paired observation, not a
demonstration.

---

## Cite

Archived on Zenodo: https://doi.org/10.5281/zenodo.25684639 (always the latest version). GitHub's "Cite this repository" button gives the same reference. The archive freezes what was published; it is not peer review.

Maintainer ORCID: https://orcid.org/0009-0000-8562-4047

## Licence

Code: MIT, see [LICENSE](LICENSE). Data published under `docs/api/`: CC BY 4.0. Neither licence makes anything here clinical advice.

---

## Public Release & Privacy Boundary
- The public site is rebuilt and gated in one step with `python3 scripts/publish_snapshot.py`. It never commits or pushes; publishing stays a manual push.
- `.gitignore` uses a strict allowlist: local `.env` secrets, API keys (`ALPHAGENOME_API_KEY`, etc.), personal notes, raw local caches, and private logs are **never tracked or committed**.
- To publish a read-only public mirror on GitHub Pages, export the sanitized static `Workbench.html`, `assets/`, and `reports/SCLERO37-Clinician-Dossier.pdf` from a clean build containing strictly public bibliographic, FAERS, ClinicalTrials.gov, Open Targets, PDB, and AlphaGenome records.

### Public visit counts

Run `python3 scripts/visit_counts.py` from the checkout with the owner's signed-in Wrangler CLI to see seven-day totals. The report separates page loads, changes of Workbench view and named links. A PDF click does not prove the file was read. Repeat visits count again. Offline use, content blockers, automated browsers and privacy signals can reduce totals.

The counter sends fixed labels to a dedicated Cloudflare Worker. Analytics Engine records the labels and event time. No search text, referrers, query strings or visitor identifiers are included. The Worker rejects other labels and has request logging and tracing disabled. This public endpoint cannot authenticate visitors, so use counts as estimates.

Set `COUNT_ORIGIN` to an empty string in `counting.py` and rebuild to disable the counter. Keep the allowed labels in `counter/worker.mjs` aligned with the pages. The Worker runs on a Cloudflare account used only for this project. Its account id is kept in the untracked file `state/cloudflare-account-id`. Deploy it separately with `CLOUDFLARE_ACCOUNT_ID=$(cat state/cloudflare-account-id) wrangler deploy --config counter/wrangler.jsonc`. The browser test intercepts requests and checks them against the Worker locally.
