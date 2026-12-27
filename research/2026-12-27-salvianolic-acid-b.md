# Salvianolic acid B and systemic sclerosis

27 December 2026 · **UNVERIFIED AI DRAFT** · Focused follow-up to the [Danshen comparison](2026-12-27-danshen-evidence.md). No clinician review.

**Research verdict.** Salvianolic acid B (Sal B) has a stronger experimental case for studying skin fibrosis than for treating cold-triggered finger attacks. I found no controlled study of isolated Sal B in people with systemic sclerosis (SSc) showing fewer Raynaud’s attacks, better hand function, healing of digital ulcers or slower skin or organ disease. No clinical benefit specific to anticentromere-positive limited SSc was identified.

## Why the skin results depend on the model

| What was tested | What changed | What remains uncertain |
|---|---|---|
| [Sal B applied directly to skin fibroblasts from people with SSc](https://pubmed.ncbi.nlm.nih.gov/30530290/) | Cells grew more slowly and expressed less collagen. TGF-β/Smad and MAPK/ERK signalling fell. Mice with experimentally induced fibrosis also had thinner skin and less collagen deposition. | No patient received Sal B in this experiment. Whether established human fibrosis can regress is unknown. |
| [Sal B applied to cells lining small skin vessels](https://pubmed.ncbi.nlm.nih.gov/34648670/) | Nitric oxide increased. When researchers transferred the liquid surrounding these cells to skin fibroblasts, expression of collagen I, collagen III and elastin **increased**. | This was a different, non-SSc cell model. It measured neither circulation in fingers nor a worsening of SSc. |
| [Sal B in hypertrophic scarring](https://pubmed.ncbi.nlm.nih.gov/36810832/) | Fibrotic markers fell in scar cells and scars were smaller in an experimental model. | Wound scarring and autoimmune fibrosis have different triggers. |

The two skin studies address different questions. In intact skin, fibroblasts receive signals from vessel cells. The net effect of Sal B on both cell types together in human SSc skin remains unresolved.

## Two leads that came out of the SSc work

The original research group reported that Sal B lowered expression of two proteins. Follow-up studies examined what happens when each is reduced directly.

- [DAB2, 2020](https://pubmed.ncbi.nlm.nih.gov/32571632/) was elevated in affected SSc skin. Lowering DAB2 reduced production of proteins involved in scarring in SSc fibroblasts and reduced skin fibrosis in mice.
- [GRB2, 2023](https://pubmed.ncbi.nlm.nih.gov/37661474/) was elevated in the cells lining vessels in SSc skin. Reducing GRB2 protected cultured vessel cells against injury and reduced both vessel cell death and fibrosis in mice.

GRB2 is particularly interesting for the link between vessel injury and scarring. These studies changed gene expression directly. They do not establish that Sal B binds either protein, that either change explains all its effects, or that Sal B protects human nailfold capillaries.

## Checking what the compound actually targets

**Identity check before using predictions.** [PubChem CID 6451084](https://pubchem.ncbi.nlm.nih.gov/compound/6451084) matches [ChEMBL1615434](https://www.ebi.ac.uk/chembl/api/data/molecule/CHEMBL1615434.json) by structure identifier `SNKFFCBZYFGCQN-VWUOOIFGSA-N` (C36H30O16). Searching by preferred name instead retrieved [ChEMBL541265](https://www.ebi.ac.uk/chembl/api/data/molecule/CHEMBL541265.json), which encodes a different structure (C36H32O16). Keep those assay lists separate pending verification against each paper.

**Database check, 27 December 2026.** None of the [seven activity records for the exact match](https://www.ebi.ac.uk/chembl/api/data/activity.json?molecule_chembl_id=CHEMBL1615434) listed GRB2 or DAB2 as the tested target. [Open Targets](https://platform.opentargets.org/disease/MONDO_0005100/associations) returned only the literature evidence category for both proteins in systemic sclerosis (ENSG00000177885 and ENSG00000153071). This measures disease association. Neither database establishes direct drug binding or rules it out.

**A lead with an important limit.** A [biochemical study](https://pubmed.ncbi.nlm.nih.gov/31514831/) reported that Sal B inhibited the enzyme LSD1 (KDM1A). A [2025 SSc study](https://pubmed.ncbi.nlm.nih.gov/40136682/) found the enzyme's activity mattered for acute activation of fibroblasts. In persistently activated SSc cells, a different function of the same protein appeared more important and was insensitive to the inhibitors tested. The SSc study did not demonstrate Sal B efficacy. A model predicting inhibition could miss this distinction between starting and sustaining fibrosis.

## Independent checks on 27 December 2026

### Does skin from people with limited SSc show higher expression of these genes?

This exploratory reanalysis uses the [GENISOS skin series GSE181549](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE181549) from a [longitudinal study](https://pubmed.ncbi.nlm.nih.gov/34937693/). We compared first forearm biopsies with 44 control samples. The 13 anticentromere-positive (ACA+) participants with limited SSc are included in the 43 with limited SSc. The study did not test Sal B.

Each cell gives the ratio of geometric mean RNA signal to controls with a descriptive 95% bootstrap interval. A ratio of 1 indicates equal expression. COL1A1, which encodes part of type I collagen, was added for context.

| RNA | Limited (43) | Limited ACA+ (13) | Diffuse (70) |
|---|---|---|---|
| GRB2 | 0.935 (0.811–1.047) | 0.821 (0.548–1.062) | 1.112 (1.048–1.182) |
| DAB2 | 1.020 (0.902–1.153) | 0.990 (0.826–1.177) | 1.370 (1.200–1.567) |
| KDM1A / LSD1 | 0.937 (0.839–1.042) | 0.970 (0.849–1.103) | 1.024 (0.944–1.111) |
| COL1A1 | 1.703 (1.346–2.141) | 1.860 (1.378–2.490) | 3.018 (2.533–3.600) |

**Interpretation.** The limited groups show a higher collagen gene signal without a clear increase in the three proposed targets. GRB2 and DAB2 appear higher in diffuse SSc. The groups were each compared with controls. These results do not establish a statistical difference between subtypes. The small ACA+ sample is sensitive to individual measurements. For GRB2 the ACA+ ratio using medians is 0.932. There is no basis here for concluding that GRB2 is suppressed in that subgroup.

Whole skin mixes cell types and can mask an effect in small vessels. RNA alone cannot establish protein activity, skin thickness, blood flow, a personal prognosis or a response to treatment. The intervals are unadjusted for multiple comparisons. Treatment histories, disease duration, biopsy composition and technical factors may affect the results. The most useful follow-up would be replication in separate vascular and fibroblast populations from another limited SSc cohort.

**Reproduction.** Download the [GEO series matrix](https://ftp.ncbi.nlm.nih.gov/geo/series/GSE181nnn/GSE181549/matrix/GSE181549_series_matrix.txt.gz) and run `python3 research/salb_skin.py GSE181549_series_matrix.txt.gz` from the project root. The [script](salb_skin.py) uses Python's standard library. Probe symbols were checked against [GPL13497](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GPL13497). The matrix SHA-256 was `65faee45009266164b7feac85d7fdeea5d0c90157b0f33eb7af6e415c9a62de3`.

The script takes sample number 1 per participant, retaining 157 of 339 arrays. It uses the deposited quantile-normalised log2 signals and exponentiates differences of group means with base 2. It resamples participants within each group and controls independently 10,000 times with seed 181549. As a separate sensitivity check we fitted ordinary least squares for each group versus controls with age, gender and categorical race as recorded. Adjusted ratios for limited SSc in table order were 0.955, 0.963, 0.927 and 1.634. This check is outside the standard-library script.

### Did the models add useful evidence?

**TxGemma gave conflicting predictions.** We used the public [third-party demo](https://huggingface.co/spaces/Rocco01/TxGemma-Demo/blob/a755b4e71a2c1613e57fcd120c29ae1a5154e4e4/app.py) configured for google/txgemma-2b-predict, with sampling enabled at temperature 0.7. Two requests used the same custom binary question adapted from the [TxGemma report](https://storage.googleapis.com/research-media/txgemma/txgemma-report.pdf). Only public molecular information went to the demo.

- [PubChem isomeric SMILES](https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/6451084/property/SMILES,InChIKey/JSON) returned A, poorly absorbed.
- [ChEMBL canonical SMILES](https://www.ebi.ac.uk/chembl/api/data/molecule/CHEMBL1615434.json) returned B, well absorbed.

Both records have the same full InChIKey. Random sampling and different structure strings could each contribute. Two outputs cannot distinguish the causes. The official gated prompt file was unavailable and no model weights were installed. Discard both predictions for decision-making. The [reported 2.3% oral bioavailability](https://pubmed.ncbi.nlm.nih.gov/16905282/) is from rats. Bioavailability also depends on metabolism and cannot establish the fraction absorbed in humans.

**Open Targets and AlphaFold.** The [Open Targets SSc query](https://platform.opentargets.org/disease/MONDO_0005100/associations) again returned literature alone for all three, including KDM1A (ENSG00000004487). The existing AlphaFold DB v6 models gave mean local confidence scores of 88.69 for [GRB2](https://alphafold.ebi.ac.uk/entry/P62993), 53.69 for [DAB2](https://alphafold.ebi.ac.uk/entry/P98082) and 84.19 for [KDM1A](https://alphafold.ebi.ac.uk/entry/O60341). In DAB2, 64.8% of residues were in the very low confidence category. [These scores](https://alphafold.ebi.ac.uk/faq) describe predicted shapes. They provide no measure of Sal B binding. No new complexes were modelled.

## Human results and their limits

**Exposure.** The [skin study figure and accompanying excerpt](https://www.researchgate.net/figure/SAB-inhibited-cultured-human-skin-fibroblasts-proliferation-A-Growth-curves-measured_fig2_330801042) describe 50 µg/mL as a concentration selected for subsequent experiments. No minimum effective human level is known. In a [phase 1 study of an intravenous preparation](https://doi.org/10.3389/fphar.2023.1146309), the highest single-dose group (eight healthy volunteers) had a mean peak of 15.925 µg/mL and a mean half-life of 2.13 hours. The separate repeated-dose group had no observed accumulation across five days. The earlier 3.1-fold comparison used a brief plasma peak. Skin exposure, free drug and duration of effect in fingers remain unknown. There is no basis for converting this ratio to an oral dose.

**Other human fibrosis.** In a [six-month oral study of hepatitis B liver fibrosis](https://pmc.ncbi.nlm.nih.gov/articles/PMC4656320/), biopsy stage improved in 11 of 30 people taking Sal B and 9 of 30 receiving interferon gamma. The difference was not statistically significant. Some secondary markers favoured Sal B. Of 77 initially involved, 60 were analysed. This does not establish reversal of autoimmune skin disease.

**Safety.** The phase 1 study reported no serious adverse events. One volunteer developed low blood pressure, dizziness, palpitations, sweating and tremor and recovered within 40 minutes. A [platelet study](https://pubmed.ncbi.nlm.nih.gov/25077998/) found stronger platelet inhibition in patients taking aspirin and clopidogrel with a Sal B-rich mixture. Isolated Sal B was tested in the laboratory. The study does not quantify bleeding risk from pure Sal B. I found no direct clinical interaction study of isolated Sal B with nifedipine or tadalafil. Whole-root extract data cannot settle that question.

**Most useful next evidence.** Look for a human SSc study reporting skin exposure with fingertip blood flow after rewarming, attack frequency and pain, alongside blood pressure. Assess skin thickening separately over time. Either outcome could change independently of the other.

**Follow-up, same day.** A wider limited-skin panel, AlphaGenome scoring of the rs10488631 block, and access checks for MedGemma and Elicit are in the [remaining-platforms note](2026-12-27-remaining-platforms.md).

**Scope.** Targeted PubMed and Europe PMC searches, English and Chinese web searches, and ClinicalTrials.gov. Registry terms included salvianolic acid B, lithospermic acid B, magnesium lithospermate B, salvianolate and salvianolic acids with systemic sclerosis, scleroderma or Raynaud. No registry matches for that combination. Broad terms included related preparations to avoid missing leads. Salts, extracts and mixtures were assessed separately. The full skin paper was not freely accessible in this search. The concentration comes from the authors’ figure excerpt. Coverage of unindexed studies is incomplete. Workflow used room-cli, SCLERO37 guidance and the single-agent deep research workflow.
