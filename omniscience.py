import json
import math
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

UA = {"User-Agent": "Mozilla/5.0 (compatible; SCLERO37-research/1.0)"}

FAERS_DRUGS = [
    ("NIFEDIPINE", "Step 1 CCB"),
    ("SILDENAFIL", "Step 2 PDE-5i"),
    ("TADALAFIL", "Step 2 PDE-5i (Cialis)"),
    ("BOSENTAN", "Step 3 ERA"),
    ("NINTEDANIB", "Multi-Kinase Antifibrotic"),
    ("ATORVASTATIN", "Repurposed Endothelial"),
]

CORE_NETWORK_GENES = [
    "EDNRA",
    "EDNRB",
    "PDGFRB",
    "PDGFRA",
    "KDR",
    "FGFR1",
    "FGFR2",
    "ROCK2",
    "JAK1",
    "TYK2",
    "PDE5A",
    "CACNA1C",
    "TGFBR1",
    "IL6R",
    "STAT4",
]

GTEX_GENES = [
    "EDNRA",
    "EDNRB",
    "PDGFRB",
    "PDGFRA",
    "KDR",
    "FGFR2",
    "ROCK2",
    "JAK1",
    "TYK2",
    "PDE5A",
    "CACNA1C",
    "STAT4",
]

GTEX_TISSUES = [
    ("Artery_Tibial", "artery_tpm"),
    ("Lung", "lung_tpm"),
    ("Skin_Sun_Exposed_Lower_leg", "skin_tpm"),
    ("Esophagus_Mucosa", "esophagus_tpm"),
    ("Heart_Left_Ventricle", "heart_tpm"),
    ("Liver", "liver_tpm"),
]

REPURPOSING_CANDIDATES = [
    {
        "drug": "Belumosudil",
        "target": "ROCK2",
        "drug_class": "Selective ROCK2 Kinase Inhibitor",
        "approved_for": "Fibrotic Chronic GVHD (FDA approved)",
        "rationale": "ROCK2 drives both myofibroblast fibrosis AND RhoA/ROCK blood-vessel constriction (Raynaud's/vasculopathy) — directly bridging both halves of SSc.",
    },
    {
        "drug": "Deucravacitinib",
        "target": "TYK2",
        "drug_class": "Allosteric TYK2 Inhibitor",
        "approved_for": "Plaque Psoriasis (FDA/EMA approved)",
        "rationale": "Blocks Type I Interferon & IL-12/23 immune axis implicated in SSc GWAS (STAT4/IRF5/TYK2) without broad pan-JAK toxicity.",
    },
    {
        "drug": "Aprocitentan",
        "target": "EDNRA / EDNRB",
        "drug_class": "Next-Gen Dual Endothelin Antagonist",
        "approved_for": "Resistant Hypertension (FDA 2024)",
        "rationale": "Hits our #1 & #2 SSc vascular genes (EDNRA/EDNRB) with potentially cleaner hepatotoxicity profile than bosentan — virtually untested in SSc DUs.",
    },
    {
        "drug": "Baricitinib",
        "target": "JAK1 / JAK2",
        "drug_class": "JAK1/2 Kinase Inhibitor",
        "approved_for": "Rheumatoid Arthritis / Alopecia",
        "rationale": "Small SSc studies flagged JAK inhibitors in 2023 SLR (PMID 37335850) for digital ulcers & skin fibrosis; requires safety/thrombosis scrutiny.",
    },
    {
        "drug": "Riociguat",
        "target": "GUCY1A1 (sGC)",
        "drug_class": "Soluble Guanylate Cyclase Stimulator",
        "approved_for": "PAH / CTEPH",
        "rationale": "Directly stimulates cGMP independent of nitric oxide (same pathway as sildenafil/tadalafil); tested in RISE-SSc with mixed skin results but vascular/PAH relevance.",
    },
    {
        "drug": "Atorvastatin",
        "target": "HMGCR (Endothelial)",
        "drug_class": "Statin (Endothelial Modulator)",
        "approved_for": "Cardiovascular Prevention",
        "rationale": "Low-cost approved medicine showing positive digital ulcer signals in small RCTs (PMID 23554239, PMID 37335850) — major gap for a definitive primary-prevention RCT.",
    },
    {
        "drug": "Nintedanib",
        "target": "PDGFRB / PDGFRA / FGFR / KDR",
        "drug_class": "Triple Angiokinase Inhibitor",
        "approved_for": "SSc-ILD / IPF (Approved)",
        "rationale": "Anchor benchmark hitting 4 of our top 6 AlphaFold SSc kinase targets simultaneously; slows FVC lung decline (SENSCIS).",
    },
    {
        "drug": "Pirfenidone",
        "target": "TGF-beta / Fibrosis",
        "drug_class": "Antifibrotic",
        "approved_for": "Idiopathic Pulmonary Fibrosis",
        "rationale": "Anti-TGF-beta/collagen fibrosis modulator evaluated in SSc-ILD (SLS III) with GI/photosensitivity limits.",
    },
]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _get_json(url, data=None, headers=None, timeout=25):
    hdrs = dict(UA)
    if headers:
        hdrs.update(headers)
    req = Request(url, data=data, headers=hdrs)
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(12_000_000))


