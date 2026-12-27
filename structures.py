import json
import math
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

ALPHAFOLD_API = "https://alphafold.ebi.ac.uk/api/prediction/"
PUBCHEM_SDF = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"

MOLECULE_SEEDS = [
    {
        "id": "mol:nifedipine",
        "name": "Nifedipine",
        "category": "Western · Step 1 CCB",
        "target_note": "Blocks L-type calcium channels (CACNA1C) in vascular smooth muscle to relax digital arteries.",
        "plain": "First-line pill for Raynaud's blood-vessel spasms. Small, simple dihydropyridine ring molecule; reversible and requires no monthly liver blood tests.",
        "hazard": "Headache, flushing, ankle swelling, hypotension, can worsen acid reflux (GERD).",
    },
    {
        "id": "mol:bosentan",
        "name": "Bosentan",
        "category": "Western · Step 3 ERA",
        "target_note": "Dual antagonist of Endothelin receptors EDNRA (P25101) & EDNRB (P24530) — our #1 & #2 SSc targets.",
        "plain": "Specialist molecule that plugs the endothelin-1 docking sites to prevent NEW recurrent finger ulcers (-30% to -48% in RAPIDS-1/2), not effective for ulcer-free Raynaud's.",
        "hazard": "Mandatory monthly liver enzyme blood tests (>3x ULN transaminase risk); strict teratogenicity controls.",
    },
    {
        "id": "mol:sildenafil",
        "name": "Sildenafil",
        "category": "Western · Step 2 PDE-5i",
        "target_note": "Inhibits PDE5A to sustain nitric-oxide/cGMP vasodilation in digital microvessels.",
        "plain": "Step-2 vasodilator with strong pooled RCT evidence for healing active digital ulcers (SEDUCE & Tingey meta-analysis RR 3.28).",
        "hazard": "Strictly contraindicated with nitrates (GTN spray/patches) or riociguat; additive BP drop with CCBs.",
    },
    {
        "id": "mol:tadalafil",
        "name": "Tadalafil",
        "category": "Western · Step 2 PDE-5i (Cialis)",
        "target_note": "Long-acting PDE5A inhibitor (~36-hour half-life) sustaining cGMP-mediated blood-vessel relaxation.",
        "plain": "Longer-acting cousin of sildenafil. Fixed-dose alone missed vs placebo in Schiopu 2009 (PMID 19755613), but pooled PDE-5i data support refractory Raynaud's/ulcers under clinician supervision.",
        "hazard": "Long 36h overlap with blood-pressure drugs (like nifedipine); strictly contraindicated with nitrates.",
    },
    {
        "id": "mol:nintedanib",
        "name": "Nintedanib",
        "category": "Western · Multi-Kinase Antifibrotic",
        "target_note": "Triple tyrosine kinase inhibitor hitting PDGFRB (P09619), PDGFRA (P16234), FGFR1/2 (P21802) & KDR/VEGFR2 (P35968).",
        "plain": "Approved antifibrotic drug for SSc lung scarring (SSc-ILD) that directly blocks 4 of our top 6 AlphaFold kinase targets simultaneously.",
        "hazard": "Frequent GI side effects (diarrhea/nausea), liver enzyme monitoring, bleeding risk.",
    },
    {
        "id": "mol:atorvastatin",
        "name": "Atorvastatin",
        "category": "Repurposed · Endothelial Signal",
        "target_note": "HMG-CoA reductase inhibitor with pleiotropic endothelial nitric-oxide & anti-inflammatory protection.",
        "plain": "Common cholesterol medicine that unexpectedly showed positive digital-ulcer prevention/healing signals in small SSc trials (flagged in 2023 47-study SLR, PMID 37335850).",
        "hazard": "Muscle aches/myopathy, occasional liver enzyme rises; still needs larger definitive SSc DU RCT.",
    },
    {
        "id": "mol:tanshinone-iia",
        "name": "Tanshinone IIA",
        "category": "TCM · Danshen (Salvia miltiorrhiza)",
        "target_note": "Diterpene quinone studied in endothelial protection & fibrosis signaling (66 Europe PMC SSc hits; 5 ChEMBL targets).",
        "plain": "Active blood-flow molecule from Chinese red sage root. Lab & small observational Chinese studies exist, but blinded RCTs are missing.",
        "hazard": "MAJOR INTERACTION: Inhibits platelets and interacts with anticoagulants/vasodilators (bleeding & hypotension risk).",
    },
    {
        "id": "mol:curcumin",
        "name": "Curcumin",
        "category": "TCM + Ayurveda · Turmeric",
        "target_note": "Polyphenol hitting NF-kB / TGF-beta pathways in lab fibroblast models (681 SSc hits; 10 ChEMBL targets).",
        "plain": "Shared across Indian Ayurveda and Chinese medicine. Active in lab dishes against scar cells, but plain oral curcumin barely absorbs.",
        "hazard": "High-bioavailability/piperine supplements linked to idiosyncratic liver injury & CYP450 drug interactions.",
    },
    {
        "id": "mol:withaferin-a",
        "name": "Withaferin A",
        "category": "Ayurveda · Ashwagandha",
        "target_note": "Steroidal lactone binding vimentin & NF-kB in preclinical skin/lung fibrosis models (45 SSc hits).",
        "plain": "Potent molecule from Indian ashwagandha tested in mouse scleroderma models — zero human SSc trials so far.",
        "hazard": "Documented liver injury, overactive thyroid (thyrotoxicosis), and autoimmune flare concerns.",
    },
    {
        "id": "mol:triptolide",
        "name": "Triptolide",
        "category": "TCM · Thunder God Vine (HAZARD)",
        "target_note": "Diterpene triepoxide suppressing RNA Pol II / NF-kB / TGF-beta (102 SSc hits; small Chinese trials).",
        "plain": "Extremely potent immunosuppressive natural compound — proves real biological potency exists in TCM, but far too toxic in raw form.",
        "hazard": "SEVERE TOXICITY: Liver, kidney, bone marrow, cardiac & reproductive toxicity (narrow safety margin).",
    },
    {
        "id": "mol:asiaticoside",
        "name": "Asiaticoside",
        "category": "TCM + Ayurveda · Centella asiatica",
        "target_note": "Triterpene saponin modulating TGF-beta/Smad7 & wound healing (68 SSc hits; shared by Mandukaparni & Jixuecao).",
        "plain": "Large sugar-linked plant molecule shared across Ayurveda and TCM for skin wound repair; lab antifibrotic data, no blinded human SSc DU RCT yet.",
        "hazard": "Rare hepatotoxicity reported with prolonged oral Centella extracts; topical contact dermatitis.",
    },
]

