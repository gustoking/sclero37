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

## Human results and their limits

**Exposure.** The [skin study figure and accompanying excerpt](https://www.researchgate.net/figure/SAB-inhibited-cultured-human-skin-fibroblasts-proliferation-A-Growth-curves-measured_fig2_330801042) describe 50 µg/mL as a concentration selected for subsequent experiments. No minimum effective human level is known. In a [phase 1 study of an intravenous preparation](https://doi.org/10.3389/fphar.2023.1146309), the highest single-dose group (eight healthy volunteers) had a mean peak of 15.925 µg/mL and a mean half-life of 2.13 hours. The separate repeated-dose group had no observed accumulation across five days. The earlier 3.1-fold comparison used a brief plasma peak. Skin exposure, free drug and duration of effect in fingers remain unknown. There is no basis for converting this ratio to an oral dose.

**Other human fibrosis.** In a [six-month oral study of hepatitis B liver fibrosis](https://pmc.ncbi.nlm.nih.gov/articles/PMC4656320/), biopsy stage improved in 11 of 30 people taking Sal B and 9 of 30 receiving interferon gamma. The difference was not statistically significant. Some secondary markers favoured Sal B. Of 77 initially involved, 60 were analysed. This does not establish reversal of autoimmune skin disease.

**Safety.** The phase 1 study reported no serious adverse events. One volunteer developed low blood pressure, dizziness, palpitations, sweating and tremor and recovered within 40 minutes. A [platelet study](https://pubmed.ncbi.nlm.nih.gov/25077998/) found stronger platelet inhibition in patients taking aspirin and clopidogrel with a Sal B-rich mixture. Isolated Sal B was tested in the laboratory. The study does not quantify bleeding risk from pure Sal B. I found no direct clinical interaction study of isolated Sal B with nifedipine or tadalafil. Whole-root extract data cannot settle that question.

**Most useful next evidence.** Look for a human SSc study reporting skin exposure with fingertip blood flow after rewarming, attack frequency and pain, alongside blood pressure. Assess skin thickening separately over time. Either outcome could change independently of the other.

**Scope.** Targeted PubMed and Europe PMC searches, English and Chinese web searches, and ClinicalTrials.gov. Registry terms included salvianolic acid B, lithospermic acid B, magnesium lithospermate B, salvianolate and salvianolic acids with systemic sclerosis, scleroderma or Raynaud. No registry matches for that combination. Broad terms included related preparations to avoid missing leads. Salts, extracts and mixtures were assessed separately. The full skin paper was not freely accessible in this search. The concentration comes from the authors’ figure excerpt. Coverage of unindexed studies is incomplete. Workflow used room-cli, SCLERO37 guidance and the single-agent deep research workflow.
