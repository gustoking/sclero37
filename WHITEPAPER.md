# SCLERO37 White Paper: An Open, Multi-Model Living Evidence & Multi-Omic Workbench for Systemic Sclerosis

- **Version:** 1.0 · **Date:** 26 December 2026
- **Status:** Open-Source Research Prototype · **Tier-2 Clinical Sign-Off:** Pending External Clinician Review
- **License / Framing:** Strictly research synthesis & methodological prioritization — zero personal clinical advice, zero diagnostic claims, and zero auto-promotion of AI-generated conclusions.

---

## 1. Executive Summary & Why We Built This

Systemic sclerosis (SSc, scleroderma) is an orphan, multi-organ autoimmune disease with the highest case-specific mortality among systemic rheumatic conditions and **no known cure**. Despite extraordinary clinical and translational work across international hubs — led by University College London, Inserm / Université Paris Cité, University Hospital Zurich (EUSTAR), San Raffaele Milan, University of Michigan, the University of Manchester, Florence, Johns Hopkins, Leeds, and UTHealth Houston — critical evidence remains fragmented across disconnected silos:

- Clinical trials and observational cohorts sit in PDFs and XMLs with un-pooled prose metrics and high rates of unposted registry results (**28 of 36** completed SSc trials >1 year post-completion in our ClinicalTrials.gov audit have zero posted results).
- Pharmacovigilance databases (FDA FAERS) are routinely misread via raw event counts rather than denominator-adjusted, indication-stratified disproportionality.
- Structural biology (AlphaFold DB, RCSB PDB co-crystals), functional genomics (AlphaGenome GWAS fine-mapping), pathway biology (Reactome, STRING, Open Targets), medicinal chemistry (RDKit PAINS/Brenk/ADMET), and international traditional-medicine cross-references (TCM / Ayurveda) live in separate tools that clinicians rarely have engineering bandwidth to unify.
- Meanwhile, off-the-shelf single-LLM "medical research assistants" hallucinate statistics, skip risk-of-bias grading, and exhibit systematic **optimism bias** toward positive clinical claims.

**SCLERO37** was built by an independent engineer and patient-collaborator to solve the *infrastructure* bottleneck — unifying reproducible systematic-review epidemiology, multi-omic molecular layers, and **adversarial multi-model auditing** inside a local-first, zero-pip-dependency SQLite/Python engine — while keeping **clinical authority strictly with verified clinicians and biostatisticians**.

---

## 2. Core Methodological Architecture

Every design decision in SCLERO37 obeys five non-negotiable rules (codified in `PROTOCOL.md` and enforced by 29 automated scientific evals in `evals.py`):

1. **Computable Numeric Extraction + Formal Risk of Bias:** Every extracted study stores machine-computable numeric fields (`events_n`, `n_at_risk`, `effect_value`, `ci_low`, `ci_high`, `p_numeric`, `auc_apparent`, `auc_corrected`, `outcome_domain`, `hand_disability_scale`) paired with domain-level **PROBAST** (prediction models), **Cochrane RoB-2** (RCTs), **ROBINS-I** (observational cohorts), **AMSTAR-2** (systematic reviews), and **COSMIN** (PROM validation). Write-time validators reject mathematically impossible inputs (`auc_corrected > auc_apparent` or point estimates outside their 95% CI).
2. **PRISMA 2020 Provenance Ledger:** Every Europe PMC, ClinicalTrials.gov, and bioRxiv/medRxiv query is logged into SQLite (`search_log`) with exact query strings, dates, hit counts, and structured screening exclusion codes (`E1`–`E6`), auto-generating a live PRISMA 2020 flow diagram.
3. **Adversarial Dual-Model Extraction & Honest Per-Field Agreement:** Pass 1 (`full`) and Pass 2 (`adversarial_critic`) must be executed by **distinct model families** (e.g., Google Gemini vs Anthropic Claude). Inter-rater agreement is computed strictly **per field** (never cross-field pooled) with linearly-weighted ordinal Cohen's $\kappa_w$ for Risk of Bias and an explicit two-sided binomial sign test for directional optimism bias.
4. **Denominator-Adjusted, Indication-Stratified Safety & Molecular Integration:**
   - openFDA FAERS uses **2×2 Reporting Odds Ratios (ROR + 95% Woolf CI)** across ~21M reports, stratified by PAH vs non-PAH indication and checked against a biologically unrelated negative control (`TOOTH FRACTURE`). Raw unnormalized count rankings are banned by automated test.
   - Structural & genomic layers link real RCSB PDB drug-in-protein co-crystals (`5XPR`, `6JP5`, `1UDU`, `1UDT`, `3C7Q`, `7JOU`), RDKit PAINS/Brenk screening, and Google DeepMind **AlphaGenome Variant Impact (AVI)** scoring across genome-verified GRCh38 SSc GWAS risk loci.
