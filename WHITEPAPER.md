# SCLERO37: a patient-built, AI-assisted evidence workbench for systemic sclerosis

## Methods, self-audit and limits

**Working draft v0.2.1 · 27 December 2026 · not peer reviewed · no clinician has reviewed this document**

Maintainer: `gustoking` (GitHub), ORCID [0009-0000-8562-4047](https://orcid.org/0009-0000-8562-4047), a person living with systemic sclerosis. Not a clinician, not a statistician.
AI use: the software, the extractions and this draft were written by large language models (Claude, Gemini, GPT) under the maintainer's direction. No AI system is an author. The maintainer is responsible for the content.
Numbers: every figure below is from the public snapshot built 27 December 2026, 09:28 GMT. Current values are on the [Checks & Sign-off view](https://gustoking.github.io/sclero37/) and in [`governance.json`](https://gustoking.github.io/sclero37/governance.json).

---

## Summary

SCLERO37 is an open workbench that collects published systemic sclerosis research, has AI models extract structured findings, and records where those models disagree. It was built by a patient, with no institution, no funding and no clinician.

This paper does not report a clinical finding. It reports what happened when the method was checked against itself:

- **No clinician has checked any claim.** 0 of 27 AI-extracted claims carry a clinician verdict.
- **Two AI models reading the same six papers never agreed on the overall verdict.** Agreement was 0 of 6, Cohen's kappa 0.00. The project's own threshold is 0.60.
- **One model appears to have over-claimed in four of six papers.** It read treatment studies showing a drug worked as support for a question about prediction. A clinician has not yet confirmed that reading.
- **The project's first agreement figure was wrong, and wrong in the flattering direction.** The second reviewer had been shown the first reviewer's conclusions.
- **26 defects in the method have been recorded and published.** 7 are still open, 3 of them critical.

The claim made here is narrow. A patient-built AI evidence pipeline can be made *checkable*. That is not the same as being *right*, and nothing here should inform a treatment decision.

## 1. Why this exists

A person with a rare disease who wants to understand the research faces thousands of papers, most behind paywalls or written for specialists. AI models will summarise any of them fluently, with no indication of which summaries are wrong.

SCLERO37 started as an attempt to answer one question with a traceable method:

> In limited systemic sclerosis, do serial nailfold capillary changes add predictive value for future finger ulcers or hand disability beyond prior ulcer history?

The review question remains open. What the project produced instead is a record of how AI extraction fails and what it takes to catch it.

## 2. Methods

### 2.1 Sources and search

Searches are logged with their exact query string, date and hit count ([`PROTOCOL.md`](PROTOCOL.md), `search_log` table, PRISMA view).

| Source | Logged queries | Hits | Records added |
|---|---|---|---|
| Europe PMC (MEDLINE/PMC) | 10 | 258 | 242 |
| ClinicalTrials.gov API v2 | 1 | 56 | 56 |
| bioRxiv / medRxiv | 1 | 18 | 18 |

Search window: 25 to 27 December 2026. The corpus holds 260 unique papers, 37 with open full text and 223 as abstracts only. 243 are still waiting to be screened and 5 were excluded as non-primary or commentary. Screening is nowhere near complete, so this is not a finished systematic review and must not be cited as one.

### 2.2 Extraction

For each paper a model fills a fixed schema: study design, sample, whether serial nailfold measurement was used, whether baseline ulcer history was adjusted for, whether the model was externally validated, risk of bias with a named tool (PROBAST, RoB 2 or ROBINS-I), an overall verdict against the review question, and verbatim supporting quotes. A deterministic check confirms each quote appears in the source text.

Four model families have produced readings: Gemini (via Antigravity), Claude Opus 5.5 and 5.6, and GPT-6.3-Astra. A small on-device model drafts one further reading a day. In total, 11 papers have at least one AI reading and 27 claims are recorded.

There are two kinds of second reading, and they must not be confused:

- **Independent reading.** A second model from a different provider fills the same schema without seeing the first model's output. Only these are used for agreement statistics.
- **Critical reading.** A second model is shown the first reading and told to act as an adversarial critic. This is useful for finding errors. It is not independent, so it is never scored as agreement.

### 2.3 Agreement

Cohen's kappa is computed per field, never pooled across fields, and only between two independent readings of the same kind from different providers. The threshold for relying on a field is kappa of at least 0.60. Every disagreement is written to a queue for a human to resolve.

### 2.4 Sign-off

No AI model and no non-clinician can mark a claim verified. Only a named clinician or biostatistician can record a verdict ([`CONTRIBUTING-CLINICIANS.md`](CONTRIBUTING-CLINICIANS.md)). Until then every record states, in a sentence beside the finding, that it is an unverified AI draft. The status travels as prose because a status code in a separate field was observed to be dropped when an assistant paraphrased the record.

### 2.5 Audit record and provenance

Governance events are stored in a hash chain: each entry's SHA-256 covers the entry before it, so a silent edit breaks the chain. The chain and the recipe to recompute it are published. Each claim is audited for five links: a resolvable source ID, a retrieval date, the extracting model, a token and cost record, and a named human sign-off.

### 2.6 Automated and scheduled checks

- **Offline suite:** 30 deterministic checks, covering runaway-output detection, source and quote honesty, the search log, and the arithmetic behind predictive values, reporting odds ratios and pooled estimates.
- **Governance gate:** 122 checks. The tamper checks corrupt a throwaway copy of the database and require a failure, because a gate never seen to fail has not been tested.
- **Browser gate:** layout from 320 to 1440 pixels at normal and 150% text, colour contrast in three themes, keyboard operation, print, and the content security policy.
- **Scheduled jobs:** eight jobs run on the maintainer's own computer: tests, a daily monitor, second-reader pairing, a retraction watch, a capped new-paper sweep, a safety and trial data refresh, a sign-off reminder, and a daily backup and literature run. They run only while that computer is on. None can publish.
- **Intake pause:** scheduled paper intake was switched off on 27 December 2026. Adding unreviewed papers faster than anyone can check them made the checked-to-unchecked ratio worse each day. It stays off until a clinician has checked a claim. The backup, the tests and the retraction watch keep running.

### 2.7 Release

The public site is static. One script ([`scripts/publish_snapshot.py`](scripts/publish_snapshot.py)) rebuilds every public file from one database state and then runs the gates against the built files, not the code. Publishing is a manual commit and push by the maintainer.

### 2.8 Defect register

Every defect found in the method is recorded with its symptom, root cause, fix and lesson, and classified by failure type. The register is [public](https://gustoking.github.io/sclero37/known-issues.json), including the open items.

## 3. Results

### 3.1 Sign-off and provenance

| Measure | Value |
|---|---|
| Claims with a clinician verdict | 0 of 27 |
| Claims with a resolvable source ID | 27 of 27 |
| Claims with a retrieval date | 27 of 27 |
| Claims with the extracting model recorded | 26 of 27 |
| Claims with a token and cost record | 26 of 27 |
| Claims with a complete trail (all five links) | 0 of 27 |
| Open model disagreements awaiting a human | 26 (2 resolved) |

### 3.2 Agreement between two independent readings

Six papers were read independently by Gemini and GPT-6.3-Astra.

| Field | Agreed | Cohen's kappa |
|---|---|---|
| Study design | 6 of 6 | 1.00 |
| Serial nailfold measurement used | 5 of 6 | 0.60 |
| Baseline ulcer history adjusted for | 4 of 6 | 0.43 |
| External validation reported | 5 of 6 | 0.00 |
| Overall risk of bias | 1 of 6 | 0.09 (weighted 0.50) |
| Overall verdict against the review question | 0 of 6 | 0.00 |

The models agreed on what a study *was* and disagreed on what it *meant*. On the overall verdict, Gemini returned "supports" for four papers and "association only" for two. GPT-6.3-Astra returned "insufficient" for all six. Five of the six papers are treatment trials or a review of treatments, which cannot test whether a predictor adds predictive value. Gemini returned "supports" for four of those five. The defect register records this as a systematic over-claim by one extractor. Whether that reading is correct is one of the questions put to clinicians.

The external-validation row shows why raw agreement and kappa are both reported: 5 of 6 agreement gives a kappa of 0.00 because the answers were nearly all the same.

Six papers is a very small sample. These figures describe this corpus and these prompts. They are not an estimate of how these models behave in general.

### 3.3 A directional check, and why it proves little

Across eight papers with both a first reading and a critical reading, the first reading was more favourable in six, less favourable in none, and tied or not comparable in two (two-sided sign test p = 0.031).

An earlier version of this document presented that as evidence that single-model medical AI is systematically optimistic. That conclusion is not supported. The critic was shown the first reading and instructed to criticise it, so a harsher second reading is what the design produces. The check is kept as a prompt for further work, with a blinded design, and is not an agreement statistic.

### 3.4 What the project got wrong

26 defects are recorded across 14 failure classes: 17 fixed, 7 open, 1 accepted, 1 enforced as a standing limit. The offline suite has had at least one failing check in 6 of 39 recorded runs. A selection:

| Kind of failure | What happened | Lesson recorded |
|---|---|---|
| Measurement contamination | The evidence bundle given to the "independent" second reviewer contained the first reviewer's conclusions. | Before trusting an agreement number, ask what reviewer two could see. Contamination raises the metric, so it never looks like a bug. |
| Unsatisfiable gate | Kappa was computed between a full extraction and its own adversarial critic, so the 0.60 threshold could never be met. | A gate that has never passed is as suspect as one that always passes. |
| Stale artefact | A count was corrected in code while the public page kept showing the old number. | A green test suite says the function is right, not that the published page is. Check the file a reader downloads. |
| Silent drop | A plain-English caveat was generated, stored and downloadable, and never shown on the page. | A lay reader is least able to spot an over-claim, so the plain layer must carry its caveat harder. |
| Caveat separation | The "unverified" label sat in a separate field and vanished when an assistant summarised the record. | Put the caveat in the same sentence as the finding. |
| Process order | Extraction began before any protocol was registered, so this review can no longer be registered prospectively with PROSPERO. | Registration is the first step, not a write-up step. Do not backdate. |

The three open critical items are: no clinician adjudication of any claim; one extractor's systematic over-claim; and a prediction model in the source literature that has never been externally validated.

## 4. Exploratory layers

The workbench also holds analyses outside the review question: a pooled estimate from three bosentan trials, reporting odds ratios from FDA adverse-event reports, variant scores from AlphaGenome, protein structures, and a screen of traditional-medicine agents against vasoactive drugs. The site labels these "exploratory, hypothesis only, not checked".

None has been reviewed by a clinician or a statistician and none is offered as a result. One example of why: AlphaGenome scored rs10488631, a well-known non-HLA risk variant near TNPO3 and IRF5, as having almost no predicted regulatory effect. The obvious explanation, that it tags a causal neighbour, has not been tested. An earlier version of this document stated that explanation as a conclusion. It is an open question.

## 5. Limits

- **No clinical authority.** No clinician is involved. Nothing here is validated, accredited, or suitable for a treatment decision.
- **Small numbers.** Six paired papers. One maintainer. No estimate here generalises.
- **No protocol registered.** No protocol was registered before extraction, and no OSF or PROSPERO record exists. A snapshot of the code and this draft was archived on Zenodo on 27 December 2026 ([10.5281/zenodo.25684639](https://doi.org/10.5281/zenodo.25684639)). That freezes what was published. It is not a protocol registration and not peer review.
- **Screening incomplete.** 243 of 260 records have not been screened.
- **AI checking AI.** Quote matching confirms a quote exists in the source. It does not confirm the quote supports the claim.
- **Tamper evidence is not immutability.** Anyone with write access could rebuild the whole chain. Until the head hash is anchored somewhere the maintainer does not control, quiet revision is detectable only by someone who kept an earlier copy.
- **Local scheduling.** The scheduled jobs run only when one personal computer is on.
- **Search limits.** Lay-term searches have been shown to miss trials named by compound. A count of zero from this project is not evidence of absence.
- **Reporting guideline.** The project binds AI-extracted findings to TRIPOD-LLM. This draft has not yet been checked against it item by item.

## 6. What would change this

In order of value:

1. **One clinician answering three questions.** About twenty minutes. See [`CLINICIAN-ASK.md`](CLINICIAN-ASK.md). A verdict of "wrong" is published as wrong.
2. **A specialist setting the next question**, which is then registered on OSF or PROSPERO before any extraction.
3. **A blinded second extraction** on a larger set, so the over-claim can be measured properly.
4. **Anchoring the audit chain's head hash** outside the maintainer's control.

## 7. Working together

The project offers the bookkeeping: logged searches, structured extraction, disagreement tracking, retraction and trial-listing watches, and a public record of its own errors. It needs what it cannot supply: clinical judgement on what is worth asking and what an answer means.

- Clinicians and methodologists: [`CLINICIAN-ASK.md`](CLINICIAN-ASK.md) and [`CONTRIBUTING-CLINICIANS.md`](CONTRIBUTING-CLINICIANS.md)
- Suggest a question, a missed paper or a correction: [open an issue](https://github.com/gustoking/sclero37/issues/new?title=Suggestion%3A%20)

## 8. Availability and disclosures

- **Workbench:** https://gustoking.github.io/sclero37/
- **Data:** https://gustoking.github.io/sclero37/api/index.json (static JSON with a SHA-256 per file, CC BY 4.0)
- **Audit record:** https://gustoking.github.io/sclero37/governance.json
- **Defect register:** https://gustoking.github.io/sclero37/known-issues.json
- **Code:** https://github.com/gustoking/sclero37 (MIT licence)
- **Maintainer ORCID:** https://orcid.org/0009-0000-8562-4047
- **Archived snapshot:** https://doi.org/10.5281/zenodo.25684639 (always the latest version). Draft v0.2 as first archived, without this line, is release v0.2.0: https://doi.org/10.5281/zenodo.25684640
- **Funding:** none.
- **Ethics:** no approval was sought. The project uses published literature and public datasets only and involves no participants.
- **Competing interests:** the maintainer lives with systemic sclerosis and has a personal interest in the research question.
- **Personal data:** no personal medical record is stored in or published from this repository.
- **Visit counting:** the public pages send one fixed label per event (a page, a view or one of five named links) to a Cloudflare Worker run by the maintainer. No cookies, visitor IDs, referring addresses or search terms are sent, and IP addresses are not stored in the counts. Do Not Track and Global Privacy Control switch counting off. The endpoint is public, so totals are estimates. Code: `counting.py` and `counter/worker.mjs`.

---

*Patient-initiated resource. Not accredited, not validated, not a clinical tool and not a medical device. Every claim carries its source so it can be checked rather than trusted.*