def fetch_faers_safety(c):
    """Query openFDA FAERS real-world pharmacovigilance profiles for SSc vascular & antifibrotic drugs."""
    ts = _now()
    saved = []
    for drug, role in FAERS_DRUGS:
        try:
            time.sleep(0.3)
            # Top reactions globally
            u_top = "https://api.fda.gov/drug/event.json?" + urlencode(
                {
                    "search": f'patient.drug.openfda.generic_name:"{drug}"',
                    "count": "patient.reaction.reactionmeddrapt.exact",
                    "limit": 8,
                }
            )
            d_top = _get_json(u_top)
            top_rx = d_top.get("results") or []

            # Total FAERS report count for drug
            u_cnt = "https://api.fda.gov/drug/event.json?" + urlencode(
                {"search": f'patient.drug.openfda.generic_name:"{drug}"', "limit": 1}
            )
            total_reports = int((_get_json(u_cnt).get("meta") or {}).get("results", {}).get("total") or 0)

            # SSc-specific FAERS report count
            ssc_reports = 0
            try:
                u_ssc = "https://api.fda.gov/drug/event.json?" + urlencode(
                    {
                        "search": f'patient.drug.openfda.generic_name:"{drug}" AND patient.drug.drugindication:("SYSTEMIC SCLEROSIS" OR "SCLERODERMA" OR "RAYNAUD")',
                        "limit": 1,
                    }
                )
                ssc_reports = int((_get_json(u_ssc).get("meta") or {}).get("results", {}).get("total") or 0)
            except HTTPError:
                ssc_reports = 0

            with c:
                c.execute(
                    """insert or replace into faers_safety(
                        drug, role_label, total_reports, ssc_reports, top_reactions, source_url, updated
                    ) values(?,?,?,?,?,?,?)""",
                    (
                        drug,
                        role,
                        total_reports,
                        ssc_reports,
                        json.dumps(top_rx),
                        "https://open.fda.gov/apis/drug/event/",
                        ts,
                    ),
                )
            saved.append(
                {
                    "drug": drug,
                    "total_reports": total_reports,
                    "ssc_reports": ssc_reports,
                    "top3": [r["term"] for r in top_rx[:3]],
                }
            )
        except (HTTPError, OSError, ValueError) as exc:
            print(f"FAERS skip {drug}: {type(exc).__name__}", flush=True)
    return saved