5. **2-Tier Sign-Off & Zero Auto-Promotion Gate:**
   - **Tier 1 (`Owner Provenance & Relevance Triage`):** Non-clinical verification (`provenance_ok`, `provenance_failed`, `escalate_to_clinician`) confirming PMID resolution, verbatim quote fidelity, and topical scope. Tier 1 can reject errors but **can never bless a clinical claim**.
   - **Tier 2 (`Clinician / Methodologist Peer Review`):** Attributable, per-claim adjudication signed by an ORCID-verified clinician or biostatistician. Until Tier 2 signs off, every rendered claim on the Workbench and PDF dossier displays an explicit `UNVERIFIED AI DRAFT` badge.

---

## 3. Five Live Scientific & Methodological Findings Already Produced

Even at `0` Tier-2 clinician sign-offs, running the SCLERO37 pipeline over **246 SSc papers (36 full-text CC-BY/CC0 XMLs)**, **21M FDA FAERS reports**, **56 ClinicalTrials.gov records**, and **10 GRCh38 SSc GWAS loci** has already surfaced five concrete, verifiable results:

### Finding 1 — Single-Model Medical AI Exhibits a Statistically Significant Optimism Gradient ($p = 0.031$)
Across **7 landmark SSc studies** independently extracted by Pass 1 (Gemini) and adversarially audited by Pass 2 (Claude Opus 5.5, 20/20 verbatim quotes verified):
- Exact agreement on `verdict_signal` was **`0/7` ($\kappa = -0.065$)** and on `rob_overall` was **`3/7` ($\kappa_w = 0.000$)** — proving that naive cross-field pooling hides total disagreement on clinical judgement.
- On **6 of 6 directional papers** (`0` reversed; two-sided binomial sign test **$p = 0.03125$**), Pass 1 graded the study strictly more favourably than Pass 2 (e.g. grading RAPIDS-2 and SEDUCE `low` RoB-2 on trial design while Pass 2 flagged `high` RoB-2 on Domain 5 selective reporting of post-hoc subgroups and secondary endpoints).
- **Implication:** Any single-LLM systematic review tool without cross-family adversarial critique will systematically over-sell weak evidence.

### Finding 2 — Base-Rate Ceiling Kills Ulcer-Naive NVC Screening (CAP Study, PMID 27111549)
Full-text XML extraction and Vickers Decision-Curve simulation of the landmark CAP cohort ($n = 623$) show:
- The headline apparent AUC `0.738` was an order statistic across 6 NVC sub-bundles; bootstrap optimism-corrected AUC fell to **`0.633` [95% CI `0.510–0.756`]** — below prior digital-ulcer count alone (`0.678`).
- At the ulcer-naive 6-month base rate (**`4.1%`**, only `5` events in `123` patients), even an optimistic AUC `0.75` yields PPV ~`7–10%` and fails to achieve positive net benefit over "Treat None" at realistic intervention thresholds.
- **Implication:** Predictive utility requires enriching the **prior-DU stratum (`22%` base rate)** rather than screening ulcer-naive patients with baseline capillaroscopy.

### Finding 3 — Convergent Null on Hand Disability Across Three Vasoactive Drug Classes
Random-effects DerSimonian–Laird meta-analysis across 3 RCTs ($n = 380$: RAPIDS-1 `15593188`, RAPIDS-2 `20805294`, Phat 2025 `36278776`) confirms Bosentan reduces **new** digital ulcers (**pooled RR `0.610` [95% CI `0.468–0.796`], $p = 0.00027$, $I^2 = 0.0\%$**; Leave-One-Out omitting high-RoB Phat 2025 holds at **`0.635` [`0.480–0.839`]**). However:
- Across RAPIDS-2, SEDUCE (`25995322`, Cochin Hand Function Score), and the 47-study 2023 SLR (`37335850`, HAQ-DI across PDE-5i, ERA, and atorvastatin), **vascular ulcer reduction consistently fails to achieve clinically meaningful hand-function recovery**.
- Furthermore, `HAQ-DI` and `SSc-HAQ` measure whole-body disability and exhibit severe floor effects in limited SSc (`0.5 ± 0.5` in PMID `15674652`); future SSc hand trials require hand-specific instruments (`CHFS`, `SSiDU`, `HDISS-DU`).

