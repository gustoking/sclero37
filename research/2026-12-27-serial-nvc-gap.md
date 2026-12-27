# The one open question: serial nailfold change versus ulcer history

27 December 2026 · **UNVERIFIED AI DRAFT** · Research synthesis only. No clinician review. No contact with study teams.

**Verdict.** The project’s review question is still unanswered: in limited systemic sclerosis, no extracted study tests whether *serial* nailfold change adds prediction of later finger ulcers or hand disability beyond prior ulcer history. The library currently treats a 10-year paper with an unquantified ulcer sentence as the only serial cohort. That is incomplete. The next piece of work is to finish that one question, not to add another treatment note.

## What the extracted metrics currently show

Queried `db/research.sqlite` on 27 December 2026. `study_metrics` has 25 rows. Zero rows have both `serial_nvc=1` and `baseline_ulcer_adjusted=1`. `verdict` and `owner_triage` are both empty.

| PMID | What it actually tests | Why it does not answer the question |
| --- | --- | --- |
| [27111549](https://pubmed.ncbi.nlm.nih.gov/27111549/) CAP | Baseline capillaroscopy plus ulcer history, 6-month incident ulcers | No serial change. Internal AUC 0.738 fell to 0.633. |
| [42922009](https://pubmed.ncbi.nlm.nih.gov/42922009/) | Nailfold change over 10 years | Abstract says ulcer change was unassociated, with no counts, odds ratio or p-value. Limited subtype and ulcer-history adjustment are not reported. |
| [28291582](https://pubmed.ncbi.nlm.nih.gov/28291582/) Avouac 2017 | Annual nailfold exams for 3 years, n=140 | Already in the library, never extracted. Abstract: capillary loss associated with new ulcers, HR 5.33 (1.69–16.71). No limited-only estimate and no nested model against ulcer history in the abstract. |
| [40967366](https://pubmed.ncbi.nlm.nih.gov/40967366/) SCLEROCAP 2025 | Yearly nailfold exams for 3 years, n=369 followed | Not in the library. Outcome was cardiac, pulmonary or renal progression, AUC 0.74. |
| [35367233](https://pubmed.ncbi.nlm.nih.gov/35367233/) SCLEROCAP 2022 | Baseline nailfold findings versus ulcer *history* on the same finger | Cross-sectional. The paper itself says prediction of later ulcers still needed a prospective test. |

PubMed `SCLEROCAP` returned 7 records on 27 December 2026: 40967366, 39389419, 39352801, 35367233, 33278327, 31172926, 28957554. None is a prospective incident-ulcer prediction paper. The 2022 SCLEROCAP paper listed prediction of digital ulcers as a secondary objective. That analysis is still unpublished in this search.

A PubMed query for serial, sequential or longitudinal nailfold capillaroscopy plus digital ulcers plus systemic sclerosis returned 13 records. Several are reviews, trial designs, or unrelated vascular papers. The ones that look closest and are still unextracted or missing are 28291582, 30359309, 42370081 and 40967366.

The [100 DU protocol paper](https://pubmed.ncbi.nlm.nih.gov/43101454/), PMID 43101454, is a questionnaire and imaging study in people who already have an active ulcer. The abstract describes baseline nailfold capillaroscopy. The methods section specifies nailfold imaging and describes thermal imaging as a baseline procedure. [WHO ICTRP](https://trialsearch.who.int/Trial2.aspx?TrialID=ISRCTN17000942) lists nailfold capillaroscopy at baseline, week 6 and week 20. Those sources disagree on whether capillaroscopy is repeated. Even if it is repeated, enrolment requires an active ulcer, so the study as designed cannot test incident ulcers in people with no current ulcer. ISRCTN itself returned HTTP 503 on 27 December 2026. WHO listed the study as recruiting, last refreshed 23 March 2026.

## Closest serial or near-serial ulcer papers, abstracts only

These are unverified abstract readings, not full-text extractions.

- [Avouac 2017](https://pubmed.ncbi.nlm.nih.gov/28291582/): serial change, new ulcers, mixed subtypes. Needs full text to see whether ulcer history was in the model and whether limited disease was separated.
- [Walker 2018 CSURI](https://pubmed.ncbi.nlm.nih.gov/30359309/): 61 people with prior ulcers, images at baseline and follow-up. CSURI could not be calculated in about 40%. Positive predictive value 38%, negative predictive value 50%. Missing from the library.
- [Haverkort 2026](https://pubmed.ncbi.nlm.nih.gov/42370081/): 30 people with very early disease, 73% anticentromere-positive, serial capillaroscopy, 43% progressed over 3 years including ulcers. Predictors were baseline and univariate. In the library, unextracted.
- [2018 systematic review](https://pubmed.ncbi.nlm.nih.gov/29602558/): 17 of 18 longitudinal capillaroscopy studies reported positive associations; the main bias was failure to adjust for existing ulcer disease. In the library, unextracted.

## The one action

Extract, with full text where available, the serial nailfold ulcer papers against four gates: limited subtype, change measured before the ulcer, prior ulcer history in the comparison, and a numeric ulcer or hand-disability result. Start with Avouac 2017, because it is already in the corpus and reports a hazard ratio. Then CSURI 2018 and the 2026 early-progression follow-up. Record SCLEROCAP 2025 as organ progression, not ulcer prediction.

Until those extractions exist, further compound, device or plasma-exchange notes do not move the review question.

No independent second review. Abstracts can omit the adjustment and subtype details that decide the gates.
