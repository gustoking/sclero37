## 1. GOAL

In six months, SCLERO37 can viably be a publicly auditable, OSF- and PROSPERO-registered systemic sclerosis literature-triage and herb–vasoactive drug interaction reference whose narrow tables carry named rheumatologist or clinical-pharmacist sign-off and automated retraction tracking. The owner’s goals of accelerating cure discovery, serving facilities as a clinical tool, and generating clinical suggestions are unreachable under current constraints (one non-clinician, no ethics approval, no external patient cohorts, no regulatory clearance, zero sign-off). Replace cure discovery with rapid, quote-linked evidence pre-screening; replace clinical suggestions and facility deployment with transparent, source-linked safety lookups that save rheumatologists preparation time without offering medical advice.

## 2. KILLER

Claim: **Zero clinical accountability creates negative time value—a practising rheumatologist will spend longer verifying an unreviewed SCLERO37 entry against the primary paper than answering the same question with UpToDate, BSR/EULAR guidelines, or PubMed, and will not return.**

Rheumatologists carry medico-legal liability in 15-minute clinic slots. SHA-256 chains and 75 software gates do not create clinical trust when 0/25 claims have clinician sign-off and one extractor over-claimed support in 4/6 papers.

Falsification test: Give 10 practising rheumatologists three real SSc clinic questions (one herb–vasoactive interaction, two digital-ulcer queries), randomized to SCLERO37 versus usual tools. Measure time to a defensible answer, missed caveats, and unprompted repeat use over 30 days. The claim fails if SCLERO37 cuts verification time by ≥30% with zero missed critical caveats and ≥5/10 clinicians reopen it voluntarily.

## 3. UNIT

**A single-page, mobile-ready SSc Vasoactive Herb & Supplement Interaction Card** (`interactions.html` plus 1-page printable PDF, zero login, <1s load).

Scope: 7 core SSc vasoactive drugs (bosentan, ambrisentan, macitentan, sildenafil, tadalafil, iloprost, nifedipine) crossed with the 15 herbs/supplements Raynaud’s/SSc patients actually use (St John’s wort, danshen, ginkgo, garlic, ginseng, dong quai, ginger, turmeric, grapefruit, fish oil, L-arginine, hawthorn, ashwagandha, evening primrose, green tea extract).

Each cell shows:
- Risk badge (`Avoid`, `Caution`, `Monitor`, or explicit `No data found`).
- Mechanism (CYP3A4/2C9 induction, additive hypotension, bleeding).
- Evidence level (`Human PK`, `Case report`, `In vitro`, `Theoretical`).
- Click-to-expand verbatim quote, PMID/SmPC link, and retraction check date.
- Named pharmacist/rheumatologist ORCID sign-off—or a red `UNREVIEWED` banner—plus a 60-second error/verdict form.

Patients constantly ask about circulation supplements; BNF misses herbs and Stockley’s is paywalled.

## 4. ROLES

- **Claude Opus — Blinded Extractor A:** Extracts atomic fields, denominators, bias domains, and verbatim quotes from frozen source text. Chosen for conservative rubric adherence and spin detection.
- **GPT-Astra — Blinded Extractor B:** Runs concurrently on the identical source and schema, blind to Opus. Separate model lineage makes field-level Cohen’s kappa meaningful.
- **Gemini — Post-Kappa Full-Text Auditor (no rating or promotion authority):** Because Gemini over-claimed support in 4/6 papers despite its own fields, exclude it from scoring and tie-breaking. Use its long context to verify quote fidelity, catch missed caveats, and draft clinician disagreement packets.

**Handoff contract:** Python freezes `{pmid, sha256, raw_text}` → Opus and GPT-Astra write isolated `extract_{pmid}_{model}.json` plus cost receipts (no free-text support verdict) → Python locks hashes, computes kappa, strips model names into `diff_{pmid}.json` → Gemini writes `audit_{pmid}.json` → disagreements queue for clinicians only.

## 5. STOP

1. **Stop building new features, gates, and dashboards.** 75 gates and 30 evals already dwarf 0/25 clinician sign-offs and 0 registrations. Freeze code until at least three claims carry named clinician adjudication and one review is prospectively registered.
2. **Stop extracting papers into the unregistered nailfold review.** Adding unreviewed rows grows backlog and cannot undo PROSPERO ineligibility.
3. **Stop working on the nailfold digital-ulcer prediction model.** Without external cohorts and ethics approval, internal-only metrics cannot produce clinical utility.
4. **Stop expanding ICD-11 TM1/TM2 taxonomy work (831 nodes).** Dual-coding traditional pattern ontologies helps zero rheumatologists; concrete herb–drug pharmacology does.
5. **Stop allowing free-text "supports question" model verdicts or uncosted extractions.** Compute consistency deterministically from atomic fields, log real dollar cost on 100% of calls, and never label an unblinded critique pass "dual-reviewed."
