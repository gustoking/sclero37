# SCLERO37 council — Claude Opus 5, round 1 (written before reading any other answer)

## 1. GOAL

In six months SCLERO37 can be a citable, independently re-computable
evidence-provenance record for one narrow SSc question — valuable to systematic
reviewers, trainees and methodologists — but not a clinical tool.

The unreachable part is "make suggestions". Software that offers a
patient-level recommendation is a medical device under UK MDR 2002 / EU MDR
Rule 11, needs a conformity route, a quality system and a legal manufacturer.
One unaffiliated person cannot ship that, and shouldn't pretend to.

What replaces it: flag **absence and disagreement**, never recommendation.
"No paper in this set tests incremental predictive value" and "two independent
models disagreed on this verdict" are both genuinely useful, carry no
regulatory weight, and are things no existing product gives a clinician.
Discovery acceleration survives as hypothesis *flagging*, not cure-finding.

## 2. KILLER

**Claim:** SCLERO37 currently costs a rheumatologist more time than it saves,
because every claim is labelled an unverified AI draft, and an unverified claim
must be checked against the source paper — which is the entire cost of the task
they were trying to avoid. The honesty labelling that makes the project
trustworthy is precisely what makes it unusable.

**Test:** three rheumatologists, one clinical question each, measure time to an
answer they would act on, SCLERO37 versus their current habit (PubMed +
UpToDate). If any one of the three gets there faster, the claim is wrong and
the problem is discovery, not trust.

Nobody has run this. Zero clinicians have ever opened the workbench. That is
the cheapest unrun experiment in the project.

## 3. UNIT

A one-page, dated herb–drug interaction sheet for SSc vasoactive therapy.

Why this and not a dashboard: a rheumatologist whose SSc patient on bosentan
mentions a Chinese herbal formula has a real, immediate question with no good
reference anywhere. It is narrow, safety-relevant, recurring — so it gets
opened twice — and it needs no clinician sign-off to be useful, because
"consider checking LFTs" is a flag, not a recommendation.

Build: one A4 side per agent. Mechanism, which SSc drug, direction, severity
with explicit confidence grade, the exact citation per line, last-checked date,
printable, and a stated denominator for how often traditional medicine use is
actually reported in SSc cohorts. Plus the honest footer: what we looked for
and could not find.

## 4. ROLES

Assign by information isolation, not capability.

**Gemini and GPT-Astra: blind extractors**, same bundle, same schema, neither
sees the other. Use these two precisely because their biases diverge — gemini
over-claims, Astra defaults to `insufficient`. Two models that fail the same
way produce a high kappa and a wrong answer; divergent bias is what makes a
rater pair informative.

**Claude: adjudicator and gate author, never a third extractor.** Whoever
writes the independence guard cannot be measured by it. I reconcile conflicts
and write the rules that catch them.

**Contract:** `engine.py bundle --for-pass full` is the only channel in; it
withholds `existing_reviews` and states the count. Extractor returns schema
JSON only. Kappa pairs same-`pass_kind`, distinct-provider.

**Fourth role, human, unfillable by any model: the clinician adjudicator.**

## 5. STOP

Stop extracting papers. Freeze the corpus at 25.

Every new extraction raises the denominator of unverified claims and makes the
one number that matters — 0 of 25 adjudicated — worse, while feeling like
progress. The project has repeatedly answered "we are not trusted" with "build
more capability". This session alone added governance, ICD-11, an issues
register and a loop. All defensible; none moved 0/25.

Also stop building for an audience that has never been asked. No clinician has
seen this. Showing three claims to one rheumatologist costs twenty minutes and
would invalidate or confirm more of the roadmap than six months of code.

Freeze. Adjudicate one claim. Then resume.
