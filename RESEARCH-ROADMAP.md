# Research roadmap

## Primary question

In limited systemic sclerosis, do serial nailfold changes improve prediction of subsequent finger ulcers or hand disability beyond prior ulcer history?

Screen longitudinal cohorts first. Record limited-subtype denominator, repeated imaging intervals, capillary density and pattern definitions, blinding, attrition and follow-up. Separate incident ulcers from prevalent ulcers and hand disability scales from vascular endpoints. Check whether baseline ulcer history is available at the prediction date. Compare nested models on identical subjects with discrimination, calibration, confidence intervals and external validation. Separate association from incremental prediction. Avoid double-counting shared centres and recruitment periods.

## Later searches

Explore Raynaud’s, microvascular dysfunction, immune dysregulation, fibrosis, progression and earlier identification. Track pulmonary and gastrointestinal involvement, pain, quality of life, treatments, trial outcomes, digital monitoring, imaging and AI separately. For Chinese and Ayurvedic traditions classify historical claims, observational findings, controlled studies, harms and unanswered questions separately. The 27 December 2026 appointment pack is [research/2026-12-27-specialist-pack.md](research/2026-12-27-specialist-pack.md).

## Network

institutions/network.csv is an owner-supplied watchlist. Populate only from public institutional pages, grants and trial registries. Keep evidence URL, date and status with each relationship. Add international centres from validated affiliations. The existing 08:00 UK external monitor remains separate. No contact or application is authorised.

## Open finding: AlphaGenome scored the headline non-coding SSc signal as near-null (tested 29 Dec 2026)

Flagged 26 Dec 2026. Of 10 published SSc GWAS variants scored with the AlphaGenome
Atlas AVI API, the two highest-impact were a protein-coding change (rs35677470,
DNASE1L3 R206C, Phred 23.6, top 0.4%) and a splicing change (rs2004640, IRF5,
Phred 18.6, top 1.4%). rs10488631 near TNPO3/IRF5 — the strongest non-HLA SSc
signal in the literature — returned Phred 0.21, 95th percentile, meaning almost
no predicted regulatory impact. rs2056626 (CD247) likewise scored 0.22.

This cut against the assumption that SSc risk is predominantly non-coding
regulatory. Before treating it as a finding, we tested the leading alternative
explanation: **rs10488631 may be a linkage-disequilibrium tag rather than the
causal variant.** A tag SNP can carry the entire association signal while having
no functional effect itself, which would produce exactly this null.

**Result (29 Dec 2026):** Pulling the 1000 Genomes EUR LD block (`r² >= 0.8`,
40 linked variants, 41 SNV alleles scored on GRCh38) confirmed the tag-SNP
hypothesis at the molecular-prediction layer: **`rs12539476`**
(`chr7:129017429:T>C`, `r² = 1.000` with `rs10488631`) scored **AVI Phred 16.93
(top 2.03% genome-wide)**, driven by PRO-cap (`+0.142`), DNase-seq (`+0.140`),
and ChIP-Histone (`+0.094`), with *IRF5* RNA-seq attribution in `HFFc6`
fibroblasts. See [research/2026-12-29-rs10488631-ld-block.md](research/2026-12-29-rs10488631-ld-block.md)
(the 6 linked indels in the block were not scored).

Next step: check the remaining non-coding null tag (`rs2056626` / *CD247*) in
EUR LD, and test `rs12539476` vs `rs10488631` in trans-ancestry fine-mapping
literature where `r² < 1`.

Caveat: AVI scores predict molecular impact, not disease risk. Top-scoring
tracks come from AlphaGenome's full panel and include tissues irrelevant to SSc
(breast epithelium, H1-hESC), so biosample reads need curating before any
cell-type claim.

## Private n=1 vault (personal.py)

Gathers an individual's own bloods, medical history and genotypes and presents the
findings with their limits attached. Three rules govern it:

1. **The vault lives outside this repository.** Default `~/.sclero37-private`, mode 0700,
   files 0600. `personal.py` refuses outright to use any path inside a git work tree,
   because a `.gitignore` entry is one `git add -f` away from failing.
2. **No network access.** The module imports no HTTP library; `tests/personal_safety.py`
   asserts this.
3. **No clinical interpretation.** Values are compared only against the reference range
   the person's own laboratory printed, never a hardcoded range. Findings become
   questions to put to a clinician, not answers. The safety gate fails the build if the
   report ever says "abnormal", asserts a diagnosis, or states a personal risk.

What it can and cannot do: an n=1 series cannot validate this project's research
question, which needs external cohorts. It can surface direction of travel, flag
results against the person's own range, warn when a trend crosses laboratories, and
match genotypes against the SSc GWAS panel and drug-metabolism markers. No drug used
in systemic sclerosis currently carries a CPIC Level A pharmacogenomic guideline; the
markers included are graded honestly as weak or not established.

