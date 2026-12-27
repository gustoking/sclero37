# Remaining AI platforms and limited-skin gene panel

27 December 2026 · **UNVERIFIED AI DRAFT** · Follow-up to the [salvianolic acid B note](2026-12-27-salvianolic-acid-b.md). No clinician review. Co-Scientist was left untouched. No personal medical information was sent to any external tool.

**Research verdict.** In first-visit forearm skin from limited systemic sclerosis (SSc), the genes that survive a multiple-comparison correction are collagen III, a lower SMAD3 signal, and the interferon gene ISG15. H19, a fibrosis-related RNA previously discussed with Danshen compounds, is higher in diffuse SSc and not in limited SSc. AlphaGenome, MedGemma and Elicit did not produce a usable new treatment lead. Isolated salvianolic acid B still has no controlled human trial in SSc or Raynaud’s in the sources checked here.

## What the remaining platforms actually returned

| Platform | What was run | Result |
|---|---|---|
| AlphaGenome Atlas | Re-scored the 10 saved SSc GWAS variants, then scored 27 biallelic SNVs in the rs10488631 linkage-disequilibrium block | The 10 saved scores reproduced exactly. The tag SNP stayed near-null (Phred 0.21). One linked TNPO3 intron SNP scored Phred 16.93. A laboratory-prioritised enhancer SNP in the same block scored Phred 1.95. |
| MedGemma | Official Hugging Face models and two public Spaces, literature-only questions | Official models are gated. Hugging Face inference without a token returned 401. Two public Spaces returned an error and no answer. |
| Elicit | API search without an account key | HTTP 401, `missing_authorization`. [Elicit documents API access on Pro plans and above](https://docs.elicit.com/). Papers were checked through Europe PMC instead. |
| Europe PMC / ClinicalTrials.gov | Compound synonyms plus SSc, scleroderma or Raynaud | Title/abstract search found 4 Sal B–SSc papers, all laboratory or animal. No Sal B trial record for SSc or Raynaud. |
| Open Targets | Limited scleroderma (`EFO_1001017`) and systemic sclerosis (`MONDO_0005100`) | For the panel genes, SSc associations were literature-only. Limited scleroderma returned almost no gene rows. |

AlphaGenome outputs are research-use molecular predictions. Check the [AlphaGenome terms](https://deepmind.google.com/science/alphagenome/) before any further use. An AVI score is not a diagnosis, a personal risk estimate, or evidence that a variant causes SSc.

## Skin panel beyond GRB2, DAB2 and KDM1A

This uses the same [GSE181549](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE181549) first-visit biopsies as the earlier four-gene check: 43 limited SSc, including 13 anticentromere-positive (ACA+), 70 diffuse SSc and 44 controls. Probe symbols were checked against [GPL13497](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GPL13497). All 45 panel probes matched the intended gene and were present in the matrix. The earlier four-gene table reproduced exactly.

Ratios are geometric-mean RNA versus controls. P values are two-sided Mann-Whitney normal approximations. Holm correction covers 32 genes in both the limited and ACA+ comparisons (64 tests). The ACA+ group sits inside the limited group.

### Limited SSc genes with Holm-adjusted p < 0.05

| Gene | Limited ratio | Median ratio | Unadjusted p | Holm p | ACA+ ratio |
|---|---:|---:|---:|---:|---:|
| COL3A1 | 1.563 | 1.739 | 0.00011 | 0.0071 | 1.580 |
| SMAD3 | 0.884 | 0.859 | 0.00039 | 0.025 | 0.848 |
| ISG15 | 1.286 | 1.287 | 0.00067 | 0.042 | 1.236 |

COL1A2 was 1.255 in limited SSc (unadjusted p 0.006) but did not survive Holm. COMP was 1.422 and POSTN 1.283, also unadjusted only. In the 13 ACA+ biopsies, COL3A1 and POSTN were higher and PECAM1, CDH5, NOS3 and VEGFA were lower on unadjusted tests. None of those ACA+ findings survived Holm. The small ACA+ sample cannot support a subtype claim.

CXCL10 had blank probe values, so 6 controls, 1 other limited biopsy and 3 ACA+ biopsies were dropped for that gene only. Every other panel gene used the full group sizes.

**H19, checked separately because it was already a Danshen/STAT3 lead.** Probe `A_24_P52697`. Limited ratio 1.013 (p 0.72). ACA+ ratio 0.958 (p 0.93). Diffuse ratio 2.657 (p 2.3×10⁻⁸). A [2026 study](https://pubmed.ncbi.nlm.nih.gov/41728987/) reported higher H19 in diffuse SSc skin and fibroblasts. This public array agrees with that subtype pattern. It does not show H19 elevation in limited or ACA+ skin.

**Interpretation.** Limited skin still looks like a collagen and interferon problem more than a GRB2/DAB2/KDM1A overexpression problem. Lower SMAD3 RNA can sit beside higher collagen RNA; whole-skin arrays mix cell types and cannot prove pathway shutdown. These measurements do not predict one person’s course and do not test salvianolic acid B.

Reproduction: `python3 research/salb_panel.py GSE181549_series_matrix.txt.gz` from `research/`. Matrix SHA-256 `65faee45009266164b7feac85d7fdeea5d0c90157b0f33eb7af6e415c9a62de3`. Saved table: [salb_panel_results.json](salb_panel_results.json).

## AlphaGenome on the IRF5/TNPO3 tag SNP

The project roadmap asked whether the near-null AlphaGenome score for rs10488631 could be a tagging effect. Ensembl 1000 Genomes EUR linkage with r² ≥ 0.8 returned 40 partner variants. Twenty-seven were biallelic SNVs and were scored. Thirteen indels or multi-allelic sites were left unscored. Three Ensembl IDs remapped to other rsIDs and were also unscored as SNVs.

| Variant | GRCh38 | r² with rs10488631 | AVI Phred | Top modality | Note |
|---|---|---:|---:|---|---|
| rs10488631 | chr7:128954129:T>C | 1 | 0.21 | Cactus | Original tag SNP, reproduced |
| rs12539476 | chr7:129017429:T>C | 1.00 | 16.93 | PRO-cap | TNPO3 intron; highest score in the scored block |
| rs12539741 | chr7:128956751:C>T | 1.00 | 8.86 | Splicing | TNPO3; splicing track named TNPO3 in CD8 T cells |
| rs35234849 | chr7:129008899:T>C | 1.00 | 8.64 | DNASE-seq | TNPO3 |
| rs13239597 | chr7:129055929:C>A | 0.989 | 1.95 | CAGE | Laboratory study prioritised this SNP as an IRF5 enhancer |

A [2020 experimental paper](https://doi.org/10.1016/j.jid.2019.06.147) reported that rs13239597-A can act as an allele-specific enhancer of IRF5 through long-range chromatin looping. AlphaGenome did not rank that SNP highly. Open Targets lists rs12539476 in autoimmune credible sets, with IRF5 as a likely mapped gene, and still calls it a TNPO3 intron variant. The tag-SNP null therefore does not prove the block is inert. It also does not identify the causal variant. Several perfectly linked SNPs remain unscored because they are not simple SNVs. Cell-type tracks include tissues irrelevant to SSc.

## Literature substitute for Elicit and MedGemma

Europe PMC, 27 December 2026:

- `TITLE_ABS:("salvianolic acid B" OR salvianolate OR "lithospermic acid B") AND TITLE_ABS:("systemic sclerosis" OR scleroderma)` returned 4 records: PMIDs [30530290](https://pubmed.ncbi.nlm.nih.gov/30530290/), [32571632](https://pubmed.ncbi.nlm.nih.gov/32571632/), [37661474](https://pubmed.ncbi.nlm.nih.gov/37661474/), [27278104](https://pubmed.ncbi.nlm.nih.gov/27278104/).
- Adding trial terms returned 0 hits.
- ClinicalTrials.gov searches for salvianolic acid B, salvianolate, Danshen or Salvia with scleroderma, systemic sclerosis or Raynaud returned 0 studies. Four salvianolic acid B records exist for other conditions.

This is a lower bound. Unindexed and non-English reports may exist. The earlier unverified Chinese Danshen series remains unverified.

## What this changes

Keep collagen, type I interferon genes and limited-skin replication as the measurement priority. Do not promote H19, GRB2, DAB2 or KDM1A as limited-skin overexpression targets on this dataset. Do not treat AlphaGenome’s highest linked SNP as a proven SSc cause. MedGemma and Elicit need account access before they can add anything beyond Europe PMC.

These findings remain exploratory and clinically unverified.
