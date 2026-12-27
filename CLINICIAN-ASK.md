# Three questions, about twenty minutes

**What this is.** SCLERO37 is a patient-initiated evidence resource for systemic
sclerosis, built independently. It uses two AI models to read papers separately and
reports where they disagree. **Nothing in it has ever been checked by a clinician** —
0 of 27 extracted claims. Until that changes, every finding is labelled an unverified
AI draft, which is accurate but makes the whole thing unusable.

**What I am asking for.** Your judgement on three specific questions. Not endorsement,
not review of the project, not anything that follows you afterwards. If you think a
claim is wrong, that is the most useful possible answer and I will publish it as
wrong.

**What happens to your answer.** Recorded against the claim with your name and ORCID
if you are willing, or anonymously as "a consultant rheumatologist" if you prefer.
Either way it is recorded as *adjudication*, not agreement with the project. You can
withdraw it at any time.

The review question the project is built around:

> In limited systemic sclerosis, do serial nailfold capillary changes add predictive
> value for future finger ulcers or hand disability **beyond prior ulcer history**?

---

## Question 1 — the one I think is genuinely arguable

**Paper.** Nailfold Videocapillaroscopic Features and Other Clinical Risk Factors for
Digital Ulcers in Systemic Sclerosis: A Multicenter, Prospective Cohort Study (2016).
PMID [27111549](https://pubmed.ncbi.nlm.nih.gov/27111549/). CAP cohort, n=623, 468 at
risk.

**In plain English, for anyone reading over your shoulder.** Researchers checked the
tiny blood vessels near the fingernails at the start of a six-month study. Among
people who had already had finger ulcers, 22% developed a new one. The number of small
vessels, the number of existing ulcers and severely reduced blood flow to a finger
were all linked to new ulcers. *What it does not show:* no separate prediction results
were reported for people with limited disease, and the doctors checking for new ulcers
knew the initial findings, which could have influenced them.

**What was extracted.** In the ulcer-history group, the final model's apparent AUC was
**0.738**, falling to **0.633** on internal bootstrap correction. No external
validation. Risk of bias by PROBAST: high overall, driven by the analysis and outcome
domains.

**Where the two models split.**

| Model | Verdict |
|---|---|
| Model A | `association_only` — a real association, not evidence of added prediction |
| Model B | `insufficient` — cannot answer the review question at all |

**The question for you.** Given the drop from 0.738 to 0.633 and no external
validation, which is the honest summary — "association only" or "insufficient"? Or is
a different word right?

---

## Question 2 — the one I think should take thirty seconds

**Paper.** Bosentan treatment of digital ulcers related to systemic sclerosis: RAPIDS-2,
randomised, double-blind, placebo-controlled (2011). PMID
[20805294](https://pubmed.ncbi.nlm.nih.gov/20805294/). n=188.

**In plain English.** The trial compared bosentan with a dummy pill in people with
systemic sclerosis who already had at least one active ulcer. People on bosentan
developed fewer new ulcers over 24 weeks. There was no difference in how quickly the
selected ulcer healed, or in disability. *What it does not show:* no separate results
for limited systemic sclerosis, and the main analysis left out four people who had no
valid assessment after the trial started.

**What was extracted.** Over 24 weeks bosentan reduced the mean number of new digital
ulcers by about 30% versus placebo (1.9 ± 0.2 vs 2.7 ± 0.3, mean ± SE, p = 0.04). No
difference in cardinal ulcer healing.

**Where the two models split.**

| Model | Verdict |
|---|---|
| Model A | `supports_incremental` — supports the review question |
| Model B | `insufficient` — a treatment trial cannot address a prediction question |

**The question for you.** RAPIDS-2 tests whether a drug works. Can it say anything at
all about whether nailfold capillaroscopy adds predictive value beyond ulcer history?

I believe Model A made a category error here and that this is obvious to you. I am
asking because if I am right, it means one of the two models systematically mistakes
"the drug worked" for "the predictor predicts" — and it did this in four of six
papers. Your answer decides whether four claims get retracted.

---

## Question 3 — the one that would actually be useful to you

Patients ask about supplements and there is no free reference that covers them. The
BNF omits herbs; Stockley's is paywalled. The plan is a one-page interaction card for
SSc vasoactive therapy. Here is the first row as it currently stands:

**St John's wort (*Hypericum perforatum*) + bosentan** — graded **major**

- **Mechanism:** potent CYP3A4 and P-glycoprotein inducer.
- **Direction:** reduced exposure to the SSc drug; possible loss of efficacy.
- **Also affects:** macitentan, sildenafil, tadalafil, ciclosporin, tacrolimus.
- **Note as written:** bosentan is itself a CYP3A4 inducer, so the two compound. One
  healthy-volunteer study reported adding St John's wort to therapeutic bosentan
  increased CYP3A4 induction by roughly 47%. Effects on bosentan's own levels were
  inconsistent between studies, with wide individual variation.
- **Confidence as written:** established inducer; magnitude for bosentan specifically
  is inconsistent across studies.

**Three questions.** Is `major` the right grade? Is anything above wrong or
overstated? And would a card like this be of any use to you in clinic, or not?

Only six agents have been screened so far, so the card states explicitly that a
missing row is **not** evidence of safety.

---

## Or set the question yourself

If none of the above is a good use of your time, something else may be. Tell me what
you would want looked up and I will run it through the same logged process:

- a question you have not had time to search properly
- a paper or trial this project has missed
- a trial listing or a retraction you want watched
- something patients keep asking that the guidelines do not cover

**What you get back.** The logged searches, a table of what each paper reports with
its source passage, where two AI readings disagree, and what was not found.

**What you do not get.** A conclusion. That part is yours.

One rule I now hold to: a new review question is registered publicly before any
extraction starts. The first review was not, and it can no longer be registered
properly. That mistake is in the public defect list.

Replying to this message is enough. If you prefer, open an issue at
https://github.com/gustoking/sclero37/issues/new

---

## If you want to check anything yourself

Everything is public, with no login.

- Workbench: https://gustoking.github.io/sclero37/ (open the Checks & Sign-off view first)
- Methods, self-audit and limits: https://github.com/gustoking/sclero37/blob/main/WHITEPAPER.md
- Raw data as JSON: https://gustoking.github.io/sclero37/api/index.json
- The audit trail, independently recomputable:
  https://gustoking.github.io/sclero37/governance.json
- Mistakes already found in this project, written up:
  https://gustoking.github.io/sclero37/known-issues.json

The last link is deliberate. Every defect found in the project's own method is
published, including the ones still open, and including one found this week where the
agreement statistic was comparing a model against its own designated opponent — which
made the quality gate impossible to pass by construction. If anything here is going to
be trusted, the errors have to be as visible as the findings.

---

*Patient-initiated resource. Not accredited, not validated, not a clinical tool and
not a medical device. No institution, no ethics approval, no funding. Every claim
carries its source so it can be checked rather than trusted.*
