# Adjunct therapies in systemic sclerosis: what the evidence actually says

Evidence map, 26 December 2026. Patient-initiated research note. **UNVERIFIED AI DRAFT.** **Not medical
advice, not a recommendation, and not checked by a clinician.** It maps what has
been studied in systemic sclerosis (SSc) and what has not.

## Method

Europe PMC REST API, queried 26 Dec 2026. Every modality was searched as
`("systemic sclerosis" OR scleroderma) AND <modality terms>` in title and abstract,
then counted overall, as randomised controlled trials (RCTs), as systematic
reviews or meta-analyses, and as case reports. Exact query strings are in
`count_query.py` and `rct_query.py`; raw results in `counts.json`, `rcts.json`,
`rest.json`. Re-running the scripts reproduces the counts, though they will drift
as new papers are indexed.

**Then every RCT was read**, because the raw counts were wrong in three ways:

| Trap | What the count said | What reading showed |
|---|---|---|
| "Scleroderma" also means **localised scleroderma (morphea)**, a different disease | UVA1: 4 RCTs | 1 in SSc; 2 in morphea; 1 in psoriasis |
| ***Scleroderma* is also a genus of fungi** (earthballs) | Medicinal mushrooms: 8 papers | 0 clinical or lab studies in SSc; mushroom metal content, fungal taxonomy, airborne spores |
| "Raynaud's disease" usually means **primary** Raynaud's | Ginkgo: 1 RCT | It explicitly **excluded** SSc |

## Summary

Across 15 modalities, the original search returned 13 records tagged as RCTs. The initial screen classified **9 as RCTs in SSc**. Most were small. **Only one of those nine met
its primary endpoint against control**: transcutaneous vagus nerve stimulation for
pain, a single trial in 21 completers. The rest were null against control,
improved only against baseline, or positive on a secondary outcome only.

A later compound-name search found one more trial that included SSc patients: oral
calcitriol, with only 7 SSc patients, and no conclusion possible (see Vitamin D).

These counts describe the original searches only. A separate search found a
positive short-term pain result for water-filtered infrared-A below. A full
15-modality synonym re-run (`synonym_sweep.py`, `counts_synonyms.json`,
`rcts_synonyms.json`) on 29 Dec 2026 checked compound, device and brand synonyms
and uncovered three additional RCT-tagged records missed by the initial lay-term
queries: a 1992 extracorporeal photochemotherapy vs D-penicillamine RCT
(PMID 1550365), a 2004 dose-comparison broad-band UVA study including 15 SSc
patients (PMID 15144393), and a 1999 intra-arterial L-arginine infusion report
(PMID 10475187). None changes the overall clinical-evidence picture. For
supervised exercise and difficult finger ulcers see the [treatment research note](../2026-12-26-treatment-options.md).

## By modality

Grades: **Tested in SSc** (at least one SSc RCT) · **Thin** (reviews or case series,
no SSc RCT located) · **Lab only** (cells or animals) · **Nothing** (no SSc studies located in that search).

### Light and photonics