HORIZON_SUGGESTIONS = [
    {
        "slug": "alphafold-kinome-ssc",
        "area": "AlphaFold Kinome & Kinase Selectivity (PDGFR / FGFR / JAK / TYK2 / ROCK2)",
        "category": "Structural Biology",
        "status": "live_ready",
        "source_tool": "AlphaFold DB + Open Targets + ChEMBL + KLIFS",
        "plain_english": "4 of our top 6 SSc biological targets (PDGFRB, PDGFRA, KDR, FGFR2) are receptor tyrosine kinases — molecular switches that drive scar-tissue growth and blood-vessel wall thickening. Mapping the broader SSc kinome (including JAK1/2, TYK2, and ROCK2 — the target of belumosudil, already FDA-approved for fibrotic GVHD) reveals which already-safe kinase drugs might be repurposed.",
        "why_it_adds_value": "Connects your 3D AlphaFold kinase pockets directly to selectivity profiles in ChEMBL and highlights kinase inhibitors already tested in related fibrotic diseases (like chronic GVHD) that haven't been trialled in limited SSc yet.",
        "next_action": "Query Open Targets + ChEMBL for kinase-selective inhibitors hitting PDGFRB + ROCK2 + TYK2 and compare against ClinicalTrials.gov SSc gaps.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "openfda-faers-safety",
        "area": "Real-World Drug Safety & Interaction Mining (openFDA FAERS)",
        "category": "Clinical Safety & Pharmacovigilance",
        "status": "live_ready",
        "source_tool": "openFDA FAERS API (free, live skill installed)",
        "plain_english": "Clinical trials only follow 70 to 200 people for a few months. The FDA Adverse Event Reporting System (FAERS) holds millions of real-world patient safety reports — letting us check actual liver, reflux (GERD), blood-pressure, and drug-combination signals for nifedipine, sildenafil, tadalafil, bosentan, and nintedanib.",
        "why_it_adds_value": "Gives clinicians & patients grounded real-world tolerability context alongside RCT efficacy — zero diagnosis, pure pharmacovigilance evidence.",
        "next_action": "Pull openFDA FAERS reaction profiles for nifedipine, tadalafil, sildenafil, bosentan, and nintedanib in systemic sclerosis indications.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "reactome-string-convergence",
        "area": "Pathway & Protein Network Convergence (Reactome + STRING)",
        "category": "Systems Biology",
        "status": "live_ready",
        "source_tool": "Reactome API + STRING PPI API (free, live skills installed)",
        "plain_english": "Instead of looking at one gene or one herb at a time, pathway networks show where completely different approaches (Western drugs, genetic variants, and TCM/Ayurveda compounds) collide on the exact same cellular bottleneck — like Endothelin-1/RhoA-ROCK, TGF-beta/SMAD, Nitric Oxide/cGMP, or Type I Interferon.",
        "why_it_adds_value": "Transforms isolated papers into a unified mechanistic map that molecular biologists immediately recognize as rigorous systems pharmacology.",
        "next_action": "Run Reactome enrichment + STRING interaction clustering on our top 42 Open Targets SSc genes plus ChEMBL hits from TCM/Ayurveda.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "gtex-hpa-tissue-expression",
        "area": "Where SSc Targets Actually Live in Human Skin, Lung & Vessels (GTEx + Human Protein Atlas)",
        "category": "Tissue & Spatial Biology",
        "status": "live_ready",
        "source_tool": "GTEx Portal + Human Protein Atlas (free, live skills installed)",
        "plain_english": "A drug target only makes sense if the protein is actually active in the affected tissues (skin fibroblasts, finger blood-vessel endothelial cells, lung alveoli) rather than causing side effects in the liver or heart.",
        "why_it_adds_value": "Separates vascular-selective targets (for finger ulcers) from lung/liver targets — directly answering why some drugs cause liver injury (like bosentan) or GI reflux.",
        "next_action": "Pull skin, artery/vessel, lung, and liver expression profiles from GTEx & HPA for our top 15 SSc targets.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "alphagenome-noncoding-gwas",
        "area": "Non-Coding SSc Genetics at Single-Cell Resolution (AlphaGenome Atlas)",
        "category": "Genomics",
        "status": "live_ready",
        "source_tool": "Google DeepMind AlphaGenome Atlas AVI API (scored; re-runs need ALPHAGENOME_API_KEY)",
        "plain_english": "Many scleroderma risk markers sit in non-coding DNA that works like a dimmer switch, and AlphaGenome scores how badly a variant disturbs one. We have now scored 10 published SSc GWAS variants, and the result argues against the simple story: the two highest-impact variants were a protein-coding change (DNASE1L3 R206C) and a splicing change (IRF5), while rs10488631 near TNPO3/IRF5 — the strongest non-HLA SSc signal in the literature — came back with almost no predicted regulatory impact (95th percentile).",
        "why_it_adds_value": "A negative result worth more than the hypothesis it tested: for this panel, the headline non-coding signal is NOT where AlphaGenome predicts the damage. Useful for separating testable regulatory hypotheses from assumptions. Research-use-only variant scoring; it predicts molecular impact, not disease risk, and cannot explain limited vs diffuse SSc on its own.",
        "next_action": "Human review of the 10 scored variants. Top modality per variant names a biosample (memory B cell for DNASE1L3 chromatin access), but these are the strongest tracks across AlphaGenome's whole panel, including irrelevant tissues like breast epithelium, so cell-type reads need curating before any claim is made.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "boltz2-af3-cofolding",
        "area": "3D Protein-Ligand Co-Folding & Docking (Boltz-2 / AlphaFold 3 / RDKit)",
        "category": "Computational Chemistry",
        "status": "live_ready",
        "source_tool": "cheminformatics-cofolding + cheminformatics-core skills (installed)",
        "plain_english": "Right now we show proteins and drugs separately in 3D. Co-folding (AlphaFold 3 / Boltz-2) predicts how a small molecule physically fits inside a protein's 3D binding pocket — letting us compare how bosentan vs repurposed drugs or natural compounds dock into EDNRA, PDGFRB, or ROCK2.",
        "why_it_adds_value": "Hypothesis-generation tool to check whether a proposed TCM/Ayurveda or repurposed drug actually fits the 3D binding pocket cleanly or is just non-specific lab noise (PAINS).",
        "next_action": "Run RDKit PAINS/ADMET alerts first (already installed) to filter out noisy natural products before preparing AF3/Boltz-2 co-folding inputs.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "medgemma-imaging-triage",
        "area": "Specialist Medical AI Models (MedGemma / Gemini for Science)",
        "category": "Biomedical Foundation Models",
        "status": "pending_access",
        "source_tool": "MedGemma (terms review) + Gemini for Science (owner application pending)",
        "plain_english": "MedGemma is Google's open medical-domain Gemma model built specifically for medical text and clinical imaging research. Once access/terms are approved, it can be benchmarked directly against our evals.py gold suite (just like Qwen3-4B) to test if it catches subtle clinical caveats better than general 4B models.",
        "why_it_adds_value": "Drop-in comparison on our exact same deterministic evals.py benchmark — objective scoring instead of marketing hype.",
        "next_action": "Keep tracking Gemini for Science approval; review MedGemma terms before running any local benchmark.",
        "suggested_by": "gemini/antigravity",
    },
    {
        "slug": "cart-and-early-interception",
        "area": "Emerging 2025-2026 Frontiers: CD19 CAR-T, Atorvastatin & Automated AI Capillaroscopy",
        "category": "Clinical Frontiers",
        "status": "live_ready",
        "source_tool": "SCLERO37 220-paper DB (CASTLE PMID 41501497, 2023 SLR PMID 37335850, Capilytics)",
        "plain_english": "Three fast-moving clinical frontiers already surfaced in our own database: (1) CD19 CAR-T immune reset trials in severe SSc (CASTLE trial), (2) repurposed atorvastatin showing positive endothelial/ulcer signals, and (3) smartphone/AI nailfold capillaroscopy apps enabling cheap repeat monitoring.",
        "why_it_adds_value": "Positions SCLERO37 ahead of static review papers by tracking emerging trials and negative-result gaps in real time.",
        "next_action": "Run frontier Plain-English + TRIPOD appraisals on PMID 37335850 (2023 47-study XML SLR) and PMID 41501497 (CASTLE CAR-T XML).",
        "suggested_by": "gemini/antigravity",
    },
]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _get_text(url, timeout=20):
    req = Request(url, headers={"User-Agent": "SCLERO37-research/1.0"})
    with urlopen(req, timeout=timeout) as r:
        return r.read(12_000_000).decode("utf-8", errors="replace")


