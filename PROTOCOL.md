# SCLERO37 Systematic Review & Translational Evidence Protocol

- **Protocol Version:** 1.0
- **Date Registered Locally:** 2026-12-26
- **Workspace:** Local SQLite (`db/research.sqlite`) — research synthesis only; zero personal clinical advice.
- **Reporting Standards:** PRISMA 2020 (identification/screening/synthesis), TRIPOD+AI (clinical prediction models), PROBAST (prediction-model risk of bias), Cochrane RoB-2 (RCTs), ROBINS-I (observational cohorts), AMSTAR-2 (systematic reviews).

---

## 1. Review Questions

### Primary Prediction Question (PROBAST / TRIPOD Scope)
> *In limited systemic sclerosis (lcSSc), do serial nailfold video-capillaroscopy (NVC) changes add incremental predictive value for incident digital ulcers or hand disability beyond prior digital ulcer history?*

- **Population (P):** Adults with systemic sclerosis (SSc), stratified by limited cutaneous (lcSSc / ACA+) vs diffuse cutaneous (dcSSc) and prior digital ulcer (DU) history (ulcer-naive vs prior-DU strata).
- **Index Predictor (I):** Serial/longitudinal nailfold capillary changes (capillary density, CSURI, cutolo stage transitions, neoangiogenesis, avascular areas).
- **Comparator (C):** Baseline clinical history alone — specifically prior digital ulcer count/history and baseline NVC.
- **Outcomes (O):** (1) Incident new digital ulcers (binary or count) at 6–24 months; (2) Hand-specific disability instruments (`CHFS` / Cochin Hand Function Scale, `SSiDU`, `HDISS-DU`) tracked **separately** from whole-body physical function scales (`HAQ-DI`, `SSc-HAQ`, which suffer floor effects in limited SSc) and global `WHO Functional Class`.
- **Clinical Utility Gate:** Incremental value must demonstrate positive Vickers Decision-Curve net benefit at the relevant stratum base rate (e.g., `4.1%` ulcer-naive vs `22%` prior-DU 6-month risk).

### Secondary Translational & Therapeutic Tracks
1. `nvc_prediction` — Longitudinal NVC prognostic & prediction-model studies.
2. `vascular_prevention` — Oral & IV vasoactive therapies (CCBs/nifedipine, PDE-5i/sildenafil/tadalafil, ERAs/bosentan/macitentan, iloprost) for Raynaud's phenomenon, DU prevention, and DU healing.
3. `early_interception` — Limited SSc / VEDOSS early microvascular interception and disease modification.
4. `hand_disability` — Functional hand outcomes (`HAQ-DI`, `CHFS`, `SSiDU`, hand rehabilitation).
5. `cross_tradition` — Traditional Chinese Medicine (TCM) and Indian Ayurvedic botanicals mapped to human targets (PubChem/ChEMBL/Europe PMC) with mandatory harms & interaction screening.

---

## 2. Information Sources & Automated Search Strategy

Exact executable query strings are version-controlled in `goals/sclero.json` and every executed query is logged automatically into SQLite `search_log` with run date, database, query string, sort order, hits returned, new records ingested, and duplicates skipped.

- **Primary Bibliographic Database:** Europe PMC REST API (`MEDLINE` + open-access `CC-BY`/`CC0` full-text JATS XML).
- **Clinical Trial Registers:** ClinicalTrials.gov API v2 (including >1-year post-completion results-posting audit).
- **Preprint Servers:** bioRxiv and medRxiv APIs (recent SSc preprints).
- **Pharmacovigilance:** openFDA FAERS Event API using **2×2 Reporting Odds Ratios (ROR + 95% Woolf CI)** across all reports, stratified by PAH vs non-PAH indication, and validated against a known negative control (`TOOTH FRACTURE`). Raw unnormalized report counts are prohibited from safety ranking.
- **Multi-Omic & Structural Layers:** Open Targets (`MONDO_0005100`, `EFO_0008536`), AlphaFold DB, RCSB PDB experimental co-crystals, Reactome, STRING PPI, GTEx v8 (bulk tissue reference only; never interpreted as causal hepatotoxicity), PubChem/ChEMBL + RDKit PAINS/Brenk screening, OpenAlex.

---

## 3. Eligibility Criteria & Exclusion Codes

Every archived or rejected record in `queue` must record a structured exclusion code (`queue.exclusion_reason`):

- `E1_wrong_population` — Non-SSc condition (e.g., multiple sclerosis, localized morphea without systemic vasculopathy, animal-only study when clinical endpoint required).
- `E2_no_abstract_or_data` — Missing abstract/full text or insufficient quantitative data to evaluate.
- `E3_duplicate_or_cohort_overlap` — Duplicate publication or overlapping cohort window without distinct incremental analysis.
- `E4_non_primary_or_commentary` — Editorial, letter, narrative commentary, or protocol without outcome results.
- `E5_retracted` — Retracted publication flagged by Europe PMC retraction audit.
- `E6_out_of_scope` — Unrelated organ domain or off-topic methodology.

---

## 4. Data Extraction, Risk of Bias & Dual-Model Agreement

1. **Computable Numeric Schema (`study_metrics`):** Every extracted study records numeric `events_n`, `n_at_risk`, `effect_value`, `ci_low`, `ci_high`, `p_numeric`, `auc_apparent`, `auc_corrected`, `calibration_slope`, `calibration_intercept`, `outcome_domain`, and explicit `hand_disability_scale` (never silently omitted).
2. **Formal Domain-Level Risk of Bias:**
   - Prediction models → **PROBAST** (`participants`, `predictors`, `outcome`, `analysis`)
   - Randomized controlled trials → **RoB-2** (`randomization`, `deviations`, `missing_outcome`, `measurement`, `selection`)
   - Non-randomized cohorts → **ROBINS-I** (`confounding`, `selection`, `classification`, `deviations`, `missing_data`, `measurement`, `reporting`)
   - Systematic reviews → **AMSTAR-2** (`protocol`, `search`, `rob_assessment`, `meta_methods`, `funding_bias`)
   - Patient-reported outcome / instrument validation studies → **COSMIN** (reliability, responsiveness, floor/ceiling effects, construct validity)
3. **Dual Independent Extraction & Conflict Queue:**
   - Pass 1 (`full`) and Pass 2 (`adversarial_critic`) must be executed by **distinct model providers**.
   - Inter-model agreement is computed deterministically via `engine.py agreement` (observed agreement + **Cohen's kappa**, target threshold `>= 0.60`).
   - Any field-level discrepancy (`verdict_signal`, `study_design`, `serial_nvc`, `baseline_ulcer_adjusted`, `external_validation`, `rob_overall`, `tripod_grade`) is routed automatically to the `disagreements` table for clinician adjudication (`engine.py resolve-conflict`).
4. **2-Tier Sign-Off & Zero Auto-Promotion Gate (Rule 5):**
   - **Tier 1 (`engine.py triage`):** Project owner provenance & relevance triage (non-clinical: verifies quote fidelity, scope relevance, and plain-English clarity without making clinical judgements).
   - **Tier 2 (`engine.py verdict`):** Qualified clinician / methodologist peer review. No AI draft, extraction, or non-clinician triage can promote itself to clinical verification.
   - Every rendered claim in `Workbench.html` and `reports/SCLERO37-Clinician-Dossier.pdf` displays its explicit adjudication state (`UNVERIFIED AI DRAFT` vs `CLINICIAN VERIFIED`).