### Finding 4 — PAH Indication Stratification Separates Channelling from True Drug Toxicity in 21M FDA FAERS Reports
- Across all FAERS reports, Bosentan (`ROR 5.38`), Sildenafil (`1.82`), and Tadalafil (`1.50`) all appear elevated for `DEATH` due to pulmonary arterial hypertension (PAH) disease severity channelling.
- Stratifying strictly within **`pah_indicated`** reports collapses Sildenafil (`1.82 → 0.77`) and Tadalafil (`1.50 → 0.52`) to `not_elevated` and cuts Bosentan by >60% (`5.38 → 2.00`), whereas **Bosentan hepatotoxicity remains sharply elevated in both PAH (`ROR 9.64 [8.87–10.47]`) and non-PAH (`ROR 3.19 [2.81–3.62]`)**.
- All 5 drugs test **`not_elevated`** on the biologically unrelated negative control (**`TOOTH FRACTURE`**), confirming estimator specificity.

### Finding 5 — AlphaGenome Live Fine-Mapping Separates Causal SSc Effectors from GWAS Tag SNPs
Live Google DeepMind AlphaGenome Variant Impact (AVI) scoring across 10 published GRCh38 SSc GWAS risk loci (`genomics.py`, molecular/functional annotation only):
- **`DNASE1L3` (`rs35677470`, `chr3:58197909:G>A` — ACA+ limited SSc R206C):** **AVI Phred `23.64` (Top `0.43%` genome-wide)** · Modality: `Cactus`
- **`IRF5` (`rs2004640`, `chr7:128938247:T>G`):** **AVI Phred `18.60` (Top `1.38%` genome-wide)** · Modality: **`Splicing`** (independently recovers the exon 1B alternative splice donor mechanism)
- **`CD226` (`rs763361`, `chr18:69864406:T>C`, Gly307Ser):** **AVI Phred `10.80` (Top `8.33%`)** · Modality: `AlphaMissense`
- Meanwhile, high-p-value GWAS linkage-disequilibrium tag SNPs (`TNPO3/IRF5` `rs10488631` Phred `0.21`; `CD247` `rs2056626` Phred `0.22`) score in the bottom 95% — cleanly prioritizing direct functional effectors for mechanistic follow-up.

---

## 4. Natural-Language Access & Verified Clinician Consortium Model

SCLERO37 rejects anonymous Wikipedia-style editing in favour of an **ORCID-Verified Living Consortium**:

- **Universal Read-Only Access (`Workbench.html` + `mcp_server.py`):** Any clinician, researcher, or patient can explore the visual Workbench or connect our read-only **Model Context Protocol (`sclero37-mcp`)** server to Claude, ChatGPT, or Gemini to query all 246+ papers, numeric RoB tables, meta-analyses, stratified FAERS RORs, and AlphaGenome loci in plain English — receiving deterministic SQLite-grounded answers with verbatim PMID quotes.
- **Invite-Only Tier-2 Clinician Adjudication:** Verified rheumatologists and biostatisticians (institutional affiliation + ORCID iD) review scoped conflict queues (starting with the 9 substantive disagreements in our corpus) via GitHub Pull Requests or signed adjudication JSON (`CONTRIBUTING-CLINICIANS.md`), earning transparent, citable authorship credit on every resolved claim.

---

## 5. Recommended 3-Phase Roadmap

| Phase | Horizon | Concrete Milestones | Success Gate |
|---|---|---|---|
| **Phase 1 — Founding UK Peer Audit** | Weeks 1–4 | Publish public-safe GitHub repo + static Workbench; invite 1–2 methodological reviewers at **University of Manchester (#6)**, **UCL/Royal Free (#1)**, and **University of Leeds (#11)** (plus SRUK) to critique our 9-item conflict queue & 4-page Dossier PDF. | First 3–5 Tier-2 clinician verdicts logged with ORCID attribution; methodology critique incorporated into Protocol v1.1. |
| **Phase 2 — Hand Function & International Consortium** | Months 2–4 | Complete COSMIN extraction of `CHFS`, `HDISS-DU`, and `100 DU / SSiDU` cohort; expand ORCID reviewer invitations across top EUSTAR/US/Asia hubs (Zurich, Paris Cité, Florence, Michigan, Johns Hopkins, UTHealth Houston, PUMCH Beijing, AIIMS India); add 3rd/4th independent AI model families (GPT / Grok) to the adversarial council. | Per-field Tier-2 adjudication across >=25 landmark SSc studies; automated retraction/FAERS/trial-result loops running weekly with zero unverified auto-promotion. |
| **Phase 3 — Reproducible Multi-Disease Living Evidence Template** | Months 5–12 | Generalize the `goals/*.json` + `PROTOCOL.md` + `evals.py` + `mcp_server.py` architecture so any orphan rheumatic or rare autoimmune disease consortium (e.g., myositis, Sjögren's, vasculitis) can fork and deploy an auditable living systematic review + multi-omic workbench in one afternoon. | Peer-reviewed methods paper documenting the multi-model optimism gradient, open MCP interface, and ORCID living-review governance. |