**Combined LED light for finger ulcers — feasibility evidence.** The original
query returned 33 papers and zero RCT tags. A [pilot](https://pubmed.ncbi.nlm.nih.gov/29862855/)
used red, violet and infrared light on 14 ulcers in eight people. Without a
control group it cannot tell us whether ulcers healed faster. A [Salford study](https://www.hra.nhs.uk/planning-and-improving-research/application-summaries/research-summaries/light-treatment-for-scleroderma-finger-ulcers-study-2/)
randomised the order of three doses to measure blood flow and temperature.
It had no placebo arm. The [registry](https://www.isrctn.com/pdf/ISRCTN51052440)
listed recruitment but gave 13 November 2026 as final enrolment. Current availability is unclear.

**Water-filtered infrared-A (wIRA) for severe Raynaud’s — short-term pain signal.**
A [2026 trial](https://pubmed.ncbi.nlm.nih.gov/41972282/) randomised 46 people
with SSc and 38 completed it. Both groups received iloprost and carbon dioxide
hand baths. Adding eight days of wIRA reduced pain by an adjusted 14.7 points
on a 100-point scale versus control (95% CI 0.7 to 28.8 points better).
Attack duration improved but frequency and intensity did not differ significantly.
The estimate is imprecise. This does not establish ulcer healing, long-term
benefit or the effectiveness of home red-light panels.

**UVA1 phototherapy — Tested in SSc, did not beat control.** One sham-like
within-patient trial: 9 patients, one hand treated and the other as control, for
14 weeks. Conclusion: UVA1 "does not improve cutaneous thickness in acrosclerosis",
with occasional functional gains and ulcer healing (PMID 17986056). A synonym
query (`UVA phototherapy`) also surfaced a 2004 dose-comparison study (PMID
15144393) that randomised 63 morphea and 15 SSc patients to 5, 10, or 20 J/cm²
of broad-band UVA without an untreated control arm; all three doses were reported
to soften skin clinically, with morphometry performed only in morphea. UVA1's
better evidence is in morphea, which is a different disease. It is ultraviolet, so
skin-cancer risk and photosensitising drugs matter, and it is delivered in
dermatology units.

**Extracorporeal photopheresis — Tested in SSc, did not beat sham.** Three
trials. A 1992 single-blinded multicenter RCT (PMID 1550365, missed by
`photopheresis` alone because it used `photochemotherapy`) randomised 79 patients
with recent-onset SSc to monthly ECP versus D-penicillamine and reported skin
improvement in 21/31 vs 8/25 at 6 months (p = 0.02); D-penicillamine was later
shown ineffective in SSc and patients were unblinded. In a subsequent 64-patient
sham-controlled trial in early disease, skin and joints improved against baseline
but **not against sham** (PMID 16635659). In 19 patients, there was no
significant effect: "too small to justify photopheresis as a regular treatment"
(PMID 10570373).

### Oxygen

**Hyperbaric oxygen — Thin.** 21 papers, 0 RCTs, 13 case reports, mostly digital
ulcers. Reviews: "conflicting results or limited published data reflected the low
level of evidence" (PMID 34043013); "no one modality was proven to be the most
effective" (PMID 25296352).
*Safety, relevant to SSc:* the only absolute contraindication is untreated
pneumothorax, but **pulmonary fibrosis raises the risk of pressure-related lung
injury** (barotrauma). Lung fibrosis is common in SSc, so lung imaging matters
first. Whether pulmonary hypertension is a contraindication could not be
confirmed.

### Nerve stimulation

**Vagus nerve stimulation (ear-clip, transcutaneous) — Tested in SSc, one positive
trial.** A randomised crossover trial, patient-blinded: 21 completers, 90% limited
cutaneous SSc, 4 weeks per arm. Pain fell 27.7% against 7.7% with active control
(p = 0.002), and IL-6 fell. There was **no difference** in pain interference,
quality of life or heart-rate variability (PMID 37536947). It is one small trial
and needs replicating. Low-risk in the trial.

### Psychedelics and mushrooms

**Psilocybin / psychedelics — Nothing.** Zero SSc papers. In the UK psilocybin is
Class A, Schedule 1. It interacts with fluoxetine, which is sometimes prescribed for
Raynaud's: SSRIs blunt its effect, and combining serotonergic drugs carries risk.
Clinical trials report a rise in blood pressure and heart rate during sessions. Its
effect on a disease whose core problem is blood vessels going into spasm has never
been studied: **the risk is unknown, not absent**.

**Medicinal mushrooms (reishi, lion's mane, cordyceps, turkey tail, chaga) —
Nothing.** Zero SSc studies of any kind. See the fungal-genus trap above.
*Safety:* reishi has hepatotoxicity case reports, including a fatal one (PMID
17621752), though LiverTox describes many as poorly documented and weakly
attributed. Reference sources list a possible bleeding risk with antiplatelet drugs,
on mechanistic rather than case evidence. Both matter here: bosentan requires
regular liver tests, and iloprost is antiplatelet.

### Supplements

**N-acetylcysteine — Tested in SSc, null.** Lung function over 24 weeks: no effect
against placebo (PMID 31830885, 25 patients). Raynaud's blood flow at 1,800 mg/day
for 4 weeks: no vasodilator effect, and both arms improved equally in attack
frequency (PMID 25458027, 42 patients). Well tolerated.

**Probiotics — Tested in SSc, mostly null.** 73 patients, 8 weeks: no improvement in
gut symptoms, though Th17 cells fell (PMID 31056685). 40 patients: no improvement at
60 days; reflux improved at 120 days, a secondary outcome (PMID 31208714). Safe in
both trials. A general caution applies to anyone heavily immunosuppressed.

**L-arginine — Tested in SSc, oral supplementation null.** A small crossover trial
of oral supplementation found no effect on finger skin blood flow (PMID 10555898).
Removing the `supplement*` filter surfaced a 1999 short report (PMID 10475187)
in which *intra-arterial infusion* of L-arginine reduced laboratory-induced
Raynaud's vasospasm acutely — a mechanistic vascular probe rather than an oral
regimen.

**Vitamin D — Thin for treatment, consistent for deficiency.** 148 papers matched
"vitamin D". A second search on compound names (cholecalciferol, calcitriol,
ergocalciferol, vitamin D3, paricalcitol, alfacalcidol) found **one RCT the first
search missed**: oral calcitriol versus placebo for 9 months in 27 patients
(PMID 11100017). Only 7 had SSc. The authors said that group was too small to draw
any conclusion, and it showed no benefit in the 20 with morphea. So there is still
no adequately sized trial of vitamin D as a treatment for SSc.

Reviews agree that deficiency is common in SSc. Whether supplementing changes the
disease "remains controversial" (PMID 34881335, 29138534). People with SSc are also
at higher risk of low bone density (PMID 24037552). That is a reason vitamin D status
is part of standard care regardless.

**Oral supplements may not raise levels in some people with SSc.** One retrospective
series looked at 12 women whose levels stayed low after at least 6 months of oral
cholecalciferol. Two intramuscular injections of ergocalciferol raised the mean level
from 12.9 to 37.2 ng/mL, and 10 of the 12 reached 30 ng/mL or more. No adverse events
were reported. Disease outcomes were not measured (PMID 43069809; the same series
appeared as a 2023 abstract). The 2023 abstract also reports, without a separate
citation, that oral supplements brought fewer than a third of SSc patients to a
normal level. Laboratory and small prospective studies report effects on immune and
DNA-repair markers (PMID 31587692, 36813139, 42258083). These are biomarkers, not
outcomes that patients feel.

The 2023 EULAR treatment recommendations do not mention vitamin D (Del Galdo et al.,
Ann Rheum Dis 2025;84:29-40, PMID 39874231).

**Fish oil / omega-3 — Nothing clinical.** 5 papers, all mechanistic or general
rheumatic reviews.

**Curcumin / turmeric — Lab only.** Fibroblast and mouse studies (PMID 21798239,
14742295); no human SSc trial. Already in the interaction layer for CYP450 and
P-glycoprotein effects.

**Ginkgo — Nothing in SSc.** The one RCT was in primary Raynaud's and explicitly
excluded SSc; it found fewer attacks per day (PMID 12710841). Antiplatelet, so it
carries bleeding risk alongside iloprost, aspirin or anticoagulants.

### Diet protocols

**Elimination / autoimmune-protocol / anti-inflammatory diets — Thin.** 7 papers,
0 RCTs. Across rheumatic diseases: "moderate evidence for a small benefit for
certain dietary components"; high-level evidence of meaningful effects "is missing"
(PMID 35654458).

### Added later: acupuncture, Boswellia, green tea

These were searched with synonyms from the start (electroacupuncture, acupoint,
moxibustion; boswellic acid, frankincense, AKBA; epigallocatechin, EGCG, catechin),
across "systemic sclerosis" or "Raynaud".

**Acupuncture — Tested once against placebo, null.** 19 papers. One double-blind
RCT in secondary Raynaud's over 8 weeks: both groups improved, with no significant
difference on attacks or skin microcirculation (PMID 16279219). The rest are an
uncontrolled electroacupuncture study in 11 patients reporting lower endothelin-1, a
blood marker (PMID 9673897), and a two-patient case report (PMID 26829845).

**Boswellia serrata — No SSc studies.** 0 papers.

**Green tea / EGCG — Lab only, with a liver caution.** 5 papers. EGCG reduced
collagen and fibronectin output in SSc skin cells in a dish (PMID 20627968). There
are no human SSc studies. One case report describes toxic hepatitis in a woman with
limited SSc after a multi-ingredient supplement containing green tea extract
(PMID 23257938). Several standard SSc drugs, bosentan among them, also need liver
monitoring.

### Ayurveda and traditional Chinese medicine · 27 December 2026

**Unverified AI draft.** These studies describe particular treatments. None
demonstrates prevention of organ damage in anticentromere-positive limited SSc.
The findings below are separate from the original counts.

**Ayurveda.** A [case abstract about suspected CREST](https://doi.org/10.1016/j.jaim.2018.02.112)
reported symptom relief and better quality of life over six months. The authors
also advised surgical assessment for leg ulcers. Two reports in diffuse SSc
describe [mild skin softening and better sleep](https://pubmed.ncbi.nlm.nih.gov/39303382/)
and [less joint pain and ulcer healing](https://pubmed.ncbi.nlm.nih.gov/38760244/).
Each involved one person. Several treatments were used together in the diffuse
cases. Without a comparison group the cause of improvement is uncertain.

A later check on 27 December 2026 added four further human reports, all
uncontrolled. A [yoga series](https://pubmed.ncbi.nlm.nih.gov/34776323/) in two
women with limited SSc, already on conventional care, reported better pain,
stiffness and quality-of-life scores after 4–5 weeks. A
[limited-disease case](https://doi.org/10.4103/jacr.jacr_46_22) reported a skin-score
fall from 23 to 6 and healed ulcers after purgation and later oral medicines;
conventional drugs had been stopped, and a skin score of 23 needs checking
against the limited-disease label. A
[leech-therapy leg-ulcer case](https://pubmed.ncbi.nlm.nih.gov/32670976/) is a
wound report with bleeding implications. [WHO ICTRP](https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2021/07/035099)
still lists the Patanjali Basti/Virechana limited-SSc trial as not yet
recruiting, last refreshed 24 November 2021. See the
[specialist pack](../2026-12-27-specialist-pack.md).

**Chinese herbal baths.** In a [randomised trial](https://pubmed.ncbi.nlm.nih.gov/28197938/)
in early diffuse SSc, both groups took prednisone. Among 135 people analysed,
Taohong Siwu limb baths outperformed placebo baths on skin thickening and
Raynaud’s scores after 12 weeks. The abstract gives no size of the between-group
benefit and reports inconsistent enrolment and allocation totals. It cannot
tell us how much relief to expect in limited disease or from taking herbs by mouth.

**Other Chinese treatments.** A [fumigation trial](https://pubmed.ncbi.nlm.nih.gov/30640987/)
reported improved Raynaud’s scores with herbal steam added to leflunomide and
prednisone. Participants already had pulmonary arterial hypertension, 86 of
99 completed the trial and the control group had no sham steam treatment.
A [review of eight oral herbal trials](https://pubmed.ncbi.nlm.nih.gov/32744019/)
covered primary Raynaud’s. The studies were generally weak and did not report
attack frequency, duration or adverse events. They cannot settle whether an
oral formula helps SSc-related Raynaud’s.

A [2025 Beijing hospital review](https://pubmed.ncbi.nlm.nih.gov/41372490/) of
232 inpatients recorded traditional Chinese medicine in 23.7%. Tripterygium
glycosides were the most frequent named product among those records, and three
of ten recorded adverse drug reactions involved tripterygium. A
[2025 Bawei Yijing capsule report](https://doi.org/10.13683/j.wph.2025.05.011)
is a single-centre Chinese paper outside PubMed; its “total effective rate”
cannot be treated as a confirmed SSc outcome. ClinicalTrials.gov on
27 December 2026 listed no recruiting Chinese-herbal or Ayurveda trial coded
to systemic sclerosis.

**Safety and scope.** The [NHS](https://www.nhs.uk/medicines/nifedipine/) flags
low blood pressure and possible interactions with herbal products. A missing
interaction record cannot clear a mixture. Ingredients, dose, route and all
medicines matter for a pharmacist’s review. Product quality also varies
([Ayurveda](https://www.nccih.nih.gov/health/ayurvedic-medicine-in-depth),
[Chinese medicine](https://www.nccih.nih.gov/health/traditional-chinese-medicine-what-you-need-to-know/)).

Targeted abstract checks used PubMed and Europe PMC, with separate searches
for CREST, limited SSc, Raynaud’s, Ayurveda, Panchakarma, Vatarakta, Chinese
herbal treatments, Taohong Siwu and Danggui Sini. This was not a comprehensive
review of Indian or Chinese journals.

## Why this matters

People with SSc frequently take supplements and herbal products (PMID 39466382,
2024 survey). They are doing so almost entirely without evidence specific to their
disease. That makes the **interaction risk with SSc drugs** the most actionable part
of this map.

## Candidates for the interaction card (not added; frozen until adjudication)

| Agent | Concern | Affects | Evidence level |
|---|---|---|---|
| Reishi (*Ganoderma*) | Hepatotoxicity case reports; possible antiplatelet | Bosentan liver monitoring; iloprost | Case reports, weakly attributed; reference-level |
| Ginkgo | Antiplatelet | Iloprost, aspirin, anticoagulants | Established mechanism |
| Fish oil (high dose) | Mild antiplatelet | Anticoagulants | Mechanistic |
| Probiotics | Bacteraemia in the heavily immunosuppressed | Mycophenolate, cyclophosphamide | Case reports in immunocompromised patients |
| Psilocybin | Serotonergic interaction | Fluoxetine | Established pharmacology |

## Limits of this note

Searches covered title and abstract only. Trials without an RCT publication tag
may have been missed. **Searching a lay term misses trials that use the compound
name.** The first vitamin D search missed the calcitriol RCT for exactly this
reason; a full 15-modality synonym re-run on 29 Dec 2026 (`synonym_sweep.py`,
`counts_synonyms.json`, `rcts_synonyms.json`) also recovered the 1992
photochemotherapy trial (PMID 1550365), a 2004 broad-band UVA dose comparison
(PMID 15144393), and a 1999 intra-arterial L-arginine report (PMID 10475187),
with zero additional RCTs found across the remaining modalities.
The light follow-up used low-level light, LED, infrared and water-filtered
infrared-A plus UK study records. These checks are separate from the archived
counts. A zero count means no matches in that query. The initial screen used abstracts. One reader (an AI)
graded everything and nobody has checked it. Treat every line as an unverified AI
draft until a clinician has looked.