def fetch_reactome_pathways(c):
    """Run live Reactome biological pathway enrichment on our Open Targets SSc + kinome gene set."""
    ot_syms = [r[0] for r in c.execute("select symbol from targets order by overall_score desc limit 30")]
    genes = sorted(set(ot_syms + CORE_NETWORK_GENES))
    body = "\n".join(genes).encode("utf-8")
    data = _get_json(
        "https://reactome.org/AnalysisService/identifiers/projection?pageSize=15&page=1",
        data=body,
        headers={"Content-Type": "text/plain", "Accept": "application/json"},
    )
    ts = _now()
    saved = []
    with c:
        c.execute("delete from pathway_enrichment")
        for p in (data.get("pathways") or [])[:15]:
            ent = p.get("entities") or {}
            rec = {
                "st_id": p["stId"],
                "name": p["name"],
                "found": int(ent.get("found") or 0),
                "total": int(ent.get("total") or 0),
                "p_value": float(ent.get("pValue") or 1.0),
                "fdr": float(ent.get("fdr") or 1.0),
                "url": f"https://reactome.org/content/detail/{p['stId']}",
            }
            c.execute(
                """insert or replace into pathway_enrichment(
                    st_id, name, found_genes, total_genes, p_value, fdr, source_url, updated
                ) values(?,?,?,?,?,?,?,?)""",
                (
                    rec["st_id"],
                    rec["name"],
                    rec["found"],
                    rec["total"],
                    rec["p_value"],
                    rec["fdr"],
                    rec["url"],
                    ts,
                ),
            )
            saved.append(rec)
    return {"genes_submitted": len(genes), "pathways_stored": len(saved), "top5": saved[:5]}


def fetch_string_ppi(c):
    """Fetch real human protein-protein interaction edges from STRING DB."""
    url = "https://string-db.org/api/json/network?" + urlencode(
        {"identifiers": "\r".join(CORE_NETWORK_GENES), "species": 9606, "required_score": 400}
    )
    edges = _get_json(url)
    ts = _now()
    seen = set()
    saved = []
    with c:
        c.execute("delete from ppi_edges")
        for e in edges:
            a, b = sorted((e["preferredName_A"], e["preferredName_B"]))
            if (a, b) in seen:
                continue
            seen.add((a, b))
            sc = round(float(e.get("score") or 0.0), 3)
            c.execute(
                "insert or replace into ppi_edges(gene_a, gene_b, score, source, updated) values(?,?,?,?,?)",
                (a, b, sc, "https://string-db.org/", ts),
            )
            saved.append({"a": a, "b": b, "score": sc})
    return {"nodes": len(CORE_NETWORK_GENES), "edges": len(saved), "top_edges": sorted(saved, key=lambda x: -x["score"])[:8]}


