import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

UA = {"User-Agent": "Mozilla/5.0 (compatible; SCLERO37-research/1.0)"}

COCRYSTAL_COMPLEXES = [
    {
        "id": "pdb:5XPR",
        "pdb_id": "5XPR",
        "file": "structures/pdb/5XPR.pdb",
        "ligand": "K86",
        "name": "EDNRB + Bosentan (Co-Crystal)",
        "drug": "Bosentan",
        "protein": "Human Endothelin Receptor Type B (EDNRB)",
        "method": "X-ray Diffraction · 3.6 Å",
        "plain": "Experimental structure of bosentan (shown as sticks) bound in the ligand-binding pocket within the seven transmembrane helices of the human endothelin B receptor, where it blocks binding of the vasoconstrictor endothelin-1.",
        "mechanism": "Blocks endothelin-1 signaling inside digital blood vessels (reduces NEW recurrent digital ulcers by 30-48% in RAPIDS-1/2; does not improve ulcer-free Raynaud's).",
        "caveat": "Experimental RCSB PDB structure (5XPR). Bosentan requires monthly liver monitoring in clinical use. Research visualization only.",
    },
    {
        "id": "pdb:6JP5",
        "pdb_id": "6JP5",
        "file": "structures/pdb/6JP5.pdb",
        "ligand": "C5U",
        "name": "Calcium Channel + Nifedipine (Cryo-EM)",
        "drug": "Nifedipine",
        "protein": "Rabbit Voltage-Gated Calcium Channel (Cav1.1, skeletal muscle)",
        "method": "Cryo-EM · 2.9 Å",
        "plain": "Cryo-EM structure of nifedipine (first-line treatment for Raynaud's) bound at the dihydropyridine site of a voltage-gated calcium channel, where it reduces calcium entry into vascular smooth muscle and so limits vasoconstriction.",
        "mechanism": "Relaxes vascular smooth muscle in digital arteries; reduces Raynaud's attack frequency (-10.2/2wk) and severity (~35%) in meta-analysis (PMID 11508437).",
        "caveat": "Experimental RCSB PDB cryo-EM structure (6JP5) of RABBIT skeletal-muscle Cav1.1; nifedipine's vascular target is the closely related Cav1.2. Research visualization only.",
    },
    {
        "id": "pdb:1UDU",
        "pdb_id": "1UDU",
        "file": "structures/pdb/1UDU.pdb",
        "ligand": "CIA",
        "name": "PDE5A + Tadalafil / Cialis (Co-Crystal)",
        "drug": "Tadalafil (Cialis)",
        "protein": "Human Phosphodiesterase 5A (PDE5A)",
        "method": "X-ray Diffraction · 2.83 Å",
        "plain": "Experimental structure of tadalafil (Cialis) bound in the catalytic site of human PDE5A, where it blocks breakdown of cGMP so blood vessels stay relaxed for longer (half-life ~17.5 hours; effect lasts up to ~36 hours).",
        "mechanism": "Compare with 1UDT (sildenafil) in the same binding site: both drugs occupy the same pocket but differ in shape and duration of action.",
        "caveat": "Experimental RCSB PDB structure (1UDU). Strictly unsafe with nitrates; additive BP drop with nifedipine. Research visualization only.",
    },
    {
        "id": "pdb:1UDT",
        "pdb_id": "1UDT",
        "file": "structures/pdb/1UDT.pdb",
        "ligand": "VIA",
        "name": "PDE5A + Sildenafil (Co-Crystal)",
        "drug": "Sildenafil",
        "protein": "Human Phosphodiesterase 5A (PDE5A)",
        "method": "X-ray Diffraction · 2.3 Å",
        "plain": "Experimental structure of sildenafil bound in the catalytic site of human PDE5A—the Step-2 vasodilator with pooled RCT evidence for healing active digital ulcers (SEDUCE; Tingey meta-analysis RR 3.28).",
        "mechanism": "Sits inside the exact same PDE5A pocket as Tadalafil (1UDU) with a shorter half-life (dosed 2-3x daily in SEDUCE).",
        "caveat": "Experimental RCSB PDB structure (1UDT). Research visualization only.",
    },
    {
        "id": "pdb:3C7Q",
        "pdb_id": "3C7Q",
        "file": "structures/pdb/3C7Q.pdb",
        "ligand": "XIN",
        "name": "VEGFR2/KDR Kinase + Nintedanib (Co-Crystal)",
        "drug": "Nintedanib",
        "protein": "Human VEGFR2 / KDR Kinase Domain",
        "method": "X-ray Diffraction · 2.1 Å",
        "plain": "High-resolution (2.1 Å) structure of nintedanib bound in the ATP-binding site at the kinase hinge region, which blocks signalling from the growth-factor receptors (PDGFR/FGFR/VEGFR) that drive fibrosis.",
        "mechanism": "Approved antifibrotic for SSc-ILD (SENSCIS trial) hitting 4 of our top 6 SSc Open Targets kinases simultaneously.",
        "caveat": "Experimental RCSB PDB structure (3C7Q). Research visualization only.",
    },
    {
        "id": "pdb:7JOU",
        "pdb_id": "7JOU",
        "file": "structures/pdb/7JOU.pdb",
        "ligand": "VFS",
        "name": "ROCK Kinase + Inhibitor (Kinome Frontier)",
        "drug": "ROCK Kinase Inhibitor",
        "protein": "Human Rho-Associated Protein Kinase 1 (ROCK1)",
        "method": "X-ray Diffraction · 3.32 Å",
        "plain": "Experimental structure of the ROCK1 kinase binding site in the RhoA/ROCK pathway—the pathway targeted by belumosudil (FDA-approved for chronic GVHD), which is involved in both vasoconstriction and tissue fibrosis.",
        "mechanism": "GTEx shows ROCK2 is heavily expressed in peripheral arteries (61.4 TPM) AND lungs (36.4 TPM)—a major early-frontier repurposing axis.",
        "caveat": "Experimental RCSB PDB structure (7JOU). The bound ligand is a research phenylpyrazole amide (VFS), NOT belumosudil (which is ROCK2-selective). Research visualization only.",
    },
]

