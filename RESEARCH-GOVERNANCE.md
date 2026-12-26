# SCLERO37 Research Governance

How this project decides what it is allowed to say, and how anyone can check it.

`PROTOCOL.md` covers the review methodology: question, searches, eligibility, extraction,
risk of bias, sign-off. This document covers the layer around it: standing, standards,
provenance, permitted language, and the daily cadence.

Machine-checked by `tests/governance_gate.py` (45 checks). Audited by
`python3 governance.py verify`.

---

## 1. Standing: what we are, and the word we will not use

**SCLERO37 is a patient-initiated resource.** It was built independently by someone
living with systemic sclerosis, because the evidence on this disease is scattered,
paywalled and hard for anyone to check. That origin is stated plainly because it is
the honest description, and because patient-initiated research is a recognised
contributor type rather than an apology: NIHR mandates patient and public
involvement, and the James Lind Alliance exists so that patients can set research
priorities. It is not a credential, and it is not claimed as one.

What it does not do is confer standing.

**SCLERO37 is not accredited, and cannot be.** Accreditation is a specific legal and
institutional status. The relevant ones are:

| Status | What it governs | Why it is not available to us |
|---|---|---|
| ISO 15189 | Medical laboratory competence | We run no laboratory and generate no clinical measurements |
| ICH E6 Good Clinical Practice | Conduct of clinical trials | We run no trial and enrol no participants |
| UK HRA approval + Research Ethics Committee opinion | Research involving NHS patients, tissue or identifiable data | We recruit nobody and hold no third party's identifiable data |
| MHRA Clinical Trial Authorisation | Trials of investigational medicines | We administer nothing to anyone |
| CQC registration | Provision of regulated healthcare activity | We provide no care and give no advice |

Calling this work "accredited", "certified" or "clinically validated" would be false, and
would be the fastest way to lose the credibility the rest of this document is built to
earn. The project says "independent research workbench" and nothing stronger.

**What does not require approval**, and is what we actually do: synthesis of already
published literature, analysis of public datasets under their own licences, computational
prediction, and analysis of the project owner's own health data by the owner. The moment
the project wanted another person's identifiable health data, or wanted to recruit anyone,
it would need REC approval first, and that line is not close to being crossed.

### 1.1 Accreditation is a proxy. The thing it proxies for is available to us.

Accreditation exists so a reader who cannot inspect the work can still trust it. We cannot
be accredited, but we can make the work inspectable, which is the underlying goal. Four
pillars, all free, none requiring an institution:

1. **Prospective registration** — say what you will do before you do it (§3)
2. **Published reporting standards** — report it the way the field agreed to (§4)
3. **Provenance to source** — every claim traceable to a document, a date and a model (§5)
4. **Tamper evidence** — a record that cannot be quietly rewritten (§6)

---

## 2. Current honest status

Run `python3 governance.py verify` for the live version. Counts move as work lands; the ratios below are what matter. As of 2026-12-26:

| Property | State |
|---|---|
| Claims recorded | 25 |
| Claims with a resolvable source identifier | all |
| Claims with a recorded retrieval date | all |
| Claims with a named extracting model | all |
| Claims with token accounting | all; gemini and Claude passes **estimated**, GPT-6.3-Astra passes **provider-metered** |
| Claims with cost in money | **0** — no price table entry for any model used |
| Claims with qualified clinician sign-off | **0** |
| Prospective registrations held | **0** |
| Audit chain | intact |

The two zeros are the honest headline. Every claim in this project is an
**unverified AI draft** by its own definition, and nothing is prospectively registered.
That is not a defect being hidden; it is the measured state, and it is what the next
actions exist to change.

---

## 3. Prospective registration

Registering a protocol before you look at the data is the single strongest signal an
independent researcher can send, because it removes the ability to change the question
after seeing the answer. It costs nothing.

**PROSPERO** (`crd.york.ac.uk/PROSPERO`) accepts systematic reviews with a health-related
outcome, including prognostic-factor and prediction reviews, from independent researchers
with no institutional affiliation, free of charge. It excludes scoping reviews, literature
reviews, and reviews whose only outcome is reporting quality.

**The binding rule:** PROSPERO will not accept a review once data extraction has begun.

The nailfold capillaroscopy prediction review is past that point — `study_metrics` is
already populated — so it is recorded as `ineligible`, not registered retrospectively.
Backdating a registration would be worse than having none.

**Consequence, now enforced as practice:** every new review question is registered before
any extraction. Registration order is now a constraint on how work starts, not a step at
the end. `governance.py register` records the state of each, including `not_registered`,
so an absence is visible rather than silent.

| Registry | Scope | Status |
|---|---|---|
| PROSPERO | nailfold NVC prediction review | ineligible — extraction already begun |
| PROSPERO | next review question | planned — register before extraction |
| OSF Registries | project protocol | not registered — free DOI, accepts what PROSPERO excludes |
| Zenodo | code and dataset DOI | not registered |
| ORCID | researcher identifier | not registered |
| ClinicalTrials.gov / ISRCTN | interventional trial | not applicable — we run no trial |