def fetch_gtex_tissues(c):
    """Fetch GTEx v8 median tissue RNA expression (TPM) across SSc-relevant organs."""
    ts = _now()
    saved = []
    for sym in GTEX_GENES:
        try:
            time.sleep(0.25)
            g_url = "https://gtexportal.org/api/v2/reference/gene?" + urlencode({"geneId": sym})
            g_hits = _get_json(g_url).get("data") or []
            if not g_hits:
                continue
            exact = next((x for x in g_hits if (x.get("geneSymbol") or "").upper() == sym.upper()), g_hits[0])
            gid = exact["gencodeId"]
            e_url = "https://gtexportal.org/api/v2/expression/medianGeneExpression?" + urlencode(
                {"gencodeId": gid, "datasetId": "gtex_v8"}
            )
            rows = _get_json(e_url).get("data") or []
            tmap = {r["tissueSiteDetailId"]: round(float(r.get("median") or 0.0), 1) for r in rows}
            vals = {col: tmap.get(tid, 0.0) for tid, col in GTEX_TISSUES}
            with c:
                c.execute(
                    """insert or replace into tissue_expression(
                        symbol, gencode_id, artery_tpm, lung_tpm, skin_tpm,
                        esophagus_tpm, heart_tpm, liver_tpm, source_url, updated
                    ) values(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        sym,
                        gid,
                        vals["artery_tpm"],
                        vals["lung_tpm"],
                        vals["skin_tpm"],
                        vals["esophagus_tpm"],
                        vals["heart_tpm"],
                        vals["liver_tpm"],
                        f"https://gtexportal.org/home/gene/{sym}",
                        ts,
                    ),
                )
            saved.append({"symbol": sym, **vals})
        except (HTTPError, OSError, ValueError, KeyError) as exc:
            print(f"GTEx skip {sym}: {type(exc).__name__}", flush=True)
    return saved


def fetch_kinome_repurposing(c):
    """Cross-check approved/repurposable kinase & vascular drugs against live ClinicalTrials.gov SSc trials."""
    ts = _now()
    saved = []
    for cand in REPURPOSING_CANDIDATES:
        try:
            time.sleep(0.35)
            url = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
                {
                    "query.cond": '"systemic sclerosis" OR "scleroderma"',
                    "query.intr": cand["drug"],
                    "pageSize": 20,
                }
            )
            data = _get_json(url)
            studies = data.get("studies") or []
            ncts = []
            active_n = 0
            for st in studies:
                ps = st.get("protocolSection") or {}
                nct = (ps.get("identificationModule") or {}).get("nctId")
                st_val = (ps.get("statusModule") or {}).get("overallStatus") or ""
                if nct:
                    ncts.append(nct)
                if st_val in ("RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING"):
                    active_n += 1
            total_n = len(ncts)
            if total_n == 0:
                opp = "white_space"
            elif total_n <= 2:
                opp = "early_frontier"
            else:
                opp = "established_clinical"
            with c:
                c.execute(
                    """insert or replace into kinome_repurposing(
                        drug, target, drug_class, approved_for, ssc_trials_total,
                        ssc_trials_active, sample_ncts, opportunity_tier, rationale, updated
                    ) values(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        cand["drug"],
                        cand["target"],
                        cand["drug_class"],
                        cand["approved_for"],
                        total_n,
                        active_n,
                        json.dumps(ncts[:6]),
                        opp,
                        cand["rationale"],
                        ts,
                    ),
                )
            saved.append(
                {
                    "drug": cand["drug"],
                    "target": cand["target"],
                    "ssc_trials_total": total_n,
                    "ssc_trials_active": active_n,
                    "opportunity_tier": opp,
                    "sample_ncts": ncts[:4],
                }
            )
        except (HTTPError, OSError, ValueError) as exc:
            print(f"Repurposing skip {cand['drug']}: {type(exc).__name__}", flush=True)
    return saved


FAERS_ENDPOINTS = [
    (
        "Hepatotoxicity / Liver Enzymes",
        '("HEPATIC ENZYME INCREASED" OR "TRANSAMINASES INCREASED" OR "HEPATOTOXICITY" OR "DRUG-INDUCED LIVER INJURY" OR "ALANINE AMINOTRANSFERASE INCREASED")',
    ),
    (
        "Hypotension / Dizziness",
        '("HYPOTENSION" OR "BLOOD PRESSURE DECREASED" OR "DIZZINESS" OR "ORTHOSTATIC HYPOTENSION")',
    ),
    (
        "Peripheral Oedema / Fluid Retention",
        '("OEDEMA PERIPHERAL" OR "PERIPHERAL SWELLING" OR "FLUID RETENTION")',
    ),
    (
        "GI Reflux (GERD) / Diarrhoea",
        '("GASTROOESOPHAGEAL REFLUX DISEASE" OR "DIARRHOEA" OR "NAUSEA")',
    ),
]


def _faers_total(query):
    url = "https://api.fda.gov/drug/event.json?" + urlencode({"search": query, "limit": 1})
    try:
        return int((_get_json(url).get("meta") or {}).get("results", {}).get("total") or 0)
    except HTTPError:
        return 0


