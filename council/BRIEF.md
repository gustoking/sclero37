# SCLERO37 council brief — round 1 (independent)

You are one of three models being asked the same question separately. You cannot
see the others' answers. Do not speculate about them. Answer from the facts below.

## What SCLERO37 is

An independent systemic sclerosis (scleroderma) research workbench. Public:
github.com/gustoking/sclero37 and gustoking.github.io/sclero37. Built and run by
ONE person who is NOT a clinician, with NO institution, NO ethics approval, NO
funding, NO lab. Local SQLite database, Python, static GitHub Pages site.

## What actually exists and works (verified, not claimed)

- 25 extracted claims from PubMed papers, each with resolvable ID, retrieval
  date, extracting model, token count. Provenance audit: 25/25 on five of six links.
- Tamper-evident SHA-256 audit chain over every gate result and research-log
  entry; published to docs/governance.json so a third party can recompute it.
- Reporting-standards registry (TRIPOD+AI, PRISMA 2020, CONSORT 2025, STRICTA,
  CONSORT-CHM Formulas 2017, Cochrane RoB 2, PROBAST...) bound to work types,
  with declared gaps where no standard could be confirmed to exist.
- WHO ICD-11 vocabulary fetched live from the official API, including the
  Traditional Medicine chapter: TM1 (302 nodes) and TM2 (529 categories).
  Every traditional-medicine pattern must dual-code to a real ICD-11 code.
- Herb-drug interaction layer for 6 traditional agents against SSc vasoactive
  drugs (bosentan, iloprost, PDE-5 inhibitors), each with mechanism and
  severity grading.
- Known-issues register: 20 recorded failures in 14 transferable classes, 7
  injected into every agent's evidence bundle.
- A nailfold capillaroscopy digital-ulcer prediction model.
- A private, gitignored n=1 personal vault (bloods, history, genotypes).
- A daily monitoring loop that refreshes retraction status and reports drift.
- 75 governance gate checks, 30 evals, all passing. Every gate proven able to fail.

## What is measured and bad (do not soften this)

- 0 of 25 claims carry qualified clinician sign-off. Zero. This is the binding constraint.
- Inter-rater agreement was being computed between a full extraction and an
  adversarial critic, making the kappa >= 0.60 gate unsatisfiable by construction.
  Fixed. Consequence: of 7 papers reported as dual-reviewed, exactly 1 genuinely was.
- The prediction model has internal validation only. Never externally validated.
- One extracting model (gemini) was found to over-claim support for the review
  question in 4 of 6 papers, contradicting its own extracted fields.
- The current review can no longer be prospectively registered in PROSPERO:
  extraction already began. Stated rather than backdated.
- The project holds ZERO registrations: no PROSPERO, no OSF, no Zenodo DOI, no ORCID.
- Real money cost is known for only 3 of 25 claims.
- Forbidden vocabulary, enforced by gate: "accredited", "validated", "confirmed",
  "established". Nothing here is validated.

## The owner's goal, in their words

SCLERO37 should become a viable tool that professional clinicians, technicians
and facilities can access and use — for education, and as useful data. It should
save clinicians' time, help speed up discovery of potential cures, flag things
that need looking at further, and make suggestions.

## Answer these five. Hard limit 150 words each. No preamble, no flattery.

1. GOAL. One sentence stating the most honest version of what SCLERO37 can
   viably be in 6 months under these constraints. Not aspirational. If the
   owner's goal as stated is unreachable, say which part and what replaces it.

2. KILLER. The single biggest reason a practising rheumatologist will not use
   this, stated as a claim that could be tested and proven wrong.

3. UNIT. The one artefact that, if it existed next month, a rheumatologist
   would open twice. Be specific enough to build.

4. ROLES. The division of labour across three models (Claude Opus, Gemini,
   GPT-Astra) for this project. Which role does each hold, why that one, and
   what is the exact handoff contract between them? Account for the fact that
   agreement between two models is only meaningful if neither saw the other's work.

5. STOP. What should this project stop doing immediately.