---

## 4. Reporting standards

Each kind of output is bound to the published guideline that governs it. The registry
lives in `governance.py` (`REPORTING_STANDARDS`) and prints with
`python3 governance.py standards`.

| Output | Standard |
|---|---|
| Synthesis of multiple studies | PRISMA 2020 |
| Prediction model (the NVC work) | **TRIPOD+AI** (BMJ 2024;385:e078378) — supersedes TRIPOD 2015, which must not be used |
| Prediction model risk of bias | PROBAST |
| Randomised trial | CONSORT 2025 (30 items) |
| Randomised trial risk of bias | Cochrane RoB 2 |
| Observational study | STROBE / ROBINS-I |
| Systematic review appraisal | AMSTAR 2 |
| n-of-1 case write-up | CARE |
| LLM-derived finding | TRIPOD-LLM (Nat Med 2025) |
| Acupuncture trial | STRICTA 2010, official CONSORT extension |
| Chinese herbal formula trial | CONSORT-CHM Formulas 2017 (Ann Intern Med 2017;167:112-121) |
| Single-herb / Ayurvedic drug trial | CONSORT 2025 + elaborated CONSORT statement for herbal interventions |
| Animal study | ARRIVE 2.0 |

Each entry carries `citation_checked`: the date the citation string was confirmed against a
retrieved source, or `None`. 5 of 14 are checked. An unchecked citation means the standard
still applies but the reference has not been verified, and the tool says so rather than
letting it pass as verified.

### Declared standards gaps

- **Ayurveda has no confirmed trial reporting extension.** TCM has two EQUATOR-listed
  extensions (STRICTA, CONSORT-CHM Formulas). Ayurveda has neither equivalent; AYUR-CASE is
  a proposal only. Ayurvedic trials fall back to CONSORT 2025 plus CONSORT-Herbal. The
  asymmetry is recorded rather than smoothed over, because it changes what an Ayurvedic
  trial can be held to.
- **Integrated Chinese and Western medicine** (CONSORT-ICWM) was in development via the
  EQUATOR process; not confirmed published.

---

## 5. Provenance: proving any single claim

`governance.py verify` walks every claim back through six links and reports which fail:

| Link | Question it answers |
|---|---|
| `resolvable_id` | Does the source have a PMID or DOI a reader can look up? |
| `retrieval_date` | When did we fetch it? |
| `extracting_model` | Which model read it? |
| `token_accounting` | How many tokens did that take? |
| `cost_accounting` | What did it cost, or is the cost explicitly unknown? |
| `human_signoff` | Who adjudicated it, and what did they decide? |

A claim failing any link is reported as untraceable. It is not silently rendered.

### The AI side, reverse-engineerable

For every extraction the project records provider, exact model identifier, pass kind
(`full` vs `adversarial_critic`), roles, prompt and completion tokens, wall-clock seconds,
cost, and `usage_source`.

`usage_source` is the honesty field and has three values:

- `reported` — counts came from the provider's API
- `estimated` — counts came from our own heuristic of roughly 4 characters per token
- `unpriced` — no price exists for this model, so cost is `NULL`, not `0.00`

**Currently every record is `estimated` and every cost is `NULL`.** We know exactly which
model produced each claim; we know its token count only approximately; we do not know what
it cost in money. A zero would be a lie, so the field is null. Populating
`model_prices.json` is what converts this from unknown to known.

---

## 6. Tamper evidence

Every governance event is appended to `audit_chain` with a SHA-256 digest committing to the
entry before it. Editing an earlier entry breaks every hash after it;
`governance.py verify` reports which entry and how. Deleting one breaks the sequence.

Entry types: `protocol_amendment`, `claim_promotion`, `registration`, `retraction`,
`finding`, `standard_binding`, `gate_result`.

### Published so it is verifiable by someone else

`db/research.sqlite` is not tracked by git, so a chain that stayed in the database would
only be checkable by whoever holds this machine — which proves nothing to a reader.
`governance.py export` writes the whole chain, with the recomputation recipe, to
`docs/governance.json`, which ships with the public site.

Anyone can verify it independently in about fifteen lines:

```python
import hashlib, json
d = json.load(open("governance.json"))
prev = d["genesis_prev_hash"]
for e in d["chain"]:
    payload = json.dumps(e["payload"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    blob = "\x1f".join([str(e["seq"]), e["recorded"], e["entry_type"], e["actor"], payload, prev])
    assert hashlib.sha256(blob.encode()).hexdigest() == e["entry_hash"], e["seq"]
    assert e["prev_hash"] == prev, e["seq"]
    prev = e["entry_hash"]
```

**The honest limit that remains:** anyone with write access can rebuild the whole chain
from scratch and re-export it. This does not make history immutable; it makes quiet
revision impossible, which is the achievable property. Closing that gap needs an external
anchor — publishing the head hash somewhere we do not control, such as a signed git tag or
a Zenodo deposit, so a rebuilt chain can be caught. **Not yet done.**

