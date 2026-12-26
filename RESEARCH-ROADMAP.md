# Research roadmap

## Primary question

In limited systemic sclerosis, do serial nailfold changes improve prediction of subsequent finger ulcers or hand disability beyond prior ulcer history?

Screen longitudinal cohorts first. Record limited-subtype denominator, repeated imaging intervals, capillary density and pattern definitions, blinding, attrition and follow-up. Separate incident ulcers from prevalent ulcers and hand disability scales from vascular endpoints. Check whether baseline ulcer history is available at the prediction date. Compare nested models on identical subjects with discrimination, calibration, confidence intervals and external validation. Separate association from incremental prediction. Avoid double-counting shared centres and recruitment periods.

## Later searches

Explore Raynaud’s, microvascular dysfunction, immune dysregulation, fibrosis, progression and earlier identification. Track pulmonary and gastrointestinal involvement, pain, quality of life, treatments, trial outcomes, digital monitoring, imaging and AI separately. For Chinese and Ayurvedic traditions classify historical claims, observational findings, controlled studies, harms and unanswered questions separately.

## Network

institutions/network.csv is an owner-supplied watchlist. Populate only from public institutional pages, grants and trial registries. Keep evidence URL, date and status with each relationship. Add international centres from validated affiliations. The existing 08:00 UK external monitor remains separate. No contact or application is authorised.

## Open finding: AlphaGenome scored the headline non-coding SSc signal as near-null

Flagged 26 Dec 2026. Of 10 published SSc GWAS variants scored with the AlphaGenome
Atlas AVI API, the two highest-impact were a protein-coding change (rs35677470,
DNASE1L3 R206C, Phred 23.6, top 0.4%) and a splicing change (rs2004640, IRF5,
Phred 18.6, top 1.4%). rs10488631 near TNPO3/IRF5 — the strongest non-HLA SSc
signal in the literature — returned Phred 0.21, 95th percentile, meaning almost
no predicted regulatory impact. rs2056626 (CD247) likewise scored 0.22.

This cuts against the assumption that SSc risk is predominantly non-coding
regulatory. Before treating it as a finding, test the leading alternative
explanation: **rs10488631 may be a linkage-disequilibrium tag rather than the
causal variant.** A tag SNP can carry the entire association signal while having
no functional effect itself, which would produce exactly this null.

Next step: pull the LD block around rs10488631 (1000 Genomes EUR, r² > 0.8),
score every variant in the block, and check whether a neighbour carries the
regulatory impact. If no variant in the block scores highly, the negative result
strengthens. If one does, the panel simply had the wrong variant. Either outcome
is publishable and neither requires an API key beyond the one already used.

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