def fetch_faers_ror(c):
    """Compute true 2x2 Reporting Odds Ratios (ROR + 95% Woolf CI) across all FAERS reports."""
    ts = _now()
    total_n = _faers_total("receivedate:[20040101 TO 20261231]")
    if total_n <= 0:
        raise RuntimeError("FAERS denominator unavailable")

    ep_totals = {}
    for ep_name, ep_query in FAERS_ENDPOINTS:
        time.sleep(0.25)
        ep_totals[ep_name] = _faers_total(f"patient.reaction.reactionmeddrapt.exact:{ep_query}")

    saved = []
    for drug, _role in FAERS_DRUGS:
        time.sleep(0.25)
        drug_n = _faers_total(f'patient.drug.openfda.generic_name:"{drug}"')
        if drug_n <= 0:
            continue
        for ep_name, ep_query in FAERS_ENDPOINTS:
            time.sleep(0.25)
            a = _faers_total(
                f'patient.drug.openfda.generic_name:"{drug}" AND patient.reaction.reactionmeddrapt.exact:{ep_query}'
            )
            rx_n = ep_totals[ep_name]
            b = max(1, drug_n - a)
            c_cnt = max(1, rx_n - a)
            d = max(1, total_n - drug_n - rx_n + a)
            if a == 0:
                ror, ci_low, ci_high = 0.0, 0.0, 0.0
            else:
                ror = (a * d) / (b * c_cnt)
                se = math.sqrt(1.0 / a + 1.0 / b + 1.0 / c_cnt + 1.0 / d)
                ci_low = math.exp(math.log(ror) - 1.96 * se)
                ci_high = math.exp(math.log(ror) + 1.96 * se)
            flag = "elevated" if (a >= 5 and ci_low > 1.5) else ("mild" if (a >= 5 and ci_low > 1.0) else "not_elevated")
            with c:
                c.execute(
                    """insert or replace into faers_ror(
                        drug, endpoint, a_count, drug_total, total_faers,
                        ror, ci_low, ci_high, signal_flag, updated
                    ) values(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        drug,
                        ep_name,
                        a,
                        drug_n,
                        total_n,
                        round(ror, 2),
                        round(ci_low, 2),
                        round(ci_high, 2),
                        flag,
                        ts,
                    ),
                )
            saved.append(
                {
                    "drug": drug,
                    "endpoint": ep_name,
                    "a": a,
                    "ror": round(ror, 2),
                    "ci_95": [round(ci_low, 2), round(ci_high, 2)],
                    "signal": flag,
                }
            )
    return {"total_faers_n": total_n, "rows": len(saved), "signals": saved}


FAERS_STRATIFIED_DRUGS = ("BOSENTAN", "SILDENAFIL", "TADALAFIL", "NIFEDIPINE", "NINTEDANIB")
FAERS_STRATIFIED_ENDPOINTS = [
    (
        "Hepatotoxicity / Liver Enzymes",
        '("HEPATIC ENZYME INCREASED" OR "TRANSAMINASES INCREASED" OR "HEPATOTOXICITY" OR "DRUG-INDUCED LIVER INJURY" OR "ALANINE AMINOTRANSFERASE INCREASED")',
    ),
    (
        "Death / Fatal Outcome (Channelling Check)",
        '("DEATH")',
    ),
    (
        "Negative Control: Tooth Fracture",
        '("TOOTH FRACTURE")',
    ),
]


def _calc_ror(a, drug_n, rx_n, total_n):
    b = max(1, drug_n - a)
    c_cnt = max(1, rx_n - a)
    d = max(1, total_n - drug_n - rx_n + a)
    if a == 0:
        return 0.0, 0.0, 0.0, "not_elevated"
    ror = (a * d) / (b * c_cnt)
    se = math.sqrt(1.0 / a + 1.0 / b + 1.0 / c_cnt + 1.0 / d)
    ci_low = math.exp(math.log(ror) - 1.96 * se)
    ci_high = math.exp(math.log(ror) + 1.96 * se)
    flag = "elevated" if (a >= 5 and ci_low > 1.5) else ("mild" if (a >= 5 and ci_low > 1.0) else "not_elevated")
    return round(ror, 2), round(ci_low, 2), round(ci_high, 2), flag


def fetch_faers_ror_stratified(c):
    """Indication-stratified 2x2 FAERS ROR (PAH vs Non-PAH) + known negative control (Tooth Fracture)."""
    ts = _now()
    strata = [
        ("all_faers", "receivedate:[20040101 TO 20261231]"),
        (
            "pah_indicated",
            'patient.drug.drugindication:("PULMONARY ARTERIAL HYPERTENSION" OR "PULMONARY HYPERTENSION")',
        ),
        (
            "non_pah",
            'receivedate:[20040101 TO 20261231] AND NOT patient.drug.drugindication:("PULMONARY ARTERIAL HYPERTENSION" OR "PULMONARY HYPERTENSION")',
        ),
    ]
    saved = []
    for s_name, s_filter in strata:
        time.sleep(0.25)
        s_total = _faers_total(s_filter)
        if s_total <= 0:
            continue
        ep_totals = {}
        for ep_name, ep_query in FAERS_STRATIFIED_ENDPOINTS:
            # Negative control only needs all_faers (and non_pah check)
            if ep_name.startswith("Negative Control") and s_name == "pah_indicated":
                continue
            time.sleep(0.25)
            ep_totals[ep_name] = _faers_total(
                f"({s_filter}) AND patient.reaction.reactionmeddrapt.exact:{ep_query}"
            )
        for drug in FAERS_STRATIFIED_DRUGS:
            time.sleep(0.25)
            d_n = _faers_total(
                f'({s_filter}) AND patient.drug.openfda.generic_name:"{drug}"'
            )
            if d_n <= 0:
                continue
            for ep_name, ep_query in FAERS_STRATIFIED_ENDPOINTS:
                if ep_name not in ep_totals:
                    continue
                time.sleep(0.25)
                a = _faers_total(
                    f'({s_filter}) AND patient.drug.openfda.generic_name:"{drug}" AND patient.reaction.reactionmeddrapt.exact:{ep_query}'
                )
                ror, lo, hi, flag = _calc_ror(a, d_n, ep_totals[ep_name], s_total)
                with c:
                    c.execute(
                        """insert or replace into faers_ror_stratified(
                            drug, stratum, endpoint, a_count, drug_total, total_faers,
                            ror, ci_low, ci_high, signal_flag, updated
                        ) values(?,?,?,?,?,?,?,?,?,?,?)""",
                        (drug, s_name, ep_name, a, d_n, s_total, ror, lo, hi, flag, ts),
                    )
                saved.append(
                    {
                        "drug": drug,
                        "stratum": s_name,
                        "endpoint": ep_name,
                        "a": a,
                        "drug_total": d_n,
                        "ror": ror,
                        "ci_95": [lo, hi],
                        "signal": flag,
                    }
                )
    return {"rows": len(saved), "signals": saved}


def run_all_omniscience(c):
    """Execute all live multi-omic & pharmacovigilance engines and return unified summary."""
    faers = fetch_faers_safety(c)
    faers_ror = fetch_faers_ror(c)
    faers_strat = fetch_faers_ror_stratified(c)
    reactome = fetch_reactome_pathways(c)
    ppi = fetch_string_ppi(c)
    gtex = fetch_gtex_tissues(c)
    kinome = fetch_kinome_repurposing(c)
    return {
        "faers_drugs": len(faers),
        "faers_ror_rows": faers_ror["rows"],
        "faers_stratified_rows": faers_strat["rows"],
        "reactome": reactome,
        "string_ppi": ppi,
        "gtex_genes": len(gtex),
        "kinome_repurposing": kinome,
    }
