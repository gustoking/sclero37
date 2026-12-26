## 1. GOAL

In six months, SCLERO37 can be a public reading list for systemic sclerosis journal clubs that links each finding to its source and flags unanswered research questions, while patient-specific advice and claims of faster cure discovery remain out of reach.

## 2. KILLER

With clinician sign-off on 0 of 25 claims, I predict that checking the summaries against the papers will erase any time saving. Give ten practising rheumatologists matched paper sets in randomised order, using SCLERO37 for one set and PubMed alone for the other. Ask them to identify which papers directly address the review question and cite the supporting passage. My prediction fails if median completion time falls with SCLERO37 and an independent clinician scoring blinded answers finds no loss of accuracy.

## 3. UNIT

Build one bookmarked page called **Nailfold capillaroscopy and digital ulcers — what changed this month?** Lead with one question. Did the study track new ulcers after imaging, or only describe ulcers already present?

Give each paper one row showing PMID link, study design, sample size, follow-up, ulcer definition, reported effect with uncertainty, and the source passage locator. Mark missing fields explicitly. Separate prospective findings from cross-sectional associations. Show clinician review status beside each row.

On the first visit, a reader can pick a paper for journal club. On return, a “Since my last visit” filter shows new papers, corrected interpretations with before-and-after wording, and retraction alerts. Store the last visit locally. Show the search date and scope even when nothing changed.

## 4. ROLES

Claude Opus extracts A and GPT-Astra extracts B. Both need to produce complete records for a fair comparison. Assign the letters arbitrarily and measure each model’s errors against later clinician decisions. Gemini checks contradictions because it overstated relevance in four of six papers despite its own fields. Give it no deciding vote.

Send Opus and Astra identical paper text, review question, rubric and schema in isolated sessions. Each independently returns JSON containing PMID, source hash, model version, population, exposure, comparator, outcome, timing, effect, uncertainty and relevance, with a source locator or explicit missing value per field.

Lock both outputs before Python computes agreement on prespecified categories. Then give Gemini both records and the source. It returns field, conflicting values, passage locator and reason. Route disagreements and flags to a clinician. Keep sign-off pending even on unanimous records.

## 5. STOP

Stop counting automated checks as progress towards clinical use. Correct the public review count immediately. Only one of seven papers had two genuine reviews. Recheck all six Gemini relevance decisions against their source passages and flag the four overclaims wherever they appear.

Freeze expansion of the prediction model, traditional medicine catalogue and governance framework. Keep retraction monitoring running. Spend the next month building the reading page and recruiting one practising rheumatologist to check a small batch against the papers. If nobody agrees, keep the page labelled as an unreviewed research aid and report that recruitment failed.