REGIONAL_SILOS = [
    {
        "region": "United States (USA)",
        "rank_note": "#1 globally (2,070 SSc works in 2024-2026)",
        "registries": "NIH PubMed · ClinicalTrials.gov v2 · openFDA FAERS · GTEx · dbGaP · CONQUER / PRESS / GENISOS cohorts",
        "access_reality": "Best open machine-readable REST APIs in the world for literature, trials, safety, and reference genomics. Individual patient EHR/genomic data requires HIPAA / IRB / dbGaP data-use agreements.",
        "blind_spots": "78% of completed SSc trials (>1 yr) still lack posted registry results; high drug-pricing/insurance bias in standard-of-care adoption.",
    },
    {
        "region": "Europe & United Kingdom",
        "rank_note": "Italy #2 (1,077), UK #4 (934), Germany #5 (656), France #6 (509)",
        "registries": "Europe PMC (full-text CC-BY XML) · EUSTAR (Medidata, 20k+ SSc patients) · EU CTIS · UK Biobank · NHS SDE · AlphaFold DB / Open Targets / ChEMBL (EMBL-EBI)",
        "access_reality": "World's strongest open bioinformatics APIs (EBI: Europe PMC, Open Targets, AlphaFold, ChEMBL, Reactome) + Manchester/Royal Free/Zurich SSc hubs. Raw clinical registry data sits behind GDPR/NHS Trusted Research Environments (TREs) requiring academic partnership.",
        "blind_spots": "Heavy cohort overlap across EUSTAR/CAP/DeSScipher publications (easy to double-count the same patients without automated overlap tracking).",
    },
    {
        "region": "China & East Asia",
        "rank_note": "China #3 (959), Japan #8 (463) in 2024-2026",
        "registries": "ChiCTR (Chinese Clinical Trial Registry) · CNKI & Wanfang (Chinese-language journals) · NMPA · PubMed-indexed English cohorts (PUMCH, Huashan, Japan single-center cohorts)",
        "access_reality": "Massive real-world patient volume (especially SSc-ILD, PAH, CAR-T, and integrative TCM trials), but split across a hard language & paywall divide: CNKI/Wanfang are mostly outside PubMed/Europe PMC.",
        "blind_spots": "Frequent missing blinding/randomization details (as we saw in PMID 36278776), multi-herb decoction confounding, and different comparator standards.",
    },
    {
        "region": "India",
        "rank_note": "#7 globally (503 SSc works in 2024-2026)",
        "registries": "CTRI (Clinical Trials Registry - India) · ICMR · AYUSH Research Portal · TKDL (Traditional Knowledge Digital Library) · AIIMS / PGIMER / CMC Vellore rheumatology cohorts",
        "access_reality": "Fast-growing academic clinical rheumatology output plus rich botanical/Ayurvedic pharmacological catalog (TKDL protects traditional knowledge from biopiracy; PubChem/ChEMBL capture single bioactives).",
        "blind_spots": "Ayurvedic studies are rarely cross-registered on ClinicalTrials.gov or standardized to isolated compound PK/toxicity—bridging via ChEMBL + mandatory harms tracking is essential.",
    },
]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _get_json(url, timeout=25):
    req = Request(url, headers=UA)
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(12_000_000))


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r"</?[a-zA-Z][^>]*>", " ", str(s or ""))).strip()