---

## 7. Language we are not allowed to use

Enforced by the existing gates, which fail the build rather than warn:

- No **"proven"**, **"cures"**, **"breakthrough treatment"** for anything we have not seen
  externally validated
- No **"accredited"**, **"certified"**, **"clinically validated"** about this project
- No **"validated"** about the NVC prediction model: its validation is internal only, and
  its AUC fell from 0.738 to 0.633 on correction. That drop is published on the resource,
  not buried
- No **"abnormal"** about anybody's result, and no clinical advice (`personal.py`)
- No implied endorsement by any NHS body or named institution
- Every rendered claim shows its adjudication state: `UNVERIFIED AI DRAFT` or
  `CLINICIAN VERIFIED`

---

## 8. The traditional medicine layers

See `tradmed.py`. Three layers, kept apart because their evidential weight differs by
orders of magnitude.

**Layer 1 — Pattern.** How the tradition classifies the patient, recorded with WHO ICD-11
traditional medicine codes. Module TM1 (ICD-11 Chapter 26, in force January 2022) covers
patterns originating in Traditional Chinese Medicine with parallel use in Kampo, Korean and
Vietnamese practice. Module TM2, covering Ayurveda, Siddha and Unani, was released in 2025
with 529 categories.

The cross-reference mechanism is WHO's own design rule: **a traditional code is recorded
alongside a conventional ICD-11 code, never instead of it.** Record systemic sclerosis as
`4A42` and the pattern on the same record, and every pattern becomes queryable against
every biomedical variable we hold. `tradmed.py` refuses a pattern that is not dual-coded.

**This layer is blocked from predictive use, in code.** `PROTOCOL.md` requires inter-rater
agreement of kappa >= 0.60. Published pattern-diagnosis agreement does not reach it:
median kappa 0.26 across 38 practitioners in a randomised trial where training did not
help; mean kappa 0.34 across a review; weighted kappa 0.370, non-significant, for pulse
diagnosis; best case kappa 0.56 with a confidence interval of 0.25 to 0.81. Two
practitioners shown the same patient will often disagree. A variable that unreliable cannot
be a predictor, so `record_pattern` will not mark one analysis-ready until SSc-specific
reliability is measured and clears the threshold. There is a live argument that kappa is the
wrong statistic here — it penalises correlated items and is prevalence-sensitive, with
Gwet's AC1/AC2 proposed instead — so the module records *which* statistic was used rather
than assuming.

Codes are no longer merely format-checked. `icd11.py` pulls the real vocabulary from the
WHO ICD-11 API (release 2026-01, chapter 26, entity 718687701) and `record_pattern` checks
each code against it, so a well-formed invention like `SZ99` is rejected and a TM2 code
declared as TM1 is rejected. **833 codes are stored**: TM1 302 (106 disorders, 196
patterns) and TM2 530 including the module node, i.e. **529 categories, which independently
confirms the figure published for the TM2 release**. The gate asserts no code in the
database is absent from the WHO vocabulary.

**Layer 2 — Intervention.** What is actually given: a multi-herb formula or a modality, not
a purified compound. The existing `traditions` table holds single compounds, which answers
"is there a drug in there?" and not "what does the tradition do?". Each intervention type is
bound to its reporting standard automatically.

**Layer 3 — Safety.** Interactions with the drugs SSc patients actually take. This is the
only layer where the evidence currently justifies acting, and it cuts both ways: the most
useful thing traditional medicine data contributes to SSc care today is a list of things
that will interact with bosentan, iloprost and immunosuppressants. Severity is graded, and
a mechanistic extrapolation is graded `theoretical`, never `major` — the gate enforces that
for the one preclinical-only entry in the set.

---

## 9. Daily cadence

Research does not stop, so the record should show motion or explain its absence. Each
working day appends to `research_log` and the audit chain via `governance.py log`.

Entry kinds, and the reason `null_result` is first among equals:

- `hypothesis` — something now testable, with the test named
- `result` — something found, with its standard and limits
- `null_result` — something looked for and not found. **Logged with the same weight as a
  positive.** The AlphaGenome rs10488631 null is in the log and on the resource
- `method_change` — a change to how we work, and why
- `retraction` — something previously stated that is now withdrawn
- `note` — context worth keeping

A day with nothing to report records nothing. An empty day is honest; a manufactured
finding is not.

---

## 10. Checking this yourself

```bash
python3 governance.py verify        # chain, provenance, standards, registrations
python3 governance.py standards     # the full standards registry
python3 governance.py show          # tail of the audit chain
python3 tradmed.py status           # the three traditional medicine layers
python3 tradmed.py interactions --drug bosentan
python3 tests/governance_gate.py    # 45 checks
python3 tests/check.py              # project gate
python3 evals.py                    # 29 evaluations
```
