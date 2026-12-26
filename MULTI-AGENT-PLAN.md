# SCLERO37 multi-agent plan

Settled 2026-12-26 by three models answering the same brief in isolation
(`council/BRIEF.md`). Claude Opus 5, Gemini 4 Neon and GPT-6.3-Astra each wrote
their answers without sight of the others. Where they converged independently,
that is recorded as agreement. Where they split, the disagreement and its
resolution are recorded, not averaged.

## 1. The goal, as all three stated it

SCLERO37 can viably become **a publicly auditable, registered evidence-triage
and herb–vasoactive-drug interaction reference for systemic sclerosis, carrying
named clinician sign-off on narrow tables.**

All three independently ruled the same three things out of reach:

| Owner's words | Verdict | What replaces it |
|---|---|---|
| "help speed up discovery for potential cures" | Unreachable | Quote-linked pre-screening that tells a reviewer which papers *do not* test the question |
| "make suggestions" | Unreachable and unlawful | Flag **absence and disagreement**. Patient-level recommendation makes this a regulated medical device (UK MDR 2002 / EU MDR Rule 11) with a legal manufacturer and a conformity route one unaffiliated person cannot hold |
| "facilities can access and use" as a clinical tool | Unreachable | Education, journal club and safety lookup. No deployment into care |

"Saves clinicians' time" and "flags things that need looking at further" both
survive intact. Those are the goal.

## 2. The killer, and the experiment that settles it

All three named the same failure mode without conferring:

> **SCLERO37 currently has negative time value. A rheumatologist will spend
> longer verifying an unreviewed entry against the primary paper than answering
> the same question with UpToDate, BSR/EULAR guidance or PubMed, and will not
> return. The honesty labelling that makes the project trustworthy is exactly
> what makes it unusable.**

Tamper-evident chains and 81 passing gates do not create clinical trust while
0 of 25 claims carry sign-off.

**Falsification test.** Ten practising rheumatologists, three real clinic
questions each (one herb–vasoactive interaction, two digital-ulcer), randomised
SCLERO37 versus usual tools, answers scored blind by an independent clinician.

The claim is **wrong** if verification time falls by ≥30% with no missed
critical caveat, and ≥5 of 10 reopen it unprompted within 30 days. Repeat use
is the primary endpoint, because it measures the actual goal: would they open
it twice.

Nobody has run this. Zero clinicians have opened the workbench. It is the
cheapest unrun experiment in the project.

## 3. The unit to build first

**The SSc Vasoactive Herb & Supplement Interaction Card.** Two of three models
chose this over a literature page, and named the same market gap: the BNF omits
herbs and Stockley's is paywalled, so the question has no free, citable answer.

- `interactions.html`, mobile-first, no login, plus a one-page printable PDF.
- 7 SSc vasoactive drugs — bosentan, ambrisentan, macitentan, sildenafil,
  tadalafil, iloprost, nifedipine — crossed with the 15 supplements Raynaud's
  and SSc patients actually take.
- Each cell: risk badge (`Avoid` / `Caution` / `Monitor` / **`No data found`**);
  mechanism; evidence level (`Human PK` / `Case report` / `In vitro` /
  `Theoretical`); click-to-expand verbatim quote with PMID or SmPC link;
  retraction-check date.
- Named clinician or pharmacist sign-off with ORCID **or** a red `UNREVIEWED`
  banner. No third state.
- A 60-second correction form on every cell.
- "Since your last visit" filter: new rows, corrected wording shown
  before-and-after, retraction alerts. This is the return mechanism.

`No data found` is a first-class answer, not a blank. It is the most honest
cell in the table and often the most useful.

## 4. Roles, assigned by information isolation

| Model | Role | Why this one |
|---|---|---|
| **Claude Opus** | Blinded extractor A | Conservative rubric adherence, spin detection |
| **GPT-Astra** | Blinded extractor B | Separate model lineage, so field-level agreement means something |
| **Gemini** | Post-agreement full-text auditor — **no rating, no tie-break, no promotion authority** | Measured over-claiming in 4 of 6 papers while contradicting its own extracted fields. Long context still makes it the best quote-fidelity checker |
| **A practising clinician** | Adjudicator | **Unfillable by any model.** Named in the plan as a role, not an afterthought |

Gemini and Astra independently proposed the same demotion of Gemini. Gemini
argued for its own, from the evidence.

**Handoff contract.**

1. Python freezes `{pmid, sha256, raw_text}`.
2. `engine.py bundle --for-pass full` is the only channel to an extractor. It
   withholds `existing_reviews` and states the withheld count.
3. Extractors write isolated `extract_{pmid}_{model}.json` — atomic fields,
   denominators, bias domains, verbatim quotes, cost receipt. **No free-text
   "supports the question" verdict.** Consistency is computed from the fields.
4. Python locks the hashes, computes agreement, strips model names into
   `diff_{pmid}.json`.
5. Gemini audits that diff against the source, returning field, conflicting
   values, passage locator, reason.
6. Disagreements queue for the clinician. **Sign-off stays pending even when
   both extractors agree.**

Two models agreeing is evidence about the models, not about the paper. The
quantity that matters is accuracy against clinician decisions, so agreement is
reported, never treated as a pass.

## 5. Stop list

Frozen until **three claims carry named clinician adjudication and one review
is prospectively registered**:

1. New features, gates and dashboards. 81 gates and 30 evals against 0 sign-offs.
2. Extracting papers into the unregistered nailfold review. More rows cannot
   undo PROSPERO ineligibility.
3. The nailfold prediction model. Without external cohorts there is no path
   from internal metrics to utility.
4. **ICD-11 TM taxonomy expansion.** Resolved against Gemini's stronger call to
   drop it entirely: the vocabulary stays as the coding backbone for the
   interaction card, because coded rows are queryable and a blog post is not.
   No new nodes, no new patterns.
5. Free-text model verdicts, and any uncosted call.

## 6. Cadence

The daily loop keeps running. It only verifies — retraction refresh and drift
reporting — and cannot add an unverified claim.

Weekly, one question: **did a clinician look at anything?** If the answer is no
for four consecutive weeks, the recruitment approach is wrong and changes. The
project does not get to answer "we are not trusted" with "we built more".

## 7. What this exercise already paid for

GPT-Astra's answer flagged that the public review count was still wrong.
Checking it found the κ pairing defect reproduced in a second query, 50 lines
from the one already fixed: the PRISMA flow published "Dual-model reviewed: 7"
beside a corrected "6". Both now read 6, the page is republished, and a gate
asserts the two counts can never diverge again. Recorded as
`prisma-dual-count-ignored-pass-kind` and `published-artifact-lagged-code-fix`.

The first genuine two-rater agreement figure is **κ = 0.0** on `verdict_signal`
across 6 papers. That is the honest number. The previous −0.065 was measuring
a model against its own designated opponent.
