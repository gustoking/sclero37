# SCLERO37 Platform Blueprint: From Systemic Sclerosis to Any Rare or Chronic Disease

## 1. What Clinicians AND Patients Actually Ask For (Evidence-Grounded)

Based on **SPIN** (*Scleroderma Patient-centered Intervention Network*), **EUSTAR**, and **James Lind Alliance**-style priority setting in systemic sclerosis:

### What Patients Ask For
1. **Plain-English translation of live research** — research stays locked in dense academic PDFs; patients want clear, honest, jargon-free briefings with explicit caveats (never hype or clinical advice).
2. **Quality-of-life & daily-burden symptoms** — pain, fatigue, itch, reflux (GERD), hand mobility, anxiety/body image, and **staying ulcer-free** are often sidelined by organ-mortality trials.
3. **Real-world tolerability & drug-interaction clarity** — knowing what real patients actually experience (openFDA FAERS + RCT side effects) so clinic conversations are focused and calm.
4. **Early recognition & clear care pathways** — understanding *why* medicines are sequenced (e.g. Step 1 CCB → Step 2 PDE-5i → Step 3 ERA → Step 4 IV prostanoid) and what baseline tests matter.

### What Leading Clinicians & Researchers Ask For
1. **Living, TRIPOD-audited systematic evidence** — manual reviews go stale in months; clinicians need continuous scoring of blinding, calibration, missing data, internal/external validation, and **cohort double-counting** (EUSTAR/CAP/Manchester).
2. **Hidden negative evidence & retraction vigilance** — 78% of completed SSc trials (>1 yr old) in our audit lack posted ClinicalTrials.gov results, and published trials accumulate errata (e.g. Tocilizumab Phase 3 `PMID 32866440`).
3. **Cross-scale translational links** — connecting clinical phenotypes directly to **Open Targets genetics**, **GTEx organ expression**, **Reactome signaling pathways**, **STRING protein networks**, **AlphaFold 3D structures**, **ChEMBL/kinome drug repurposing**, and **cross-tradition (TCM/Ayurveda) molecular pharmacology with mandatory harms**.
4. **Strict provenance & zero hallucination** — every claim linked to stable PMIDs, verbatim quote checks, human verdicts, and reproducible evals.

## 2. How This Same Architecture Scales to ANY Disease

The entire SCLERO37 stack is already **95% disease-agnostic** — zero pip dependencies, local SQLite + FTS5, declarative JSON → interactive visual workbench. To launch a new disease workbench (e.g., **Lupus**, **IPF**, **Rheumatoid Arthritis**, **Sjögren's**, **Pulmonary Hypertension**), only one config file changes (`goals/<disease>.json`):

1. `question` & `tracks` — 4 Europe PMC queries (core prediction, standard therapies, early interception, cross-tradition/non-drug).
2. `disease_ids` — Open Targets MONDO / EFO ontology IDs (e.g. `MONDO_0005100` for SSc, `MONDO_0007915` for SLE, `EFO_0000768` for IPF).
3. `faers_drugs` & `repurposing_candidates` — standard-of-care drugs + candidate repurposed drugs to scan across openFDA FAERS, PubChem 3D, and ClinicalTrials.gov.
4. `target_tissues` — disease-relevant GTEx organs (e.g. Artery/Lung/Skin/Esophagus for SSc; Kidney/Skin/Blood for Lupus).
5. `evals` — 2–3 gold-standard benchmark papers per disease to score any local or frontier AI model objectively before trusting its drafts.

## 3. Next High-Leverage Platform Milestones
1. **Multi-disease goal key (`--goal <slug>`)** across `db/<slug>.sqlite`, `engine.py`, `omniscience.py`, and `workbench.py`.
2. **Cross-model adversarial CircleBot Loop** — pair **Gemini (`acp-antigravity`)** as Reader/Extractor with **Claude Code** as independent Adversarial Critic on the same deterministic grounding gate.
3. **AlphaGenome Atlas & MedGemma benchmarks** — plug in `ALPHAGENOME_API_KEY` for non-coding GWAS variant scoring and benchmark MedGemma against `evals.py` once access is approved.
4. **RDKit PAINS / ADMET + Boltz-2 / AlphaFold 3 co-folding pipeline** — filter noisy natural products and run 3D pocket-fit hypothesis checks on `white_space` repurposing candidates (e.g. `Aprocitentan` on `EDNRA/B`, `Belumosudil` on `ROCK2`, `Deucravacitinib` on `TYK2`).