def _center_scale(points):
    if not points:
        return points
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    cz = sum(p[2] for p in points) / len(points)
    centered = [(p[0] - cx, p[1] - cy, p[2] - cz) for p in points]
    max_r = max((math.sqrt(x * x + y * y + z * z) for x, y, z in centered), default=1.0) or 1.0
    return [(round(x / max_r, 4), round(y / max_r, 4), round(z / max_r, 4)) for x, y, z in centered]


def parse_pdb_ca_backbone(pdb_text, max_points=460):
    raw = []
    for line in pdb_text.splitlines():
        if line.startswith("ATOM") and line[12:16].strip() == "CA":
            try:
                resname = line[17:20].strip()
                resseq = int(line[22:26].strip())
                x = float(line[30:38])
                y = float(line[38:46])
                z = float(line[46:54])
                plddt = float(line[60:66])
                raw.append((x, y, z, round(plddt, 1), resseq, resname))
            except ValueError:
                continue
    if not raw:
        return None
    step = max(1, math.ceil(len(raw) / max_points))
    sampled = raw[::step]
    norm_xyz = _center_scale([(p[0], p[1], p[2]) for p in sampled])
    coords = [
        [norm_xyz[i][0], norm_xyz[i][1], norm_xyz[i][2], sampled[i][3], sampled[i][4], sampled[i][5]]
        for i in range(len(sampled))
    ]
    return {
        "total_residues": len(raw),
        "sampled_residues": len(coords),
        "stride": step,
        "ca": coords,
    }


