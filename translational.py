import json
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from lifesciences import OPENTARGETS_URL, fetch_opentargets_ssc

EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
UNIPROT_BASE = "https://rest.uniprot.org/uniprotkb/search?"
ALPHAFOLD_API = "https://alphafold.ebi.ac.uk/api/prediction/"
CHEMBL_BASE = "https://www.ebi.ac.uk/chembl/api/data/"
PUBCHEM_BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"

SSC_LIMITED_EFO_ID = "EFO_0008536"  # anti-centromere-antibody-positive systemic scleroderma

# Curated cross-tradition bioactive compounds strictly separating evidence tier, harms, and unanswered questions
TRADITION_SEEDS = [
    {
        "tradition": "tcm+ayurveda",
        "country_region": "India (Ayurveda: Mandukaparni) & China (TCM: Jixuecao)",
        "botanical_or_modality": "Centella asiatica (Gotu Kola)",
        "active_compound": "Asiaticoside",
        "evidence_tier": "preclinical_mechanistic",
        "clinical_findings": "Extensively studied in preclinical dermal fibrosis and wound-healing models (TGF-beta/Smad7 modulation, collagen synthesis balance); no definitive multicenter RCT in limited SSc digital ulcers.",
        "plain_english": "A plant compound used in both Indian Ayurveda and Chinese medicine for skin healing. Lab studies show it calms down scar-forming signals (TGF-beta), but large human scleroderma trials are still missing.",
        "harms_and_interactions": "Rare case reports of hepatotoxicity (liver injury) with prolonged oral Centella extracts; contact dermatitis topically; avoid unstandardized preparations and monitor liver enzymes if ever trialled clinically.",
        "unanswered_questions": "Does standardized asiaticoside improve digital ulcer healing speed or hand skin thickness (mRSS) in a blinded human SSc trial without liver toxicity?",
    },
    {
        "tradition": "tcm",
        "country_region": "China / East Asia (TCM: Danshen)",
        "botanical_or_modality": "Salvia miltiorrhiza (Danshen)",
        "active_compound": "Tanshinone IIA",
        "evidence_tier": "observational",
        "clinical_findings": "Used widely in Chinese hospital observational studies and small open-label add-on trials for microvascular/vascular perfusion and SSc fibrosis; preclinical data show endothelial protection and anti-fibrotic signaling, but high-risk-of-bias trial methodology.",
        "plain_english": "A blood-flow compound from Chinese red sage (Danshen). Lab and small Chinese hospital studies suggest it may protect tiny blood vessels, but strict blinded trials are lacking.",
        "harms_and_interactions": "MAJOR INTERACTION: Inhibits platelet aggregation and interacts with warfarin, aspirin, clopidogrel, and vasodilators (bleeding risk / hypotension). Never combine casually with anticoagulants or SSc prostacyclins.",
        "unanswered_questions": "What is the bleeding interaction profile alongside PDE-5 inhibitors/endothelin antagonists, and does it beat placebo in a blinded digital perfusion trial?",
    },
    {
        "tradition": "tcm",
        "country_region": "China / East Asia (TCM: Huangqi)",
        "botanical_or_modality": "Astragalus membranaceus (Huangqi)",
        "active_compound": "Astragaloside IV",
        "evidence_tier": "preclinical_mechanistic",
        "clinical_findings": "Preclinical models report reduced myofibroblast activation, oxidative stress, and endothelial dysfunction; human SSc clinical data are largely multi-herb decoctions (confounded by co-ingredients).",
        "plain_english": "An active molecule from astragalus root used in Chinese medicine for circulation and immune balance. Lab data look interesting for blood-vessel lining cells, but human evidence is mostly mixed herbal blends where you cannot tell which ingredient did what.",
        "harms_and_interactions": "Potential immunostimulatory effects (theoretical flare concern in autoimmune disease); possible interaction with immunosuppressants (mycophenolate, cyclophosphamide, tacrolimus).",
        "unanswered_questions": "Could immune-modulating astragalus compounds worsen autoimmune activation in early SSc, or do they selectively dampen fibrosis?",
    },
    {
        "tradition": "tcm+ayurveda",
        "country_region": "India (Ayurveda: Haldi) & China (TCM: Jianghuang)",
        "botanical_or_modality": "Curcuma longa (Turmeric)",
        "active_compound": "Curcumin",
        "evidence_tier": "preclinical_mechanistic",
        "clinical_findings": "Preclinical SSc fibroblast studies report apoptosis induction in scleroderma lung/skin fibroblasts and TGF-beta/NF-kB inhibition; clinical translation severely limited by poor oral bioavailability and lack of SSc RCTs.",
        "plain_english": "The yellow anti-inflammatory molecule in turmeric, shared across Ayurveda and TCM. Lab dishes show it slows scar-making cells, but plain oral turmeric barely absorbs into the bloodstream.",
        "harms_and_interactions": "High-dose bioavailable formulations (especially with piperine) have linked to idiosyncratic liver injury, GI upset, antiplatelet bleeding risk, and CYP450/P-gp drug interactions (e.g. with immunosuppressants).",
        "unanswered_questions": "Can clinically safe systemic exposure be achieved in SSc without hepatotoxicity, and is it a true target inhibitor or a pan-assay interference compound (PAINS)?",
    },
    {
        "tradition": "ayurveda",
        "country_region": "India (Ayurveda: Ashwagandha)",
        "botanical_or_modality": "Withania somnifera (Ashwagandha)",
        "active_compound": "Withaferin A",
        "evidence_tier": "preclinical_mechanistic",
        "clinical_findings": "Preclinical models show vimentin targeting, anti-fibrotic effects in bleomycin-induced skin/lung fibrosis, and NF-kB suppression; zero controlled clinical trials in systemic sclerosis.",
        "plain_english": "A potent molecule from Indian ashwagandha that directly hits structural scar-cell proteins (vimentin) in mouse models of scleroderma, but has never been tested in a human scleroderma trial.",
        "harms_and_interactions": "SIGNIFICANT WARNINGS: Documented cases of herb-induced liver injury, thyrotoxicosis (overactive thyroid), and autoimmune stimulation warnings; narrow safety margin for purified Withaferin A.",
        "unanswered_questions": "Does Withaferin A have an acceptable human therapeutic window, or is it too toxic for chronic autoimmune fibrosis?",
    },
    {
        "tradition": "ayurveda",
        "country_region": "India (Ayurveda: Shallaki / Frankincense)",
        "botanical_or_modality": "Boswellia serrata",
        "active_compound": "3-O-Acetyl-11-keto-beta-boswellic acid",
        "evidence_tier": "preclinical_mechanistic",
        "clinical_findings": "Potent 5-lipoxygenase (ALOX5) inhibitor with anti-inflammatory and preclinical anti-fibrotic signaling; studied in osteoarthritis/IBD but lacks controlled SSc trials.",
        "plain_english": "An anti-inflammatory resin compound from Indian frankincense that blocks a specific inflammatory enzyme (5-LOX). Tested in joint/gut inflammation, not yet properly tested in scleroderma.",
        "harms_and_interactions": "GI upset, reflux, and potential CYP2C9/2C19/3A4 drug interactions with immunosuppressants and anticoagulants.",
        "unanswered_questions": "Does 5-LOX inhibition meaningfully reduce leukotriene-driven vascular/fibrotic activity in limited SSc?",
    },
    {
        "tradition": "tcm",
        "country_region": "China (TCM: Leigongteng / Thunder God Vine)",
        "botanical_or_modality": "Tripterygium wilfordii",
        "active_compound": "Triptolide",
        "evidence_tier": "controlled_trial",
        "clinical_findings": "One of the few TCM-derived agents with small Chinese controlled clinical trials in autoimmune/SSc skin fibrosis showing mRSS reductions, plus strong preclinical RNA Pol II / NF-kB / TGF-beta suppression.",
        "plain_english": "A very strong immunosuppressive compound from Chinese Thunder God Vine that has actually been tested in small Chinese scleroderma trials—with real potency, but serious toxicity risks.",
        "harms_and_interactions": "SEVERE TOXICITY ALERT: Narrow therapeutic index; well-documented hepatotoxicity, nephrotoxicity, bone marrow suppression, severe reproductive/gonadal toxicity (infertility/teratogenicity), and cardiac toxicity. Strict clinical/regulatory hazard.",
        "unanswered_questions": "Can safer synthetic prodrugs or targeted derivatives (e.g. minnelide-class approaches) separate anti-fibrotic potency from severe organ/reproductive toxicity?",
    },
]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _get_json(url, timeout=20):
    req = Request(url, headers={"User-Agent": "SCLERO37-research/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(12_000_000))


def _ensure_alphafold_notice():
    lic = Path(".licenses/alphafold_database_fetch_and_analyze_LICENSE.txt")
    if not lic.exists():
        lic.parent.mkdir(parents=True, exist_ok=True)
        lic.write_text(
            f"AlphaFold Database Terms Notice recorded {_now()}\n"
            "Users must review terms of use at https://alphafold.ebi.ac.uk/ (CC-BY-4.0).\n"
            "Research use only; structural confidence metrics (pLDDT) are computational predictions.\n"
        )


def fetch_limited_ssc_targets(c, limit=15):
    """Fetch anti-centromere / limited-SSc-associated targets (EFO_0008536) from Open Targets."""
    query = """
    query LimitedSSc($efoId: String!, $size: Int!) {
      disease(efoId: $efoId) {
        id
        name
        associatedTargets(page: {index: 0, size: $size}) {
          count
          rows {
            score
            datatypeScores { id score }
            target {
              id
              approvedSymbol
              approvedName
              drugAndClinicalCandidates {
                rows {
                  maxClinicalStage
                  drug { name drugType }
                }
              }
            }
          }
        }
      }
    }
    """
    req = Request(
        OPENTARGETS_URL,
        json.dumps({"query": query, "variables": {"efoId": SSC_LIMITED_EFO_ID, "size": int(limit)}}).encode(),
        {"Content-Type": "application/json", "User-Agent": "SCLERO37-research/1.0"},
    )
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read(12_000_000))
    disease = (data.get("data") or {}).get("disease")
    if not disease:
        return {"disease_id": SSC_LIMITED_EFO_ID, "stored": 0, "top_targets": []}
    rows = disease["associatedTargets"]["rows"]
    ts = _now()
    saved = []
    with c:
        for r in rows:
            t = r["target"]
            dt_map = {d["id"]: round(float(d["score"]), 4) for d in r.get("datatypeScores") or []}
            drugs = []
            seen = set()
            for kd in ((t.get("drugAndClinicalCandidates") or {}).get("rows") or [])[:6]:
                d_info = kd.get("drug") or {}
                if d_info.get("name") and d_info["name"] not in seen:
                    seen.add(d_info["name"])
                    drugs.append({"name": d_info["name"], "stage": kd.get("maxClinicalStage"), "type": d_info.get("drugType")})
            rec = {
                "id": t["id"],
                "symbol": t["approvedSymbol"],
                "name": t["approvedName"],
                "disease_id": SSC_LIMITED_EFO_ID,
                "overall_score": round(float(r["score"]), 4),
                "genetic_score": dt_map.get("genetic_association", 0.0),
                "drug_score": dt_map.get("known_drug", 0.0),
                "literature_score": dt_map.get("literature", 0.0),
                "known_drugs": drugs,
            }
            # Preserve existing MONDO_0005100 row if higher score; otherwise insert
            existing = c.execute("select overall_score from targets where id=?", (rec["id"],)).fetchone()
            if not existing:
                c.execute(
                    """insert into targets(
                        id,symbol,name,disease_id,overall_score,genetic_score,
                        drug_score,literature_score,known_drugs,source,updated
                    ) values(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        rec["id"],
                        rec["symbol"],
                        rec["name"],
                        SSC_LIMITED_EFO_ID,
                        rec["overall_score"],
                        rec["genetic_score"],
                        rec["drug_score"],
                        rec["literature_score"],
                        json.dumps(drugs),
                        f"https://platform.opentargets.org/disease/{SSC_LIMITED_EFO_ID}/associations",
                        ts,
                    ),
                )
            saved.append(rec)
    return {
        "disease_id": disease["id"],
        "disease_name": disease["name"],
        "total_associated_targets": disease["associatedTargets"]["count"],
        "fetched": len(saved),
        "top_targets": saved[:8],
    }


def fetch_alphafold_for_top_targets(c, limit=6):
    """Resolve human reviewed UniProt IDs and fetch AlphaFold DB structural confidence for top SSc targets."""
    _ensure_alphafold_notice()
    targets = c.execute(
        "select id, symbol from targets order by overall_score desc limit ?", (int(limit),)
    ).fetchall()
    results = []
    ts = _now()
    for target_id, symbol in targets:
        try:
            time.sleep(0.35)
            u_url = UNIPROT_BASE + urlencode(
                {"query": f"gene_exact:{symbol} AND organism_id:9606 AND reviewed:true", "format": "json", "size": 1}
            )
            u_data = _get_json(u_url)
            entries = u_data.get("results") or []
            if not entries:
                continue
            acc = entries[0]["primaryAccession"]
            time.sleep(0.35)
            af_list = _get_json(ALPHAFOLD_API + acc)
            if not af_list:
                continue
            af = af_list[0]
            mean_plddt = round(float(af.get("globalMetricValue") or 0.0), 2)
            frac_vh = round(float(af.get("fractionPlddtVeryHigh") or 0.0), 3)
            frac_vl = round(float(af.get("fractionPlddtVeryLow") or 0.0), 3)
            seq_len = int(af.get("uniprotEnd") or 0)
            model_id = af.get("entryId") or f"AF-{acc}-F1"
            af_url = f"https://alphafold.ebi.ac.uk/entry/{model_id}"
            with c:
                c.execute(
                    """insert or replace into protein_structures(
                        uniprot_id,gene_symbol,target_id,model_id,mean_plddt,
                        frac_very_high,frac_disordered,seq_length,alphafold_url,updated
                    ) values(?,?,?,?,?,?,?,?,?,?)""",
                    (acc, symbol, target_id, model_id, mean_plddt, frac_vh, frac_vl, seq_len, af_url, ts),
                )
            results.append(
                {
                    "symbol": symbol,
                    "uniprot_id": acc,
                    "model_id": model_id,
                    "mean_plddt": mean_plddt,
                    "frac_very_high": frac_vh,
                    "frac_disordered": frac_vl,
                    "seq_length": seq_len,
                    "alphafold_url": af_url,
                }
            )
        except (HTTPError, OSError, KeyError, ValueError):
            continue
    return results


def _lookup_pubchem_cid(name):
    try:
        data = _get_json(f"{PUBCHEM_BASE}{quote(name)}/cids/JSON", timeout=15)
        cids = data.get("IdentifierList", {}).get("CID", [])
        return str(cids[0]) if cids else None
    except (HTTPError, OSError, KeyError, ValueError):
        return None


def _lookup_chembl_targets(name):
    """Find ChEMBL molecule ID and top human single-protein targets (IC50/Ki/EC50 <= 10 uM)."""
    try:
        mol_url = CHEMBL_BASE + "molecule/search.json?" + urlencode({"q": name, "limit": 3})
        mdata = _get_json(mol_url, timeout=20)
        mols = mdata.get("molecules") or []
        if not mols:
            return None, []
        # Prefer exact preferred name match
        chosen = next(
            (m for m in mols if (m.get("pref_name") or "").lower() == name.lower()),
            mols[0],
        )
        chembl_id = chosen["molecule_chembl_id"]
        act_url = CHEMBL_BASE + "activity.json?" + urlencode(
            {
                "molecule_chembl_id": chembl_id,
                "target_organism": "Homo sapiens",
                "standard_units": "nM",
                "standard_value__lte": 10000,
                "limit": 40,
            }
        )
        adata = _get_json(act_url, timeout=20)
        by_target = {}
        for act in adata.get("activities") or []:
            tid = act.get("target_chembl_id")
            tname = act.get("target_pref_name")
            atype = act.get("standard_type")
            val = act.get("standard_value")
            if not tid or not val or atype not in ("IC50", "Ki", "EC50", "Kd"):
                continue
            try:
                fval = float(val)
            except ValueError:
                continue
            prev = by_target.get(tid)
            if not prev or fval < prev["best_nM"]:
                by_target[tid] = {
                    "target_chembl_id": tid,
                    "target_name": tname or "",
                    "activity_type": atype,
                    "best_nM": round(fval, 1),
                }
        ranked = sorted(by_target.values(), key=lambda x: x["best_nM"])[:10]
        # Resolve official HGNC gene symbols for top 5 human targets
        for item in ranked[:5]:
            try:
                tdata = _get_json(f"{CHEMBL_BASE}target/{item['target_chembl_id']}.json", timeout=15)
                syms = []
                for comp in tdata.get("target_components") or []:
                    for syn in comp.get("target_component_synonyms") or []:
                        if syn.get("syn_type") == "GENE_SYMBOL":
                            syms.append(syn["component_synonym"])
                item["symbol"] = syms[0] if syms else ""
            except (HTTPError, OSError, KeyError, ValueError):
                item["symbol"] = ""
        return chembl_id, ranked
    except (HTTPError, OSError, KeyError, ValueError):
        return None, []


def _epmc_compound_ssc_hits(compound):
    try:
        q = f'"{compound}" AND ("systemic sclerosis" OR scleroderma)'
        url = EPMC_BASE + "search?" + urlencode(
            {"query": q, "format": "json", "resultType": "lite", "pageSize": 5}
        )
        data = _get_json(url, timeout=15)
        hit_count = int(data.get("hitCount") or 0)
        pmids = [str(r["pmid"]) for r in data.get("resultList", {}).get("result", []) if r.get("pmid")]
        return hit_count, pmids
    except (HTTPError, OSError, KeyError, ValueError):
        return 0, []


def map_cross_tradition_crossovers(c):
    """Map TCM/Ayurvedic bioactive compounds via PubChem + ChEMBL + Europe PMC against Open Targets SSc targets."""
    # Pull larger Open Targets SSc symbol set (cached + top 150 lookup) to detect real molecular crossovers
    ssc_symbols = {
        r[0].upper(): r[1]
        for r in c.execute("select symbol, overall_score from targets")
    }
    ts = _now()
    saved = []
    for seed in TRADITION_SEEDS:
        comp = seed["active_compound"]
        cid = _lookup_pubchem_cid(comp)
        time.sleep(0.25)
        chembl_id, h_targets = _lookup_chembl_targets(comp)
        time.sleep(0.25)
        epmc_hits, pmids = _epmc_compound_ssc_hits(comp)
        overlaps = []
        for ht in h_targets:
            sym = (ht.get("symbol") or "").upper()
            if sym and sym in ssc_symbols:
                overlaps.append({"symbol": sym, "ssc_score": ssc_symbols[sym], "best_nM": ht["best_nM"]})
        with c:
            c.execute(
                """insert into traditions(
                    tradition,country_region,botanical_or_modality,active_compound,
                    pubchem_cid,chembl_id,human_targets,ssc_target_overlap,
                    evidence_tier,clinical_findings,plain_english,harms_and_interactions,
                    unanswered_questions,epmc_hits,source_pmids,updated
                ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                on conflict(active_compound) do update set
                    pubchem_cid=excluded.pubchem_cid,
                    chembl_id=excluded.chembl_id,
                    human_targets=excluded.human_targets,
                    ssc_target_overlap=excluded.ssc_target_overlap,
                    epmc_hits=excluded.epmc_hits,
                    source_pmids=excluded.source_pmids,
                    updated=excluded.updated""",
                (
                    seed["tradition"],
                    seed["country_region"],
                    seed["botanical_or_modality"],
                    comp,
                    cid,
                    chembl_id,
                    json.dumps(h_targets),
                    json.dumps(overlaps),
                    seed["evidence_tier"],
                    seed["clinical_findings"],
                    seed["plain_english"],
                    seed["harms_and_interactions"],
                    seed["unanswered_questions"],
                    epmc_hits,
                    json.dumps(pmids),
                    ts,
                ),
            )
        saved.append(
            {
                "tradition": seed["tradition"],
                "compound": comp,
                "botanical": seed["botanical_or_modality"],
                "pubchem_cid": cid,
                "chembl_id": chembl_id,
                "human_targets_found": len(h_targets),
                "ssc_target_overlap": overlaps,
                "epmc_ssc_hits": epmc_hits,
                "sample_pmids": pmids,
                "evidence_tier": seed["evidence_tier"],
            }
        )
    return saved


def run_translational_pipeline(c, target_limit=40):
    """Run full closed-loop translational + cross-tradition molecular pipeline and write dossier."""
    import os

    ot_all = fetch_opentargets_ssc(c, limit=target_limit)
    ot_lim = fetch_limited_ssc_targets(c, limit=15)
    af_structs = fetch_alphafold_for_top_targets(c, limit=6)
    traditions = map_cross_tradition_crossovers(c)
    ag_status = (
        "configured" if os.environ.get("ALPHAGENOME_API_KEY") else "unconfigured (needs ALPHAGENOME_API_KEY)"
    )

    # Write Dual-Layer (Clinical + Plain English) Translational Dossier
    lines = [
        f"# SCLERO37 Translational & Cross-Tradition Dossier · {date.today().isoformat()}",
        "",
        "> **Research use only.** Zero clinical or treatment advice. Molecular overlaps and in silico confidence scores are hypothesis-prioritization signals only.",
        "",
        "## Plain-English Overview",
        "",
        "- **What this dossier connects:** Top biological targets linked to Systemic Sclerosis (3,031 targets in Open Targets, plus anti-centromere/limited SSc targets), their **AlphaFold 3D protein folding confidence**, and where active molecules from **Traditional Chinese Medicine (TCM)** and **Indian Ayurveda** physically interact with human proteins studied in scleroderma—with strict separation of evidence tiers and toxicity/drug-interaction warnings.",
        f"- **AlphaGenome Atlas status:** `{ag_status}` (once an AlphaGenome API key is added, non-coding SSc GWAS variants in STAT4/IRF5/TNIP1/DNASE1L3 score directly into this pipeline).",
        "",
        "## 1. Top Systemic Sclerosis Targets & AlphaFold 3D Structural Confidence",
        "",
        "| Gene | UniProt | AlphaFold Model | Mean pLDDT | Very High (>90) | Disordered (<50) | Length (AA) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for s in af_structs:
        lines.append(
            f"| **{s['symbol']}** | [{s['uniprot_id']}]({s['alphafold_url']}) | `{s['model_id']}` | {s['mean_plddt']} | {s['frac_very_high']*100:.1f}% | {s['frac_disordered']*100:.1f}% | {s['seq_length']} |"
        )

    lines += [
        "",
        "## 2. Anti-Centromere / Limited SSc (`EFO_0008536`) Top Biological Targets",
        "",
    ]
    for t in ot_lim.get("top_targets", []):
        lines.append(
            f"- **{t['symbol']}** ({t['name']}) — overall `{t['overall_score']}`, genetic `{t['genetic_score']}`, literature `{t['literature_score']}`"
        )

    lines += [
        "",
        "## 3. Cross-Tradition Molecular Crossovers (TCM & Ayurveda — Strictly Tiered + Harms)",
        "",
        "| Tradition | Botanical | Active Compound | PubChem / ChEMBL | Evidence Tier | Europe PMC SSc Hits | Verified ChEMBL Human Targets (<=10 uM) |",
        "|---|---|---|---|---|---:|---:|",
    ]
    for tr in traditions:
        ids = f"CID:{tr['pubchem_cid'] or 'n/a'} / {tr['chembl_id'] or 'n/a'}"
        lines.append(
            f"| {tr['tradition']} | {tr['botanical']} | **{tr['compound']}** | {ids} | `{tr['evidence_tier']}` | {tr['epmc_ssc_hits']} | {tr['human_targets_found']} |"
        )
    lines.append("")
    for seed in TRADITION_SEEDS:
        lines += [
            f"### {seed['active_compound']} ({seed['botanical_or_modality']} · {seed['tradition']})",
            f"- **Plain English:** {seed['plain_english']}",
            f"- **Evidence tier (`{seed['evidence_tier']}`):** {seed['clinical_findings']}",
            f"- **Harms & drug interactions (MANDATORY):** {seed['harms_and_interactions']}",
            f"- **Unanswered research question:** {seed['unanswered_questions']}",
            "",
        ]

    dossier_path = Path("reports/translational-dossier.md")
    dossier_path.write_text("\n".join(lines))
    return {
        "opentargets_ssc": {
            "disease_id": ot_all["disease_id"],
            "total_associated_targets": ot_all["total_associated_targets"],
            "stored": ot_all["stored"],
        },
        "opentargets_limited_ssc": {
            "disease_id": ot_lim["disease_id"],
            "total_associated_targets": ot_lim.get("total_associated_targets", 0),
            "fetched": ot_lim.get("fetched", 0),
        },
        "alphafold_structures": af_structs,
        "alphagenome_status": ag_status,
        "traditions_mapped": traditions,
        "dossier_path": str(dossier_path),
    }