def fetch_breakthroughs(c):
    """Pull live bioRxiv/medRxiv preprints, newest 2026 ClinicalTrials updates, and OpenAlex global geography."""
    ts = _now()

    # 1. Latest preprints (bioRxiv / medRxiv via Europe PMC SRC:PPR)
    u_ppr = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urlencode(
        {
            "query": 'SRC:PPR AND TITLE_ABS:"systemic sclerosis"',
            "format": "json",
            "resultType": "core",
            "sort": "P_PDATE_D desc",
            "pageSize": 18,
        }
    )
    ppr_data = _get_json(u_ppr)
    ppr_list = ppr_data.get("resultList", {}).get("result", [])
    with c:
        c.execute("delete from preprints")
        for item in ppr_list:
            pid = item.get("id") or item.get("doi") or ""
            if not pid:
                continue
            title = _clean(item.get("title"))
            abs_txt = _clean(item.get("abstractText"))[:700]
            pub_date = item.get("firstPublicationDate") or item.get("pubYear") or ""
            authors = item.get("authorString") or ""
            source = (item.get("bookOrReportDetails") or {}).get("publisher") or "Preprint (bioRxiv/medRxiv)"
            doi = item.get("doi") or ""
            url = f"https://doi.org/{doi}" if doi else f"https://europepmc.org/article/PPR/{pid}"
            c.execute(
                """insert or replace into preprints(
                    id, title, authors, pub_date, source, doi, abstract, url, updated
                ) values(?,?,?,?,?,?,?,?,?)""",
                (pid, title, authors, pub_date, source, doi, abs_txt, url, ts),
            )

    # 2. Latest ClinicalTrials.gov v2 updates (watching 2026-2027 breakthroughs!)
    u_ct = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
        {
            "query.cond": '"systemic sclerosis"',
            "sort": "LastUpdatePostDate:desc",
            "pageSize": 20,
        }
    )
    ct_studies = _get_json(u_ct).get("studies") or []
    latest_trials_saved = 0
    with c:
        c.execute("delete from latest_trials")
        for st in ct_studies:
            ps = st.get("protocolSection") or {}
            ident = ps.get("identificationModule") or {}
            nct = ident.get("nctId")
            if not nct:
                continue
            title = ident.get("briefTitle") or ""
            sm = ps.get("statusModule") or {}
            status = sm.get("overallStatus") or ""
            upd_date = (sm.get("lastUpdatePostDateStruct") or {}).get("date") or ""
            design = ps.get("designModule") or {}
            phases = ",".join(design.get("phases") or []) or "N/A"
            enroll = (design.get("enrollmentInfo") or {}).get("count") or 0
            intervs = [
                iv.get("name")
                for iv in ((ps.get("armsInterventionsModule") or {}).get("interventions") or [])[:4]
                if iv.get("name")
            ]
            locs = (ps.get("contactsLocationsModule") or {}).get("locations") or []
            countries = sorted({loc.get("country") for loc in locs if loc.get("country")})[:4]
            c.execute(
                """insert or replace into latest_trials(
                    nct_id, title, status, phase, updated_date, enrollment,
                    interventions, countries, url, fetched
                ) values(?,?,?,?,?,?,?,?,?,?)""",
                (
                    nct,
                    title,
                    status,
                    phases,
                    upd_date,
                    enroll,
                    json.dumps(intervs),
                    json.dumps(countries),
                    f"https://clinicaltrials.gov/study/{nct}",
                    ts,
                ),
            )
            latest_trials_saved += 1

    # 3. OpenAlex global country & top-institution output (2024-2026)
    u_geo = "https://api.openalex.org/works?" + urlencode(
        {
            "filter": "title_and_abstract.search:systemic sclerosis,publication_year:2024-2026",
            "group_by": "authorships.institutions.country_code",
        }
    )
    geo = [
        {"country": g["key_display_name"], "code": g["key"].split("/")[-1], "count": g["count"]}
        for g in (_get_json(u_geo).get("group_by") or [])[:15]
    ]
    u_inst = "https://api.openalex.org/works?" + urlencode(
        {
            "filter": "title_and_abstract.search:systemic sclerosis,publication_year:2024-2026",
            "group_by": "authorships.institutions.id",
        }
    )
    insts = [
        {"name": g["key_display_name"], "count": g["count"]}
        for g in (_get_json(u_inst).get("group_by") or [])[:15]
    ]
    landscape = {
        "updated": ts,
        "window": "2024-2026",
        "preprints_total": int(ppr_data.get("hitCount") or len(ppr_list)),
        "countries": geo,
        "institutions": insts,
        "regional_silos": REGIONAL_SILOS,
    }
    with c:
        c.execute("replace into state values('global_landscape', ?)", (json.dumps(landscape),))

    # 4. Ensure key AlphaFold PDBs exist locally for full WebGL ribbon view too
    pdb_dir = Path("structures/pdb")
    pdb_dir.mkdir(parents=True, exist_ok=True)
    for acc in ("P25101", "P09619"):
        target_f = pdb_dir / f"AF-{acc}-F1.pdb"
        if not target_f.exists():
            try:
                af = _get_json(f"https://alphafold.ebi.ac.uk/api/prediction/{acc}")[0]
                if af.get("pdbUrl"):
                    txt = urlopen(Request(af["pdbUrl"], headers=UA), timeout=25).read().decode("utf-8", errors="replace")
                    target_f.write_text(txt)
            except Exception:
                pass

    return {
        "preprints_total_live": landscape["preprints_total"],
        "preprints_stored": len(ppr_list),
        "latest_trials_stored": latest_trials_saved,
        "top_countries": geo[:8],
        "top_institutions": insts[:6],
    }