def parse_sdf_molecule(sdf_text, keep_hydrogens=False):
    lines = sdf_text.splitlines()
    if len(lines) < 5:
        return None
    counts = lines[3]
    try:
        n_atoms = int(counts[0:3].strip())
        n_bonds = int(counts[3:6].strip())
    except ValueError:
        parts = counts.split()
        if len(parts) < 2:
            return None
        n_atoms, n_bonds = int(parts[0]), int(parts[1])

    raw_atoms = []
    for i in range(4, 4 + n_atoms):
        if i >= len(lines):
            break
        parts = lines[i].split()
        if len(parts) < 4:
            continue
        x, y, z, elem = float(parts[0]), float(parts[1]), float(parts[2]), parts[3]
        raw_atoms.append((x, y, z, elem))

    # Map original 1-based atom index -> filtered 0-based index
    idx_map = {}
    kept_atoms = []
    for old_i, (x, y, z, elem) in enumerate(raw_atoms, start=1):
        if not keep_hydrogens and elem == "H":
            continue
        idx_map[old_i] = len(kept_atoms)
        kept_atoms.append((x, y, z, elem))

    if not kept_atoms:
        return None
    norm_xyz = _center_scale([(a[0], a[1], a[2]) for a in kept_atoms])
    atoms = [[norm_xyz[i][0], norm_xyz[i][1], norm_xyz[i][2], kept_atoms[i][3]] for i in range(len(kept_atoms))]

    bonds = []
    for i in range(4 + n_atoms, 4 + n_atoms + n_bonds):
        if i >= len(lines):
            break
        ln = lines[i]
        try:
            a1 = int(ln[0:3].strip())
            a2 = int(ln[3:6].strip())
            order = int(ln[6:9].strip())
        except ValueError:
            parts = ln.split()
            if len(parts) < 3:
                continue
            a1, a2, order = int(parts[0]), int(parts[1]), int(parts[2])
        if a1 in idx_map and a2 in idx_map:
            bonds.append([idx_map[a1], idx_map[a2], order])

    is_3d = any(abs(a[2]) > 0.01 for a in atoms)
    return {
        "heavy_atoms": len(atoms),
        "bonds_count": len(bonds),
        "is_3d": is_3d,
        "atoms": atoms,
        "bonds": bonds,
    }