Run: `python3 personal.py init`, fill the CSVs, then `python3 personal.py report`.
Gate: `python3 tests/personal_safety.py`.

---

# Next actions, in priority order (set 2026-12-26)

The governance audit changed what the priorities should be. Before it, the
instinct was to add capability. After it, the numbers say otherwise:

    claims with clinician sign-off     0 / 26
    prospective registrations held     0
    external validations               0
    cost in money actually known       5 / 26

More features would add more unverified claims to a pile of unverified claims.
The binding constraint is adjudication and registration, not capability. The
list below is ordered by that, not by how interesting the work is.

## 1. Get one qualified clinician to adjudicate one claim  [BLOCKING]

0/26 is the number that invalidates everything else. Until a rheumatologist or
methodologist signs off on something, every rendered claim is correctly labelled
UNVERIFIED AI DRAFT, and no amount of additional machinery changes that.

The mistake to avoid is asking for too much. "Review our project" is a week of
unpaid work and will be declined. The ask is: **three specific claims, with the
quotes and the sources already attached, twenty minutes.** `engine.py verdict`
records the outcome either way, and a rejection is as valuable as an approval
because it calibrates the extraction.

Targets already identified: Manchester, UCL Royal Free, Leeds. Use
CONTRIBUTING-CLINICIANS.md, not a generic email.

## 2. Register the next review in PROSPERO before touching any data

PROSPERO is free, accepts unaffiliated researchers, and accepts prognostic and
prediction reviews. It will not accept a review after extraction has begun,
which is why the nailfold review is recorded as ineligible.

Proposed question, chosen because it is the one place our evidence is strongest
and the literature is genuinely thin:

> **Herb-drug interactions between traditional medicine agents and
> vasoactive therapies (endothelin receptor antagonists, PDE-5 inhibitors,
> prostacyclin analogues) in systemic sclerosis: a systematic review.**

Why this one: it has a clear health-related outcome, so it is eligible; no
review appears to exist; the mechanisms are pharmacologically established rather
than speculative; it does not require us to claim any herb works; and it
produces something a clinician can actually use in clinic. It is also the only
question here we can answer without external patient data.

Order of operations, which is now binding: write the protocol, register it, get
the registration number, *then* extract. Not the other way round.

## 3. Populate model_prices.json  [cheap, closes a measured gap]

Four models in use, none priced, so `cost_usd` is NULL everywhere and the
resource cannot state what it cost to build. Adding per-million input and output
rates converts "unknown" to "known" across the whole ledger, and
`engine.py backfill-usage --apply` recomputes retrospectively. An afternoon.

## 4. The LD-block test for rs10488631  [resolves an open null]

AlphaGenome scored the strongest non-HLA SSc signal at Phred 0.21. The competing
explanation - that rs10488631 is an LD tag whose causal neighbour carries the
regulatory effect - has not been excluded, so the null cannot yet be interpreted.
Pull the LD block (1000 Genomes EUR, r2 > 0.8), score every variant, and report
whichever way it falls.

## 5. External validation of the nailfold prediction model  [hardest, most important]

Still the weakest claim in the resource: internal validation only, AUC 0.738
falling to 0.633 on correction. TRIPOD+AI requires external validation to be
reported, and we have none. This needs a cohort we do not hold, so it depends
entirely on action 1 succeeding first. Until then the honest label stays.

## 6. WHO ICD-11 API credential  [DONE 2026-12-26]

Credentials obtained and stored in `.env` (gitignored). `icd11.py` fetched 833
real codes from release 2026-01: TM1 302, TM2 529 categories plus the module
node. `tradmed.py` now validates every code against that vocabulary rather than
against a regular expression. Remaining: map which patterns are actually used
for SSc in the literature, which needs sources, not credentials.

## 7. Daily cadence as a scheduled loop  [DONE 2026-12-26]

`sclero-daily-research-tick` (auto_w3w25kymvx8), 07:00 Europe/London, script
mode, P2. It MONITORS and VERIFIES; it does not ingest. Ingesting papers nightly
would worsen the adjudication ratio while looking like productivity, and an
agent loop told to find something daily will find something daily. The one
research-advancing step it takes is refreshing retraction status, which can only
remove false confidence, never add a claim. Confirmed to record a silent tick on
a quiet day. Constraint: it is Local, so it runs only while the Mac is awake --
Cloud is not an option because `db/research.sqlite` is untracked and would not
exist in a cloud checkout.

## 8. Surface governance in the workbench  [public accountability]

`docs/governance.json` is published but nothing links to it. A governance panel
showing live sign-off counts, registration status and token/cost provenance puts
the uncomfortable numbers on the public page rather than in a file nobody opens.
That is the point of measuring them.

## Deliberately not next

- More data connectors. We cannot adjudicate what we already hold.
- More 3D structures. The six work; a seventh proves nothing.
- Any efficacy claim for any traditional medicine agent. The evidence does not
  support one, and the safety layer is where the value actually is.