def fetch_all_3d_structures(c):
    """Fetch real AlphaFold DB 3D PDB backbones + PubChem 3D SDF conformers and seed Horizon Suggestions."""
    ts = _now()
    proteins_saved = []
    molecules_saved = []

    # 1. AlphaFold 3D proteins from protein_structures table
    prot_rows = c.execute(
        """select p.uniprot_id, p.gene_symbol, p.model_id, p.mean_plddt, p.seq_length,
                  p.alphafold_url, t.name, t.known_drugs
           from protein_structures p
           left join targets t on t.symbol = p.gene_symbol
           order by coalesce(t.overall_score, 0) desc"""
    ).fetchall()

    for acc, sym, model_id, plddt, seq_len, af_url, tname, drugs_raw in prot_rows:
        try:
            time.sleep(0.35)
            af_meta = json.loads(_get_text(ALPHAFOLD_API + acc))[0]
            pdb_url = af_meta.get("pdbUrl")
            if not pdb_url:
                continue
            time.sleep(0.35)
            pdb_txt = _get_text(pdb_url, timeout=25)
            parsed = parse_pdb_ca_backbone(pdb_txt)
            if not parsed:
                continue
            drugs = [d.get("name") for d in json.loads(drugs_raw or "[]")[:5]]
            canonical_af = f"https://alphafold.ebi.ac.uk/entry/{model_id or f'AF-{acc}-F1'}"
            meta = {
                "uniprot": acc,
                "symbol": sym,
                "model_id": model_id,
                "mean_plddt": plddt,
                "seq_length": seq_len,
                "category": "AlphaFold 3D Protein · SSc Target",
                "target_note": f"{tname or sym} (UniProt {acc}, {seq_len} AA, mean pLDDT {plddt})",
                "plain": (
                    f"Real AlphaFold 3D predicted protein backbone for {sym} ({tname or sym}). "
                    f"Colors show AlphaFold confidence: dark blue = very high (>90), light blue = confident (70-90), yellow = low (50-70), orange = flexible/disordered (<50)."
                    + (f" Clinical drugs hitting this target: {', '.join(drugs)}." if drugs else "")
                ),
                "hazard": "Computational AlphaFold structural prediction (CC-BY-4.0, https://alphafold.ebi.ac.uk/) — research visualization only.",
                "source_url": canonical_af,
            }
            with c:
                c.execute(
                    """insert or replace into structures_3d(
                        id, kind, name, subtitle, geometry_json, meta_json, source_url, updated
                    ) values(?,?,?,?,?,?,?,?)""",
                    (
                        f"prot:{sym}",
                        "protein",
                        f"{sym} ({acc})",
                        tname or sym,
                        json.dumps(parsed),
                        json.dumps(meta),
                        pdb_url,
                        ts,
                    ),
                )
            proteins_saved.append({"symbol": sym, "uniprot": acc, "residues": parsed["total_residues"], "sampled": parsed["sampled_residues"]})
        except (HTTPError, OSError, ValueError, KeyError) as exc:
            print(f"AF 3D skip {sym}/{acc}: {type(exc).__name__}", flush=True)

    # 2. PubChem 3D small molecules (fallback to 2D if 3D conformer unavailable)
    for seed in MOLECULE_SEEDS:
        name = seed["name"]
        parsed = None
        src_url = ""
        for rec_type in ("3d", "2d"):
            try:
                time.sleep(0.25)
                url = f"{PUBCHEM_SDF}{quote(name)}/SDF?record_type={rec_type}"
                sdf_txt = _get_text(url, timeout=20)
                parsed = parse_sdf_molecule(sdf_txt)
                if parsed:
                    try:
                        cid_j = json.loads(_get_text(f"{PUBCHEM_SDF}{quote(name)}/cids/JSON", timeout=15))
                        cid = (cid_j.get("IdentifierList") or {}).get("CID", [None])[0]
                    except (HTTPError, OSError, ValueError, KeyError):
                        cid = None
                    src_url = (
                        f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}"
                        if cid
                        else f"https://pubchem.ncbi.nlm.nih.gov/#query={quote(name)}"
                    )
                    break
            except (HTTPError, OSError, ValueError):
                continue
        if not parsed:
            continue
        meta = dict(seed, source_url=src_url, is_3d=parsed["is_3d"])
        with c:
            c.execute(
                """insert or replace into structures_3d(
                    id, kind, name, subtitle, geometry_json, meta_json, source_url, updated
                ) values(?,?,?,?,?,?,?,?)""",
                (
                    seed["id"],
                    "molecule",
                    name,
                    seed["category"],
                    json.dumps(parsed),
                    json.dumps(meta),
                    src_url,
                    ts,
                ),
            )
        molecules_saved.append({"name": name, "atoms": parsed["heavy_atoms"], "bonds": parsed["bonds_count"], "is_3d": parsed["is_3d"]})

    # 3. Seed evidence-backed Horizon / Frontier Research Suggestions
    with c:
        for h in HORIZON_SUGGESTIONS:
            c.execute(
                """insert into research_suggestions(
                    slug,area,category,status,source_tool,plain_english,
                    why_it_adds_value,next_action,suggested_by,created
                ) values(?,?,?,?,?,?,?,?,?,?)
                    on conflict(slug) do update set
                    status=case when research_suggestions.status='live_ready'
                                then research_suggestions.status else excluded.status end,
                    plain_english=excluded.plain_english,
                    why_it_adds_value=excluded.why_it_adds_value,
                    next_action=excluded.next_action""",
                (
                    h["slug"],
                    h["area"],
                    h["category"],
                    h["status"],
                    h["source_tool"],
                    h["plain_english"],
                    h["why_it_adds_value"],
                    h["next_action"],
                    h["suggested_by"],
                    ts,
                ),
            )

    return {
        "proteins_3d": len(proteins_saved),
        "molecules_3d": len(molecules_saved),
        "suggestions_seeded": len(HORIZON_SUGGESTIONS),
        "proteins": proteins_saved,
        "molecules": molecules_saved,
    }


def add_suggestion(c, slug, area, category, status, source_tool, plain_english, why_it_adds_value, next_action, suggested_by):
    ts = _now()
    with c:
        c.execute(
            """insert into research_suggestions(
                slug,area,category,status,source_tool,plain_english,
                why_it_adds_value,next_action,suggested_by,created
            ) values(?,?,?,?,?,?,?,?,?,?)
            on conflict(slug) do update set
                area=excluded.area,
                category=excluded.category,
                status=excluded.status,
                source_tool=excluded.source_tool,
                plain_english=excluded.plain_english,
                why_it_adds_value=excluded.why_it_adds_value,
                next_action=excluded.next_action,
                suggested_by=excluded.suggested_by,
                created=excluded.created""",
            (slug, area, category, status, source_tool, plain_english, why_it_adds_value, next_action, suggested_by, ts),
        )
    return {"slug": slug, "area": area, "status": status, "suggested_by": suggested_by}
