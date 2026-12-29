import hashlib
import re
import base64
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import counting
from breakthroughs import COCRYSTAL_COMPLEXES, REGIONAL_SILOS
from meta import compute_sclero_meta_analyses


def _safe_json(raw, default):
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


# The timer-driven checks as scheduled in CircleBot. Their run state lives in the
# scheduler, not in the database, so this list is kept by hand. Entries with a
# loop name must match scripts/loops/README.md; tests/governance_gate.py compares them.
SCHEDULED_CHECKS = [
    {"loop": "sclero-eval-gate", "name": "Test suite", "when": "Daily, 06:30",
     "what": "Runs the offline checks. It reports only when one fails."},
    {"loop": "sclero-daily-research-tick", "name": "Daily monitor", "when": "Daily, 07:00",
     "what": "Compares today's counts with yesterday's and re-exports the audit record. It adds no papers."},
    {"loop": "sclero-adversarial-pair", "name": "Second-reader pairing", "when": "Daily, 08:00",
     "what": "Sends one paper that has a single AI reading to a different model family for a critical second reading."},
    {"loop": "sclero-retraction-watch", "name": "Retraction watch", "when": "Mondays, 07:00",
     "what": "Rechecks every stored paper against Europe PMC for retractions and corrections."},
    {"loop": "sclero-frontier-sweep", "name": "New-paper sweep", "when": "Tuesdays and Fridays, 07:00", "intake": True,
     "what": "Reruns the logged searches, capped at ten records per track. It pauses itself while the review backlog is too large."},
    {"loop": "sclero-data-layer-refresh", "name": "Safety and trial data refresh", "when": "Sundays, 05:00",
     "what": "Recomputes FDA adverse-event signals and unpublished-trial status, and reports what changed."},
    {"loop": "sclero-verdict-nudge", "name": "Sign-off reminder", "when": "Fridays, 16:00",
     "what": "Lists the oldest unverified papers and open model disagreements for the maintainer."},
    # Not a CircleBot loop: the macOS LaunchAgent uk.sclero37.daily (Daily.command).
    {"loop": None, "name": "Daily backup and literature run", "when": "Daily, 09:15", "intake": True,
     "what": "Backs up the database every day. When intake is on it also reruns the review searches, adds new records to the screening queue, and has an on-device model draft a reading of one paper."},
]


def _utc_label(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %H:%M UTC")
    except (TypeError, ValueError):
        return None


def build_checks(c):
    """Accountability numbers for the Checks & Sign-off view.

    Read from the same tables and the same governance.py functions that write
    docs/governance.json and docs/known-issues.json, so the page cannot state a
    figure those files do not. Each block degrades to None on a database that
    lacks the table, such as the scratch database the tests build.
    """
    import governance

    out = {"scheduled": SCHEDULED_CHECKS, "evals": None, "chain": None,
           "provenance": None, "registrations": [], "issues": None, "intake_paused": None}
    flag = Path(__file__).resolve().parent / "state" / "intake-paused"
    if flag.is_file():
        # First line of the flag file is the date the pause began.
        out["intake_paused"] = {"since": (flag.read_text().strip().splitlines() or [""])[0][:10]}
    try:
        last = c.execute(
            "select created, passed, total from eval_runs where suite='offline' order by id desc limit 1"
        ).fetchone()
        if last:
            runs, failed, first = c.execute(
                "select count(*), coalesce(sum(passed < total), 0), min(created) "
                "from eval_runs where suite='offline'"
            ).fetchone()
            out["evals"] = {"passed": last[1], "total": last[2], "at": _utc_label(last[0]),
                            "runs": runs, "runs_with_failures": failed,
                            "first": (_utc_label(first) or "")[:11]}
    except sqlite3.Error:
        pass
    try:
        chain = governance.verify_chain(c)
        out["chain"] = {"entries": chain["entries"], "intact": chain["intact"]}
        summary, _rows = governance.provenance_summary(c)
        out["provenance"] = {"claims": summary["claims"],
                             "fully_traceable": summary["fully_traceable"],
                             "by_link": summary["by_link"]}
        out["registrations"] = [
            {"registry": r[0], "identifier": r[1], "scope": r[2], "status": r[3], "note": r[5]}
            for r in governance.registration_report(c)
        ]
    except sqlite3.Error:
        pass
    try:
        counts = dict(c.execute("select status, count(*) from known_issues group by status").fetchall())
        if counts:
            rank = "case severity when 'critical' then 0 when 'high' then 1 when 'medium' then 2 else 3 end"
            out["issues"] = {
                "counts": counts,
                "open": [
                    {"title": r[0], "severity": r[1]}
                    for r in c.execute(
                        f"select title, severity from known_issues where status='open' order by {rank}, slug"
                    ).fetchall()
                ],
            }
    except sqlite3.Error:
        pass
    return out


def build_workbench_data(c, g):
    """Export a clean declarative A2UI-style JSON payload directly from SQLite."""
    stats = {
        "docs": c.execute("select count(*) from docs").fetchone()[0],
        "xml": c.execute("select count(body) from docs").fetchone()[0],
        "edges": c.execute("select count(*) from edges").fetchone()[0],
        "targets": c.execute("select count(*) from targets").fetchone()[0],
        "alphafold": c.execute("select count(*) from protein_structures").fetchone()[0],
        "traditions": c.execute("select count(*) from traditions").fetchone()[0],
        "trials": c.execute("select count(*) from trial_audit").fetchone()[0],
        "pub_bias": c.execute("select count(*) from trial_audit where publication_bias_flag=1").fetchone()[0],
        "completed_trials": c.execute("select count(*) from trial_audit where status='COMPLETED'").fetchone()[0],
        "frontier_reviews": c.execute("select count(*) from model_reviews").fetchone()[0],
        "verdicts": c.execute("select count(*) from verdict").fetchone()[0],
        "owner_triage": c.execute("select count(*) from owner_triage").fetchone()[0],
    }

    tracks = [
        {"id": r[0], "label": r[0].replace("_", " ").title(), "count": r[1]}
        for r in c.execute(
            "select track, count(*) from doc_tracks group by track order by count(*) desc"
        ).fetchall()
    ]

    # Country counts from trial_audit
    country_counts = {}
    for (raw_c,) in c.execute("select countries from trial_audit"):
        for country in _safe_json(raw_c, []):
            country_counts[country] = country_counts.get(country, 0) + 1
    top_countries = [
        {"country": k, "count": v}
        for k, v in sorted(country_counts.items(), key=lambda x: -x[1])[:10]
    ]

    # AlphaFold structures joined with Open Targets scores & drugs
    alphafold = []
    for r in c.execute(
        """select p.gene_symbol, p.uniprot_id, p.model_id, p.mean_plddt,
                  p.frac_very_high, p.frac_disordered, p.seq_length, p.alphafold_url,
                  t.name, t.overall_score, t.literature_score, t.known_drugs,
                  t.id, t.disease_id
           from protein_structures p
           left join targets t on t.symbol = p.gene_symbol
           order by coalesce(t.overall_score, 0) desc, p.mean_plddt desc"""
    ).fetchall():
        mid = r[2] or f"AF-{r[1]}-F1"
        ens_id = r[12] or ""
        dis_id = r[13] or "MONDO_0005100"
        alphafold.append(
            {
                "symbol": r[0],
                "uniprot": r[1],
                "model_id": mid,
                "plddt": r[3],
                "very_high": round((r[4] or 0) * 100, 1),
                "disordered": round((r[5] or 0) * 100, 1),
                "mid": round(max(0.0, 100.0 - (r[4] or 0) * 100 - (r[5] or 0) * 100), 1),
                "length": r[6],
                "url": f"https://alphafold.ebi.ac.uk/entry/{mid}",
                "uniprot_url": f"https://www.uniprot.org/uniprotkb/{r[1]}/entry",
                "ensembl_id": ens_id,
                "target_url": f"https://platform.opentargets.org/target/{ens_id}" if ens_id else "",
                "evidence_url": f"https://platform.opentargets.org/evidence/{ens_id}/{dis_id}" if ens_id else "",
                "name": r[8] or r[0],
                "ssc_score": r[9] or 0.0,
                "lit_score": r[10] or 0.0,
                "drugs": [d.get("name") for d in _safe_json(r[11], [])[:5]],
            }
        )

    # Top targets (even without AlphaFold fetched yet)
    top_targets = [
        {
            "ensembl_id": r[0],
            "symbol": r[1],
            "name": r[2],
            "disease_id": r[3],
            "score": r[4],
            "lit": r[5],
            "drugs": [d.get("name") for d in _safe_json(r[6], [])[:4]],
            "target_url": f"https://platform.opentargets.org/target/{r[0]}" if r[0] else "",
            "evidence_url": f"https://platform.opentargets.org/evidence/{r[0]}/{r[3]}" if (r[0] and r[3]) else "",
        }
        for r in c.execute(
            "select id, symbol, name, disease_id, overall_score, literature_score, known_drugs from targets order by overall_score desc limit 16"
        ).fetchall()
    ]

    # Cross-tradition TCM & Ayurveda
    traditions = [
        {
            "tradition": r[0],
            "region": r[1],
            "botanical": r[2],
            "compound": r[3],
            "cid": r[4] or "n/a",
            "chembl": r[5] or "n/a",
            "targets_n": len(_safe_json(r[6], [])),
            "tier": r[7],
            "clinical": r[8],
            "plain": r[9],
            "harms": r[10],
            "unanswered": r[11],
            "epmc_hits": r[12] or 0,
            "pmids": _safe_json(r[13], []),
        }
        for r in c.execute(
            """select tradition, country_region, botanical_or_modality, active_compound,
                      pubchem_cid, chembl_id, human_targets, evidence_tier,
                      clinical_findings, plain_english, harms_and_interactions,
                      unanswered_questions, epmc_hits, source_pmids
               from traditions order by epmc_hits desc"""
        ).fetchall()
    ]

    # Unpublished completed trials
    pub_bias_trials = [
        {
            "nct": r[0],
            "title": r[1],
            "completed": r[2],
            "enrollment": r[3] or 0,
            "countries": _safe_json(r[4], [])[:3],
            "url": r[5],
        }
        for r in c.execute(
            """select nct_id, title, completion_date, enrollment, countries, source_url
               from trial_audit where publication_bias_flag=1
               order by completion_date desc limit 15"""
        ).fetchall()
    ]

    # Verified human verdict PMIDs (Rule 5: claim-level adjudication gating)
    verified_pmids = {
        str(r[0])
        for r in c.execute(
            "select distinct d.pmid from verdict v join docs d on d.id=v.doc"
        ).fetchall()
    }

    # Papers (latest + highest cited + frontier reviews)
    mrev_map = {}
    for r in c.execute(
        """select doc, provider, model, pass_kind, roles, audit, plain_english, tripod, day
           from model_reviews order by id desc"""
    ).fetchall():
        mrev_map.setdefault(r[0], []).append(
            {
                "provider": r[1],
                "model": r[2],
                "pass_kind": r[3],
                "roles": _safe_json(r[4], {}),
                "audit": _safe_json(r[5], {}),
                "plain_english": _safe_json(r[6], None),
                "tripod": _safe_json(r[7], None),
                "day": r[8],
            }
        )

    tracks_by_doc = {}
    for doc_id, trk in c.execute("select doc, track from doc_tracks"):
        tracks_by_doc.setdefault(doc_id, []).append(trk)

    papers = []
    for r in c.execute(
        """select d.id, d.pmid, d.title, d.abstract, d.body is not null, d.metadata, q.status
           from docs d join queue q on d.id=q.doc
           order by (d.id in (select doc from model_reviews)) desc,
                    cast(coalesce(json_extract(d.metadata,'$.citedByCount'),0) as integer) desc,
                    d.id desc"""
    ).fetchall():
        meta = _safe_json(r[5], {})
        revs = mrev_map.get(r[0], [])
        top_rev = revs[0] if revs else None
        pid_str = str(r[1])
        papers.append(
            {
                "pmid": pid_str,
                "year": str(meta.get("pubYear") or ""),
                "cites": int(meta.get("citedByCount") or 0),
                "journal": (meta.get("journalInfo") or {}).get("journal", {}).get("title", ""),
                "title": r[2],
                "abstract": r[3] or "",
                "has_xml": bool(r[4]),
                "status": r[6],
                "adjudication": "verified" if pid_str in verified_pmids else "unverified",
                "tracks": tracks_by_doc.get(r[0], []),
                "frontier": bool(top_rev),
                "tripod": top_rev["tripod"] if top_rev else None,
                "plain": top_rev["plain_english"] if top_rev else None,
                "roles": top_rev["roles"] if top_rev else None,
                "reviews": [
                    {
                        "provider": rv["provider"],
                        "model": rv["model"],
                        "pass_kind": rv["pass_kind"],
                        "day": rv["day"],
                        "tripod": rv["tripod"],
                        "plain": rv["plain_english"],
                        "roles": rv["roles"],
                    }
                    for rv in revs
                ],
            }
        )

    # Verified Forest / Effect-Size benchmarks (grounded in our local SQLite PMIDs!)
    effect_benchmarks = [
        {
            "id": "rapids1",
            "label": "Bosentan vs Placebo (RAPIDS-1, n=122)",
            "pmid": "15593188",
            "domain": "Prevent NEW Ulcers",
            "metric": "-48% new DUs (p=0.0083)",
            "magnitude": 48,
            "direction": "benefit",
            "note": "Strongest in patients entering WITH active ulcers; zero effect on healing existing ulcers; liver enzymes >3x ULN.",
        },
        {
            "id": "phat2025",
            "label": "Bosentan vs Nifedipine (Vietnam RCT, n=70)",
            "pmid": "36278776",
            "domain": "Prevent NEW Ulcers",
            "metric": "-58% new DUs (p<0.05) · NO Raynaud's gain",
            "magnitude": 58,
            "direction": "caution",
            "note": "Small 16-week RCT (~23 on nifedipine); blinding, nifedipine dose & liver safety omitted from abstract.",
        },
        {
            "id": "rapids2",
            "label": "Bosentan vs Placebo (RAPIDS-2, n=188)",
            "pmid": "20805294",
            "domain": "Prevent NEW Ulcers",
            "metric": "-30% new DUs (p=0.04)",
            "magnitude": 30,
            "direction": "benefit",
            "note": "41-centre double-blind RCT (full-text XML in DB). Zero benefit on ulcer healing, pain, or hand disability.",
        },
        {
            "id": "thompson",
            "label": "Nifedipine vs Placebo (Meta-analysis, 5 RCTs)",
            "pmid": "11508437",
            "domain": "Raynaud's Attacks",
            "metric": "-10.21 attacks/2wk · ~35% less severe",
            "magnitude": 35,
            "direction": "benefit",
            "note": "First-line under EULAR & NHS England; inexpensive, reversible, no monthly liver monitoring.",
        },
        {
            "id": "tingey_pde5",
            "label": "PDE-5 Inhibitors (Tingey 31-RCT Meta, n=1,989)",
            "pmid": "23554239",
            "domain": "Heal Active Ulcers",
            "metric": "RR 3.28 ulcer healing (p=0.01)",
            "magnitude": 65,
            "direction": "benefit",
            "note": "Strongest pooled oral evidence for healing active digital ulcers (sildenafil/tadalafil); Step 2 under NHS.",
        },
        {
            "id": "schiopu_tad",
            "label": "Tadalafil 20mg Alone (Schiopu RCT, n=39)",
            "pmid": "19755613",
            "domain": "Raynaud's Attacks",
            "metric": "Null vs placebo (high placebo effect)",
            "magnitude": 4,
            "direction": "null",
            "note": "Fixed-dose tadalafil alone did not beat placebo on RCS in 4-week crossover; supports stepwise care.",
        },
        {
            "id": "nguyen_bos",
            "label": "Bosentan WITHOUT Ulcers (Nguyen RCT, n=17)",
            "pmid": "20040526",
            "domain": "Ulcer-Free Raynaud's",
            "metric": "Null for RP frequency/severity",
            "magnitude": 3,
            "direction": "null",
            "note": "Directly confirms bosentan does NOT improve Raynaud's attacks in ulcer-free SSc patients.",
        },
        {
            "id": "cap_auc",
            "label": "CAP NVC Model (n=623, Bootstrap Validated)",
            "pmid": "27111549",
            "domain": "DU Prediction (AUC)",
            "metric": "AUC 0.738 -> 0.633 bootstrap (4.1% no-DU risk)",
            "magnitude": 27,
            "direction": "caution",
            "note": "Full-text XML revealed unblinded DU assessors and baseline-only NVC; ulcer-free 6-month risk only 4.1%.",
        },
    ]

    # Evidence Heatmap Matrix (Treatments x Clinical Endpoints)
    matrix_rows = [
        {
            "agent": "Nifedipine (CCB)",
            "line": "Step 1 · First-line",
            "raynaud": {"level": "strong", "text": "Proven (-35% severity)"},
            "new_du": {"level": "mod", "text": "Indirect (spasm control)"},
            "heal_du": {"level": "none", "text": "Not proven"},
            "hand": {"level": "unknown", "text": "Limited data"},
            "safety": {"level": "good", "text": "Low burden (headache/GERD)"},
            "pmids": ["11508437", "27941129", "36278776"],
            "plain": "Standard reversible first-line blood-vessel relaxer for Raynaud's phenomenon. No monthly liver blood tests required.",
        },
        {
            "agent": "Sildenafil / Tadalafil (PDE-5i)",
            "line": "Step 2 · Escalation",
            "raynaud": {"level": "mod", "text": "Mixed single / + pooled"},
            "new_du": {"level": "mod", "text": "Lower active DU counts"},
            "heal_du": {"level": "strong", "text": "RR 3.28 (p=0.01)"},
            "hand": {"level": "mod", "text": "Secondary gains"},
            "safety": {"level": "good", "text": "No LFTs · Unsafe w/ nitrates"},
            "pmids": ["25995322", "19755613", "23554239"],
            "plain": "Boosts nitric-oxide vessel relaxation. Best oral evidence for healing active digital ulcers; avoid stacking with nifedipine without doctor clearance.",
        },
        {
            "agent": "Bosentan (ERA · EDNRA/B)",
            "line": "Step 3 · Recurrent DUs / PAH",
            "raynaud": {"level": "none", "text": "Null without ulcers"},
            "new_du": {"level": "strong", "text": "-30% to -48% new DUs"},
            "heal_du": {"level": "none", "text": "Zero healing benefit"},
            "hand": {"level": "mod", "text": "SHAQ gain in RAPIDS-1"},
            "safety": {"level": "warn", "text": "Monthly LFTs · Teratogen"},
            "pmids": ["15593188", "20805294", "20040526", "36278776"],
            "plain": "Blocks endothelin receptors (our #1/#2 SSc genes). Reserved for preventing repeated new ulcers or PAH because it carries liver toxicity risk.",
        },
        {
            "agent": "IV Iloprost (Prostanoid)",
            "line": "Step 4 · Severe / Refractory",
            "raynaud": {"level": "strong", "text": "Proven (hospital IV)"},
            "new_du": {"level": "strong", "text": "Proven (p=0.03)"},
            "heal_du": {"level": "strong", "text": "Proven for severe DUs"},
            "hand": {"level": "mod", "text": "Severe ischemia rescue"},
            "safety": {"level": "warn", "text": "Day-case IV infusion"},
            "pmids": ["7506013", "23554239", "29706243", "37335850"],
            "plain": "Hospital intravenous infusion reserved for stubborn or severe finger ulcers not responding to oral medicines.",
        },
        {
            "agent": "Atorvastatin (Repurposed)",
            "line": "Investigational Signal",
            "raynaud": {"level": "unknown", "text": "Unestablished"},
            "new_du": {"level": "mod", "text": "Positive small RCT"},
            "heal_du": {"level": "mod", "text": "Flagged in 2023 SLR"},
            "hand": {"level": "unknown", "text": "Unknown"},
            "safety": {"level": "good", "text": "Well-known statin profile"},
            "pmids": ["23554239", "37335850"],
            "plain": "Endothelial-protective statin showing unexpected positive signals in small digital ulcer studies; warrants larger confirmation.",
        },
        {
            "agent": "TCM & Ayurveda Bioactives",
            "line": "Research / Molecular Tier",
            "raynaud": {"level": "unknown", "text": "Unproven in blind RCT"},
            "new_du": {"level": "unknown", "text": "No blind SSc DU RCT"},
            "heal_du": {"level": "unknown", "text": "Preclinical fibrosis data"},
            "hand": {"level": "unknown", "text": "Triptolide small mRSS"},
            "safety": {"level": "warn", "text": "Liver/bleeding hazards!"},
            "pmids": ["41614927", "30640987"],
            "plain": "Asiaticoside (Centella), Tanshinone IIA, Curcumin & Withaferin A hit real fibrosis/vascular pathways in labs, but carry real liver/bleeding interactions and lack blinded SSc RCTs.",
        },
    ]

    # Interactive Mind Map Nodes & Links
    mindmap = {
        "nodes": [
            {
                "id": "core",
                "x": 460,
                "y": 250,
                "r": 46,
                "group": "core",
                "label": "Limited SSc\nUlcer Prevention",
                "title": "Core Mission: Prevent First Digital Ulcers & Hand Disability in Limited SSc",
                "plain": "Everything in SCLERO37 connects back to one practical goal: spotting early microvascular changes and understanding which proven therapies, molecular targets, and cross-tradition pathways protect blood vessels before irreversible ulcers or fibrosis occur.",
                "bullets": [
                    f"{stats['docs']} curated papers ({stats['xml']} full-text XML) across 4 active research tracks.",
                    "CAP study (PMID 27111549): ulcer-free patients have only 4.1% 6-month DU risk vs 22.0% with prior ulcers.",
                    "Zero unverified AI promotion: deterministic quote + PMID audits + human verdicts required.",
                ],
                "pmids": ["27111549", "42922009", "27941129"],
                "tab": "all",
            },
            {
                "id": "nvc",
                "x": 200,
                "y": 100,
                "r": 34,
                "group": "nvc",
                "label": "Serial NVC &\nPrediction",
                "title": "Microvascular Imaging & Dynamic Risk Prediction (CAP & 10-Yr Cohort)",
                "plain": "Nailfold videocapillaroscopy (NVC) photographs the tiny blood vessels at the fingernail base. Baseline capillary loss correlates with ulcer risk, but whether repeat serial scans improve prediction beyond ulcer history alone is still an open frontier gap.",
                "bullets": [
                    "CAP study (PMID 27111549, n=623): apparent AUC 0.738 dropped to 0.633 on bootstrap; unblinded assessors; baseline-only NVC.",
                    "10-yr NVC cohort (PMID 42922009, n=84): null for digital ulcers; adjusted mRSS p=0.0291; adjusted DLco null (p=0.0684).",
                    "Frontier gap: blinded, externally validated, dynamic serial-NVC prediction models in pure lcSSc.",
                ],
                "pmids": ["27111549", "42922009"],
                "tab": "nvc_prediction",
            },
            {
                "id": "vascular",
                "x": 720,
                "y": 100,
                "r": 36,
                "group": "vascular",
                "label": "Vascular Drugs\n(Step 1 -> 4)",
                "title": "Nifedipine, PDE-5 Inhibitors, Bosentan & IV Iloprost Evidence Ladder",
                "plain": "Different vascular drugs do different jobs. Nifedipine calms Raynaud's spasms first-line; PDE-5 inhibitors aid active ulcer healing; bosentan prevents NEW recurrent ulcers but fails in ulcer-free Raynaud's and requires monthly liver monitoring.",
                "bullets": [
                    "Nifedipine (PMID 11508437): -10.21 ischemic attacks/2wk, ~35% less severe.",
                    "Bosentan without ulcers (PMID 20040526): null for Raynaud's; RAPIDS-1/2 cut NEW ulcers 30-48% with liver risk.",
                    "PDE-5i meta-analysis (PMID 23554239, n=1,989): RR 3.28 for DU healing (p=0.01); Tadalafil alone (PMID 19755613) null on RP.",
                ],
                "pmids": ["11508437", "15593188", "20805294", "20040526", "25995322", "19755613", "36278776"],
                "tab": "vascular_prevention",
            },
            {
                "id": "targets",
                "x": 740,
                "y": 385,
                "r": 35,
                "group": "targets",
                "label": "SSc Targets &\nAlphaFold 3D",
                "title": "Open Targets (3,031 SSc Genes) + AlphaFold 3D Protein Confidence",
                "plain": "Connecting clinical endpoints to real human biology: Open Targets ranks Endothelin receptors (EDNRA/EDNRB) and PDGF/VEGF/FGF fibrosis-vascular receptors at the top of Systemic Sclerosis, with AlphaFold 3D structures verified (mean pLDDT 71-75).",
                "bullets": [
                    "EDNRA (P25101, pLDDT 74.4) & EDNRB (P24530, pLDDT 75.0) — targets of bosentan/macitentan/aprocitentan.",
                    "PDGFRB (P09619), PDGFRA (P16234), KDR (P35968), FGFR2 (P21802) — fibrosis/angiogenesis axes (nintedanib).",
                    "Anti-centromere / Limited SSc (EFO_0008536) tracked separately; AlphaGenome hook ready once API key is added.",
                ],
                "pmids": ["27941129", "40592721"],
                "tab": "early_interception",
            },
            {
                "id": "traditions",
                "x": 195,
                "y": 385,
                "r": 35,
                "group": "traditions",
                "label": "TCM & Ayurveda\nCrossovers",
                "title": "Chinese Medicine & Ayurvedic Bioactive Molecular Crossovers (Strictly Tiered)",
                "plain": "Separating hype from real pharmacology: 7 botanical compounds mapped via PubChem, ChEMBL, and Europe PMC hit fibrosis & vascular pathways in lab models—with mandatory liver, thyroid, and bleeding interaction warnings.",
                "bullets": [
                    "Shared TCM + Ayurveda: Asiaticoside (Centella, 68 SSc hits) & Curcumin (681 SSc hits, 10 ChEMBL human targets).",
                    "TCM: Tanshinone IIA (Danshen, 66 hits — MAJOR anticoagulant bleeding hazard) & Triptolide (102 hits — SEVERE toxicity hazard).",
                    "Ayurveda: Withaferin A (Ashwagandha, 45 hits — vimentin/fibrosis target, liver/thyroid warning).",
                ],
                "pmids": ["41614927", "30640987"],
                "tab": "cross_tradition",
            },
            {
                "id": "trials",
                "x": 460,
                "y": 445,
                "r": 32,
                "group": "trials",
                "label": "Global Trials &\nHidden Gaps",
                "title": "International Trial Audit: 78% of Completed SSc Trials Lack Posted Results",
                "plain": "Published journals hide negative trials. Our live ClinicalTrials.gov v2 audit across 12+ countries exposed 28 of 36 completed SSc trials (>1 yr old) with zero posted registry results, plus 2 errata on the Phase 3 Tocilizumab trial.",
                "bullets": [
                    f"{stats['pub_bias']} of {stats['completed_trials']} completed SSc trials (>1 yr) have no posted results on ClinicalTrials.gov.",
                    "Retraction sweep audited all stored PMIDs: 0 retracted, 2 published errata flagged on Tocilizumab Phase 3 (PMID 32866440).",
                    "Cohort overlap detector prevents double-counting shared EUSTAR/CAP/Manchester patients.",
                ],
                "pmids": ["32866440", "37335850"],
                "tab": "trials",
            },
        ],
        "edges": [
            ["core", "nvc"],
            ["core", "vascular"],
            ["core", "targets"],
            ["core", "traditions"],
            ["core", "trials"],
            ["vascular", "targets"],
            ["traditions", "targets"],
            ["nvc", "trials"],
            ["vascular", "trials"],
        ],
    }

    structures_3d = [
        {
            "id": r[0],
            "kind": r[1],
            "name": r[2],
            "subtitle": r[3],
            "geom": _safe_json(r[4], {}),
            "meta": _safe_json(r[5], {}),
            "source_url": r[6],
        }
        for r in c.execute(
            "select id, kind, name, subtitle, geometry_json, meta_json, source_url from structures_3d order by kind='molecule', id"
        ).fetchall()
    ]

    suggestions = [
        {
            "slug": r[0],
            "area": r[1],
            "category": r[2],
            "status": r[3],
            "source_tool": r[4],
            "plain": r[5],
            "why": r[6],
            "next_action": r[7],
            "by": r[8],
            "created": r[9],
        }
        for r in c.execute(
            """select slug, area, category, status, source_tool, plain_english,
                      why_it_adds_value, next_action, suggested_by, created
               from research_suggestions
               order by (status='live_ready') desc, id asc"""
        ).fetchall()
    ]

    faers_ror_stratified = [
        {
            "drug": r[0],
            "stratum": r[1],
            "endpoint": r[2],
            "a": r[3],
            "drug_total": r[4],
            "total_faers": r[5],
            "ror": r[6],
            "ci_low": r[7],
            "ci_high": r[8],
            "signal": r[9],
        }
        for r in c.execute(
            """select drug, stratum, endpoint, a_count, drug_total, total_faers,
                      ror, ci_low, ci_high, signal_flag
               from faers_ror_stratified order by endpoint, drug, stratum"""
        ).fetchall()
    ]

    pathways = [
        {
            "id": r[0],
            "name": r[1],
            "found": r[2],
            "total": r[3],
            "fdr": r[4],
            "url": r[5],
        }
        for r in c.execute(
            "select st_id, name, found_genes, total_genes, fdr, source_url from pathway_enrichment order by fdr asc limit 10"
        ).fetchall()
    ]

    ppi = [
        {"a": r[0], "b": r[1], "score": r[2]}
        for r in c.execute("select gene_a, gene_b, score from ppi_edges order by score desc").fetchall()
    ]

    tissues = [
        {
            "symbol": r[0],
            "artery": r[1],
            "lung": r[2],
            "skin": r[3],
            "esophagus": r[4],
            "heart": r[5],
            "liver": r[6],
            "url": r[7],
        }
        for r in c.execute(
            "select symbol, artery_tpm, lung_tpm, skin_tpm, esophagus_tpm, heart_tpm, liver_tpm, source_url from tissue_expression order by artery_tpm desc"
        ).fetchall()
    ]

    repurposing = [
        {
            "drug": r[0],
            "target": r[1],
            "drug_class": r[2],
            "approved_for": r[3],
            "total": r[4],
            "active": r[5],
            "ncts": _safe_json(r[6], []),
            "tier": r[7],
            "rationale": r[8],
        }
        for r in c.execute(
            """select drug, target, drug_class, approved_for, ssc_trials_total,
                      ssc_trials_active, sample_ncts, opportunity_tier, rationale
               from kinome_repurposing
               order by (opportunity_tier='white_space') desc, (opportunity_tier='early_frontier') desc, ssc_trials_total asc"""
        ).fetchall()
    ]

    preprints = [
        {
            "id": r[0],
            "title": r[1],
            "authors": r[2],
            "date": r[3],
            "source": r[4],
            "doi": r[5],
            "abstract": r[6],
            "url": r[7],
        }
        for r in c.execute(
            "select id, title, authors, pub_date, source, doi, abstract, url from preprints order by pub_date desc limit 18"
        ).fetchall()
    ]

    latest_trials = [
        {
            "nct": r[0],
            "title": r[1],
            "status": r[2],
            "phase": r[3],
            "updated": r[4],
            "enrollment": r[5],
            "interventions": _safe_json(r[6], []),
            "countries": _safe_json(r[7], []),
            "url": r[8],
        }
        for r in c.execute(
            "select nct_id, title, status, phase, updated_date, enrollment, interventions, countries, url from latest_trials order by updated_date desc limit 20"
        ).fetchall()
    ]

    gl_row = c.execute("select value from state where key='global_landscape'").fetchone()
    global_landscape = _safe_json(gl_row[0], {"countries": [], "institutions": [], "preprints_total": len(preprints), "regional_silos": REGIONAL_SILOS}) if gl_row else {"countries": [], "institutions": [], "preprints_total": len(preprints), "regional_silos": REGIONAL_SILOS}

    council = [
        {
            "id": r[0],
            "provider": r[1],
            "model": r[2],
            "lens": r[3],
            "topic": r[4],
            "headline": r[5],
            "plain": r[6],
            "discoveries": _safe_json(r[7], []),
            "blind_spots": _safe_json(r[8], []),
            "hypotheses": _safe_json(r[9], []),
            "pmids": _safe_json(r[10], []),
            "created": r[11],
        }
        for r in c.execute(
            """select id, provider, model, role_lens, topic, headline, plain_english,
                      key_discoveries, blind_spots_flagged, proposed_hypotheses,
                      cited_pmids, created
               from council_insights order by id desc"""
        ).fetchall()
    ]

    chem_screen = [
        {
            "name": r[0],
            "category": r[1],
            "mw": r[2],
            "clogp": r[3],
            "tpsa": r[4],
            "qed": r[5],
            "lipinski": r[6],
            "pains": _safe_json(r[7], []),
            "brenk": _safe_json(r[8], []),
            "grade": r[9],
        }
        for r in c.execute(
            """select name, category, mw, clogp, tpsa, qed, lipinski_violations,
                      pains_alerts, brenk_alerts, druggability_grade
               from chem_screening order by (druggability_grade='CLEAN_DRUGLIKE') desc, qed desc"""
        ).fetchall()
    ]

    faers_ror = [
        {
            "drug": r[0],
            "endpoint": r[1],
            "a": r[2],
            "drug_total": r[3],
            "total_faers": r[4],
            "ror": r[5],
            "ci_low": r[6],
            "ci_high": r[7],
            "signal": r[8],
        }
        for r in c.execute(
            "select drug, endpoint, a_count, drug_total, total_faers, ror, ci_low, ci_high, signal_flag from faers_ror order by drug, endpoint"
        ).fetchall()
    ]

    hand_rows = [
        {
            "pmid": r[0],
            "cohort": r[1],
            "n_total": r[2],
            "scale": r[3] or "Not measured",
            "result": r[4] or "Not reported",
        }
        for r in c.execute(
            """select d.pmid, m.cohort_name, m.n_total, m.hand_disability_scale, m.hand_disability_result
               from study_metrics m join docs d on d.id=m.doc
               group by d.pmid order by m.id desc"""
        ).fetchall()
    ]

    numeric_studies = [
        {
            "id": r[0],
            "pmid": str(r[1]),
            "provider": r[2],
            "model": r[3],
            "design": r[4],
            "cohort": r[5],
            "n_total": r[6],
            "events_n": r[7],
            "n_at_risk": r[8],
            "effect_value": r[9],
            "ci_low": r[10],
            "ci_high": r[11],
            "p_numeric": r[12],
            "auc_apparent": r[13],
            "auc_corrected": r[14],
            "outcome_domain": r[15] or "other",
            "rob_tool": r[16] or "not_applicable",
            "rob_overall": r[17] or "unclear",
            "rob_domains": _safe_json(r[18], {}),
            "verdict_signal": r[19],
            "effect_text": r[20],
            "adjudication": "verified" if str(r[1]) in verified_pmids else "unverified",
        }
        for r in c.execute(
            """select m.id, d.pmid, m.provider, m.model, m.study_design, m.cohort_name,
                      m.n_total, m.events_n, m.n_at_risk, m.effect_value, m.ci_low,
                      m.ci_high, m.p_numeric, m.auc_apparent, m.auc_corrected,
                      m.outcome_domain, m.rob_tool, m.rob_overall, m.rob_domains,
                      m.verdict_signal, m.effect_size
               from study_metrics m join docs d on d.id=m.doc
               order by m.id desc"""
        ).fetchall()
    ]

    for bm in effect_benchmarks:
        bm["adjudication"] = "verified" if str(bm["pmid"]) in verified_pmids else "unverified"
    for cn in council:
        cn["adjudication"] = "verified" if stats["verdicts"] > 0 else "unverified"

    import engine as _eng_mod
    prisma = _eng_mod.compute_prisma_counts(c)
    agreement = _eng_mod.compute_dual_agreement(c, sync_db=False)
    search_log = [
        {
            "date": r[0],
            "db": r[1],
            "track": r[2],
            "sort": r[3],
            "hits": r[4],
            "new": r[5],
            "dups": r[6],
            "notes": r[7],
        }
        for r in c.execute(
            """select run_date, database_name, track, sort_order, hits_returned,
                      new_ingested, duplicates_skipped, notes
               from search_log order by id desc limit 25"""
        ).fetchall()
    ]

    alphagenome = [
        {
            "rsid": r[0],
            "gene": r[1],
            "role": r[2],
            "variant": r[3],
            "pmid": r[4],
            "phred": r[5],
            "raw": r[6],
            "quantile": r[7],
            "top_pct": r[8],
            "top_modality": r[9],
            "top_fi": r[10],
            "atlas_url": r[11],
            "status": r[12],
        }
        for r in c.execute(
            """select rsid, gene, locus_role, variant_grch38, gwas_pmid,
                      avi_phred, avi_raw, avi_quantile, top_percentile,
                      top_modality, top_feature_importance, atlas_url, status
               from alphagenome_variants order by coalesce(avi_phred, -1) desc, gene"""
        ).fetchall()
    ]
    meta_analyses = compute_sclero_meta_analyses(c)

    return {
        "generated": datetime.now().astimezone().strftime("%d %b %Y, %H:%M %Z"),
        "question": g["question"],
        "stats": stats,
        "tracks": tracks,
        "top_countries": top_countries,
        "alphafold": alphafold,
        "alphagenome": alphagenome,
        "meta_analyses": meta_analyses,
        "top_targets": top_targets,
        "traditions": traditions,
        "pub_bias_trials": pub_bias_trials,
        "effect_benchmarks": effect_benchmarks,
        "matrix_rows": matrix_rows,
        "mindmap": mindmap,
        "papers": papers,
        "structures_3d": structures_3d,
        "glossary": _load_glossary(),
        "suggestions": suggestions,
        "faers_ror": faers_ror,
        "faers_ror_stratified": faers_ror_stratified,
        "hand_coverage": hand_rows,
        "numeric_studies": numeric_studies,
        "prisma": prisma,
        "search_log": search_log,
        "agreement": agreement,
        "pathways": pathways,
        "ppi": ppi,
        "tissues": tissues,
        "repurposing": repurposing,
        "cocrystals": COCRYSTAL_COMPLEXES,
        "preprints": preprints,
        "latest_trials": latest_trials,
        "global_landscape": global_landscape,
        "council": council,
        "chem_screen": chem_screen,
        "checks": build_checks(c),
    }


HTML_SHELL = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<!--__CSP__-->
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>SCLERO37 · Visual Scientific Workbench</title>
<meta name="description" content="An independent, open research workbench on systemic sclerosis (scleroderma): whether serial nailfold capillaroscopy predicts digital ulcers beyond prior ulcer history. Evidence synthesis with verbatim quotes, PMIDs and stated limits. Research only, not clinical advice.">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="https://gustoking.github.io/sclero37/">
<!-- Tells the browser chrome (scrollbars, form controls) to follow the active theme. -->
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#005952" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0e1716" media="(prefers-color-scheme: dark)">
<link rel="manifest" href="manifest.webmanifest">
<meta property="og:type" content="website">
<meta property="og:site_name" content="SCLERO37">
<meta property="og:title" content="SCLERO37 · Systemic Sclerosis Research Workbench">
<meta property="og:description" content="Open evidence synthesis on nailfold capillaroscopy and digital ulcers in systemic sclerosis. Every claim carries a PMID, a verbatim quote and its limits.">
<meta property="og:url" content="https://gustoking.github.io/sclero37/">
<meta name="twitter:card" content="summary">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23005952'/%3E%3Cg fill='none' stroke='%23fff' stroke-width='2.4' stroke-linecap='round'%3E%3Cpath d='M8 26V16a8 8 0 0 1 16 0v10'/%3E%3Cpath d='M12.5 26V16a3.5 3.5 0 0 1 7 0v10'/%3E%3C/g%3E%3Ccircle cx='24.5' cy='7.5' r='2.5' fill='%23d96b14'/%3E%3C/svg%3E">
<style>
  :root{
    /* Clinical Light theme (SRUK-inspired green/teal + warm terracotta-orange on warm off-white).
       Unconditional default regardless of OS dark mode. Every ink/surface pair verified >= 4.5:1 (WCAG AA). */
    --bg:#fafbf8;--surface:#ffffff;--surface-alt:#f2f7f5;--ink:#162422;--muted:#485e5a;
    --teal:#005952;--teal-2:#007a74;--teal-soft:#e6f4f1;--teal-border:#c2e2db;
    --blue:#00547a;--blue-soft:#eaf3f7;
    --amber:#9a3412;--amber-accent:#c2590a;--amber-bar:#d96b14;--amber-soft:#fef2e8;--amber-border:#f3cba7;
    --red:#9f1d1d;--red-soft:#fdecec;
    --purple:#5b3688;--purple-soft:#f2ecfa;
    --border:#d8e3e0;--border-strong:#9bb3ad;
    --ok:#0b5d3f;--ok-soft:#e2f5ec;
    --neutral:#455855;--neutral-soft:#edf1f0;
    --track:#e4eeeb;--row-hover:#f3f9f7;--field:#fbfcfa;
    --on-accent:#ffffff;
    --mm-bg-1:#ffffff;--mm-bg-2:#eef6f4;
    --stage-1:#153030;--stage-2:#0b1818;--stage-edge:#1f3f3d;--stage-ink:#e9f4f3;--stage-muted:#b9d2cf;
    --focus:#c2590a;--focus-ink:#ffffff;
    --r-sm:6px;--r-md:8px;--r-lg:12px;--r-full:9999px;
    --radius:12px;--shadow:0 1px 2px rgba(0,45,40,.05),0 2px 8px rgba(0,45,40,.03);
    --tscale:1;
  }
  /* Opt-in Dark theme (only when explicitly chosen). Light-on-dark pairs verified >= 4.5:1. */
  [data-theme="dark"]{
    --bg:#0e1716;--surface:#152220;--surface-alt:#111c1b;--ink:#ecf3f2;--muted:#a4bbb7;
    --teal:#5fd3bd;--teal-2:#7de0cd;--teal-soft:#16332f;--teal-border:#25524b;
    --blue:#7fc4ee;--blue-soft:#142b38;
    --amber:#f6ad6d;--amber-accent:#f6ad6d;--amber-bar:#eb8b3e;--amber-soft:#301f11;--amber-border:#613b1c;
    --red:#ff9a94;--red-soft:#3a1a1a;
    --purple:#c5a8ec;--purple-soft:#261a38;
    --border:#263b38;--border-strong:#4d6b66;
    --ok:#6ee0ad;--ok-soft:#103022;
    --neutral:#a4b7b4;--neutral-soft:#1b2927;
    --track:#213431;--row-hover:#1a2b29;--field:#0f1918;
    --on-accent:#061715;
    --mm-bg-1:#182826;--mm-bg-2:#101c1a;
    --stage-1:#112322;--stage-2:#081211;--stage-edge:#274643;--stage-ink:#ecf3f2;--stage-muted:#b5ccc9;
    --focus:#ffcf54;--focus-ink:#0e1716;
    --shadow:0 2px 10px rgba(0,0,0,.38);
  }
  /* High contrast (WCAG AAA >= 10:1). */
  [data-theme="contrast"]{
    --bg:#ffffff;--surface:#ffffff;--surface-alt:#ffffff;--ink:#000000;--muted:#1a1a1a;
    --teal:#004039;--teal-2:#002f2a;--teal-soft:#ffffff;--teal-border:#000000;
    --blue:#00336b;--blue-soft:#ffffff;
    --amber:#6b2100;--amber-accent:#6b2100;--amber-bar:#6b2100;--amber-soft:#ffffff;--amber-border:#000000;
    --red:#8a0000;--red-soft:#ffffff;
    --purple:#3d1a6b;--purple-soft:#ffffff;
    --border:#000000;--border-strong:#000000;
    --ok:#00402b;--ok-soft:#ffffff;
    --neutral:#000000;--neutral-soft:#ffffff;
    --track:#ffffff;--row-hover:#f0f0f0;--field:#ffffff;
    --on-accent:#ffffff;
    --mm-bg-1:#ffffff;--mm-bg-2:#ffffff;
    --stage-1:#000000;--stage-2:#000000;--stage-edge:#ffffff;--stage-ink:#ffffff;--stage-muted:#ffffff;
    --focus:#b84700;--focus-ink:#ffffff;
    --shadow:none;
  }
  [data-theme="contrast"] .card,[data-theme="contrast"] .kpi,[data-theme="contrast"] .paper-card,
  [data-theme="contrast"] .chip,[data-theme="contrast"] .cell-pill,[data-theme="contrast"] .kpis,
  [data-theme="contrast"] .mrev-role-group,[data-theme="contrast"] .mrev-entry,
  [data-theme="contrast"] .nav-views,[data-theme="contrast"] .a11y-bar{border:2px solid #000!important}

  *{box-sizing:border-box}
  html{font-size:calc(100% * var(--tscale,1))}
  body{margin:0;background:var(--bg);color:var(--ink);
    font:1rem/1.55 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,system-ui,sans-serif;
    overflow-wrap:anywhere;-webkit-font-smoothing:antialiased}
  @media(min-width:48rem){body{font-size:1rem;line-height:1.58}}

  /* --- Accessibility --------------------------------------------------- */
  a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,
  textarea:focus-visible,summary:focus-visible,[tabindex]:focus-visible{
    outline:3px solid var(--focus);outline-offset:2px;border-radius:6px}
  .skip-link{position:absolute;left:-9999px;top:0;z-index:100;background:var(--focus);color:var(--focus-ink);
    padding:.75rem 1.1rem;font-weight:700;border-radius:0 0 8px 0;text-decoration:none}
  .skip-link:focus{left:0}
  .visually-hidden{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;
    clip:rect(0 0 0 0);white-space:nowrap;border:0}
  @media(prefers-reduced-motion:reduce){
    *,*::before,*::after{animation-duration:.001ms!important;animation-iteration-count:1!important;
      transition-duration:.001ms!important;scroll-behavior:auto!important}
  }

  .app{max-width:1400px;margin:auto;padding:.75rem .85rem 3.5rem}
  @media(min-width:52rem){.app{padding:1rem 1.5rem 4rem}}

  /* Top Clinical Header */
  .topbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.65rem;
    padding:.75rem 1rem;background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);
    box-shadow:var(--shadow);margin-bottom:.75rem}
  .brand-wrap{display:flex;align-items:center;gap:.7rem;flex-wrap:wrap;min-width:0}
  .brand-badge{display:inline-flex;align-items:center;gap:.55rem;min-width:0}
  .logo{display:block;flex:none;width:34px;height:34px}
  .logo-bg{fill:var(--teal)}.logo-arch{fill:none;stroke:var(--on-accent);stroke-width:2.2;stroke-linecap:round}.logo-dot{fill:var(--amber-bar)}
  .brand-title{font-weight:750;font-size:1.08rem;letter-spacing:.02em;color:var(--ink)}
  .brand-num{color:var(--teal);font-weight:500}
  .subtitle{font-size:.86rem;color:var(--muted);font-weight:500;padding-left:.65rem;border-left:1px solid var(--border)}
  @media(max-width:44rem){.subtitle{border-left:none;padding-left:0}}
  .top-links{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center}
  .btn-link,.btn-primary,.btn-ghost{
    display:inline-flex;align-items:center;justify-content:center;gap:.4rem;
    min-height:44px;padding:.5rem .85rem;border-radius:var(--r-md);
    font:600 .88rem/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,system-ui,sans-serif;
    text-decoration:none;cursor:pointer;transition:background-color .15s ease-out,border-color .15s ease-out,transform .1s ease-out}
  .btn-link:active,.btn-primary:active,.btn-ghost:active{transform:scale(.985)}
  .btn-link{color:var(--ink);border:1px solid var(--border-strong);background:var(--surface)}
  .btn-link:hover{background:var(--surface-alt);border-color:var(--teal)}
  .btn-link.accent{color:var(--amber);background:var(--amber-soft);border-color:var(--amber-border)}
  .btn-link.accent:hover{background:var(--amber-soft);border-color:var(--amber)}
  .btn-primary{background:var(--teal);color:var(--on-accent);border:1px solid var(--teal)}
  .btn-primary:hover{background:var(--teal-2);border-color:var(--teal-2)}
  .btn-ghost{background:var(--surface);color:var(--teal);border:1px solid var(--teal-border)}
  .btn-ghost:hover{background:var(--teal-soft);border-color:var(--teal)}
  .ico{width:17px;height:17px;flex-shrink:0;display:inline-block}

  /* Compact Reader & Utility Strip (segmented controls) */
  .a11y-bar{display:flex;flex-wrap:wrap;gap:.6rem .9rem;align-items:center;justify-content:space-between;
    margin:0 0 .9rem;padding:.45rem .75rem;background:var(--surface);border:1px solid var(--border);
    border-radius:var(--r-lg);box-shadow:var(--shadow)}
  .a11y-bar .grp{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center}
  .a11y-bar .lbl{font-size:.82rem;font-weight:700;color:var(--muted);margin-right:.2rem;letter-spacing:.01em}
  .seg-group{display:inline-flex;flex-wrap:wrap;gap:.2rem;padding:.2rem;background:var(--surface-alt);
    border:1px solid var(--border);border-radius:var(--r-md)}
  .a11y-btn{border:1px solid transparent;background:transparent;color:var(--ink);
    border-radius:var(--r-sm);padding:.38rem .68rem;font:600 .84rem/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,system-ui,sans-serif;
    cursor:pointer;min-height:44px;min-width:44px;display:inline-flex;align-items:center;justify-content:center;gap:.35rem;
    transition:background-color .15s ease-out,color .15s ease-out,border-color .15s ease-out}
  .a11y-btn:hover{background:var(--teal-soft);color:var(--teal)}
  .a11y-btn[aria-pressed="true"]{background:var(--teal);color:var(--on-accent);border-color:var(--teal);box-shadow:0 1px 2px rgba(0,45,40,.14)}
  .a11y-btn[aria-pressed="true"]:hover{background:var(--teal-2)}
  .a11y-bar .grp-actions .a11y-btn{border:1px solid var(--border);background:var(--surface)}
  .a11y-bar .grp-actions .a11y-btn:hover{background:var(--surface-alt);border-color:var(--teal);color:var(--teal)}

  /* 2-Column Clinical App Shell (Sidebar Rail on Desktop, Stacked Flow on Tablet/Mobile) */
  .workspace{display:grid;grid-template-columns:minmax(0,1fr);gap:1rem;align-items:start}
  @media(min-width:66rem){
    .workspace{grid-template-columns:256px minmax(0,1fr);gap:1.25rem}
  }
  .work-main{min-width:0}

  /* Clinical Governance Ribbon & Hero */
  .safety-strip{display:block;
    background:var(--amber-soft);border:1px solid var(--amber-border);border-left:4px solid var(--amber-accent);
    border-radius:var(--r-md);padding:.7rem .95rem;font-size:.89rem;line-height:1.5;color:var(--amber);margin-bottom:.95rem}
  .safety-strip strong{font-weight:700}
  .hero{margin:0 0 1rem}
  .kicker{display:inline-flex;align-items:center;gap:.45rem;font-size:.82rem;font-weight:700;
    text-transform:uppercase;letter-spacing:.06em;color:var(--teal-2);margin:0 0 .3rem}
  .kicker::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--teal-2);flex-shrink:0}
  h1{font:700 clamp(1.3rem,2.3vw,1.72rem)/1.28 -apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,system-ui,sans-serif;
    letter-spacing:-.015em;margin:0;color:var(--ink);max-width:62ch}

  /* Unified Clinical KPI Strip */
  .kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
    background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);
    box-shadow:var(--shadow);margin:0 0 1.15rem;overflow:hidden}
  @media(min-width:44rem){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
  @media(min-width:74rem){.kpis{grid-template-columns:repeat(6,minmax(0,1fr))}.kpi{border-bottom:none}.kpi:last-child{border-right:none}}
  .kpi{padding:.85rem .95rem;border-right:1px solid var(--border);border-bottom:1px solid var(--border);min-width:0;background:var(--surface)}
  .kpi strong{display:block;font:700 1.48rem/1.15 -apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,sans-serif;
    font-variant-numeric:tabular-nums;letter-spacing:-.02em;color:var(--teal)}
  .kpi span{display:block;font-size:.84rem;color:var(--muted);font-weight:600;margin-top:.18rem;line-height:1.3}
  .kpi.short{background:var(--amber-soft)}
  .kpi.short strong{color:var(--amber-accent)}
  .kpi.short span{color:var(--amber)}

  /* Structured Left Clinical Rail / Mobile Pill Navigation */
  .nav-views{padding:.75rem;background:var(--surface);border:1px solid var(--border);
    border-radius:var(--r-lg);box-shadow:var(--shadow)}
  @media(min-width:66rem){
    .nav-views{position:sticky;top:.85rem;padding:.85rem .7rem}
  }
  .nav-group{display:flex;flex-wrap:wrap;gap:.35rem;align-items:stretch}
  @media(min-width:66rem){
    .nav-group{flex-direction:column;gap:.2rem}
  }
  .nav-group + .nav-group{margin-top:.75rem;padding-top:.75rem;border-top:1px solid var(--border)}
  .nav-group-label{flex:0 0 100%;font:700 .8125rem/1.3 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
    letter-spacing:.05em;text-transform:uppercase;color:var(--muted);padding:.15rem .5rem .35rem}
  .nav-group-label.exploratory{color:var(--amber)}
  .view-btn{position:relative;display:inline-flex;align-items:center;gap:.55rem;text-align:left;
    border:1px solid transparent;background:transparent;color:var(--ink);
    font:600 .88rem/1.25 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,system-ui,sans-serif;
    padding:.55rem .75rem;border-radius:var(--r-md);cursor:pointer;min-height:44px;
    transition:background-color .15s ease-out,color .15s ease-out}
  @media(min-width:66rem){.view-btn{width:100%}}
  @media(max-width:65.99rem){.view-btn{border-color:var(--border);background:var(--surface-alt)}}
  .view-btn .ico{color:var(--muted)}
  .view-btn:hover{background:var(--teal-soft);color:var(--teal)}
  .view-btn:hover .ico{color:var(--teal)}
  .view-btn[aria-selected="true"],.view-btn[aria-selected="true"]:hover{
    background:var(--teal-soft);color:var(--teal);border-color:var(--teal-border);font-weight:700}
  .view-btn[aria-selected="true"] .ico{color:var(--teal)}
  @media(min-width:66rem){
    .view-btn[aria-selected="true"]::before{content:"";position:absolute;left:0;top:7px;bottom:7px;width:3.5px;
      border-radius:0 4px 4px 0;background:var(--teal)}
  }
  .view-btn.exp-tab[aria-selected="true"],.view-btn.exp-tab[aria-selected="true"]:hover{
    background:var(--amber-soft);color:var(--amber);border-color:var(--amber-border)}
  .view-btn.exp-tab[aria-selected="true"] .ico{color:var(--amber-accent)}
  @media(min-width:66rem){
    .view-btn.exp-tab[aria-selected="true"]::before{background:var(--amber-accent)}
  }
  .exp-dot{width:7px;height:7px;border-radius:50%;background:var(--amber-bar);margin-left:auto;flex-shrink:0}
  .panel{display:none;scroll-margin-top:1rem}
  .panel.active{display:block}

  /* Checks & sign-off */
  .stand{display:grid;gap:.8rem;grid-template-columns:minmax(0,1fr)}
  @media(min-width:54rem){.stand{grid-template-columns:repeat(3,minmax(0,1fr))}}
  .stand-item{border:1px solid var(--border);border-radius:var(--r-md);padding:.9rem 1rem;background:var(--surface-alt);min-width:0}
  .stand-item strong{display:block;font:700 1.45rem/1.15 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
    font-variant-numeric:tabular-nums;color:var(--teal)}
  .stand-item.short{background:var(--amber-soft);border-color:var(--amber-border)}
  .stand-item.short strong{color:var(--amber-accent)}
  .stand-item .lbl{display:block;font-weight:700;margin:.25rem 0 .3rem;color:var(--ink)}
  .stand-item p{margin:0;font-size:.9rem;color:var(--muted)}
  .check-list{list-style:none;margin:0;padding:0}
  .check-row{display:grid;grid-template-columns:minmax(0,1fr);gap:.25rem 1rem;padding:.75rem 0;border-bottom:1px solid var(--border)}
  .check-row:first-child{padding-top:0}
  .check-row:last-child{border-bottom:none;padding-bottom:0}
  @media(min-width:44rem){.check-row{grid-template-columns:minmax(0,13rem) minmax(0,1fr)}}
  .check-row .k{font-weight:700;overflow-wrap:anywhere}
  .check-row .k small{display:block;font-weight:600;color:var(--muted);font-size:.84rem;margin-top:.1rem}
  .check-row .v{min-width:0;overflow-wrap:anywhere;font-size:.93rem}
  .check-row a,.ask-list a{color:var(--teal);font-weight:600}
  .check-row .v .chip{margin:0 .3rem .3rem 0}
  .check-row .v p{margin:.2rem 0 0;font-size:.9rem;color:var(--muted)}
  .check-row .v ul{margin:.35rem 0 0;padding-left:1.1rem;font-size:.9rem}
  .check-row .v li{margin:.22rem 0}
  .check-actions{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.95rem}
  .ask-list{margin:0;padding-left:1.15rem;max-width:72ch;font-size:.94rem}
  .ask-list li{margin:.45rem 0}

  /* Cards & Grids */
  .grid{display:grid;gap:1rem;grid-template-columns:minmax(0,1fr)}
  @media(min-width:54rem){.grid.cols-2{grid-template-columns:repeat(2,minmax(0,1fr))}.grid.cols-3{grid-template-columns:repeat(3,minmax(0,1fr))}}
  .card{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);padding:1.15rem 1.25rem;box-shadow:var(--shadow);min-width:0}
  .card h2{font:700 1.08rem/1.3 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;letter-spacing:-.01em;margin:0 0 .3rem;color:var(--ink)}
  .card h3{font:700 .98rem/1.35 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0 0 .4rem;color:var(--teal)}
  .card .sub{font-size:.9rem;color:var(--muted);margin:0 0 .9rem;line-height:1.5}

  /* SVG Visuals */
  .svg-box{width:100%;overflow-x:auto}
  svg{display:block;max-width:100%;height:auto}
  .bar-row{cursor:pointer}
  .bar-row:hover rect.bar-fill{opacity:.86}

  /* Mind map */
  .mm-layout{display:grid;gap:1rem;grid-template-columns:1fr}
  @media(min-width:58rem){.mm-layout{grid-template-columns:1.35fr 1fr;align-items:start}}
  .mm-svg-wrap{background:radial-gradient(circle at 50% 48%,var(--mm-bg-1) 0%,var(--mm-bg-2) 100%);
    border:1px solid var(--border);border-radius:var(--r-lg);padding:.6rem;box-shadow:var(--shadow)}
  .mm-node{cursor:pointer}
  .mm-node rect.node-box{transition:stroke-width .1s}
  .mm-node:hover rect.node-box{stroke-width:3.5}
  .mm-node.selected rect.node-box{stroke:var(--ink);stroke-width:4}
  .inspector{background:var(--surface);border:1px solid var(--border);border-top:4px solid var(--teal);
    border-radius:var(--r-lg);padding:1.15rem 1.25rem;box-shadow:var(--shadow)}
  .inspector ul{padding-left:1.15rem;margin:.6rem 0}
  .inspector li{margin:.4rem 0;font-size:.92rem}
  .pmid-chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.7rem 0}
  .chip{display:inline-flex;align-items:center;background:var(--teal-soft);color:var(--teal);
    font-size:.82rem;font-weight:700;padding:.26rem .62rem;border-radius:var(--r-full);text-decoration:none}
  .chip.red{background:var(--red-soft);color:var(--red)}
  .chip.amber{background:var(--amber-soft);color:var(--amber)}
  .chip.blue{background:var(--blue-soft);color:var(--blue)}
  .chip.purple{background:var(--purple-soft);color:var(--purple)}

  /* Matrix table */
  .table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:var(--r-md);background:var(--surface)}
  table{width:100%;border-collapse:collapse;min-width:680px;font-size:.9rem;font-variant-numeric:tabular-nums}
  th,td{padding:.7rem .85rem;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}
  th{background:var(--surface-alt);color:var(--ink);font-size:.8125rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em}
  tbody tr{cursor:pointer}
  tbody tr:hover{background:var(--row-hover)}
  tr:last-child td{border-bottom:none}
  .cell-pill{display:inline-block;padding:.22rem .55rem;border-radius:var(--r-sm);font-weight:700;font-size:.82rem}
  .lvl-strong{background:var(--ok-soft);color:var(--ok)}
  .lvl-mod{background:var(--blue-soft);color:var(--blue)}
  .lvl-none{background:var(--red-soft);color:var(--red)}
  .lvl-warn{background:var(--amber-soft);color:var(--amber)}
  .lvl-good{background:var(--teal-soft);color:var(--teal)}
  .lvl-unknown{background:var(--neutral-soft);color:var(--neutral)}

  /* Forest Plot */
  .fp-item{display:grid;gap:.35rem;padding:.75rem 0;border-bottom:1px solid var(--border)}
  .fp-item:last-child{border-bottom:none}
  .fp-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.4rem;font-size:.9rem}
  .fp-track{height:12px;background:var(--track);border-radius:var(--r-full);overflow:hidden;position:relative}
  .fp-fill{height:100%;border-radius:var(--r-full)}
  .fp-benefit{background:linear-gradient(90deg,#005952,#007a74)}
  .fp-caution{background:linear-gradient(90deg,#c2590a,#d96b14)}
  .fp-null{background:var(--neutral)}
  .fp-note{font-size:.88rem;color:var(--muted)}

  /* 3D Viewer */
  .viewer-layout{display:grid;gap:1rem;grid-template-columns:1fr}
  @media(min-width:58rem){.viewer-layout{grid-template-columns:1.35fr 1fr;align-items:start}}
  .stage-card{background:radial-gradient(circle at 45% 40%,var(--stage-1) 0%,var(--stage-2) 100%);
    border:1px solid var(--stage-edge);border-radius:var(--r-lg);padding:.85rem;color:var(--stage-ink)}
  .stage-bar{display:flex;flex-wrap:wrap;gap:.4rem;justify-content:space-between;align-items:center;margin-bottom:.6rem}
  .stage-btn{background:rgba(255,255,255,.12);color:#fff;border:1px solid rgba(255,255,255,.35);
    border-radius:var(--r-md);padding:.45rem .75rem;font:600 .84rem/1.2 system-ui,sans-serif;cursor:pointer;min-height:44px}
  .stage-btn:hover,.stage-btn[aria-pressed="true"]{background:#007a74;border-color:#007a74}
  #mol-canvas{width:100%;height:390px;display:block;border-radius:var(--r-md);cursor:grab;touch-action:none}
  #mol-canvas:active{cursor:grabbing}
  #webgl-3d-stage{width:100%;height:440px;position:relative;border-radius:var(--r-md);overflow:hidden;background:#0a1717}
  .hidden-stage{display:none!important}
  .legend-3d{display:flex;flex-wrap:wrap;gap:.65rem;font-size:.82rem;color:var(--stage-muted);margin-top:.55rem;align-items:center}
  .dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:.28rem;vertical-align:middle}
  .struct-group-tabs{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:.65rem;padding-bottom:.65rem;border-bottom:1px solid var(--border)}
  .struct-picker{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:.75rem}
  .struct-picker[hidden]{display:none!important}
  .struct-chip{border:1px solid var(--border-strong);background:var(--surface);color:var(--ink);
    border-radius:var(--r-full);padding:.38rem .78rem;font:600 .84rem/1.2 system-ui,sans-serif;cursor:pointer;min-height:44px}
  .struct-chip:hover{background:var(--surface-alt);border-color:var(--teal)}
  .struct-chip[aria-pressed="true"]{background:var(--teal);color:var(--on-accent);border-color:var(--teal)}
  .struct-chip.mol-type[aria-pressed="true"]{background:var(--amber-accent);border-color:var(--amber-accent);color:#fff}
  .af-links-list{margin-top:.75rem;border-top:1px solid var(--border);padding-top:.55rem;display:grid;gap:.45rem}
  .af-link-row{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.45rem;padding:.45rem 0;border-bottom:1px solid var(--border)}
  .af-link-row:last-child{border-bottom:none;padding-bottom:0}
  .af-link-actions{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center}
  .mini-btn{display:inline-flex;align-items:center;gap:.25rem;border:1px solid var(--teal-border);background:var(--teal-soft);color:var(--teal);
    font:700 .82rem/1.2 system-ui,sans-serif;padding:.28rem .62rem;border-radius:var(--r-full);cursor:pointer;text-decoration:none;min-height:36px}
  .mini-btn:hover{background:var(--teal);color:var(--on-accent);border-color:var(--teal)}
  .target-link{color:var(--teal);font-weight:800;text-decoration:none}
  .target-link:hover{text-decoration:underline}

  /* Research Radar */
  .radar-badge-live{background:var(--ok-soft);color:var(--ok)}
  .radar-badge-key{background:var(--amber-soft);color:var(--amber)}
  .radar-badge-pending{background:var(--purple-soft);color:var(--purple)}

  /* Traditions & Harms */
  .hazard{background:var(--red-soft);border-left:3.5px solid var(--red);color:var(--red);padding:.6rem .8rem;border-radius:var(--r-sm);font-size:.86rem;margin-top:.5rem}
  .plain-box{background:var(--teal-soft);border-left:3.5px solid var(--teal);padding:.7rem .85rem;border-radius:var(--r-sm);font-size:.9rem;margin:.55rem 0}
  .plain-caveat{margin-top:.5rem;padding:.55rem .65rem;background:var(--amber-soft);border-left:3.5px solid var(--amber-accent);border-radius:var(--r-sm);color:var(--ink)}
  .plain-status{display:block;margin-top:.5rem;font-size:.82rem;font-weight:700}
  .plain-status.warn{color:var(--amber)}
  .plain-status.ok{color:var(--ok)}

  /* Paper Explorer */
  .controls{display:flex;flex-wrap:wrap;gap:.45rem;margin-bottom:.85rem;align-items:center}
  .controls input{flex:1 1 13rem;min-width:0;max-width:100%;padding:.65rem .9rem;border:1px solid var(--border-strong);
    border-radius:var(--r-md);font:inherit;background:var(--field);color:var(--ink);min-height:44px}
  .pill-filter{border:1px solid var(--border-strong);background:var(--surface);color:var(--ink);
    border-radius:var(--r-full);padding:.42rem .82rem;font:600 .84rem/1.2 system-ui,sans-serif;cursor:pointer;min-height:44px}
  .pill-filter:hover{background:var(--surface-alt);border-color:var(--teal)}
  .pill-filter[aria-pressed="true"]{background:var(--teal);color:var(--on-accent);border-color:var(--teal)}
  .paper-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);padding:.95rem 1.05rem;margin-bottom:.7rem}
  .paper-card summary{cursor:pointer;font-weight:700;list-style:none;min-height:40px}
  .paper-card summary::-webkit-details-marker{display:none}
  .paper-meta{font-size:.84rem;color:var(--teal);font-weight:700;margin-bottom:.3rem;display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
  .paper-actions{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.75rem;align-items:center}
  .mrev-section{margin-top:.75rem;border-top:1px solid var(--border);padding-top:.65rem}
  .mrev-banner{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin-bottom:.55rem;font-size:.86rem;font-weight:700;color:var(--ink)}
  .mrev-role-group{margin:.55rem 0;border:1px solid var(--border);border-radius:var(--r-md);padding:.65rem .8rem;background:var(--surface-alt)}
  .mrev-role-title{margin:0 0 .45rem;font-size:.92rem;font-weight:800;color:var(--teal)}
  .mrev-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:.55rem}
  .mrev-entry{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-sm);padding:.6rem .75rem;min-width:0;overflow-wrap:anywhere}
  .mrev-entry-head{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin-bottom:.4rem;font-size:.82rem}
  .mrev-entry p{margin:0;font-size:.88rem;line-height:1.5;color:var(--ink)}
  .mrev-details{margin-top:.6rem}
  .mrev-details summary{cursor:pointer;font-size:.88rem;font-weight:700;color:var(--teal);min-height:36px;display:flex;align-items:center;gap:.4rem}

  /* Article Composer & Glossary Drawers */
  .drawer{position:fixed;inset:0;background:rgba(15,32,29,.52);backdrop-filter:blur(2px);display:none;align-items:center;justify-content:center;padding:1rem;z-index:50}
  .drawer.open{display:flex}
  .drawer-box{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);width:min(860px,100%);max-height:90vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 52px rgba(0,25,22,.22)}
  .drawer-head{padding:1rem 1.25rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:.5rem;background:var(--surface-alt)}
  .drawer-head h3{margin:0;font:700 1.05rem/1.3 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:var(--teal)}
  .drawer-body{padding:1.05rem 1.25rem;overflow-y:auto;flex:1}
  .drawer-body textarea{width:100%;min-height:360px;font:0.9rem/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;border:1px solid var(--border);border-radius:var(--r-md);padding:.85rem;background:var(--field);color:var(--ink)}
  .drawer-foot{padding:.85rem 1.25rem;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;gap:.5rem;justify-content:flex-end;background:var(--surface-alt)}

  /* Glossary */
  .gloss-list{margin:0}
  .gloss-list dt{font-weight:700;color:var(--teal);margin:1rem 0 .2rem;font-size:1rem}
  .gloss-list dd{margin:0 0 .3rem;font-size:.94rem}
  .gloss-list .g-detail{color:var(--muted);font-size:.9rem;margin-bottom:.9rem;
    border-left:3px solid var(--teal-border);padding-left:.75rem}
  .gloss-list .g-cat{display:inline-block;background:var(--neutral-soft);color:var(--neutral);
    font-size:.8125rem;font-weight:700;padding:.12rem .5rem;border-radius:var(--r-full);margin-left:.4rem;vertical-align:middle}
  .g-empty{color:var(--muted);font-style:italic;padding:1rem 0}

  footer{margin-top:2rem;padding-top:1rem;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;justify-content:space-between;gap:.75rem;font-size:.86rem;color:var(--muted)}
  footer a{color:var(--teal);font-weight:600}
  #count-notice a{color:var(--teal);font-weight:600}
  /* --- Print: the view on screen should come out as a usable handout ----- */
  @media print{
    @page{margin:14mm}
    :root{--bg:#fff;--surface:#fff;--surface-alt:#fff;--ink:#000;--muted:#333;
          --teal:#003d35;--amber:#5c2100;--border:#999;--shadow:none}
    html{font-size:100%!important}
    body{background:#fff;color:#000;font-size:11pt;line-height:1.45}
    .nav-views,.top-links,.controls,.paper-actions,.drawer,.a11y-bar,.skip-link,
    .stage-bar,.struct-picker,#btn-article-global{display:none!important}
    .workspace{display:block!important}
    .panel{display:none!important}
    .panel.active{display:block!important}
    .card,.kpi,.kpis,.paper-card,.mrev-role-group,.mrev-entry{border:1px solid #999!important;box-shadow:none!important;
      break-inside:avoid;page-break-inside:avoid}
    h1,h2,h3{break-after:avoid;page-break-after:avoid}
    table{font-size:9.5pt}
    thead{display:table-header-group}
    tr{break-inside:avoid}
    .safety-strip,.hazard,.plain-box{border:1px solid #666!important;background:#fff!important;color:#000!important}
    .plain-caveat{border:1px solid #000!important;background:#fff!important;color:#000!important}
    .plain-status{color:#000!important}
    .paper-card a[href^="http"]::after,.inspector a[href^="http"]::after{
      content:" (" attr(href) ")";font-size:8.5pt;color:#444;word-break:break-all}
    #webgl-3d-stage,#mol-canvas{border:1px solid #999}
    .gloss-list dt{break-after:avoid}
    .gloss-list dd{break-inside:avoid}
    footer{border-top:1px solid #999}
    .print-only{display:block!important}
  }
  .print-only{display:none}
</style>
</head>
<body>
<a class="skip-link" href="#main-content">Skip to main content</a>
<div class="app">
  <header class="topbar">
    <div class="brand-wrap">
      <span class="brand-badge">
        <svg class="logo" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><rect class="logo-bg" width="32" height="32" rx="8"/><g class="logo-arch"><path d="M8 26V16a8 8 0 0 1 16 0v10"/><path d="M12.5 26V16a3.5 3.5 0 0 1 7 0v10"/></g><circle class="logo-dot" cx="24.5" cy="7.5" r="2.5"/></svg>
        <span class="brand-title">SCLERO<span class="brand-num">37</span></span>
      </span>
      <span class="subtitle" id="gen-stamp">Visual Scientific Workbench</span>
    </div>
    <div class="top-links">
      <a class="btn-link" href="reports/SCLERO37-Clinician-Dossier.pdf" target="_blank" rel="noopener" data-count="dossier pdf">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
        Clinician Dossier (PDF)
      </a>
      <a class="btn-link accent" href="reports/nifedipine-vs-bosentan.html">Nifedipine vs Bosentan Brief</a>
      <a class="btn-link" href="Explore.html">Classic Library</a>
      <button type="button" class="btn-primary" id="btn-article-global">Convert View &rarr; Article</button>
    </div>
  </header>

  <div class="a11y-bar" role="group" aria-label="Reading options">
    <div class="grp">
      <span class="lbl" id="ts-lbl">Text</span>
      <div class="seg-group">
        <button type="button" class="a11y-btn" data-tsize="1" aria-pressed="true" aria-describedby="ts-lbl" title="Normal text size">A</button>
        <button type="button" class="a11y-btn" data-tsize="1.25" aria-pressed="false" aria-describedby="ts-lbl" title="Large text size" style="font-size:1rem">A+</button>
        <button type="button" class="a11y-btn" data-tsize="1.5" aria-pressed="false" aria-describedby="ts-lbl" title="Largest text size" style="font-size:1.12rem">A++</button>
      </div>
    </div>
    <div class="grp">
      <span class="lbl" id="th-lbl">Theme</span>
      <div class="seg-group">
        <button type="button" class="a11y-btn" data-theme-set="light" aria-pressed="true" aria-describedby="th-lbl">Light</button>
        <button type="button" class="a11y-btn" data-theme-set="dark" aria-pressed="false" aria-describedby="th-lbl">Dark</button>
        <button type="button" class="a11y-btn" data-theme-set="contrast" aria-pressed="false" aria-describedby="th-lbl">High contrast</button>
      </div>
    </div>
    <div class="grp grp-actions">
      <button type="button" class="a11y-btn" id="btn-glossary" aria-expanded="false">Plain-English glossary</button>
      <button type="button" class="a11y-btn" id="btn-print">Print this view</button>
      <button type="button" class="a11y-btn" id="btn-share">Share this page</button>
      <button type="button" class="a11y-btn" id="btn-email">Email this page</button>
    </div>
  </div>
  <p class="visually-hidden" id="view-announcer" role="status" aria-live="polite"></p>

  <main id="main-content" tabindex="-1" class="workspace">
  <nav class="nav-views" role="tablist" aria-label="Views">
    <div class="nav-group" role="presentation">
      <span class="nav-group-label">Evidence &amp; checks</span>
      <button type="button" class="view-btn" role="tab" id="tab-mindmap" aria-controls="view-mindmap" data-view="mindmap" aria-selected="true"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v6m0 6v6M3 12h6m6 0h6"/></svg>Mind Map</button>
      <button type="button" class="view-btn" role="tab" id="tab-checks" aria-controls="view-checks" data-view="checks" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>Checks &amp; Sign-off</button>
      <button type="button" class="view-btn" role="tab" id="tab-library" aria-controls="view-library" data-view="library" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>Paper Library</button>
      <button type="button" class="view-btn" role="tab" id="tab-overview" aria-controls="view-overview" data-view="overview" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/></svg>PRISMA &middot; RoB &middot; Trial Bias</button>
      <button type="button" class="view-btn" role="tab" id="tab-forest" aria-controls="view-forest" data-view="forest" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/></svg>Trial Charts &amp; Matrix</button>
      <button type="button" class="view-btn" role="tab" id="tab-netbenefit" aria-controls="view-netbenefit" data-view="netbenefit" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><line x1="4" y1="21" x2="4" y2="14"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="20" y1="21" x2="20" y2="16"/><circle cx="4" cy="11" r="2"/><circle cx="12" cy="9" r="2"/><circle cx="20" cy="13" r="2"/></svg>Base-Rate &amp; Net-Benefit Lab</button>
      <button type="button" class="view-btn" role="tab" id="tab-traditions" aria-controls="view-traditions" data-view="traditions" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/></svg>TCM &amp; Ayurveda</button>
      <button type="button" class="view-btn" role="tab" id="tab-council" aria-controls="view-council" data-view="council" aria-selected="false"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>Model Agreement</button>
    </div>
    <div class="nav-group" role="presentation">
      <span class="nav-group-label exploratory" id="nav-explore-note">Exploratory &middot; hypothesis only, not checked</span>
      <button type="button" class="view-btn exp-tab" role="tab" id="tab-radar" aria-controls="view-radar" data-view="radar" aria-selected="false" aria-describedby="nav-explore-note"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><line x1="12" y1="12" x2="18" y2="6"/></svg>Research Radar<span class="exp-dot" aria-hidden="true"></span></button>
      <button type="button" class="view-btn exp-tab" role="tab" id="tab-omni" aria-controls="view-omni" data-view="omni" aria-selected="false" aria-describedby="nav-explore-note"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>Multi-Omic Network &amp; Repurposing<span class="exp-dot" aria-hidden="true"></span></button>
      <button type="button" class="view-btn exp-tab" role="tab" id="tab-targets" aria-controls="view-targets" data-view="targets" aria-selected="false" aria-describedby="nav-explore-note"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>AlphaFold &amp; Targets<span class="exp-dot" aria-hidden="true"></span></button>
      <button type="button" class="view-btn exp-tab" role="tab" id="tab-viewer3d" aria-controls="view-viewer3d" data-view="viewer3d" aria-selected="false" aria-describedby="nav-explore-note"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/></svg>3D Structures<span class="exp-dot" aria-hidden="true"></span></button>
      <button type="button" class="view-btn exp-tab" role="tab" id="tab-breakthroughs" aria-controls="view-breakthroughs" data-view="breakthroughs" aria-selected="false" aria-describedby="nav-explore-note"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>Global Research &amp; Pipeline<span class="exp-dot" aria-hidden="true"></span></button>
    </div>
  </nav>

  <div class="work-main">
  <div class="safety-strip" id="adjudication-banner">
    <strong>Research Synthesis Only</strong> — Zero personal clinical advice. Every chart, node, and generated article draft links back to its source PMIDs, verbatim quotes, and explicit harms/caveats.
  </div>

  <section class="hero">
    <p class="kicker">Independent Systemic Sclerosis Research Workbench · Patient-Initiated</p>
    <h1 id="q-title"></h1>
  </section>

  <section class="kpis" id="kpi-strip"></section>

  <!-- VIEW 1: INTERACTIVE MIND MAP -->
  <section class="panel active" id="view-mindmap" role="tabpanel" aria-labelledby="tab-mindmap" tabindex="0">
    <div class="mm-layout">
      <div class="mm-svg-wrap">
        <svg id="mm-svg" viewBox="0 0 920 520" role="img" aria-label="Interactive Systemic Sclerosis Knowledge Mind Map"></svg>
      </div>
      <aside class="inspector" id="mm-inspector"></aside>
    </div>
  </section>

  <!-- VIEW 1C: CHECKS & SIGN-OFF (public accountability) -->
  <section class="panel" id="view-checks" role="tabpanel" aria-labelledby="tab-checks" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Where this stands today</h2>
      <p class="sub">The numbers to read before trusting anything on this site. They come from the project database each time this page is built.</p>
      <div class="stand" id="checks-stand"></div>
    </div>
    <div class="card" style="margin-bottom:1rem">
      <h2>Check our work, or tell us what to look up</h2>
      <p class="sub">This is a patient-built project with no clinician on it yet. Two things would help most.</p>
      <ul class="ask-list">
        <li><strong>Three questions, about twenty minutes.</strong> Your judgement on two claims where the AI models disagree, and on one herb and drug interaction entry. &ldquo;This is wrong&rdquo; is the most useful answer, and it is published as wrong.</li>
        <li><strong>Set the next question.</strong> Name a question worth a literature check, a paper we missed, or a trial listing to watch. The software does the searching and the bookkeeping. You decide what is worth asking and what the answer means.</li>
      </ul>
      <div class="check-actions">
        <a class="btn-link" href="https://github.com/gustoking/sclero37/blob/main/CLINICIAN-ASK.md" target="_blank" rel="noopener" data-count="three questions">The three questions</a>
        <a class="btn-link" href="https://github.com/gustoking/sclero37/issues/new?title=Suggestion%3A%20" target="_blank" rel="noopener" data-count="suggest a question">Suggest a question or correction</a>
        <a class="btn-link" href="https://github.com/gustoking/sclero37/blob/main/CONTRIBUTING-CLINICIANS.md" target="_blank" rel="noopener" data-count="how sign-off works">How sign-off is recorded</a>
        <a class="btn-link" href="https://github.com/gustoking/sclero37/blob/main/WHITEPAPER.md" target="_blank" rel="noopener" data-count="methods paper">Methods and limits</a>
      </div>
    </div>
    <div class="grid cols-2" style="margin-bottom:1rem">
      <div class="card">
        <h2>Automated checks</h2>
        <p class="sub">What the software checks about itself. A pass shows the pipeline did what it was told. It does not show that any claim is clinically right.</p>
        <ul class="check-list" id="checks-auto"></ul>
      </div>
      <div class="card">
        <h2>Scheduled checks</h2>
        <p class="sub">These run on a timer on the maintainer&rsquo;s own computer, only while it is switched on. None of them can publish. This page changes only when a new snapshot passes the checks and is pushed by hand.</p>
        <ul class="check-list" id="checks-sched"></ul>
      </div>
    </div>
    <div class="card">
      <h2>Registration and identifiers</h2>
      <p class="sub">Where this work is registered, and where it is not.</p>
      <ul class="check-list" id="checks-reg"></ul>
    </div>
    __COUNT_NOTICE__
  </section>

  <!-- VIEW 1Z: MULTI-MODEL ADVERSARIAL COUNCIL -->
  <section class="panel" id="view-council" role="tabpanel" aria-labelledby="tab-council" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Dual-Model Inter-Rater Agreement (Cohen&rsquo;s &kappa;) &amp; Human Conflict Queue</h2>
      <p class="sub">Cochrane-style dual independent extraction check across <code>model_reviews</code>. Every discrepancy between independent providers routes automatically into the human adjudication queue (<code>engine.py resolve-conflict</code>).</p>
      <div id="agreement-summary" style="margin-bottom:.75rem"></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>PMID</th><th>Field</th><th>Model A</th><th>Model B</th><th>Status</th></tr></thead>
          <tbody id="conflicts-body"></tbody>
        </table>
      </div>
    </div>
    <div class="card" style="margin-bottom:1rem">
      <h2>Multi-Model Adversarial Council · Independent Perspectives Side-by-Side</h2>
      <p class="sub">Different model families (<strong>Gemini Neon</strong>, <strong>Claude Opus 5.5</strong>, <strong>GPT-6.3-Astra</strong>, <strong>Grok 4.5</strong>) independently crunch the same SCLERO37 SQLite database through different scientific lenses, so one model’s reading can be checked against another’s. This reduces single-model blind spots. It does not replace a clinician. Every card carries its live adjudication badge.</p>
    </div>
    <div class="grid cols-2" id="council-cards"></div>
  </section>

  <!-- VIEW 1NB: INTERACTIVE BASE-RATE & DECISION-CURVE NET-BENEFIT SIMULATOR -->
  <section class="panel" id="view-netbenefit" role="tabpanel" aria-labelledby="tab-netbenefit" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Base-Rate Ceiling &amp; Vickers Decision-Curve Net-Benefit Simulator</h2>
      <p class="sub">Inspired by Claude Opus 5.5's audit of CAP (PMID 27111549): test mathematically whether a capillaroscopy prediction model actually beats "Treat None" or "Treat All" at a <strong>4.1% ulcer-naive base rate</strong> vs a <strong>22.0% prior-ulcer base rate</strong>.</p>
      <div class="controls" style="margin-bottom:.85rem">
        <button type="button" class="pill-filter nb-preset" data-prev="4.1" data-auc="0.633" data-pt="10" aria-pressed="true">Ulcer-Naive CAP (4.1%, AUC 0.633)</button>
        <button type="button" class="pill-filter nb-preset" data-prev="4.1" data-auc="0.75" data-pt="10" aria-pressed="false">Ulcer-Naive Optimistic (4.1%, AUC 0.75)</button>
        <button type="button" class="pill-filter nb-preset" data-prev="22.0" data-auc="0.633" data-pt="15" aria-pressed="false">Prior-DU CAP Bootstrap (22.0%, AUC 0.633)</button>
        <button type="button" class="pill-filter nb-preset" data-prev="22.0" data-auc="0.78" data-pt="15" aria-pressed="false">Prior-DU Improved Serial NVC (22.0%, AUC 0.78)</button>
      </div>
      <div class="grid cols-3" style="margin-bottom:1rem">
        <div class="card" style="box-shadow:none;background:var(--surface-alt)">
          <label for="sl-prev" style="font-weight:700;font-size:.86rem">Event Base Rate (Prevalence): <span id="val-prev" style="color:var(--teal)">4.1%</span></label>
          <input id="sl-prev" type="range" min="1" max="45" step="0.1" value="4.1" style="width:100%;margin-top:.4rem">
        </div>
        <div class="card" style="box-shadow:none;background:var(--surface-alt)">
          <label for="sl-auc" style="font-weight:700;font-size:.86rem">Model ROC AUC: <span id="val-auc" style="color:var(--teal)">0.633</span></label>
          <input id="sl-auc" type="range" min="0.55" max="0.92" step="0.001" value="0.633" style="width:100%;margin-top:.4rem">
        </div>
        <div class="card" style="box-shadow:none;background:var(--surface-alt)">
          <label for="sl-pt" style="font-weight:700;font-size:.86rem">Clinical Action Threshold (p<sub>t</sub>): <span id="val-pt" style="color:var(--teal)">10%</span></label>
          <input id="sl-pt" type="range" min="3" max="35" step="1" value="10" style="width:100%;margin-top:.4rem">
        </div>
      </div>
      <div class="grid cols-2">
        <div class="card" style="box-shadow:none;background:var(--surface-alt)">
          <h3>Vickers Decision-Curve Analysis (Net Benefit vs Threshold)</h3>
          <div class="svg-box"><svg id="dca-svg" viewBox="0 0 540 280" role="img" aria-label="Decision curve analysis net benefit plot"></svg></div>
        </div>
        <div class="card" style="box-shadow:none;background:var(--surface-alt)" id="nb-metrics"></div>
      </div>
    </div>

    <div class="card">
      <h2>Hand Disability Coverage Audit (Half of Our Primary Question!)</h2>
      <p class="sub">Tracking HAQ-DI, Cochin Hand Function Scale (CHFS), and SSiDU across our reviewed landmark studies — exposing where vascular trials completely omit hand function.</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>PMID</th><th>Study / Cohort</th><th>n</th><th>Hand Disability Scale</th><th>Finding</th></tr></thead>
          <tbody id="hand-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- VIEW 1A: MULTI-OMIC CONNECTIONS, REPURPOSING & REAL-WORLD SAFETY -->
  <section class="panel" id="view-omni" role="tabpanel" aria-labelledby="tab-omni" tabindex="0">
    <div class="grid cols-2" style="margin-bottom:1rem">
      <div class="card">
        <h2>STRING Real Human Protein Interaction Network</h2>
        <p class="sub">22 verified physical/functional interactions bridging Immune GWAS (purple) &harr; Fibrosis Kinases (blue) &harr; Vascular Receptors (teal).</p>
        <div class="svg-box"><svg id="ppi-svg" viewBox="0 0 560 360" role="img" aria-label="STRING human protein interaction network"></svg></div>
      </div>
      <div class="card">
        <h2>Reactome Enriched SSc Signaling Pathways</h2>
        <p class="sub">Top human pathways enriched across 35 SSc targets (bars show &minus;log10 FDR statistical significance).</p>
        <div class="svg-box"><svg id="reactome-svg" viewBox="0 0 560 360" role="img" aria-label="Reactome pathway enrichment chart"></svg></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:1rem">
      <h2>Kinome &amp; Drug-Repurposing White-Space Scanner (Live ClinicalTrials.gov Gap Check)</h2>
      <p class="sub">Approved drugs hitting top SSc pathways cross-checked against ClinicalTrials.gov — highlighting <strong>0-trial white space</strong> (research hypothesis prioritization only).</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Approved Drug</th><th>SSc Target</th><th>Approved For</th><th>SSc Trials</th><th>Tier</th><th>Scientific Rationale</th></tr>
          </thead>
          <tbody id="repurp-body"></tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-bottom:1rem">
      <h2>GTEx v8 Human Organ Expression Heatmap (Median TPM)</h2>
      <p class="sub"><strong>Scope caveat (per Claude Opus audit):</strong> Healthy post-mortem bulk-tissue RNA abundance — NOT finger microvasculature cell types and NOT drug hepatotoxicity (which runs via CYP3A4 &amp; BSEP transporter inhibition).</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Gene</th><th>Peripheral Artery</th><th>Lung</th><th>Skin</th><th>Esophagus</th><th>Heart</th><th>Liver</th></tr>
          </thead>
          <tbody id="gtex-body"></tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-bottom:1rem">
      <h2>RDKit Medicinal Chemistry · PAINS, Brenk &amp; ADMET Drug-Likeness Screen (14 Compounds)</h2>
      <p class="sub">Real RDKit computational screen comparing Western drugs, white-space repurposing candidates &amp; TCM/Ayurveda compounds. Separates clean oral drugs (<strong>Deucravacitinib, Belumosudil, Sildenafil</strong>) from PAINS/reactive alerts (<strong>Tanshinone IIA quinone, Curcumin Michael acceptor, Triptolide/Withaferin epoxides, Asiaticoside MW 959</strong>).</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Compound</th><th>Class</th><th>MW</th><th>cLogP</th><th>TPSA</th><th>QED</th><th>Lipinski</th><th>PAINS / Brenk Alerts</th><th>Grade</th></tr>
          </thead>
          <tbody id="chem-body"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>openFDA FAERS 2&times;2 Reporting Odds Ratios (ROR + 95% CI Across ~21M FDA Reports)</h2>
      <p class="sub">Denominator-adjusted disproportionality only — raw unnormalized report counts are permanently removed so prescription volume and PAH channelling cannot invert safety rankings.</p>
      <div class="table-wrap" style="margin-bottom:1rem">
        <table>
          <thead><tr><th>Drug</th><th>Hepatotoxicity / Liver</th><th>Hypotension / Dizziness</th><th>Peripheral Oedema</th><th>GI Reflux / Diarrhoea</th></tr></thead>
          <tbody id="ror-body"></tbody>
        </table>
      </div>
      <h3 style="margin-top:1rem">Indication-Stratified Sensitivity Check (PAH vs Non-PAH) &amp; Negative Control (Tooth Fracture)</h3>
      <p class="sub">Directly tests PAH channelling bias (e.g. fatal outcomes in PAH vs non-PAH strata) and validates specificity against a biologically unrelated negative control (<code>TOOTH FRACTURE</code>).</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Endpoint</th><th>Drug</th><th>All FAERS ROR</th><th>PAH-Indicated ROR</th><th>Non-PAH ROR</th></tr></thead>
          <tbody id="ror-strat-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- VIEW 1B: WEBGL 3D DRUG-PROTEIN CO-CRYSTAL STRUCTURES & MOLECULES -->
  <section class="panel" id="view-viewer3d" role="tabpanel" aria-labelledby="tab-viewer3d" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>3D Drug–Protein Binding Structures (Experimental Co-Crystals)</h2>
      <p class="sub">Real experimental X-ray &amp; Cryo-EM crystal structures from RCSB PDB showing <strong>Bosentan, Nifedipine, Tadalafil (Cialis), Sildenafil, Nintedanib &amp; a ROCK inhibitor</strong> bound in the binding sites of their target proteins—plus AlphaFold predicted protein structures &amp; 11 individual 3D drugs/botanicals. Drag to rotate, scroll to zoom.</p>
      <div class="struct-group-tabs" id="struct-group-tabs" role="group" aria-label="3D structure category">
        <button type="button" class="pill-filter" data-sgroup="cocrystals" aria-pressed="true">Drug-in-Protein Pockets (6)</button>
        <button type="button" class="pill-filter" data-sgroup="proteins" aria-pressed="false">AlphaFold 3D Proteins (6)</button>
        <button type="button" class="pill-filter" data-sgroup="molecules" aria-pressed="false">3D Molecules (11)</button>
      </div>
      <div class="struct-picker" id="cocrystal-picker"></div>
      <div class="struct-picker" id="af-struct-picker" hidden></div>
      <div class="struct-picker" id="mol-struct-picker" hidden></div>
      <div class="viewer-layout">
        <div class="stage-card">
          <div class="stage-bar">
            <strong id="stage-title" style="font-size:.95rem">Loading 3D WebGL complex...</strong>
            <div style="display:flex;gap:.35rem;flex-wrap:wrap">
              <button type="button" class="stage-btn" id="btn-pocket-zoom">Zoom to Drug Pocket</button>
              <button type="button" class="stage-btn" id="btn-full-view">Full Protein</button>
              <button type="button" class="stage-btn" id="btn-surface-toggle" aria-pressed="true">Pocket Surface</button>
              <button type="button" class="stage-btn" id="btn-spin" aria-pressed="true">Auto-Spin</button>
              <button type="button" class="stage-btn" id="btn-zoom-in" style="display:none">Zoom +</button>
              <button type="button" class="stage-btn" id="btn-zoom-out" style="display:none">Zoom &minus;</button>
              <button type="button" class="stage-btn" id="btn-reset-3d" style="display:none">Reset</button>
            </div>
          </div>
          <div id="webgl-3d-stage" aria-label="Interactive WebGL 3D protein-drug complex viewer"></div>
          <canvas id="mol-canvas" class="hidden-stage" width="700" height="390" aria-label="Interactive 3D molecular structure viewer"></canvas>
          <div class="legend-3d" id="legend-3d"></div>
        </div>
        <aside class="inspector" id="struct-inspector"></aside>
      </div>
    </div>
  </section>

  <!-- VIEW 1D: 2026-2027 BREAKTHROUGH TRACKER & GLOBAL DATA SILOS -->
  <section class="panel" id="view-breakthroughs" role="tabpanel" aria-labelledby="tab-breakthroughs" tabindex="0">
    <div class="grid cols-2" style="margin-bottom:1rem">
      <div class="card">
        <h2>Global SSc Research Powerhouses (OpenAlex 2024-2026)</h2>
        <p class="sub">Live worldwide publication volume showing USA, Europe/UK, China (#3) &amp; India (#7) side-by-side.</p>
        <div class="svg-box"><svg id="geo-svg" viewBox="0 0 560 320" role="img" aria-label="Global SSc publications by country"></svg></div>
      </div>
      <div class="card">
        <h2>Top Global SSc Institutions (2024-2026)</h2>
        <p class="sub">Leading international centers publishing on systemic sclerosis right now.</p>
        <div id="inst-list"></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:1rem">
      <h2>How Global Research Data Actually Works: USA · Europe/UK · China · India</h2>
      <p class="sub">Real registries, access rules, language/privacy boundaries, and where SCLERO37 bridges international silos.</p>
      <div class="grid cols-2" id="silo-cards"></div>
    </div>

    <div class="grid cols-2">
      <div class="card">
        <h2>Live Breakthrough Preprints (bioRxiv / medRxiv)</h2>
        <p class="sub" id="ppr-sub">Newest preprints months before journal peer review (treat as unverified early findings).</p>
        <div id="preprints-list"></div>
      </div>
      <div class="card">
        <h2>Newest 2026-2027 ClinicalTrials.gov Updates</h2>
        <p class="sub">Most recently updated &amp; recruiting SSc trials (novel biologics, CAR-T, devices, biomarkers).</p>
        <div id="latest-trials-list"></div>
      </div>
    </div>
  </section>

  <!-- VIEW 1C: RESEARCH RADAR & FRONTIER AI SUGGESTIONS -->
  <section class="panel" id="view-radar" role="tabpanel" aria-labelledby="tab-radar" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Research Radar · Suggested Frontier Databases, Models &amp; Investigations</h2>
      <p class="sub">Model-proposed avenues (AlphaFold Kinome, openFDA FAERS, Reactome/STRING, GTEx/HPA, AlphaGenome, Boltz-2/AF3, MedGemma, CD19 CAR-T). Any CircleBot agent can add new leads via <code>python3 engine.py suggest</code>. Strictly research-only.</p>
      <div class="controls" style="margin-bottom:0">
        <button type="button" class="pill-filter radar-flt" data-st="all" aria-pressed="true">All Frontiers</button>
        <button type="button" class="pill-filter radar-flt" data-st="live_ready" aria-pressed="false">Live Ready Now</button>
        <button type="button" class="pill-filter radar-flt" data-st="needs_key" aria-pressed="false">Needs API Key</button>
        <button type="button" class="pill-filter radar-flt" data-st="pending_access" aria-pressed="false">Pending Access / Terms</button>
      </div>
    </div>
    <div class="grid cols-2" id="radar-cards"></div>
  </section>

  <!-- VIEW 2: TRIAL EFFECT CHARTS, META-ANALYSIS & EVIDENCE MATRIX -->
  <section class="panel" id="view-forest" role="tabpanel" aria-labelledby="tab-forest" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Random-Effects Meta-Analysis (DerSimonian&ndash;Laird + Leave-One-Out Sensitivity)</h2>
      <p class="sub">Computable inverse-variance random-effects pooling (Cochran's Q, I&sup2;, &tau;&sup2;) over grounded SSc RCTs — exposing exact sensitivity to high-risk-of-bias trials.</p>
      <div id="meta-container"></div>
    </div>
    <div class="grid">
      <div class="card">
        <h2>Click-to-Inspect Therapy &amp; Evidence Matrix</h2>
        <p class="sub">Click any row below to inspect its Plain-English summary, source PMIDs, or turn it into an article draft.</p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Therapy / Class</th><th>Raynaud's</th><th>Prevent NEW DU</th><th>Heal Active DU</th><th>Safety / Monitoring</th></tr>
            </thead>
            <tbody id="matrix-body"></tbody>
          </table>
        </div>
        <div id="matrix-detail" style="margin-top:1rem"></div>
      </div>
      <div class="card">
        <h2>Clinical Trial &amp; Prediction Effect Comparison</h2>
        <p class="sub">Visual magnitude comparison grounded in our stored source PMIDs (click any PMID to open Europe PMC).</p>
        <div id="forest-list"></div>
      </div>
    </div>
  </section>

  <!-- VIEW 3: ALPHAFOLD & OPEN TARGETS -->
  <section class="panel" id="view-targets" role="tabpanel" aria-labelledby="tab-targets" tabindex="0">
    <div class="grid cols-2">
      <div class="card">
        <h2>AlphaFold 3D Structural Confidence (Top SSc Targets)</h2>
        <p class="sub">Live pLDDT folding breakdown from AlphaFold DB (teal = Very High &gt;90, blue = Confident 70-90, amber = Disordered &lt;50). Click any protein to inspect in 3D or open AlphaFold DB / UniProt.</p>
        <div class="svg-box"><svg id="af-svg" viewBox="0 0 560 320" role="img" aria-label="AlphaFold structural confidence chart"></svg></div>
        <div class="af-links-list" id="af-links"></div>
      </div>
      <div class="card">
        <h2>Open Targets SSc Universe (MONDO_0005100 + Limited SSc)</h2>
        <p class="sub">Top ranked systemic sclerosis biological targets &amp; clinical drug candidates.</p>
        <div id="targets-list"></div>
      </div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h2>Google DeepMind AlphaGenome Variant Impact (AVI) · Top 10 SSc GWAS Risk Loci</h2>
      <p class="sub"><strong>Research Use Only (Molecular &amp; Functional Annotation):</strong> Live AlphaGenome Atlas predictions across genome-verified GRCh38 systemic sclerosis susceptibility variants (splicing, chromatin, TF binding, missense). Never for clinical diagnosis or personal genetic risk prediction. Click any variant to inspect tracks in the official AlphaGenome Atlas.</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th style="white-space:nowrap">Gene / rsID</th><th style="white-space:nowrap">GRCh38 Variant</th><th>SSc Susceptibility Role</th><th style="white-space:nowrap">AVI Phred (Top %)</th><th style="white-space:nowrap">Top Biological Modality</th><th style="white-space:nowrap">Atlas &amp; Ref</th></tr></thead>
          <tbody id="alphagenome-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- VIEW 4: TCM & AYURVEDA CROSSOVERS -->
  <section class="panel" id="view-traditions" role="tabpanel" aria-labelledby="tab-traditions" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>Europe PMC Systemic Sclerosis Literature Volume (TCM &amp; Ayurveda Bioactives)</h2>
      <p class="sub">Live Europe PMC hit counts mapped alongside PubChem CIDs, ChEMBL IDs, strict evidence tiers, and mandatory safety hazards.</p>
      <div class="svg-box"><svg id="trad-svg" viewBox="0 0 760 250" role="img" aria-label="TCM and Ayurveda literature hits chart"></svg></div>
    </div>
    <div class="grid cols-2" id="trad-cards"></div>
  </section>

  <!-- VIEW 5: PRISMA 2020, NUMERIC RISK-OF-BIAS & TRIAL BIAS -->
  <section class="panel" id="view-overview" role="tabpanel" aria-labelledby="tab-overview" tabindex="0">
    <div class="card" style="margin-bottom:1rem">
      <h2>PRISMA 2020 Systematic Review Flow (DB-Generated · Protocol v1.0)</h2>
      <p class="sub">Auditable provenance from <code>PROTOCOL.md</code> and SQLite <code>search_log</code> — tracking every database hit, register, preprint, screening exclusion code, dual-model review, and human verdict.</p>
      <div class="svg-box" style="margin-bottom:.85rem"><svg id="prisma-svg" viewBox="0 0 860 215" role="img" aria-label="PRISMA 2020 flow diagram generated from SQLite"></svg></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th style="white-space:nowrap">Date</th><th style="white-space:nowrap">Source Database</th><th style="white-space:nowrap">Track</th><th style="white-space:nowrap">Sort / Mode</th><th style="white-space:nowrap">Hits</th><th style="white-space:nowrap">New</th><th style="white-space:nowrap">Dups</th><th>Notes</th></tr></thead>
          <tbody id="search-log-body"></tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-bottom:1rem">
      <h2>Computable Numeric Study Metrics &amp; Formal Risk-of-Bias (PROBAST · RoB-2 · ROBINS-I · AMSTAR-2)</h2>
      <p class="sub">Machine-computable numeric outcomes (no prose-only blobs) paired with domain-level risk-of-bias judgements and claim-level human adjudication badges.</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>PMID</th><th>Cohort / Design</th><th>n / Events</th><th>Numeric Estimate (95% CI / AUC)</th><th>Outcome Domain</th><th>RoB Tool &amp; Overall</th><th>Domain Breakdown</th><th>Status</th></tr></thead>
          <tbody id="rob-body"></tbody>
        </table>
      </div>
    </div>

    <div class="grid cols-2">
      <div class="card">
        <h2>Papers by Research Track (Click a Bar to Browse)</h2>
        <p class="sub">Multi-track Europe PMC corpus covering landmarks and 2025-2026 findings.</p>
        <div class="svg-box"><svg id="tracks-svg" viewBox="0 0 540 230" role="img" aria-label="Papers by research track"></svg></div>
      </div>
      <div class="card">
        <h2>ClinicalTrials.gov Publication-Bias Audit (International)</h2>
        <p class="sub">Completed SSc trials (&gt;1 yr) with ZERO posted registry results vs results posted, plus top trial countries.</p>
        <div class="svg-box"><svg id="bias-svg" viewBox="0 0 540 230" role="img" aria-label="Trial publication bias and countries"></svg></div>
      </div>
    </div>
    <div class="card" style="margin-top:1rem">
      <h2>Flagged Completed SSc Trials Without Posted Results</h2>
      <div id="bias-list"></div>
    </div>
  </section>

  <!-- VIEW 6: PAPER LIBRARY -->
  <section class="panel" id="view-library" role="tabpanel" aria-labelledby="tab-library" tabindex="0">
    <div class="card">
      <div class="controls">
        <input id="lib-search" type="search" placeholder="Search papers by drug, gene, PMID, title or keyword...">
        <button type="button" class="pill-filter" data-track="all" aria-pressed="true">All Papers</button>
        <button type="button" class="pill-filter" data-track="frontier" aria-pressed="false">Frontier + Plain-English</button>
        <button type="button" class="pill-filter" data-track="vascular_prevention" aria-pressed="false">Vascular RCTs</button>
        <button type="button" class="pill-filter" data-track="nvc_prediction" aria-pressed="false">NVC Prediction</button>
        <button type="button" class="pill-filter" data-track="hand_disability" aria-pressed="false">Hand Disability</button>
        <button type="button" class="pill-filter" data-track="early_interception" aria-pressed="false">Early / Limited SSc</button>
        <button type="button" class="pill-filter" data-track="cross_tradition" aria-pressed="false">TCM &amp; Ayurveda</button>
        <button type="button" class="pill-filter" data-track="xml" aria-pressed="false">Full-Text XML</button>
      </div>
      <div id="lib-count" class="sub" style="margin-bottom:.65rem"></div>
      <div id="lib-list"></div>
    </div>
  </section>

  </div><!-- /.work-main -->
  </main>

  <p class="print-only" id="print-stamp" style="font-size:9.5pt;color:#333;border-top:1px solid #999;margin-top:1rem;padding-top:.4rem"></p>

  <footer>
    <span>SCLERO37 Independent Research Workbench · Manchester · Static site, no accounts</span>
    <span><a href="reports/SCLERO37-Clinician-Dossier.pdf" target="_blank" rel="noopener" data-count="dossier pdf">Clinician Dossier PDF</a> &middot; <a href="Explore.html">Classic Flat View</a> &middot; <a href="governance.json">Audit record</a> &middot; <a href="known-issues.json">Known issues</a></span>
    __COUNT_FOOTER__
  </footer>
</div>

<!-- ONE-CLICK ARTICLE GENERATOR DRAWER -->
<div class="drawer" id="glossary-drawer" role="dialog" aria-modal="true" aria-labelledby="gloss-title">
  <div class="drawer-box">
    <div class="drawer-head">
      <h3 id="gloss-title">Plain-English Glossary</h3>
      <button type="button" class="btn-ghost" id="gloss-close">Close</button>
    </div>
    <div class="drawer-body">
      <p class="sub" style="margin-top:0">Every technical term this workbench uses, in ordinary words. Research context only &mdash; nothing here is medical advice.</p>
      <div class="controls">
        <input type="search" id="gloss-search" placeholder="Search terms, e.g. AUC, ulcer, bias" aria-label="Search glossary terms">
      </div>
      <div class="pmid-chips" id="gloss-cats" role="group" aria-label="Filter glossary by category"></div>
      <p class="visually-hidden" role="status" aria-live="polite" id="gloss-count"></p>
      <dl id="gloss-list" class="gloss-list"></dl>
    </div>
  </div>
</div>

<div class="drawer" id="article-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
  <div class="drawer-box">
    <div class="drawer-head">
      <h3 id="drawer-title">Article Draft Generator (PMID-Grounded)</h3>
      <button type="button" class="btn-ghost" id="drawer-close">Close</button>
    </div>
    <div class="drawer-body">
      <p class="sub" style="margin-top:0">Generated directly from verified SQLite records, quotes, and citations. Review and human-verify before publishing anywhere.</p>
      <textarea id="article-md" aria-label="Generated article markdown"></textarea>
    </div>
    <div class="drawer-foot">
      <button type="button" class="btn-ghost" id="btn-copy-md">Copy Markdown</button>
      <button type="button" class="btn-primary" id="btn-download-md">Download .md Article</button>
    </div>
  </div>
</div>

<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Dataset",
 "name":"SCLERO37 Systemic Sclerosis Evidence Corpus",
 "description":"Curated corpus and evidence synthesis on systemic sclerosis (scleroderma), focused on whether serial nailfold videocapillaroscopy adds predictive value for digital ulcers beyond prior ulcer history. Includes risk-of-bias assessments, meta-analyses, publication-bias tracking and AI reviews that remain unverified pending human review.",
 "url":"https://gustoking.github.io/sclero37/",
 "license":"https://opensource.org/licenses/MIT",
 "isAccessibleForFree":true,
 "keywords":["systemic sclerosis","scleroderma","nailfold capillaroscopy","digital ulcer","Raynaud phenomenon","evidence synthesis"],
 "creator":{"@type":"Organization","name":"SCLERO37"},
 "measurementTechnique":"Systematic literature synthesis with deterministic quote verification",
 "disclaimer":"Research synthesis only. Not medical advice. Findings are unverified pending human review."}
</script>
<script id="sclero-data" type="application/json">__DATA_JSON__</script>
<script>
const D = JSON.parse(document.getElementById('sclero-data').textContent);
const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const SVG_NS = 'http://www.w3.org/2000/svg';
function el(tag, attrs={}, text=''){
  const n = document.createElementNS(SVG_NS, tag);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k, v);
  if(text) n.textContent = text;
  return n;
}

// Header & KPIs
document.getElementById('gen-stamp').textContent = 'Visual Scientific Workbench · ' + D.generated;
document.getElementById('q-title').textContent = D.question;
const adjEl = document.getElementById('adjudication-banner');
if(D.stats.verdicts === 0){
  adjEl.innerHTML = `<strong>Unadjudicated AI Corpus · 2-Tier Sign-Off</strong> — Tier 1 Owner Triage: <strong>${D.stats.owner_triage || 0}</strong> · Tier 2 Clinician Peer Review: <strong>0 (Pending)</strong> · ${D.stats.frontier_reviews} AI Reviews. Research synthesis only; zero clinical advice or fake clinical sign-off.`;
} else {
  adjEl.style.background = 'var(--teal-soft)'; adjEl.style.borderColor = 'var(--teal-border)'; adjEl.style.borderLeftColor = 'var(--teal)'; adjEl.style.color = 'var(--teal)';
  adjEl.innerHTML = `<strong>${D.stats.verdicts} Clinician Verdict(s) Recorded</strong> (Tier 1 Triage: ${D.stats.owner_triage || 0}) — Research synthesis only, zero clinical advice. Unreviewed AI drafts remain clearly marked.`;
}
// The headline strip states what has been checked, not how much has been collected.
const CK = D.checks || {};
const kpiItems = [
  [D.stats.docs, 'Curated Papers'],
  [(D.agreement || {}).dual_reviewed_papers ?? 0, 'Read by Two AI Models'],
  [D.stats.verdicts, 'Clinician Verdicts', D.stats.verdicts === 0],
  [CK.evals ? CK.evals.passed + '/' + CK.evals.total : 'n/a', 'Automated Checks', !CK.evals || CK.evals.passed < CK.evals.total],
  [CK.issues ? (CK.issues.counts.open || 0) : 'n/a', 'Known Issues Open', !!(CK.issues && CK.issues.counts.open)],
  [D.stats.pub_bias + '/' + D.stats.completed_trials, 'Unpublished Trials']
];
document.getElementById('kpi-strip').innerHTML = kpiItems.map(([v,l,short]) => `<div class="kpi${short ? ' short' : ''}"><strong>${esc(v)}</strong><span>${esc(l)}</span></div>`).join('');

// Checks & Sign-off view
(function renderChecks(){
  const A = D.agreement || {};
  const P = CK.provenance || {};
  const claims = P.claims ?? 0;
  const num = x => typeof x === 'number' ? x.toFixed(2) : 'n/a';
  const links = P.by_link || {};
  const stand = [
    {n: D.stats.verdicts + ' of ' + claims, short: D.stats.verdicts === 0,
     lbl: 'Claims checked by a clinician',
     p: D.stats.verdicts === 0
       ? 'No clinician has checked any claim on this site. Every finding is an unverified AI draft until one does.'
       : 'Checked claims carry the reviewer’s verdict. The rest remain unverified AI drafts.'},
    {n: 'Kappa ' + num(A.verdict_kappa), short: !A.gate_passed,
     lbl: 'Agreement between two AI models',
     p: (A.dual_reviewed_papers ?? 0) + ' papers were read separately by two different models. On the overall verdict their agreement is ' + num(A.verdict_kappa)
        + ', where 0 is chance and 1 is full agreement. This project requires ' + num(A.kappa_threshold) + '. '
        + (A.gate_passed ? 'The threshold is met.' : 'The threshold is not met.')},
    {n: (P.fully_traceable ?? 0) + ' of ' + claims, short: (P.fully_traceable ?? 0) < claims,
     lbl: 'Claims with a complete trail',
     p: 'A complete trail needs five links. Out of ' + claims + ' claims: source ID ' + (links.resolvable_id ?? 0)
        + ', retrieval date ' + (links.retrieval_date ?? 0) + ', extracting model ' + (links.extracting_model ?? 0)
        + ', token and cost record ' + Math.min(links.token_accounting ?? 0, links.cost_accounting ?? 0)
        + ', named human sign-off ' + (links.human_signoff ?? 0) + '.'}
  ];
  document.getElementById('checks-stand').innerHTML = stand.map(x =>
    `<div class="stand-item${x.short ? ' short' : ''}"><strong>${esc(x.n)}</strong><span class="lbl">${esc(x.lbl)}</span><p>${esc(x.p)}</p></div>`).join('');

  const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const day = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? Number(m[3]) + ' ' + MON[Number(m[2]) - 1] + ' ' + m[1] : (iso || 'unknown'); };
  const row = (k, sub, v) => `<li class="check-row"><div class="k">${esc(k)}${sub ? `<small>${esc(sub)}</small>` : ''}</div><div class="v">${v}</div></li>`;
  const chip = (t, cls) => `<span class="chip${cls ? ' ' + cls : ''}">${esc(t)}</span>`;
  const auto = [];
  if(CK.evals){
    const e = CK.evals;
    auto.push(row('Offline test suite', '', chip(e.passed + ' of ' + e.total + ' passing', e.passed < e.total ? 'red' : '')
      + `<p>Last run ${esc(e.at)}. ${esc(e.runs_with_failures)} of ${esc(e.runs)} recorded runs since ${esc(e.first)} had at least one failing check.</p>`));
  }
  if(CK.chain){
    auto.push(row('Audit record', '', chip(CK.chain.entries + ' entries, ' + (CK.chain.intact ? 'chain intact' : 'chain broken'), CK.chain.intact ? '' : 'red')
      + '<p>Each entry is hashed onto the one before it, so a silent edit breaks the chain. <a href="governance.json">Recompute it from governance.json</a>.</p>'));
  }
  if(CK.issues){
    const n = CK.issues.counts;
    const order = ['open', 'accepted', 'enforced', 'fixed'];
    const chips = order.filter(k => n[k]).map(k => chip(n[k] + ' ' + k, k === 'open' ? 'amber' : (k === 'fixed' ? '' : 'blue'))).join('');
    const open = CK.issues.open.map(i => `<li>${esc(i.title)} <small>(${esc(i.severity)})</small></li>`).join('');
    auto.push(row('Known issues', 'Defects found in our own method', chips
      + (open ? `<ul>${open}</ul>` : '')
      + '<p><a href="known-issues.json">Full register, with causes, fixes and lessons</a>.</p>'));
  }
  const sw = (D.prisma || {}).search_window;
  if(sw){
    auto.push(row('Literature search', '', `Last run ${esc(day(sw.last_search))}, ${esc(sw.logged_queries)} logged queries.`
      + '<p>Every search string and hit count is in the PRISMA view.</p>'));
  }
  auto.push(row('Raw data', '', '<a href="api/index.json">Static JSON, with a SHA-256 for every file</a>.'
    + '<p>No login, no key. Each record states its own review status in a sentence.</p>'));
  document.getElementById('checks-auto').innerHTML = auto.join('');

  const paused = CK.intake_paused;
  document.getElementById('checks-sched').innerHTML =
    (paused ? row('Paper intake', 'Paused ' + day(paused.since), chip('Paused', 'amber')
      + '<p>No new papers are being added. Adding unreviewed papers faster than anyone can check them makes this project less trustworthy, not more. Intake resumes once a clinician has checked a claim.</p>') : '')
    + (CK.scheduled || []).map(x => row(x.name, x.when, (paused && x.intake ? chip('Intake paused', 'amber') : '') + esc(x.what))).join('');

  const regWords = {not_registered: ['Not registered', 'amber'], ineligible: ['Not eligible', 'red'], planned: ['Planned', 'blue'], registered: ['Registered', '']};
  document.getElementById('checks-reg').innerHTML = (CK.registrations || []).map(r => {
    const [word, cls] = regWords[r.status] || [r.status, 'amber'];
    const id = String(r.identifier || '');
    const idLine = !id ? '' : /^10\.\d{4,9}\//.test(id)
      ? `<p style="overflow-wrap:anywhere"><a href="https://doi.org/${esc(id)}" target="_blank" rel="noopener">https://doi.org/${esc(id)}</a></p>`
      : /^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/.test(id)
      ? `<p style="overflow-wrap:anywhere"><a href="https://orcid.org/${esc(id)}" target="_blank" rel="noopener">https://orcid.org/${esc(id)}</a></p>`
      : `<p style="overflow-wrap:anywhere">${esc(id)}</p>`;
    return row(r.registry, String(r.scope || '').replace(/-/g, ' '), chip(word, cls) + idLine + (r.note ? `<p>${esc(r.note)}</p>` : ''));
  }).join('') || '<li class="check-row"><div class="v">No registration records in this build.</div></li>';
})();

// View Switching
let currentView = 'mindmap';
const viewBtns = [...document.querySelectorAll('.view-btn')];
const validViews = new Set(viewBtns.map(b => b.dataset.view));
const announcer = document.getElementById('view-announcer');
function showView(v, opts){
  if(!validViews.has(v)) return;
  if(v !== currentView && window.sclero37CountView) window.sclero37CountView(v);
  currentView = v;
  for(const b of viewBtns){
    const on = b.dataset.view === v;
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;               // roving tabindex: one stop for the whole tablist
  }
  const activePanel = document.getElementById('view-' + v);
  for(const p of document.querySelectorAll('.panel')) p.classList.toggle('active', p === activePanel);
  const lbl = viewBtns.find(b => b.dataset.view === v);
  if(announcer && lbl) announcer.textContent = lbl.textContent.trim() + ' view shown';
  if(!opts || opts.hash !== false){
    try{ if(location.hash !== '#' + v) history.replaceState(null, '', '#' + v); }catch(_){}
  }
  if(v === 'viewer3d'){
    init3DOnce().then(() => {
      if(glViewer){ glViewer.resize(); glViewer.render(); }
      if(activeMode3d === 'canvas' && activeStruct) draw3d();
    });
  }
  if(opts && opts.focus && lbl) lbl.focus();
  if(opts && opts.scroll && activePanel){
    const r = activePanel.getBoundingClientRect();
    if(r.top < 0 || r.top > window.innerHeight * 0.48){
      activePanel.scrollIntoView({behavior: PREFERS_LESS_MOTION ? 'auto' : 'smooth', block: 'start'});
    }
  }
}
for(const b of viewBtns) b.onclick = () => showView(b.dataset.view, {scroll:true});
addEventListener('hashchange', () => {
  const h = location.hash.replace(/^#/, '');
  if(validViews.has(h) && h !== currentView) showView(h, {scroll:true, hash:false});
});
// Arrow-key navigation, as expected of a real tablist (WAI-ARIA tabs pattern).
document.querySelector('.nav-views').addEventListener('keydown', e => {
  const i = viewBtns.indexOf(document.activeElement);
  if(i < 0) return;
  let n = null;
  if(e.key === 'ArrowRight' || e.key === 'ArrowDown') n = (i + 1) % viewBtns.length;
  else if(e.key === 'ArrowLeft' || e.key === 'ArrowUp') n = (i - 1 + viewBtns.length) % viewBtns.length;
  else if(e.key === 'Home') n = 0;
  else if(e.key === 'End') n = viewBtns.length - 1;
  if(n === null) return;
  e.preventDefault();
  showView(viewBtns[n].dataset.view, {focus:true});
});

let glViewer = null, activeMode3d = 'webgl', activeComplex = null, showSurface = true;
/* --- Reader preferences: text size + theme, remembered between visits ---- */
const PREFERS_LESS_MOTION = matchMedia('(prefers-reduced-motion: reduce)').matches;
function applyTextSize(v, save){
  document.documentElement.style.setProperty('--tscale', v);
  document.querySelectorAll('[data-tsize]').forEach(b =>
    b.setAttribute('aria-pressed', String(Number(b.dataset.tsize) === Number(v))));
  if(save){ try{ localStorage.setItem('sclero37-tsize', v); }catch(_){} }
}
function applyTheme(t, save){
  const active = t || 'light';
  if(active === 'light') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', active);
  document.querySelectorAll('[data-theme-set]').forEach(b =>
    b.setAttribute('aria-pressed', String(b.dataset.themeSet === active)));
  if(save){ try{ localStorage.setItem('sclero37-theme', active); }catch(_){} }
  if(glViewer && activeComplex) setTimeout(()=>{ glViewer.render(); }, 30);
}
document.querySelectorAll('[data-tsize]').forEach(b => b.onclick = () => applyTextSize(b.dataset.tsize, true));
document.querySelectorAll('[data-theme-set]').forEach(b => b.onclick = () => applyTheme(b.dataset.themeSet, true));
try{
  const ts = localStorage.getItem('sclero37-tsize'); if(ts) applyTextSize(ts, false);
  const th = localStorage.getItem('sclero37-theme'); applyTheme(th || 'light', false);
}catch(_){ applyTheme('light', false); }
document.getElementById('btn-print').onclick = () => window.print();

const SHARE_TEXT = 'SCLERO37 - a patient-initiated evidence resource for systemic sclerosis. '
  + 'Research synthesis only, not medical advice, and nothing in it has been checked by a clinician yet.';
function announceShare(msg){
  const el = document.getElementById('view-announcer');
  if(el) el.textContent = msg;
}
document.getElementById('btn-share').onclick = async () => {
  const url = location.href;
  if(navigator.share){
    try { await navigator.share({title:'SCLERO37', text:SHARE_TEXT, url}); return; }
    catch(e){ if(e && e.name === 'AbortError') return; }
  }
  try { await navigator.clipboard.writeText(url); announceShare('Link copied to the clipboard.'); }
  catch(e){ announceShare('Could not copy automatically. The link is in the address bar.'); }
};
document.getElementById('btn-email').onclick = () => {
  const body = SHARE_TEXT + '\n\n' + location.href
    + '\n\nPlain-English glossary and per-paper summaries are on the page. '
    + 'The underlying data is public JSON at https://gustoking.github.io/sclero37/api/index.json';
  location.href = 'mailto:?subject=' + encodeURIComponent('SCLERO37 - systemic sclerosis evidence')
    + '&body=' + encodeURIComponent(body);
};
// Offline support: keeps a read-only copy usable on hospital wifi that drops out.
if('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')){
  addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(()=>{}));
}
// Printouts get stamped with where they came from and when, so a loose page stays traceable.
addEventListener('beforeprint', () => {
  const t = (viewBtns.find(b => b.dataset.view === currentView) || {}).textContent || '';
  document.getElementById('print-stamp').textContent =
    `SCLERO37 \u00b7 ${t.trim()} \u00b7 data generated ${D.generated} \u00b7 printed ${new Date().toLocaleString()} `
    + `\u00b7 ${location.href} \u00b7 Research synthesis only, not clinical advice. Findings are unverified pending human review.`;
});

/* --- Plain-English glossary ---------------------------------------------- */
const glossTerms = D.glossary || [];
const glossDrawer = document.getElementById('glossary-drawer');
const glossBtn = document.getElementById('btn-glossary');
const glossList = document.getElementById('gloss-list');
const glossSearch = document.getElementById('gloss-search');
let glossCat = 'all', lastFocusBeforeGloss = null;

function renderGloss(){
  const q = (glossSearch.value || '').trim().toLowerCase();
  const hits = glossTerms.filter(t => {
    if(glossCat !== 'all' && t.category !== glossCat) return false;
    if(!q) return true;
    const hay = [t.term, t.short, t.detail].concat(t.aka || []).join(' ').toLowerCase();
    return hay.includes(q);
  });
  document.getElementById('gloss-count').textContent =
    `${hits.length} of ${glossTerms.length} terms shown`;
  glossList.innerHTML = hits.length
    ? hits.map(t => `<dt>${esc(t.term)}<span class="g-cat">${esc(t.category)}</span></dt>
        <dd>${esc(t.short)}</dd>
        <dd class="g-detail">${esc(t.detail)}</dd>`).join('')
    : '<p class="g-empty">No terms match that search.</p>';
}
if(glossTerms.length){
  const cats = ['all', ...new Set(glossTerms.map(t => t.category))];
  document.getElementById('gloss-cats').innerHTML = cats.map(c =>
    `<button type="button" class="pill-filter" data-gcat="${esc(c)}" aria-pressed="${c==='all'}">${esc(c)}</button>`).join('');
  document.querySelectorAll('[data-gcat]').forEach(b => b.onclick = () => {
    glossCat = b.dataset.gcat;
    document.querySelectorAll('[data-gcat]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    renderGloss();
  });
  glossSearch.oninput = renderGloss;
  renderGloss();
} else {
  glossBtn.style.display = 'none';
}
function openGloss(){
  lastFocusBeforeGloss = document.activeElement;
  glossDrawer.classList.add('open');
  glossBtn.setAttribute('aria-expanded','true');
  glossSearch.focus();
}
function closeGloss(){
  glossDrawer.classList.remove('open');
  glossBtn.setAttribute('aria-expanded','false');
  if(lastFocusBeforeGloss) lastFocusBeforeGloss.focus();   // return focus where it came from
}
glossBtn.onclick = openGloss;
document.getElementById('gloss-close').onclick = closeGloss;
glossDrawer.onclick = e => { if(e.target === glossDrawer) closeGloss(); };
document.addEventListener('keydown', e => {
  if(e.key === 'Escape' && glossDrawer.classList.contains('open')) closeGloss();
});

// Article Drawer
const drawer = document.getElementById('article-drawer');
const articleBox = document.getElementById('article-md');
let currentArticleFilename = 'sclero37-article-draft.md';
function openArticle(title, md, filename){
  document.getElementById('drawer-title').textContent = 'Article Draft · ' + title;
  articleBox.value = md;
  currentArticleFilename = filename || 'sclero37-article-draft.md';
  drawer.classList.add('open');
}
document.getElementById('drawer-close').onclick = () => drawer.classList.remove('open');
drawer.onclick = e => { if(e.target === drawer) drawer.classList.remove('open'); };
document.getElementById('btn-copy-md').onclick = async () => {
  try { await navigator.clipboard.writeText(articleBox.value); document.getElementById('btn-copy-md').textContent = 'Copied!'; setTimeout(()=>document.getElementById('btn-copy-md').textContent='Copy Markdown', 1500); } catch {}
};
document.getElementById('btn-download-md').onclick = () => {
  const blob = new Blob([articleBox.value], {type:'text/markdown;charset=utf-8'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = currentArticleFilename; a.click();
};

function makeNodeArticle(node){
  const refs = (node.pmids || []).map(pid => {
    const p = D.papers.find(x => x.pmid === pid);
    return `- **PMID ${pid}**${p ? ` (${p.year}) — ${p.title}` : ''} — https://europepmc.org/article/MED/${pid}`;
  }).join('\n');
  return `# ${node.title}\n\n> *Draft generated from SCLERO37 verified evidence library (${D.generated}). Research synthesis only — not clinical advice.*\n\n## Plain-English Summary\n\n${node.plain}\n\n## Key Verified Findings & Evidence Signals\n\n${node.bullets.map(b => '- ' + b).join('\n')}\n\n## Verified References\n\n${refs || '- See local SQLite evidence ledger'}\n\n## Next Questions for Clinical / Peer Verification\n\n- Verify subgroup denominators (limited vs diffuse SSc), blinding, and external validation across independent cohorts before drawing clinical conclusions.\n`;
}

// 1. MIND MAP
const mmColors = {core:'#005952', nvc:'#00547a', vascular:'#007a74', targets:'#5b3688', traditions:'#c2590a', trials:'#9f1d1d'};
const mmSvg = document.getElementById('mm-svg');
const nodeById = Object.fromEntries(D.mindmap.nodes.map(n => [n.id, n]));
let selectedNode = D.mindmap.nodes[0];

function renderMindMap(){
  mmSvg.innerHTML = '';
  for(const [a,b] of D.mindmap.edges){
    const na = nodeById[a], nb = nodeById[b];
    const mx = (na.x + nb.x)/2, my = (na.y + nb.y)/2 - 18;
    mmSvg.appendChild(el('path', {
      d: `M ${na.x} ${na.y} Q ${mx} ${my} ${nb.x} ${nb.y}`,
      fill: 'none', stroke: '#b4cac5', 'stroke-width': a==='core'||b==='core' ? '2.5' : '1.5',
      'stroke-dasharray': a==='core'||b==='core' ? '' : '5 5'
    }));
  }
  for(const n of D.mindmap.nodes){
    const g = el('g', {class: 'mm-node' + (selectedNode.id===n.id ? ' selected' : ''), tabindex:'0', role:'button', 'aria-label': n.title});
    const bw = n.id==='core' ? 196 : 178;
    const bh = n.id==='core' ? 68 : 60;
    const bx = n.x - bw/2, by = n.y - bh/2;
    g.appendChild(el('rect', {x:bx-5, y:by-5, width:bw+10, height:bh+10, rx:20, fill:mmColors[n.group], opacity:'0.14'}));
    g.appendChild(el('rect', {class:'node-box', x:bx, y:by, width:bw, height:bh, rx:16, fill:mmColors[n.group], stroke:'#fff', 'stroke-width':'2.5'}));
    const lines = n.label.split('\n');
    lines.forEach((ln, idx) => {
      const t = el('text', {
        x:n.x, y:n.y + (idx - (lines.length-1)/2)*18 + 5,
        'text-anchor':'middle', fill:'#fff', 'font-size': n.id==='core'?'14.5':'13.5', 'font-weight':'700'
      }, ln);
      g.appendChild(t);
    });
    const activate = () => { selectedNode = n; renderMindMap(); renderInspector(n); };
    g.onclick = activate;
    g.onkeydown = e => { if(e.key==='Enter'||e.key===' '){ e.preventDefault(); activate(); } };
    mmSvg.appendChild(g);
  }
}

function renderInspector(n){
  const chips = (n.pmids || []).map(pid => `<a class="chip" href="https://europepmc.org/article/MED/${esc(pid)}" target="_blank" rel="noopener">PMID ${esc(pid)} &nearr;</a>`).join('');
  const jumpMap = {
    targets: [
      {view:'targets', label:'Open AlphaFold & Targets'},
      {view:'viewer3d', label:'Open 3D Structures'}
    ],
    vascular: [{view:'forest', label:'Open Trial Charts & Matrix'}],
    traditions: [{view:'traditions', label:'Open TCM & Ayurveda'}],
    trials: [{view:'overview', label:'Open PRISMA & Trial Bias'}],
    nvc: [{view:'netbenefit', label:'Open Net-Benefit Lab'}]
  };
  const jumps = jumpMap[n.id] || [];
  const jumpHtml = jumps.map((j, idx) => `<button type="button" class="btn-ghost" data-mm-jump="${esc(j.view)}" id="ins-jump-${idx}">${esc(j.label)} &rarr;</button>`).join('');
  document.getElementById('mm-inspector').innerHTML = `
    <span class="chip">${esc(n.group.toUpperCase())} NODE</span>
    <h2 style="margin:.45rem 0 .4rem">${esc(n.title)}</h2>
    <div class="plain-box"><strong>Plain English:</strong> ${esc(n.plain)}</div>
    <ul>${n.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul>
    <div class="pmid-chips">${chips}</div>
    <div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.8rem">
      <button type="button" class="btn-primary" id="ins-to-article">Convert Branch &rarr; Article</button>
      <button type="button" class="btn-ghost" id="ins-to-papers">Explore Related Papers</button>
      ${jumpHtml}
    </div>`;
  document.getElementById('ins-to-article').onclick = () => openArticle(n.title, makeNodeArticle(n), `sclero37-${n.id}-article.md`);
  document.getElementById('ins-to-papers').onclick = () => {
    showView('library', {scroll:true});
    setLibTrack(n.tab === 'trials' ? 'all' : n.tab);
  };
  document.querySelectorAll('[data-mm-jump]').forEach(btn => {
    btn.onclick = () => showView(btn.dataset.mmJump, {scroll:true});
  });
}
renderMindMap();
renderInspector(selectedNode);

// 1Z. DUAL-MODEL PER-FIELD AGREEMENT, OPTIMISM GRADIENT & MULTI-MODEL COUNCIL
const ag = D.agreement || {};
const agEl = document.getElementById('agreement-summary');
if(agEl){
  const vk = ag.verdict_kappa !== null && ag.verdict_kappa !== undefined ? ag.verdict_kappa.toFixed(3) : 'n/a';
  const rk = ag.rob_weighted_kappa !== null && ag.rob_weighted_kappa !== undefined ? ag.rob_weighted_kappa.toFixed(3) : 'n/a';
  const og = ag.optimism_gradient || {};
  const bf = ag.by_field || {};
  const fieldRows = Object.entries(bf).map(([fname, st]) => {
    const kStr = st.weighted_kappa !== null && st.weighted_kappa !== undefined
      ? `&kappa;<sub>w</sub> = ${st.weighted_kappa.toFixed(3)} (&kappa;=${st.kappa !== null ? st.kappa.toFixed(3) : 'const'})`
      : (st.kappa !== null && st.kappa !== undefined ? `&kappa; = ${st.kappa.toFixed(3)}` : esc(st.note || 'const'));
    const pillCls = (fname === 'verdict_signal' || fname === 'rob_overall') && (st.agree < st.total) ? 'lvl-none' : 'lvl-good';
    return `<tr><td><code>${esc(fname)}</code></td><td><span class="cell-pill ${pillCls}">${st.agree}/${st.total}</span></td><td>${st.po !== null ? (st.po*100).toFixed(1)+'%' : '—'}</td><td>${st.pe !== null ? (st.pe*100).toFixed(1)+'%' : '—'}</td><td>${kStr}</td></tr>`;
  }).join('');
  agEl.innerHTML = `<div style="display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin-bottom:.65rem">
    <span class="cell-pill ${ag.gate_passed ? 'lvl-good' : 'lvl-none'}">Judgement Gate: ${ag.gate_passed ? 'PASS' : 'FAIL — Clinician Review Required'}</span>
    <span class="chip amber">Verdict &kappa; = ${esc(vk)}</span>
    <span class="chip amber">RoB Weighted &kappa;<sub>w</sub> = ${esc(rk)}</span>
    <span class="chip purple">Dual-Reviewed: ${ag.dual_reviewed_papers||0} papers</span>
    <span class="chip blue">Open Substantive Conflicts: ${(ag.queue||[]).filter(q=>q.status==='open').length}</span>
  </div>
  <div class="safety-strip" style="margin-bottom:.75rem">
    <strong>A directional check, not an agreement statistic.</strong> The first AI reading was more favourable than the critical second reading on <strong>${og.pass1_more_favorable||0}</strong> papers and less favourable on <strong>${og.pass2_more_favorable||0}</strong> (${og.tied_or_unordered||0} tied or not comparable; two-sided sign test p = ${og.sign_test_p ?? 'n/a'}). The critic is shown the first reading and told to criticise it, so a harsher second reading is what this design produces. It does not show that any model is optimistic. The like-for-like agreement figures are in the table below.
  </div>
  <div class="table-wrap" style="margin-bottom:.75rem">
    <table><thead><tr><th>Extraction Field</th><th>Exact Match</th><th>Observed (P<sub>o</sub>)</th><th>Chance (P<sub>e</sub>)</th><th>Per-Field &kappa;</th></tr></thead><tbody>${fieldRows}</tbody></table>
  </div>`;
}
const cfBody = document.getElementById('conflicts-body');
if(cfBody){
  const qRows = ag.queue || [];
  cfBody.innerHTML = qRows.length ? qRows.map(q => `<tr>
    <td>#${q.id}</td>
    <td><a href="https://europepmc.org/article/MED/${esc(q.pmid)}" target="_blank" rel="noopener" style="font-weight:700;color:var(--teal)">PMID ${esc(q.pmid)}</a></td>
    <td><code>${esc(q.field)}</code></td>
    <td><strong>${esc(q.value_a)}</strong><br><small style="color:var(--muted)">${esc(q.provider_a)}</small></td>
    <td><strong>${esc(q.value_b)}</strong><br><small style="color:var(--muted)">${esc(q.provider_b)}</small></td>
    <td><span class="cell-pill ${q.status==='open'?'lvl-none':'lvl-good'}">${esc(q.status.toUpperCase())}</span>${q.resolution ? `<br><small>${esc(q.resolution)}</small>` : ''}</td>
  </tr>`).join('') : '<tr><td colspan="6" style="color:var(--muted)">No dual-model disagreements queued yet.</td></tr>';
}

const councilBox = document.getElementById('council-cards');
if(D.council && D.council.length){
  councilBox.innerHTML = D.council.map(c => `
    <article class="card">
      <div style="display:flex;flex-wrap:wrap;gap:.35rem;margin-bottom:.45rem">
        <span class="cell-pill ${c.adjudication==='verified'?'lvl-good':'lvl-warn'}">${c.adjudication==='verified'?'HUMAN VERIFIED':'UNVERIFIED AI SYNTHESIS'}</span>
        <span class="chip">${esc(c.provider)} · ${esc(c.model)}</span>
        <span class="chip purple">${esc(c.lens)}</span>
        <span class="chip blue">${esc((c.created||'').slice(0,16))}</span>
      </div>
      <h3 style="margin:.15rem 0 .35rem;color:var(--ink)">${esc(c.headline)}</h3>
      <div class="plain-box"><strong>Plain English:</strong> ${esc(c.plain)}</div>
      <div style="font-size:.87rem;margin:.5rem 0"><strong>Discoveries &amp; Connections:</strong><ul style="margin:.25rem 0;padding-left:1.15rem">${(c.discoveries||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>
      <div class="hazard"><strong>Blind Spots / Weaknesses Caught:</strong><ul style="margin:.25rem 0;padding-left:1.15rem">${(c.blind_spots||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>
      <div style="font-size:.87rem;margin:.55rem 0 0"><strong>Testable Hypotheses Proposed:</strong><ul style="margin:.25rem 0;padding-left:1.15rem">${(c.hypotheses||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>
      <div class="pmid-chips" style="margin-top:.6rem">${(c.pmids||[]).map(pid=>`<a class="chip" href="https://europepmc.org/article/MED/${esc(pid)}" target="_blank" rel="noopener">PMID ${esc(pid)} &nearr;</a>`).join('')}</div>
    </article>`).join('');
} else {
  councilBox.innerHTML = '<div class="card"><p>No council submissions recorded yet. Parallel CircleBot agents submit via <code>python3 engine.py council</code>.</p></div>';
}

// 1NB. BASE-RATE & VICKERS DECISION-CURVE NET-BENEFIT SIMULATOR
function normCDF(x){
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const d = 0.3989422804 * Math.exp(-x * x / 2);
  let p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  return x > 0 ? 1 - p : p;
}
function normInv(p){
  // Rational approximation (Acklam/Beasley-Springer) accurate to ~1e-4
  p = Math.max(0.0001, Math.min(0.9999, p));
  const a = [-39.6968302866538, 220.946098424521, -275.928510446969, 138.357751867269, -30.6647980661472, 2.50662827745924];
  const b = [-54.4760987982241, 161.585836858041, -155.698979859887, 66.8013118877197, -13.2806815528857];
  const c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184, -2.54973253934373, 4.37466414146497, 2.93816398269878];
  const d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742];
  const pl = 0.02425, ph = 1 - pl;
  if(p < pl){
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);
  } else if(p <= ph){
    const q = p - 0.5, r = q * q;
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1);
  }
  const q = Math.sqrt(-2 * Math.log(1 - p));
  return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);
}
function binormalMetrics(prev, auc, pt){
  const d = Math.SQRT2 * normInv(auc);
  // Optimal Bayes threshold on binormal score X ~ N(0,1) for controls, N(d,1) for cases:
  // log-likelihood ratio = d*x - d^2/2 = ln((pt/(1-pt)) / (prev/(1-prev)))
  const logOddsRatio = Math.log((pt / (1 - pt)) / (prev / (1 - prev)));
  const xCut = d > 0.01 ? (logOddsRatio / d + d / 2) : 99;
  const sens = 1 - normCDF(xCut - d);
  const spec = normCDF(xCut);
  const tp = 1000 * prev * sens;
  const fp = 1000 * (1 - prev) * (1 - spec);
  const fn = 1000 * prev * (1 - sens);
  const tn = 1000 * (1 - prev) * spec;
  const ppv = (tp + fp) > 0 ? tp / (tp + fp) : 0;
  const npv = (tn + fn) > 0 ? tn / (tn + fn) : 1;
  const w = pt / (1 - pt);
  const nbModel = (tp / 1000) - (fp / 1000) * w;
  const nbAll = prev - (1 - prev) * w;
  return {sens, spec, tp, fp, fn, tn, ppv, npv, nbModel, nbAll};
}
function updateNetBenefit(){
  const prev = parseFloat(document.getElementById('sl-prev').value) / 100;
  const auc = parseFloat(document.getElementById('sl-auc').value);
  const pt = parseFloat(document.getElementById('sl-pt').value) / 100;
  document.getElementById('val-prev').textContent = (prev*100).toFixed(1) + '%';
  document.getElementById('val-auc').textContent = auc.toFixed(3);
  document.getElementById('val-pt').textContent = Math.round(pt*100) + '%';
  const m = binormalMetrics(prev, auc, pt);
  const gain = m.nbModel - Math.max(0, m.nbAll);
  const useful = gain > 0.002;
  document.getElementById('nb-metrics').innerHTML = `
    <span class="chip ${useful?'':'red'}">${useful ? 'POSITIVE NET BENEFIT (+'+ (gain*1000).toFixed(1) +' net TPs / 1,000)' : 'NO MEANINGFUL NET BENEFIT OVER TREAT-NONE / TREAT-ALL'}</span>
    <h3 style="margin:.45rem 0 .4rem">Per 1,000 Patients Screened at ${(pt*100).toFixed(0)}% Risk Threshold</h3>
    <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem;margin:.5rem 0">
      <div class="kpi"><strong>${m.tp.toFixed(1)}</strong><span>True Positives (caught)</span></div>
      <div class="kpi"><strong style="color:var(--red)">${m.fp.toFixed(1)}</strong><span>False Positives (over-flagged)</span></div>
      <div class="kpi"><strong>${(m.ppv*100).toFixed(1)}%</strong><span>PPV (if flagged, true risk)</span></div>
      <div class="kpi"><strong>${(m.npv*100).toFixed(1)}%</strong><span>NPV (if clear, ulcer-free)</span></div>
    </div>
    <div class="plain-box"><strong>Plain-English Verdict:</strong> ${
      !useful
      ? `At a ${(prev*100).toFixed(1)}% base rate and AUC ${auc.toFixed(3)}, flagging patients at a ${(pt*100).toFixed(0)}% action threshold yields ${m.tp.toFixed(1)} true cases vs ${m.fp.toFixed(1)} false alarms per 1,000 (PPV ${(m.ppv*100).toFixed(1)}%) — mathematically failing to beat doing nothing or treating everyone.`
      : `At a ${(prev*100).toFixed(1)}% base rate and AUC ${auc.toFixed(3)}, the model beats both Treat-None and Treat-All by +${(gain*1000).toFixed(1)} net true positives per 1,000 patients (PPV ${(m.ppv*100).toFixed(1)}%, sensitivity ${(m.sens*100).toFixed(0)}%, specificity ${(m.spec*100).toFixed(0)}%).`
    }</div>`;

  // Draw Vickers Decision-Curve SVG
  const svg = document.getElementById('dca-svg');
  svg.innerHTML = '';
  const padL=48, padR=18, padT=18, padB=36, W=540, H=280;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxY = Math.max(0.08, prev * 1.15), minY = -0.02;
  const sx = t => padL + ((t - 0.01) / 0.39) * plotW;
  const sy = nb => padT + ((maxY - Math.max(minY, Math.min(maxY, nb))) / (maxY - minY)) * plotH;
  // Grid & axes
  svg.appendChild(el('line', {x1:padL, y1:sy(0), x2:W-padR, y2:sy(0), stroke:'#64748b', 'stroke-width':'1.5', 'stroke-dasharray':'4 4'}));
  svg.appendChild(el('line', {x1:padL, y1:padT, x2:padL, y2:H-padB, stroke:'#cbd5e1'}));
  svg.appendChild(el('line', {x1:padL, y1:H-padB, x2:W-padR, y2:H-padB, stroke:'#cbd5e1'}));
  // Treat-All curve
  let dAll = '', dMod = '';
  for(let i = 1; i <= 40; i++){
    const t = i / 100;
    const res = binormalMetrics(prev, auc, t);
    dAll += (i===1?'M ':'L ') + `${sx(t).toFixed(1)} ${sy(res.nbAll).toFixed(1)} `;
    dMod += (i===1?'M ':'L ') + `${sx(t).toFixed(1)} ${sy(res.nbModel).toFixed(1)} `;
  }
  svg.appendChild(el('path', {d:dAll, fill:'none', stroke:'#8aa09c', 'stroke-width':'2'}));
  svg.appendChild(el('path', {d:dMod, fill:'none', stroke:'#005952', 'stroke-width':'3'}));
  // Current pt vertical marker
  svg.appendChild(el('line', {x1:sx(pt), y1:padT, x2:sx(pt), y2:H-padB, stroke:'#c2590a', 'stroke-width':'1.8', 'stroke-dasharray':'3 3'}));
  svg.appendChild(el('circle', {cx:sx(pt), cy:sy(m.nbModel), r:5.5, fill:'#005952', stroke:'#fff', 'stroke-width':'2'}));
  svg.appendChild(el('text', {x:padL+6, y:padT+12, 'font-size':'10.5', 'font-weight':'700', fill:'#005952'}, '— Model Net Benefit'));
  svg.appendChild(el('text', {x:padL+135, y:padT+12, 'font-size':'10.5', 'font-weight':'700', fill:'#485e5a'}, '— Treat All   - - Treat None (0)'));
  svg.appendChild(el('text', {x:W/2, y:H-8, 'text-anchor':'middle', 'font-size':'11', 'font-weight':'700', fill:'#485e5a'}, 'Threshold Probability (pt: 1% to 40%)'));
}
['sl-prev','sl-auc','sl-pt'].forEach(id => document.getElementById(id).oninput = updateNetBenefit);
document.querySelectorAll('.nb-preset').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('.nb-preset').forEach(b => b.setAttribute('aria-pressed', b===btn?'true':'false'));
    document.getElementById('sl-prev').value = btn.dataset.prev;
    document.getElementById('sl-auc').value = btn.dataset.auc;
    document.getElementById('sl-pt').value = btn.dataset.pt;
    updateNetBenefit();
  };
});
updateNetBenefit();

document.getElementById('hand-body').innerHTML = (D.hand_coverage || []).map(h => `
  <tr>
    <td><a class="chip" href="https://europepmc.org/article/MED/${esc(h.pmid)}" target="_blank" rel="noopener">PMID ${esc(h.pmid)} &nearr;</a></td>
    <td><strong>${esc(h.cohort)}</strong></td>
    <td>${esc(h.n_total ?? '?')}</td>
    <td><span class="cell-pill ${h.scale==='Not measured'?'lvl-none':'lvl-mod'}">${esc(h.scale)}</span></td>
    <td style="font-size:.86rem;color:var(--muted)">${esc(h.result)}</td>
  </tr>`).join('');

// 1A. MULTI-OMIC NETWORK, REACTOME, GTEX, REPURPOSING & FAERS
const ppiSvg = document.getElementById('ppi-svg');
if(D.ppi && D.ppi.length){
  const clusters = {
    EDNRA:{x:115,y:85,c:'#005952'}, EDNRB:{x:85,y:175,c:'#005952'}, PDE5A:{x:110,y:270,c:'#005952'}, CACNA1C:{x:190,y:320,c:'#005952'}, KDR:{x:210,y:145,c:'#005952'},
    PDGFRB:{x:290,y:95,c:'#00547a'}, PDGFRA:{x:310,y:185,c:'#00547a'}, FGFR2:{x:275,y:265,c:'#00547a'}, FGFR1:{x:365,y:285,c:'#00547a'}, ROCK2:{x:205,y:55,c:'#00547a'}, TGFBR1:{x:385,y:210,c:'#00547a'},
    JAK1:{x:445,y:125,c:'#c2590a'}, TYK2:{x:495,y:195,c:'#c2590a'}, STAT4:{x:485,y:280,c:'#c2590a'}, IL6R:{x:440,y:55,c:'#c2590a'}
  };
  for(const e of D.ppi){
    const a = clusters[e.a], b = clusters[e.b];
    if(!a || !b) continue;
    ppiSvg.appendChild(el('line', {
      x1:a.x, y1:a.y, x2:b.x, y2:b.y,
      stroke: e.score >= 0.9 ? '#0d5f54' : '#94b0aa',
      'stroke-width': e.score >= 0.9 ? '2.6' : '1.4',
      opacity: e.score >= 0.9 ? '0.85' : '0.55'
    }));
  }
  for(const [sym, pos] of Object.entries(clusters)){
    const g = el('g');
    g.appendChild(el('rect', {x:pos.x-34, y:pos.y-14, width:68, height:28, rx:14, fill:pos.c, stroke:'#fff', 'stroke-width':'2'}));
    g.appendChild(el('text', {x:pos.x, y:pos.y+4, 'text-anchor':'middle', fill:'#fff', 'font-size':'11', 'font-weight':'700'}, sym));
    ppiSvg.appendChild(g);
  }
  ppiSvg.appendChild(el('text', {x:12, y:348, 'font-size':'11', 'font-weight':'700', fill:'#005952'}, '● Vascular'));
  ppiSvg.appendChild(el('text', {x:95, y:348, 'font-size':'11', 'font-weight':'700', fill:'#00547a'}, '● Fibrosis / Kinases'));
  ppiSvg.appendChild(el('text', {x:235, y:348, 'font-size':'11', 'font-weight':'700', fill:'#c2590a'}, '● Immune / GWAS'));
  ppiSvg.appendChild(el('text', {x:365, y:348, 'font-size':'11', fill:'#485e5a'}, 'Thick line = STRING >= 0.90'));
}

const rctSvg = document.getElementById('reactome-svg');
if(D.pathways && D.pathways.length){
  const scores = D.pathways.map(p => ({...p, negLog: Math.min(16, -Math.log10(Math.max(1e-16, p.fdr)))}));
  const maxNL = Math.max(1, ...scores.map(s => s.negLog));
  scores.slice(0, 9).forEach((p, i) => {
    const y = 16 + i * 37;
    const bw = Math.max(14, (p.negLog / maxNL) * 175);
    const parent = p.url ? el('a', {href: p.url, target:'_blank', rel:'noopener', 'aria-label': `Open Reactome pathway ${p.name}`}) : el('g', {});
    parent.appendChild(el('rect', {x:2, y:y-4, width:554, height:28, rx:5, fill:'transparent'}));
    parent.appendChild(el('text', {x:8, y:y+15, 'font-size':'11', 'font-weight':'700', fill:'#005952'}, p.name.length > 32 ? p.name.slice(0,31)+'…' : p.name));
    parent.appendChild(el('rect', {x:225, y:y, width:bw, height:20, rx:5, fill:'#19537d'}));
    parent.appendChild(el('text', {x:233+bw, y:y+14, 'font-size':'10.5', 'font-weight':'700', fill:'#19537d'}, `${p.found}/${p.total} · FDR ${p.fdr < 0.001 ? p.fdr.toExponential(1) : p.fdr.toFixed(3)} ↗`));
    rctSvg.appendChild(parent);
  });
}

document.getElementById('repurp-body').innerHTML = (D.repurposing || []).map(r => {
  const pill = r.tier === 'white_space' ? '<span class="cell-pill lvl-strong">WHITE SPACE (0 trials)</span>'
    : r.tier === 'early_frontier' ? '<span class="cell-pill lvl-mod">EARLY FRONTIER</span>'
    : '<span class="cell-pill lvl-unknown">ESTABLISHED</span>';
  const nctLinks = r.ncts.slice(0,3).map(n => `<a href="https://clinicaltrials.gov/study/${esc(n)}" target="_blank" rel="noopener" style="color:var(--teal);font-weight:700;font-size:.8rem;margin-right:.35rem">${esc(n)}</a>`).join('');
  return `<tr>
    <td><strong>${esc(r.drug)}</strong><br><small style="color:var(--muted)">${esc(r.drug_class)}</small></td>
    <td><span class="chip purple">${esc(r.target)}</span></td>
    <td>${esc(r.approved_for)}</td>
    <td><strong>${r.total}</strong> (${r.active} active)<br>${nctLinks}</td>
    <td>${pill}</td>
    <td style="font-size:.85rem;color:var(--muted)">${esc(r.rationale)}</td>
  </tr>`;
}).join('');

function heatStyle(v){
  const intensity = Math.min(1, Math.log10(1 + v) / 2.2);
  const bg = `rgba(13, 95, 84, ${(0.06 + intensity * 0.78).toFixed(2)})`;
  const fg = intensity > 0.52 ? '#ffffff' : '#10232b';
  return `background:${bg};color:${fg};font-weight:700;text-align:center`;
}
document.getElementById('gtex-body').innerHTML = (D.tissues || []).map(t => `
  <tr>
    <td><a href="${esc(t.url)}" target="_blank" rel="noopener" style="font-weight:800;color:var(--teal);text-decoration:none">${esc(t.symbol)} &nearr;</a></td>
    <td style="${heatStyle(t.artery)}">${t.artery}</td>
    <td style="${heatStyle(t.lung)}">${t.lung}</td>
    <td style="${heatStyle(t.skin)}">${t.skin}</td>
    <td style="${heatStyle(t.esophagus)}">${t.esophagus}</td>
    <td style="${heatStyle(t.heart)}">${t.heart}</td>
    <td style="${heatStyle(t.liver)}">${t.liver}</td>
  </tr>`).join('');

document.getElementById('chem-body').innerHTML = (D.chem_screen || []).map(ch => {
  const alerts = [...(ch.pains||[]).map(x=>'PAINS:'+x), ...(ch.brenk||[]).map(x=>'Brenk:'+x)];
  const gCls = ch.grade === 'CLEAN_DRUGLIKE' ? 'lvl-strong' : (ch.grade === 'MODERATE' ? 'lvl-mod' : (ch.grade === 'PAINS_FLAG' ? 'lvl-none' : 'lvl-warn'));
  return `<tr>
    <td style="white-space:nowrap"><strong>${esc(ch.name)}</strong></td>
    <td style="font-size:.82rem;color:var(--muted)">${esc(ch.category)}</td>
    <td style="white-space:nowrap">${ch.mw}</td>
    <td style="white-space:nowrap">${ch.clogp}</td>
    <td style="white-space:nowrap">${ch.tpsa}</td>
    <td style="white-space:nowrap"><strong>${ch.qed}</strong></td>
    <td style="white-space:nowrap">${ch.lipinski}</td>
    <td style="font-size:.8rem;color:var(--muted)">${alerts.length ? esc(alerts.join(', ')) : '<span style="color:#0f6b47;font-weight:700">None</span>'}</td>
    <td style="white-space:nowrap"><span class="cell-pill ${gCls}">${esc(ch.grade.replace('_',' '))}</span></td>
  </tr>`;
}).join('');

const rorByDrug = {};
for(const r of (D.faers_ror || [])){
  rorByDrug[r.drug] = rorByDrug[r.drug] || {};
  rorByDrug[r.drug][r.endpoint] = r;
}
const rorEps = ['Hepatotoxicity / Liver Enzymes','Hypotension / Dizziness','Peripheral Oedema / Fluid Retention','GI Reflux (GERD) / Diarrhoea'];
document.getElementById('ror-body').innerHTML = Object.entries(rorByDrug).map(([drug, eps]) => {
  const cells = rorEps.map(ep => {
    const r = eps[ep];
    if(!r) return '<td>—</td>';
    const cls = r.signal === 'elevated' ? 'lvl-none' : (r.signal === 'mild' ? 'lvl-warn' : 'lvl-good');
    return `<td style="white-space:nowrap"><span class="cell-pill ${cls}">ROR ${r.ror.toFixed(2)}</span><br><small style="color:var(--muted)">[${r.ci_low}–${r.ci_high}] · n=${r.a.toLocaleString()}</small></td>`;
  }).join('');
  return `<tr><td style="white-space:nowrap"><strong>${esc(drug)}</strong></td>${cells}</tr>`;
}).join('');

const stratMap = {};
for(const s of (D.faers_ror_stratified || [])){
  const key = s.endpoint + '||' + s.drug;
  stratMap[key] = stratMap[key] || {endpoint: s.endpoint, drug: s.drug};
  stratMap[key][s.stratum] = s;
}
function fmtStratCell(r){
  if(!r) return '<td style="color:var(--muted)">—</td>';
  const cls = r.signal === 'elevated' ? 'lvl-none' : (r.signal === 'mild' ? 'lvl-warn' : 'lvl-good');
  return `<td style="white-space:nowrap"><span class="cell-pill ${cls}">ROR ${r.ror.toFixed(2)}</span><br><small style="color:var(--muted)">[${r.ci_low}–${r.ci_high}] · n=${r.a.toLocaleString()}</small></td>`;
}
const stratBody = document.getElementById('ror-strat-body');
if(stratBody){
  const rows = Object.values(stratMap);
  stratBody.innerHTML = rows.length ? rows.map(x => `<tr>
    <td><strong>${esc(x.endpoint)}</strong></td>
    <td style="white-space:nowrap"><strong>${esc(x.drug)}</strong></td>
    ${fmtStratCell(x.all_faers)}
    ${fmtStratCell(x.pah_indicated)}
    ${fmtStratCell(x.non_pah)}
  </tr>`).join('') : '<tr><td colspan="5" style="color:var(--muted)">Run <code>python3 engine.py faers-stratified</code> to populate PAH vs non-PAH strata and negative control.</td></tr>';
}

// 1B. INTERACTIVE 3D PROTEIN & MOLECULE VIEWER (Pure Canvas 3D — zero external dependencies)
const canvas3d = document.getElementById('mol-canvas');
const ctx3d = canvas3d.getContext('2d');
let activeStruct = (D.structures_3d && D.structures_3d[0]) || null;
let rotX = 0.35, rotY = 0.55, zoom3d = 1.0, dragging3d = false, lastX = 0, lastY = 0;
// Continuous motion is a vestibular trigger: start still when the reader asks for less motion.
let autoSpin = !matchMedia('(prefers-reduced-motion: reduce)').matches;

const CPK = {C:'#7f95a3', O:'#e64545', N:'#3b82f6', S:'#eab308', F:'#22c55e', Cl:'#16a34a', Br:'#a16207', P:'#f97316', H:'#cbd5e1'};
function plddtColor(v){
  if(v >= 90) return '#0053d6';
  if(v >= 70) return '#65cbf3';
  if(v >= 50) return '#ffdb13';
  return '#ff7d45';
}
function proj3d(x, y, z, w, h){
  const cy = Math.cos(rotY), sy = Math.sin(rotY);
  const cx = Math.cos(rotX), sx = Math.sin(rotX);
  const x1 = x * cy - z * sy;
  const z1 = x * sy + z * cy;
  const y2 = y * cx - z1 * sx;
  const z2 = y * sx + z1 * cx;
  const fov = 3.0;
  const scale = (Math.min(w, h) * 0.40 * fov * zoom3d) / (fov - z2 * 0.72);
  return {sx: w/2 + x1 * scale, sy: h/2 - y2 * scale, z: z2, s: scale};
}
function draw3d(){
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas3d.getBoundingClientRect();
  if(rect.width > 0 && rect.height > 0){
    const tw = Math.round(rect.width * dpr), th = Math.round(rect.height * dpr);
    if(canvas3d.width !== tw || canvas3d.height !== th){ canvas3d.width = tw; canvas3d.height = th; }
  }
  const w = canvas3d.width, h = canvas3d.height;
  ctx3d.clearRect(0, 0, w, h);
  if(!activeStruct) return;
  const geom = activeStruct.geom || {};
  if(activeStruct.kind === 'protein' && geom.ca && geom.ca.length > 1){
    const pts = geom.ca.map(p => ({...proj3d(p[0], p[1], p[2], w, h), plddt: p[3]}));
    const segs = [];
    for(let i = 0; i < pts.length - 1; i++){
      segs.push({a: pts[i], b: pts[i+1], z: (pts[i].z + pts[i+1].z)/2, plddt: (pts[i].plddt + pts[i+1].plddt)/2});
    }
    segs.sort((u,v) => u.z - v.z);
    ctx3d.lineCap = 'round';
    for(const sg of segs){
      const depthAlpha = Math.max(0.38, Math.min(1.0, 0.78 + sg.z * 0.30));
      const lw = Math.max(3.6, (sg.a.s / 140) * 5.2);
      ctx3d.strokeStyle = 'rgba(7,18,24,0.55)';
      ctx3d.globalAlpha = depthAlpha;
      ctx3d.lineWidth = lw + 2.2;
      ctx3d.beginPath();
      ctx3d.moveTo(sg.a.sx, sg.a.sy);
      ctx3d.lineTo(sg.b.sx, sg.b.sy);
      ctx3d.stroke();
      ctx3d.strokeStyle = plddtColor(sg.plddt);
      ctx3d.lineWidth = lw;
      ctx3d.beginPath();
      ctx3d.moveTo(sg.a.sx, sg.a.sy);
      ctx3d.lineTo(sg.b.sx, sg.b.sy);
      ctx3d.stroke();
    }
    ctx3d.globalAlpha = 1;
  } else if(activeStruct.kind === 'molecule' && geom.atoms){
    const pts = geom.atoms.map(a => ({...proj3d(a[0], a[1], a[2], w, h), el: a[3]}));
    const items = [];
    for(const [i, j, ord] of (geom.bonds || [])){
      if(pts[i] && pts[j]) items.push({type:'bond', a:pts[i], b:pts[j], ord, z:(pts[i].z+pts[j].z)/2 - 0.01});
    }
    pts.forEach(p => items.push({type:'atom', p, z:p.z}));
    items.sort((u,v) => u.z - v.z);
    for(const it of items){
      if(it.type === 'bond'){
        ctx3d.strokeStyle = 'rgba(205,224,232,0.82)';
        ctx3d.lineWidth = it.ord >= 2 ? 5.0 : 3.0;
        ctx3d.beginPath();
        ctx3d.moveTo(it.a.sx, it.a.sy);
        ctx3d.lineTo(it.b.sx, it.b.sy);
        ctx3d.stroke();
      } else {
        const p = it.p;
        const rad = Math.max(7.5, (p.el === 'C' ? 11.5 : 14.0) * (0.88 + p.z * 0.22) * zoom3d);
        const col = CPK[p.el] || '#94a3b8';
        ctx3d.fillStyle = col;
        ctx3d.beginPath();
        ctx3d.arc(p.sx, p.sy, rad, 0, Math.PI * 2);
        ctx3d.fill();
        ctx3d.strokeStyle = 'rgba(255,255,255,0.45)';
        ctx3d.lineWidth = 1.4;
        ctx3d.stroke();
        if(p.el !== 'C'){
          ctx3d.fillStyle = '#fff';
          ctx3d.font = `700 ${Math.max(11, Math.round(rad*1.0))}px system-ui`;
          ctx3d.textAlign = 'center';
          ctx3d.textBaseline = 'middle';
          ctx3d.fillText(p.el, p.sx, p.sy);
        }
      }
    }
  }
}
function tick3d(){
  if(currentView === 'viewer3d' && activeMode3d === 'canvas' && activeStruct){
    if(autoSpin && !dragging3d) rotY += 0.008;
    draw3d();
  }
  requestAnimationFrame(tick3d);
}
requestAnimationFrame(tick3d);

canvas3d.onpointerdown = e => { dragging3d = true; lastX = e.clientX; lastY = e.clientY; canvas3d.setPointerCapture(e.pointerId); };
canvas3d.onpointermove = e => {
  if(!dragging3d) return;
  rotY += (e.clientX - lastX) * 0.012;
  rotX += (e.clientY - lastY) * 0.012;
  lastX = e.clientX; lastY = e.clientY;
};
canvas3d.onpointerup = () => { dragging3d = false; };
document.getElementById('btn-zoom-in').onclick = () => { zoom3d = Math.min(2.2, zoom3d * 1.18); };
document.getElementById('btn-zoom-out').onclick = () => { zoom3d = Math.max(0.55, zoom3d / 1.18); };
document.getElementById('btn-reset-3d').onclick = () => { rotX = 0.35; rotY = 0.55; zoom3d = 1.0; };

function selectStruct(item){
  activeMode3d = 'canvas';
  activeStruct = item;
  webglEl.classList.add('hidden-stage');
  canvas3d.classList.remove('hidden-stage');
  document.getElementById('btn-pocket-zoom').style.display='none';
  document.getElementById('btn-full-view').style.display='none';
  document.getElementById('btn-surface-toggle').style.display='none';
  document.getElementById('btn-zoom-in').style.display='';
  document.getElementById('btn-zoom-out').style.display='';
  document.getElementById('btn-reset-3d').style.display='';
  rotX = 0.35; rotY = 0.55; zoom3d = 1.0;
  document.querySelectorAll('.struct-chip').forEach(b => b.setAttribute('aria-pressed', b.dataset.sid === item.id ? 'true' : 'false'));
  document.getElementById('stage-title').textContent = `${item.name} · ${item.subtitle}`;
  document.getElementById('legend-3d').innerHTML = item.kind === 'protein'
    ? '<span><i class="dot" style="background:#0053d6"></i>Very High (&gt;90)</span><span><i class="dot" style="background:#65cbf3"></i>Confident (70-90)</span><span><i class="dot" style="background:#ffdb13"></i>Low (50-70)</span><span><i class="dot" style="background:#ff7d45"></i>Disordered (&lt;50)</span>'
    : '<span><i class="dot" style="background:#7f95a3"></i>Carbon (C)</span><span><i class="dot" style="background:#e64545"></i>Oxygen (O)</span><span><i class="dot" style="background:#3b82f6"></i>Nitrogen (N)</span><span><i class="dot" style="background:#eab308"></i>Sulfur (S)</span><span><i class="dot" style="background:#22c55e"></i>F/Cl</span>';
  const m = item.meta || {};
  const g = item.geom || {};
  const statLine = item.kind === 'protein'
    ? `AlphaFold DB 3D Backbone · ${g.total_residues || '?'} amino acids · mean pLDDT ${m.mean_plddt || '?'}`
    : `PubChem ${g.is_3d ? '3D Conformer' : '2D Structure'} · ${g.heavy_atoms || '?'} heavy atoms · ${g.bonds_count || '?'} bonds`;
  const afEntryUrl = item.kind === 'protein' && m.uniprot
    ? `https://alphafold.ebi.ac.uk/entry/${m.model_id || ('AF-' + m.uniprot + '-F1')}`
    : (m.source_url || item.source_url || '');
  const afEntryLabel = item.kind === 'protein'
    ? `AlphaFold DB (${m.model_id || ('AF-' + (m.uniprot || '') + '-F1')})`
    : (m.pubchem_cid ? `PubChem CID ${m.pubchem_cid}` : 'Open Source Database');
  const afMatch = item.kind === 'protein' && m.symbol ? (D.alphafold || []).find(a => a.symbol === m.symbol) : null;
  document.getElementById('struct-inspector').innerHTML = `
    <span class="chip ${item.kind==='molecule'?'purple':''}">${esc(m.category || item.kind)}</span>
    <h2 style="margin:.45rem 0 .25rem">${esc(item.name)}</h2>
    <p style="font-size:.84rem;font-weight:700;color:var(--teal);margin:0 0 .5rem">${esc(statLine)}</p>
    <div class="plain-box"><strong>Plain English:</strong> ${esc(m.plain || '')}</div>
    <p style="font-size:.88rem;color:var(--muted);margin:.5rem 0"><strong>Molecular Target / Role:</strong> ${esc(m.target_note || '')}</p>
    <div class="hazard"><strong>Safety / Research Caveat:</strong> ${esc(m.hazard || '')}</div>
    <div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.8rem">
      ${afEntryUrl ? `<a class="chip" href="${esc(afEntryUrl)}" target="_blank" rel="noopener">${esc(afEntryLabel)} &nearr;</a>` : ''}
      ${item.kind === 'protein' && m.uniprot ? `<a class="chip blue" href="https://www.uniprot.org/uniprotkb/${esc(m.uniprot)}/entry" target="_blank" rel="noopener">UniProt ${esc(m.uniprot)} &nearr;</a>` : ''}
      ${afMatch && afMatch.target_url ? `<a class="chip purple" href="${esc(afMatch.target_url)}" target="_blank" rel="noopener">Open Targets &nearr;</a>` : ''}
      <button type="button" class="btn-primary" id="btn-struct-art">Convert Structure &rarr; Article</button>
    </div>`;
  document.getElementById('btn-struct-art').onclick = () => {
    const md = `# 3D Structural Profile: ${item.name}\n\n- **Category:** ${m.category || item.kind}\n- **Geometry:** ${statLine}\n- **Source:** ${afEntryUrl}\n\n## Plain-English Explainer\n${m.plain || ''}\n\n## Biological Target & Mechanism\n${m.target_note || ''}\n\n## Safety & Research Caveats\n${m.hazard || ''}\n`;
    openArticle(item.name, md, `sclero37-3d-${item.id.replace(/[^a-z0-9]+/gi,'-')}.md`);
  };
  draw3d();
}

// WEBGL 3Dmol.js CO-CRYSTAL VIEWER
const webglEl = document.getElementById('webgl-3d-stage');
// (glViewer, activeMode3d, activeComplex, showSurface initialized near top of script)
// 3Dmol.js is 656KB. Fetch it the first time someone opens the 3D view, not on
// every page load, so the default view paints without waiting for it.
let mol3dPromise = null, viewer3dStarted = false, activeStructGroup = 'cocrystals';
function ensure3Dmol(){
  if(typeof $3Dmol !== 'undefined') return Promise.resolve();
  if(mol3dPromise) return mol3dPromise;
  mol3dPromise = new Promise((resolve, reject) => {
    const sc = document.createElement('script');
    sc.src = 'assets/3Dmol-min.js';
    sc.onload = () => resolve();
    sc.onerror = () => reject(new Error('3D engine (3Dmol.js) could not be loaded'));
    document.head.appendChild(sc);
  });
  return mol3dPromise;
}
function setStructGroup(grp){
  activeStructGroup = grp;
  document.querySelectorAll('#struct-group-tabs [data-sgroup]').forEach(b =>
    b.setAttribute('aria-pressed', b.dataset.sgroup === grp ? 'true' : 'false'));
  const cpEl = document.getElementById('cocrystal-picker');
  const afEl = document.getElementById('af-struct-picker');
  const mlEl = document.getElementById('mol-struct-picker');
  if(cpEl) cpEl.hidden = grp !== 'cocrystals';
  if(afEl) afEl.hidden = grp !== 'proteins';
  if(mlEl) mlEl.hidden = grp !== 'molecules';
}
async function openStructureById(sid){
  viewer3dStarted = true;
  showView('viewer3d', {scroll:true});
  const cx = (D.cocrystals || []).find(x => x.id === sid);
  if(cx){
    setStructGroup('cocrystals');
    await loadComplex(cx);
    return;
  }
  const st = (D.structures_3d || []).find(x => x.id === sid);
  if(st){
    setStructGroup(st.kind === 'protein' ? 'proteins' : 'molecules');
    selectStruct(st);
  }
}
async function init3DOnce(){
  if(viewer3dStarted) return;
  viewer3dStarted = true;
  if(location.protocol === 'file:' && D.structures_3d && D.structures_3d.length){
    setStructGroup('proteins');
    selectStruct(D.structures_3d[0]);
    return;
  }
  if(D.cocrystals && D.cocrystals.length){
    setStructGroup('cocrystals');
    await loadComplex(D.cocrystals[0]);
  }else if(D.structures_3d && D.structures_3d.length){
    setStructGroup('proteins');
    selectStruct(D.structures_3d[0]);
  }
}
const pdbCache = {};
let complexLoadSeq = 0, activeFocus = null;

async function loadComplex(cx){
  activeMode3d = 'webgl';
  activeComplex = cx;
  setStructGroup('cocrystals');
  webglEl.classList.remove('hidden-stage');
  canvas3d.classList.add('hidden-stage');
  document.getElementById('btn-pocket-zoom').style.display='';
  document.getElementById('btn-full-view').style.display='';
  document.getElementById('btn-surface-toggle').style.display='';
  document.getElementById('btn-zoom-in').style.display='none';
  document.getElementById('btn-zoom-out').style.display='none';
  document.getElementById('btn-reset-3d').style.display='none';
  document.querySelectorAll('.struct-chip').forEach(b => b.setAttribute('aria-pressed', b.dataset.sid === cx.id ? 'true' : 'false'));
  document.getElementById('stage-title').textContent = `${cx.name} · ${cx.method}`;
  document.getElementById('legend-3d').innerHTML =
    '<span><i class="dot" style="background:#38bdf8"></i>Protein Helices (Ribbon)</span>' +
    '<span><i class="dot" style="background:#f59e0b"></i>Bound Drug (Ligand)</span>' +
    '<span><i class="dot" style="background:#e2e8f0"></i>Binding Pocket Residues (5 Å)</span>';
  document.getElementById('struct-inspector').innerHTML = `
    <span class="chip">REAL CO-CRYSTAL · PDB ${esc(cx.pdb_id)}</span>
    <h2 style="margin:.45rem 0 .25rem">${esc(cx.name)}</h2>
    <p style="font-size:.84rem;font-weight:700;color:var(--teal);margin:0 0 .5rem">${esc(cx.protein)} &middot; ${esc(cx.method)}</p>
    <div class="plain-box"><strong>Binding Site (Plain English):</strong> ${esc(cx.plain)}</div>
    <p style="font-size:.88rem;color:var(--muted);margin:.5rem 0"><strong>Mechanism &amp; Clinical Context:</strong> ${esc(cx.mechanism)}</p>
    <div class="hazard"><strong>Research Caveat:</strong> ${esc(cx.caveat)}</div>
    <div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.8rem">
      <a class="chip" href="https://www.rcsb.org/structure/${esc(cx.pdb_id)}" target="_blank" rel="noopener">Open RCSB PDB ${esc(cx.pdb_id)} &nearr;</a>
      <a class="chip blue" href="${esc(cx.file)}" download>Download PDB</a>
      <button type="button" class="btn-primary" id="btn-struct-art">Convert 3D Complex &rarr; Article</button>
    </div>`;
  document.getElementById('btn-struct-art').onclick = () => {
    const md = `# 3D Drug-Protein Co-Crystal Analysis: ${cx.name} (PDB ${cx.pdb_id})\n\n- **Protein:** ${cx.protein}\n- **Bound Drug Ligand:** ${cx.drug} (\`${cx.ligand}\`)\n- **Experimental Method:** ${cx.method}\n- **RCSB PDB Source:** https://www.rcsb.org/structure/${cx.pdb_id}\n\n## Binding Site (Plain English)\n${cx.plain}\n\n## Clinical & Molecular Context\n${cx.mechanism}\n\n## Research Caveat\n${cx.caveat}\n`;
    openArticle(cx.name, md, `sclero37-pdb-${cx.pdb_id.toLowerCase()}.md`);
  };

  const loadToken = ++complexLoadSeq;
  try{
    await ensure3Dmol();
    if(!glViewer){
      glViewer = $3Dmol.createViewer(webglEl, {backgroundColor:'#0a161e'});
    }
    if(!glViewer) throw new Error('WebGL is unavailable in this browser');
    if(!pdbCache[cx.file]){
      document.getElementById('stage-title').textContent = `Loading ${cx.name} (PDB ${cx.pdb_id})…`;
      const r = await fetch(cx.file);
      if(!r.ok) throw new Error(`could not fetch ${cx.file} (HTTP ${r.status})`);
      const txt = await r.text();
      if(!/^(ATOM|HETATM)/m.test(txt)) throw new Error(`${cx.file} is not a PDB file`);
      pdbCache[cx.file] = txt;
    }
    if(loadToken !== complexLoadSeq) return;
    document.getElementById('stage-title').textContent = `${cx.name} · ${cx.method}`;
    glViewer.clear();
    glViewer.resize();
    glViewer.addModel(pdbCache[cx.file], 'pdb');
    // Protein cartoon ribbon in sleek spectrum
    glViewer.setStyle({hetflag:false}, {cartoon:{color:'spectrum', opacity:0.92}});
    // Highlight binding-pocket protein sidechains within 5A of the drug!
    // Some PDB entries hold several copies of the drug (e.g. 1UDU chains A+B): focus on the first copy.
    const firstLig = glViewer.selectedAtoms({resn:cx.ligand})[0];
    if(!firstLig) throw new Error(`ligand ${cx.ligand} not found in PDB ${cx.pdb_id}`);
    const focus = {resn:cx.ligand, chain:firstLig.chain, resi:firstLig.resi};
    activeFocus = focus;
    glViewer.addStyle({hetflag:false, within:{distance:5, sel:focus}}, {stick:{radius:0.14, colorscheme:'whiteCarbon'}});
    // Bound drug molecule in bold glowing gold-carbon sticks + spheres!
    glViewer.setStyle({resn:cx.ligand}, {stick:{radius:0.28, colorscheme:'yellowCarbon'}, sphere:{scale:0.26, colorscheme:'yellowCarbon'}});
    if(showSurface){
      glViewer.addSurface($3Dmol.SurfaceType.VDW, {opacity:0.42, color:'#38bdf8'}, {hetflag:false, within:{distance:6.5, sel:focus}});
    }
    glViewer.zoomTo(focus);
    glViewer.zoom(0.75);
    glViewer.spin(autoSpin ? 'y' : false, 0.35);
    glViewer.render();
  }catch(err){
    if(loadToken !== complexLoadSeq) return;
    const isFile = location.protocol === 'file:';
    document.getElementById('stage-title').textContent = isFile
      ? `Local file:// mode blocks PDB fetch for ${cx.pdb_id} — run a local server or switch to AlphaFold 3D Proteins`
      : `Could not load ${cx.name}: ${err.message}`;
    if(isFile){
      const ins = document.getElementById('struct-inspector');
      if(ins && !document.getElementById('btn-file-fallback')){
        const note = document.createElement('div');
        note.className = 'plain-caveat';
        note.innerHTML = '<strong>Opened directly from disk (<code>file://</code>):</strong> Browsers block local PDB file fetches for security. Run <code>python3 -m http.server</code> in this folder for WebGL co-crystals, or view the 17 embedded 3D models below. <button type="button" class="mini-btn" id="btn-file-fallback" style="margin-top:.45rem">Open AlphaFold 3D Proteins &rarr;</button>';
        ins.appendChild(note);
        document.getElementById('btn-file-fallback').onclick = () => {
          if(D.structures_3d && D.structures_3d.length) openStructureById(D.structures_3d[0].id);
        };
      }
    }
  }
}

document.getElementById('btn-pocket-zoom').onclick = () => { if(glViewer && activeComplex){ glViewer.zoomTo(activeFocus || {resn:activeComplex.ligand}, 350); glViewer.zoom(0.75); glViewer.render(); } };
document.getElementById('btn-full-view').onclick = () => { if(glViewer){ glViewer.zoomTo({}, 350); glViewer.render(); } };
document.getElementById('btn-surface-toggle').onclick = e => {
  showSurface = !showSurface;
  e.target.setAttribute('aria-pressed', showSurface ? 'true' : 'false');
  if(activeComplex) loadComplex(activeComplex);
};
// Keep the Auto-Spin button honest about whether it is actually spinning.
document.getElementById('btn-spin').setAttribute('aria-pressed', String(autoSpin));
document.getElementById('btn-spin').onclick = e => {
  autoSpin = !autoSpin;
  e.target.setAttribute('aria-pressed', autoSpin ? 'true' : 'false');
  if(glViewer) glViewer.spin(autoSpin ? 'y' : false, 0.35);
};

let resize3dTimer = null;
addEventListener('resize', () => {
  if(currentView !== 'viewer3d') return;
  clearTimeout(resize3dTimer);
  resize3dTimer = setTimeout(() => {
    if(activeMode3d === 'webgl' && glViewer){ glViewer.resize(); glViewer.render(); }
    else if(activeMode3d === 'canvas' && activeStruct){ draw3d(); }
  }, 120);
});

const cp = document.getElementById('cocrystal-picker');
if(D.cocrystals && D.cocrystals.length){
  cp.innerHTML = D.cocrystals.map(cx => `<button type="button" class="struct-chip" data-sid="${esc(cx.id)}" aria-pressed="false" style="border-color:var(--teal)">${esc(cx.name)}</button>`).join('');
  cp.querySelectorAll('.struct-chip').forEach(btn => btn.onclick = () => {
    const hit = D.cocrystals.find(x => x.id === btn.dataset.sid);
    if(hit) loadComplex(hit);
  });
}

const afPicker = document.getElementById('af-struct-picker');
const molPicker = document.getElementById('mol-struct-picker');
const afStructs = (D.structures_3d || []).filter(s => s.kind === 'protein');
const molStructs = (D.structures_3d || []).filter(s => s.kind === 'molecule');
if(afPicker && afStructs.length){
  afPicker.innerHTML = afStructs.map(s => `<button type="button" class="struct-chip" data-sid="${esc(s.id)}" aria-pressed="false">${esc(s.name)}</button>`).join('');
  afPicker.querySelectorAll('.struct-chip').forEach(btn => btn.onclick = () => {
    const hit = afStructs.find(x => x.id === btn.dataset.sid);
    if(hit){ setStructGroup('proteins'); selectStruct(hit); }
  });
}
if(molPicker && molStructs.length){
  molPicker.innerHTML = molStructs.map(s => `<button type="button" class="struct-chip mol-type" data-sid="${esc(s.id)}" aria-pressed="false">${esc(s.name)}</button>`).join('');
  molPicker.querySelectorAll('.struct-chip').forEach(btn => btn.onclick = () => {
    const hit = molStructs.find(x => x.id === btn.dataset.sid);
    if(hit){ setStructGroup('molecules'); selectStruct(hit); }
  });
}
document.querySelectorAll('#struct-group-tabs [data-sgroup]').forEach(btn => {
  btn.onclick = () => {
    const g = btn.dataset.sgroup;
    setStructGroup(g);
    if(g === 'cocrystals' && D.cocrystals && D.cocrystals.length){
      if(!activeComplex || activeMode3d !== 'webgl') loadComplex(activeComplex || D.cocrystals[0]);
    }else if(g === 'proteins' && afStructs.length){
      if(activeMode3d !== 'canvas' || !activeStruct || activeStruct.kind !== 'protein') selectStruct(afStructs[0]);
    }else if(g === 'molecules' && molStructs.length){
      if(activeMode3d !== 'canvas' || !activeStruct || activeStruct.kind !== 'molecule') selectStruct(molStructs[0]);
    }
  };
});
// Deliberately not initialised here: showView('viewer3d') triggers init3DOnce().

// 1D. 2026-2027 BREAKTHROUGHS & GLOBAL DATA SILOS
const gl = D.global_landscape || {};
const geoSvg = document.getElementById('geo-svg');
const geoList = (gl.countries || []).slice(0, 10);
if(geoList.length){
  const mx = Math.max(1, ...geoList.map(x => x.count));
  geoList.forEach((g, i) => {
    const y = 16 + i * 29;
    const bw = Math.max(12, (g.count / mx) * 320);
    const col = ['China','India','Japan'].includes(g.country) ? '#c2590a' : (g.country === 'United States' ? '#00547a' : '#005952');
    geoSvg.appendChild(el('text', {x:8, y:y+15, 'font-size':'12', 'font-weight':'700', fill:'#10232b'}, g.country.slice(0,18)));
    geoSvg.appendChild(el('rect', {x:150, y:y, width:bw, height:19, rx:5, fill:col}));
    geoSvg.appendChild(el('text', {x:158+bw, y:y+14, 'font-size':'11.5', 'font-weight':'700', fill:col}, g.count.toLocaleString()));
  });
}
document.getElementById('inst-list').innerHTML = (gl.institutions || []).slice(0, 10).map((inst, i) => `
  <div style="padding:.42rem 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;font-size:.88rem">
    <span><strong>#${i+1}</strong> ${esc(inst.name)}</span>
    <span class="chip blue">${inst.count} works</span>
  </div>`).join('');

document.getElementById('silo-cards').innerHTML = (gl.regional_silos || []).map(s => `
  <article class="card" style="box-shadow:none;background:var(--surface-alt)">
    <span class="chip">${esc(s.rank_note)}</span>
    <h3 style="margin:.35rem 0 .25rem;color:var(--ink)">${esc(s.region)}</h3>
    <p style="font-size:.84rem;color:var(--teal);margin:.25rem 0"><strong>Registries &amp; APIs:</strong> ${esc(s.registries)}</p>
    <p style="font-size:.86rem;color:var(--muted);margin:.35rem 0"><strong>How access works:</strong> ${esc(s.access_reality)}</p>
    <div class="hazard"><strong>Blind Spots / Silo Risks:</strong> ${esc(s.blind_spots)}</div>
  </article>`).join('');

document.getElementById('ppr-sub').textContent = `Showing latest ${(D.preprints||[]).length} of ${(gl.preprints_total||0).toLocaleString()} live SSc preprints (bioRxiv/medRxiv — unverified early science).`;
document.getElementById('preprints-list').innerHTML = (D.preprints || []).map(p => `
  <div style="padding:.55rem 0;border-bottom:1px solid var(--border);font-size:.88rem">
    <div style="display:flex;gap:.35rem;flex-wrap:wrap;margin-bottom:.2rem">
      <span class="chip purple">${esc(p.date)}</span>
      <span class="chip amber">Preprint</span>
    </div>
    <a href="${esc(p.url)}" target="_blank" rel="noopener" style="font-weight:700;color:var(--ink);text-decoration:none">${esc(p.title)} &nearr;</a>
    <div style="font-size:.8rem;color:var(--muted);margin-top:.2rem">${esc((p.abstract||'').slice(0,220))}…</div>
  </div>`).join('');

document.getElementById('latest-trials-list').innerHTML = (D.latest_trials || []).map(t => `
  <div style="padding:.55rem 0;border-bottom:1px solid var(--border);font-size:.88rem">
    <div style="display:flex;gap:.35rem;flex-wrap:wrap;margin-bottom:.2rem">
      <a class="chip" href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.nct)} &nearr;</a>
      <span class="chip blue">${esc(t.status)}</span>
      <span class="chip">Updated ${esc(t.updated)}</span>
    </div>
    <div style="font-weight:700">${esc(t.title)}</div>
    <div style="font-size:.8rem;color:var(--muted);margin-top:.15rem">Interventions: ${esc(t.interventions.join(', ') || 'n/a')} · n=${esc(t.enrollment)} · ${esc(t.countries.join(', ') || 'n/a')}</div>
  </div>`).join('');

// 1C. RESEARCH RADAR (AI FRONTIER SUGGESTIONS)
let radarStatus = 'all';
const radarBtns = [...document.querySelectorAll('.radar-flt')];
function renderRadar(){
  const list = (D.suggestions || []).filter(s => radarStatus === 'all' || s.status === radarStatus);
  const stLabel = {live_ready:'Live Ready Now', needs_key:'Needs API Key', pending_access:'Pending Access / Terms', in_progress:'In Progress'};
  const stCls = {live_ready:'radar-badge-live', needs_key:'radar-badge-key', pending_access:'radar-badge-pending', in_progress:'chip blue'};
  document.getElementById('radar-cards').innerHTML = list.map((s, idx) => `
    <article class="card">
      <div style="display:flex;flex-wrap:wrap;gap:.35rem;margin-bottom:.45rem">
        <span class="chip ${stCls[s.status]||''}">${esc(stLabel[s.status] || s.status)}</span>
        <span class="chip blue">${esc(s.category)}</span>
        <span class="chip">Suggested by ${esc(s.by)}</span>
      </div>
      <h3 style="margin:.15rem 0 .35rem;color:var(--ink)">${esc(s.area)}</h3>
      <div class="plain-box"><strong>Plain English:</strong> ${esc(s.plain)}</div>
      <p style="font-size:.87rem;color:var(--muted);margin:.45rem 0"><strong>Why professionals care:</strong> ${esc(s.why)}</p>
      <p style="font-size:.85rem;color:var(--teal);margin:.4rem 0"><strong>Source / Tool:</strong> ${esc(s.source_tool)}</p>
      <p style="font-size:.85rem;color:var(--ink);margin:.4rem 0 .7rem"><strong>Concrete Next Step:</strong> ${esc(s.next_action)}</p>
      <button type="button" class="btn-ghost radar-art-btn" data-slug="${esc(s.slug)}">Convert to Research Brief &rarr;</button>
    </article>`).join('');
  document.querySelectorAll('.radar-art-btn').forEach(btn => {
    btn.onclick = () => {
      const s = (D.suggestions || []).find(x => x.slug === btn.dataset.slug);
      if(!s) return;
      const md = `# Research Proposal Brief: ${s.area}\n\n- **Category:** ${s.category} · **Status:** ${s.status} · **Source/Tool:** ${s.source_tool}\n- **Framing:** Research prioritization & hypothesis generation only (zero clinical claims or diagnoses).\n\n## Plain-English Rationale\n${s.plain}\n\n## Scientific Value & Gap Addressed\n${s.why}\n\n## Concrete Next Execution Step\n${s.next_action}\n`;
      openArticle(s.area, md, `sclero37-radar-${s.slug}.md`);
    };
  });
}
radarBtns.forEach(b => b.onclick = () => {
  radarStatus = b.dataset.st;
  radarBtns.forEach(x => x.setAttribute('aria-pressed', x===b ? 'true' : 'false'));
  renderRadar();
});
renderRadar();

// 2. FOREST / EFFECT COMPARISON & EVIDENCE MATRIX
document.getElementById('forest-list').innerHTML = D.effect_benchmarks.map(b => `
  <div class="fp-item">
    <div class="fp-head">
      <strong>${esc(b.label)}</strong>
      <a class="chip ${b.direction==='null'?'red':b.direction==='caution'?'amber':''}" href="https://europepmc.org/article/MED/${esc(b.pmid)}" target="_blank" rel="noopener">PMID ${esc(b.pmid)} &nearr;</a>
    </div>
    <div style="font-size:.84rem;font-weight:700;color:var(--teal);display:flex;flex-wrap:wrap;gap:.35rem;align-items:center">
      <span>${esc(b.domain)} &middot; ${esc(b.metric)}</span>
      <span class="cell-pill ${b.adjudication==='verified'?'lvl-good':'lvl-warn'}" style="font-size:.68rem">${b.adjudication==='verified'?'HUMAN VERIFIED':'UNVERIFIED AI'}</span>
    </div>
    <div class="fp-track"><div class="fp-fill fp-${esc(b.direction)}" style="width:${Math.max(5, Math.min(100, b.magnitude))}%"></div></div>
    <div class="fp-note">${esc(b.note)}</div>
  </div>`).join('');

function renderMatrixDetail(row){
  const chips = row.pmids.map(p => `<a class="chip" href="https://europepmc.org/article/MED/${esc(p)}" target="_blank" rel="noopener">PMID ${esc(p)} &nearr;</a>`).join('');
  document.getElementById('matrix-detail').innerHTML = `
    <div class="plain-box">
      <strong>${esc(row.agent)}</strong> (${esc(row.line)})<br>
      ${esc(row.plain)}
      <div class="pmid-chips" style="margin-top:.5rem">${chips}</div>
      <button type="button" class="btn-ghost" id="mat-art-btn">Convert Row &rarr; Article Section</button>
    </div>`;
  document.getElementById('mat-art-btn').onclick = () => {
    const md = `# Evidence Profile: ${row.agent} (${row.line})\n\n## Plain-English Takeaway\n${row.plain}\n\n| Endpoint | Evidence Signal |\n|---|---|\n| Raynaud's Phenomenon | ${row.raynaud.text} |\n| Preventing NEW Digital Ulcers | ${row.new_du.text} |\n| Healing Existing Digital Ulcers | ${row.heal_du.text} |\n| Hand Function | ${row.hand.text} |\n| Safety & Monitoring | ${row.safety.text} |\n\n## Verified PMIDs\n${row.pmids.map(p => `- https://europepmc.org/article/MED/${p}`).join('\n')}\n`;
    openArticle(row.agent, md, `sclero37-${row.agent.toLowerCase().replace(/[^a-z0-9]+/g,'-')}.md`);
  };
}
const mb = document.getElementById('matrix-body');
mb.innerHTML = D.matrix_rows.map((r, i) => `
  <tr data-idx="${i}">
    <td><strong>${esc(r.agent)}</strong><br><small style="color:var(--muted)">${esc(r.line)}</small></td>
    <td><span class="cell-pill lvl-${r.raynaud.level}">${esc(r.raynaud.text)}</span></td>
    <td><span class="cell-pill lvl-${r.new_du.level}">${esc(r.new_du.text)}</span></td>
    <td><span class="cell-pill lvl-${r.heal_du.level}">${esc(r.heal_du.text)}</span></td>
    <td><span class="cell-pill lvl-${r.safety.level}">${esc(r.safety.text)}</span></td>
  </tr>`).join('');
mb.querySelectorAll('tr').forEach(tr => tr.onclick = () => renderMatrixDetail(D.matrix_rows[+tr.dataset.idx]));
renderMatrixDetail(D.matrix_rows[0]);

// 2M. DERSIMONIAN-LAIRD RANDOM-EFFECTS META-ANALYSIS FOREST PLOTS
const metaBox = document.getElementById('meta-container');
if(metaBox){
  metaBox.innerHTML = (D.meta_analyses || []).map((mp, idx) => {
    const svgId = 'meta-svg-' + idx;
    const looRows = (mp.leave_one_out || []).map(x => `<tr>
      <td>Omit ${esc(x.omitted)}</td>
      <td style="white-space:nowrap"><strong>${x.pooled_re}</strong> [${x.ci_low_re}–${x.ci_high_re}]</td>
      <td style="white-space:nowrap">${x.i2_pct}%</td>
      <td style="white-space:nowrap">p=${x.p_value}</td>
    </tr>`).join('');
    return `<div class="card" style="box-shadow:none;background:var(--surface-alt);margin-bottom:.85rem">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:.5rem;align-items:center;margin-bottom:.45rem">
        <strong style="font-size:.98rem">${esc(mp.title)}</strong>
        <span class="cell-pill lvl-strong">Pooled RE ${esc(mp.metric_label)}: ${mp.pooled_re} [${mp.ci_low_re}–${mp.ci_high_re}] · p=${mp.p_value} · I&sup2;=${mp.i2_pct}%</span>
      </div>
      <div class="svg-box" style="margin-bottom:.65rem"><svg id="${svgId}" viewBox="0 0 820 ${80 + mp.studies.length * 36}" role="img" aria-label="Random-effects forest plot"></svg></div>
      ${looRows ? `<div class="table-wrap"><table><thead><tr><th>Leave-One-Out Sensitivity</th><th style="white-space:nowrap">Pooled RE [95% CI]</th><th style="white-space:nowrap">I&sup2;</th><th style="white-space:nowrap">p-value</th></tr></thead><tbody>${looRows}</tbody></table></div>` : ''}
      <div style="font-size:.82rem;color:var(--muted);margin-top:.45rem">${esc(mp.caveat || '')}</div>
    </div>`;
  }).join('');

  (D.meta_analyses || []).forEach((mp, idx) => {
    const svg = document.getElementById('meta-svg-' + idx);
    if(!svg) return;
    const allLo = Math.min(mp.ci_low_re, ...mp.studies.map(s => s.ci_low), 0.12);
    const allHi = Math.max(mp.ci_high_re, ...mp.studies.map(s => s.ci_high), mp.null_line * 1.25);
    const mapX = v => {
      if(mp.scale === 'log_ratio'){
        const lmin = Math.log(Math.max(0.08, allLo * 0.85));
        const lmax = Math.log(Math.max(1.3, allHi * 1.15));
        return 305 + ((Math.log(Math.max(0.08, v)) - lmin) / Math.max(0.01, lmax - lmin)) * 285;
      }
      return 305 + ((v - allLo) / Math.max(0.01, allHi - allLo)) * 285;
    };
    const xNull = mapX(mp.null_line);
    const h = 80 + mp.studies.length * 36;
    svg.appendChild(el('line', {x1:xNull, y1:14, x2:xNull, y2:h-22, stroke:'#982424', 'stroke-width':'1.5', 'stroke-dasharray':'4 3'}));
    svg.appendChild(el('text', {x:xNull, y:h-8, 'text-anchor':'middle', 'font-size':'10.5', 'font-weight':'700', fill:'#982424'}, `Null (${mp.null_line})`));
    mp.studies.forEach((s, si) => {
      const y = 30 + si * 36;
      const x1 = mapX(s.ci_low), x2 = mapX(s.ci_high), xm = mapX(s.estimate);
      svg.appendChild(el('text', {x:8, y:y+4, 'font-size':'11.5', 'font-weight':'700', fill:'#10232b'}, s.label.slice(0,38)));
      svg.appendChild(el('line', {x1, y1:y, x2, y2:y, stroke:'#19537d', 'stroke-width':'2.2'}));
      const sz = Math.max(6, Math.min(13, 5 + s.weight_pct * 0.12));
      svg.appendChild(el('rect', {x:xm-sz/2, y:y-sz/2, width:sz, height:sz, rx:2, fill: s.rob === 'high' ? '#c2590a' : '#005952'}));
      svg.appendChild(el('text', {x:606, y:y+4, 'font-size':'11', 'font-weight':'700', fill:'#162422'}, `${s.estimate} [${s.ci_low}–${s.ci_high}] (${s.weight_pct}%)`));
    });
    const yp = 38 + mp.studies.length * 36;
    const xp1 = mapX(mp.ci_low_re), xp2 = mapX(mp.ci_high_re), xpm = mapX(mp.pooled_re);
    svg.appendChild(el('text', {x:8, y:yp+4, 'font-size':'12', 'font-weight':'800', fill:'#005952'}, 'Pooled Random-Effects (DL)'));
    svg.appendChild(el('polygon', {points:`${xp1},${yp} ${xpm},${yp-8} ${xp2},${yp} ${xpm},${yp+8}`, fill:'#005952'}));
    svg.appendChild(el('text', {x:606, y:yp+4, 'font-size':'11.5', 'font-weight':'800', fill:'#005952'}, `${mp.pooled_re} [${mp.ci_low_re}–${mp.ci_high_re}]`));
  });
}

// 3. ALPHAFOLD, ALPHAGENOME & TARGETS
const agBody = document.getElementById('alphagenome-body');
if(agBody){
  const rows = D.alphagenome || [];
  agBody.innerHTML = rows.length ? rows.map(v => {
    const phredCls = v.phred !== null && v.phred >= 20 ? 'lvl-none' : (v.phred !== null && v.phred >= 10 ? 'lvl-warn' : 'lvl-good');
    const phredHtml = v.phred !== null
      ? `<span class="cell-pill ${phredCls}">Phred ${v.phred.toFixed(2)}</span><br><small style="color:var(--muted)">Top ${v.top_pct}% genome-wide</small>`
      : `<span class="chip amber">${esc(v.status)}</span>`;
    const rsidUrl = /^rs\d+$/i.test(v.rsid || '') ? `https://www.ncbi.nlm.nih.gov/snp/${encodeURIComponent(v.rsid)}` : '';
    return `<tr>
      <td style="white-space:nowrap"><strong>${esc(v.gene)}</strong><br>${rsidUrl ? `<a href="${esc(rsidUrl)}" target="_blank" rel="noopener" style="font-size:.82rem;color:var(--teal);font-weight:600">${esc(v.rsid)} (dbSNP) &nearr;</a>` : `<small style="color:var(--muted)">${esc(v.rsid)}</small>`}</td>
      <td style="white-space:nowrap"><code>${esc(v.variant)}</code></td>
      <td style="font-size:.84rem;color:var(--muted)">${esc(v.role)}</td>
      <td style="white-space:nowrap">${phredHtml}</td>
      <td style="white-space:nowrap"><span class="chip purple">${esc(v.top_modality || '—')}</span></td>
      <td style="white-space:nowrap"><a href="${esc(v.atlas_url)}" target="_blank" rel="noopener" title="Opens Google DeepMind AlphaGenome Atlas (Google sign-in)" style="font-weight:700;color:var(--teal)">AlphaGenome Atlas &nearr;</a><br><a href="https://europepmc.org/article/MED/${esc(v.pmid)}" target="_blank" rel="noopener" style="font-size:.82rem;color:var(--muted)">GWAS PMID ${esc(v.pmid)} &nearr;</a></td>
    </tr>`;
  }).join('') : '<tr><td colspan="6" style="color:var(--muted)">Run <code>python3 engine.py genomics</code> with ALPHAGENOME_API_KEY in ~/.env to score SSc GWAS variants.</td></tr>';
}

const afStructSet = new Set((D.structures_3d || []).filter(s => s.kind === 'protein').map(s => s.id));
const cocrystalByGene = { EDNRB: 'pdb:5XPR', KDR: 'pdb:3C7Q' };

const afSvg = document.getElementById('af-svg');
D.alphafold.forEach((a, i) => {
  const y = 26 + i * 46;
  const sid = 'prot:' + a.symbol;
  const g = el('g', {style:'cursor:pointer', tabindex:'0', role:'button', 'aria-label':`Open ${a.symbol} (${a.uniprot}) in 3D viewer`});
  g.appendChild(el('rect', {x:0, y:y-6, width:560, height:34, rx:6, fill:'transparent'}));
  g.appendChild(el('text', {x:8, y:y+16, 'font-size':'13', 'font-weight':'700', fill:'#005952'}, `${a.symbol} (${a.uniprot})`));
  const x0 = 155, w = 310;
  const w1 = w * (a.very_high/100), w2 = w * (a.mid/100), w3 = w * (a.disordered/100);
  g.appendChild(el('rect', {x:x0, y:y, width:w1, height:22, rx:4, fill:'#005952'}));
  g.appendChild(el('rect', {x:x0+w1, y:y, width:w2, height:22, fill:'#007a74'}));
  g.appendChild(el('rect', {x:x0+w1+w2, y:y, width:w3, height:22, rx:4, fill:'#d96b14'}));
  g.appendChild(el('text', {x:x0+w+10, y:y+16, 'font-size':'12', 'font-weight':'700', fill:'#005952'}, `pLDDT ${a.plddt}`));
  const openAf = () => openStructureById(sid);
  g.onclick = openAf;
  g.onkeydown = e => { if(e.key==='Enter'||e.key===' '){ e.preventDefault(); openAf(); } };
  afSvg.appendChild(g);
});

const afLinksEl = document.getElementById('af-links');
if(afLinksEl){
  afLinksEl.innerHTML = D.alphafold.map(a => {
    const sid = 'prot:' + a.symbol;
    const cxId = cocrystalByGene[a.symbol];
    const afUrl = a.url || `https://alphafold.ebi.ac.uk/entry/${a.model_id || ('AF-' + a.uniprot + '-F1')}`;
    const upUrl = a.uniprot_url || `https://www.uniprot.org/uniprotkb/${a.uniprot}/entry`;
    return `<div class="af-link-row">
      <div><strong>${esc(a.symbol)}</strong> <span style="color:var(--muted);font-size:.84rem">${esc(a.name)} · ${a.length} AA</span></div>
      <div class="af-link-actions">
        ${afStructSet.has(sid) ? `<button type="button" class="mini-btn" data-open-3d="${esc(sid)}">View 3D</button>` : ''}
        ${cxId ? `<button type="button" class="mini-btn" data-open-3d="${esc(cxId)}">3D Drug Pocket</button>` : ''}
        <a class="chip" href="${esc(afUrl)}" target="_blank" rel="noopener">AlphaFold DB &nearr;</a>
        <a class="chip blue" href="${esc(upUrl)}" target="_blank" rel="noopener">UniProt &nearr;</a>
      </div>
    </div>`;
  }).join('');
  afLinksEl.querySelectorAll('[data-open-3d]').forEach(btn => {
    btn.onclick = () => openStructureById(btn.getAttribute('data-open-3d'));
  });
}

const targetsListEl = document.getElementById('targets-list');
targetsListEl.innerHTML = D.top_targets.map(t => {
  const sid = 'prot:' + t.symbol;
  const cxId = cocrystalByGene[t.symbol];
  const geneHtml = t.target_url
    ? `<a class="target-link" href="${esc(t.target_url)}" target="_blank" rel="noopener">${esc(t.symbol)} &nearr;</a>`
    : `<strong>${esc(t.symbol)}</strong>`;
  const scoreHtml = t.evidence_url
    ? `<a class="chip purple" href="${esc(t.evidence_url)}" target="_blank" rel="noopener">Score ${esc(t.score)} &nearr;</a>`
    : `<span class="chip purple">Score ${esc(t.score)}</span>`;
  const disHtml = `<a class="chip blue" href="https://platform.opentargets.org/disease/${esc(t.disease_id)}" target="_blank" rel="noopener">${esc(t.disease_id)} &nearr;</a>`;
  return `
  <div style="padding:.55rem 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;gap:.5rem;flex-wrap:wrap;align-items:center">
    <div>${geneHtml} <span style="color:var(--muted);font-size:.86rem">${esc(t.name)}</span>
      ${t.drugs.length ? `<div style="font-size:.82rem;color:var(--teal)">Drugs: ${esc(t.drugs.join(', '))}</div>` : ''}
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:.35rem;align-items:center">
      ${afStructSet.has(sid) ? `<button type="button" class="mini-btn" data-open-3d="${esc(sid)}">3D View</button>` : ''}
      ${cxId ? `<button type="button" class="mini-btn" data-open-3d="${esc(cxId)}">3D Pocket</button>` : ''}
      ${scoreHtml} ${disHtml}
    </div>
  </div>`;
}).join('');
targetsListEl.querySelectorAll('[data-open-3d]').forEach(btn => {
  btn.onclick = () => openStructureById(btn.getAttribute('data-open-3d'));
});

// 4. TCM & AYURVEDA
const tradSvg = document.getElementById('trad-svg');
const maxHits = Math.max(1, ...D.traditions.map(t => t.epmc_hits));
D.traditions.forEach((t, i) => {
  const y = 18 + i * 32;
  const bw = Math.max(4, (t.epmc_hits / maxHits) * 440);
  tradSvg.appendChild(el('text', {x:8, y:y+15, 'font-size':'12', 'font-weight':'700', fill:'#10232b'}, t.compound.slice(0,22)));
  tradSvg.appendChild(el('rect', {x:195, y:y, width:bw, height:20, rx:5, fill: t.tradition.includes('ayurveda') && t.tradition.includes('tcm') ? '#005952' : (t.tradition==='tcm' ? '#007a74' : '#c2590a')}));
  tradSvg.appendChild(el('text', {x:203+bw, y:y+15, 'font-size':'12', 'font-weight':'700', fill:'#4a636d'}, `${t.epmc_hits} SSc hits · ${t.tier}`));
});
document.getElementById('trad-cards').innerHTML = D.traditions.map(t => {
  const cidClean = String(t.cid || '').replace(/\D+/g, '');
  const chemblClean = String(t.chembl || '').trim();
  const chemblHtml = /^CHEMBL\d+$/i.test(chemblClean)
    ? `<a class="chip purple" href="https://www.ebi.ac.uk/chembl/explore/compound/${esc(chemblClean)}" target="_blank" rel="noopener">${esc(chemblClean)} &nearr;</a>`
    : `<span class="chip purple">${esc(t.chembl)}</span>`;
  const cidHtml = cidClean
    ? `<a class="chip" href="https://pubchem.ncbi.nlm.nih.gov/compound/${esc(cidClean)}" target="_blank" rel="noopener">CID ${esc(cidClean)} &nearr;</a>`
    : `<span class="chip">CID ${esc(t.cid)}</span>`;
  return `
  <article class="card">
    <div style="display:flex;flex-wrap:wrap;gap:.35rem;margin-bottom:.45rem">
      <span class="chip">${esc(t.tradition)}</span>
      <span class="chip blue">${esc(t.tier)}</span>
      ${chemblHtml}
      ${cidHtml}
    </div>
    <h3 style="margin:.1rem 0 .25rem">${esc(t.compound)} <span style="font-weight:400;color:var(--muted)">(${esc(t.botanical)})</span></h3>
    <div class="plain-box">${esc(t.plain)}</div>
    <p style="font-size:.86rem;color:var(--muted);margin:.4rem 0"><strong>Evidence:</strong> ${esc(t.clinical)}</p>
    <div class="hazard"><strong>Harms &amp; Interactions:</strong> ${esc(t.harms)}</div>
    <p style="font-size:.84rem;color:var(--muted);margin:.45rem 0 0"><strong>Unanswered:</strong> ${esc(t.unanswered)}</p>
  </article>`;
}).join('');

// 5. PRISMA 2020, NUMERIC ROB, ANALYTICS & PUBLICATION BIAS
const prSvg = document.getElementById('prisma-svg');
if(prSvg && D.prisma){
  const P = D.prisma;
  const boxes = [
    {x:12, y:16, w:195, h:82, col:'#00547a', title:'1. Identification', lines:[
      `DB Hits: ${P.identification.database_hits_logged}`,
      `Trials: ${P.identification.registers_clinicaltrials} · Preprints: ${P.identification.preprints_biorxiv_medrxiv}`,
      `Queries logged: ${P.search_window.logged_queries}`
    ]},
    {x:228, y:16, w:195, h:82, col:'#005952', title:'2. Screening', lines:[
      `Unique in DB: ${P.screening.unique_records_in_db}`,
      `Pending screen: ${P.screening.pending_screening}`,
      `Excluded: ${P.screening.excluded_archived_or_rejected}`
    ]},
    {x:444, y:16, w:195, h:82, col:'#007a74', title:'3. Full-Text / AI Extract', lines:[
      `Full-Text XML: ${P.eligibility_and_synthesis.full_text_xml_available}`,
      `AI Extracted: ${P.eligibility_and_synthesis.studies_extracted_ai}`,
      `Dual-Model: ${P.eligibility_and_synthesis.studies_dual_model_reviewed}`
    ]},
    {x:660, y:16, w:188, h:82, col:P.eligibility_and_synthesis.studies_human_adjudicated > 0 ? '#0b5d3f' : '#c2590a', title:'4. Human Verdict Gate', lines:[
      `Human Verdicts: ${P.eligibility_and_synthesis.studies_human_adjudicated}`,
      `Open Conflicts: ${P.eligibility_and_synthesis.open_model_disagreements}`,
      `Rule 5: Zero Auto-Promote`
    ]}
  ];
  boxes.forEach((b, idx) => {
    prSvg.appendChild(el('rect', {x:b.x, y:b.y, width:b.w, height:b.h, rx:10, fill:'#fff', stroke:b.col, 'stroke-width':'2'}));
    prSvg.appendChild(el('rect', {x:b.x, y:b.y, width:b.w, height:24, rx:8, fill:b.col}));
    prSvg.appendChild(el('text', {x:b.x+10, y:b.y+16, 'font-size':'11.5', 'font-weight':'700', fill:'#fff'}, b.title));
    b.lines.forEach((ln, li) => {
      prSvg.appendChild(el('text', {x:b.x+10, y:b.y+42+li*16, 'font-size':'11', 'font-weight':'600', fill:'#10232b'}, ln));
    });
    if(idx < boxes.length - 1){
      const ax = b.x + b.w + 2, ay = b.y + 42;
      prSvg.appendChild(el('line', {x1:ax, y1:ay, x2:ax+16, y2:ay, stroke:'#4a636d', 'stroke-width':'2'}));
      prSvg.appendChild(el('polygon', {points:`${ax+16},${ay-5} ${ax+20},${ay} ${ax+16},${ay+5}`, fill:'#4a636d'}));
    }
  });
  const exclText = (P.screening.exclusion_reasons || []).map(e => `${e.reason}: ${e.count}`).join(' · ') || 'None';
  prSvg.appendChild(el('rect', {x:12, y:122, width:836, height:72, rx:10, fill:'#f7faf8', stroke:'#d4deda'}));
  prSvg.appendChild(el('text', {x:26, y:144, 'font-size':'11.5', 'font-weight':'700', fill:'#10232b'}, `Protocol Window: ${P.search_window.first_search || 'n/a'} → ${P.search_window.last_search || 'n/a'} · Protocol File: ${P.protocol_file}`));
  prSvg.appendChild(el('text', {x:26, y:164, 'font-size':'11', fill:'#4a636d'}, `Screening Exclusions: ${exclText}`));
  prSvg.appendChild(el('text', {x:26, y:182, 'font-size':'11', fill:'#982424', 'font-weight':'700'}, `Status: ${P.eligibility_and_synthesis.studies_human_adjudicated} of ${P.eligibility_and_synthesis.studies_extracted_ai} AI-extracted studies human-adjudicated (${P.eligibility_and_synthesis.in_human_review_queue} awaiting human verdict).`));
}
const slBody = document.getElementById('search-log-body');
if(slBody){
  slBody.innerHTML = (D.search_log || []).map(s => `<tr>
    <td style="white-space:nowrap">${esc(s.date)}</td>
    <td><strong>${esc(s.db)}</strong></td>
    <td><span class="chip blue">${esc(s.track)}</span></td>
    <td style="font-size:.82rem;color:var(--muted)">${esc(s.sort)}</td>
    <td style="white-space:nowrap"><strong>${s.hits}</strong></td>
    <td style="white-space:nowrap">${s.new}</td>
    <td style="white-space:nowrap">${s.dups}</td>
    <td style="font-size:.82rem;color:var(--muted)">${esc(s.notes)}</td>
  </tr>`).join('');
}
const robBody = document.getElementById('rob-body');
if(robBody){
  robBody.innerHTML = (D.numeric_studies || []).map(s => {
    const numParts = [];
    if(s.auc_apparent !== null) numParts.push(`AUC app ${s.auc_apparent} → cor ${s.auc_corrected}`);
    else if(s.effect_value !== null) numParts.push(`Est ${s.effect_value}`);
    if(s.ci_low !== null && s.ci_high !== null) numParts.push(`95% CI [${s.ci_low}, ${s.ci_high}]`);
    if(s.p_numeric !== null) numParts.push(`p=${s.p_numeric}`);
    const robCls = s.rob_overall === 'low' ? 'lvl-good' : (s.rob_overall === 'high' ? 'lvl-none' : 'lvl-warn');
    const domHtml = Object.entries(s.rob_domains || {}).map(([k,v]) => {
      const dc = v === 'low' ? 'chip' : (v === 'high' ? 'chip amber' : 'chip blue');
      return `<span class="${dc}" style="font-size:.7rem">${esc(k)}: ${esc(v)}</span>`;
    }).join(' ');
    return `<tr>
      <td style="white-space:nowrap"><a href="https://europepmc.org/article/MED/${esc(s.pmid)}" target="_blank" rel="noopener" style="font-weight:700;color:var(--teal)">PMID ${esc(s.pmid)}</a><br><small style="color:var(--muted)">${esc(s.model)}</small></td>
      <td><strong>${esc(s.cohort)}</strong><br><small style="color:var(--muted)">${esc(s.design)}</small></td>
      <td style="white-space:nowrap">n=${esc(s.n_at_risk ?? s.n_total ?? '—')}${s.events_n !== null ? `<br><small style="color:var(--muted)">events=${s.events_n}</small>` : ''}</td>
      <td style="font-size:.82rem"><strong>${esc(numParts.join(' · ') || 'No pooled numeric est')}</strong><br><small style="color:var(--muted)">${esc((s.effect_text||'').slice(0,70))}</small></td>
      <td><span class="chip purple">${esc(s.outcome_domain)}</span></td>
      <td style="white-space:nowrap"><strong>${esc(s.rob_tool)}</strong><br><span class="cell-pill ${robCls}">${esc(s.rob_overall.toUpperCase())}</span></td>
      <td style="min-width:190px;display:flex;flex-wrap:wrap;gap:.2rem">${domHtml}</td>
      <td style="white-space:nowrap"><span class="cell-pill ${s.adjudication==='verified'?'lvl-good':'lvl-warn'}">${s.adjudication==='verified'?'HUMAN VERIFIED':'UNVERIFIED AI'}</span></td>
    </tr>`;
  }).join('');
}

const tracksSvg = document.getElementById('tracks-svg');
const maxTrk = Math.max(1, ...D.tracks.map(t => t.count));
D.tracks.forEach((t, i) => {
  const y = 22 + i * 48;
  const bw = (t.count / maxTrk) * 290;
  const g = el('g', {class:'bar-row'});
  g.appendChild(el('text', {x:8, y:y+18, 'font-size':'13', 'font-weight':'700', fill:'#10232b'}, t.label));
  g.appendChild(el('rect', {class:'bar-fill', x:175, y:y, width:bw, height:26, rx:6, fill:'#0d5f54'}));
  g.appendChild(el('text', {x:185+bw, y:y+18, 'font-size':'13', 'font-weight':'700', fill:'#0d5f54'}, t.count + ' papers'));
  g.onclick = () => { showView('library'); setLibTrack(t.id); };
  tracksSvg.appendChild(g);
});

const biasSvg = document.getElementById('bias-svg');
const comp = Math.max(1, D.stats.completed_trials);
const pctBias = Math.round((D.stats.pub_bias / comp) * 100);
const r = 68, cx = 95, cy = 110, circ = 2 * Math.PI * r;
biasSvg.appendChild(el('circle', {cx, cy, r, fill:'none', stroke:'#d6ece6', 'stroke-width':'22'}));
biasSvg.appendChild(el('circle', {cx, cy, r, fill:'none', stroke:'#982424', 'stroke-width':'22', 'stroke-dasharray':`${circ*(pctBias/100)} ${circ}`, transform:`rotate(-90 ${cx} ${cy})`}));
biasSvg.appendChild(el('text', {x:cx, y:cy+2, 'text-anchor':'middle', 'font-size':'24', 'font-weight':'800', fill:'#982424'}, pctBias + '%'));
biasSvg.appendChild(el('text', {x:cx, y:cy+20, 'text-anchor':'middle', 'font-size':'10.5', 'font-weight':'700', fill:'#4a636d'}, 'No Results'));
D.top_countries.slice(0,7).forEach((c, i) => {
  const y = 24 + i * 28;
  const bw = (c.count / Math.max(1, D.top_countries[0].count)) * 185;
  biasSvg.appendChild(el('text', {x:205, y:y+14, 'font-size':'11.5', 'font-weight':'600', fill:'#10232b'}, c.country.slice(0,16)));
  biasSvg.appendChild(el('rect', {x:320, y:y, width:bw, height:17, rx:4, fill:'#19537d'}));
  biasSvg.appendChild(el('text', {x:326+bw, y:y+13, 'font-size':'11.5', 'font-weight':'700', fill:'#19537d'}, c.count));
});
document.getElementById('bias-list').innerHTML = D.pub_bias_trials.map(t => `
  <div style="padding:.5rem 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;gap:.5rem;flex-wrap:wrap;font-size:.9rem">
    <div><a href="${esc(t.url)}" target="_blank" rel="noopener" style="font-weight:700;color:var(--red)">${esc(t.nct)} &nearr;</a> ${esc(t.title)}</div>
    <div style="color:var(--muted);font-size:.82rem">Completed ${esc(t.completed)} · n=${esc(t.enrollment)} · ${esc(t.countries.join(', '))}</div>
  </div>`).join('');

// 6. 220-PAPER LIBRARY
let libTrack = 'all';
const libSearch = document.getElementById('lib-search');
const libFilters = [...document.querySelectorAll('#view-library .pill-filter')];
function setLibTrack(t){
  libTrack = t;
  for(const b of libFilters) b.setAttribute('aria-pressed', b.dataset.track === t ? 'true' : 'false');
  renderLibrary();
}
libFilters.forEach(b => b.onclick = () => setLibTrack(b.dataset.track));
libSearch.oninput = renderLibrary;

function renderLibrary(){
  const q = libSearch.value.trim().toLowerCase();
  const matched = D.papers.filter(p => {
    const trkOk = libTrack === 'all'
      || (libTrack === 'frontier' && p.frontier)
      || (libTrack === 'xml' && p.has_xml)
      || p.tracks.includes(libTrack);
    if(!trkOk) return false;
    if(!q) return true;
    return (p.title + ' ' + p.abstract + ' ' + p.pmid + ' ' + p.tracks.join(' ')).toLowerCase().includes(q);
  });
  document.getElementById('lib-count').textContent = `Showing ${Math.min(matched.length, 60)} of ${matched.length} matching papers`;
  document.getElementById('lib-list').innerHTML = matched.slice(0, 60).map(p => {
    const revs = (p.reviews && p.reviews.length) ? p.reviews : (p.roles ? [{model:'Primary review', pass_kind:'review', day:'', tripod:p.tripod, plain:p.plain, roles:p.roles}] : []);
    const peStatus = p.adjudication === 'verified'
      ? '<span class="plain-status ok">Checked by a clinician</span>'
      : '<span class="plain-status warn">Not checked by a clinician \u2014 this is an AI draft and may be wrong</span>';
    const renderPlainBox = (plain, label) => plain ? `<div class="plain-box">
      ${label ? `<div style="margin-bottom:.3rem"><span class="chip">${esc(label)}</span></div>` : ''}
      <strong>In plain English:</strong> ${esc(plain.summary)}
      <br><em>Why it matters:</em> ${esc(plain.why_it_matters)}
      ${plain.limitations_plain ? `<div class="plain-caveat"><strong>What this does NOT show:</strong> ${esc(plain.limitations_plain)}</div>` : ''}
      ${peStatus}
    </div>` : '';
    const pe = revs.length > 1
      ? revs.filter(rv => rv.plain).map(rv => renderPlainBox(rv.plain, `${rv.model} · ${rv.pass_kind}`)).join('')
      : renderPlainBox(p.plain, '');
    const roleOrder = [];
    for(const rv of revs){
      for(const k of Object.keys(rv.roles || {})){
        if(!roleOrder.includes(k)) roleOrder.push(k);
      }
    }
    let rolesHtml = '';
    if(revs.length && roleOrder.length){
      const bannerChips = revs.map(rv => {
        const tr = rv.tripod ? ` · TRIPOD ${rv.tripod.score}/${rv.tripod.max_score || 8}` : '';
        return `<span class="chip ${rv.pass_kind === 'adversarial_critic' ? 'amber' : 'purple'}">${esc(rv.model)} (${esc(rv.pass_kind)}${tr})</span>`;
      }).join('');
      const roleBlocks = roleOrder.map(roleName => {
        const entries = revs.filter(rv => rv.roles && rv.roles[roleName]).map(rv => `
          <div class="mrev-entry">
            <div class="mrev-entry-head">
              <span class="chip">${esc(rv.model)}</span>
              <span class="chip ${rv.pass_kind === 'adversarial_critic' ? 'amber' : 'blue'}">${esc(rv.pass_kind)}</span>
              ${rv.day ? `<span class="chip">${esc(rv.day)}</span>` : ''}
            </div>
            <p>${esc(rv.roles[roleName])}</p>
          </div>`).join('');
        return `<div class="mrev-role-group"><h4 class="mrev-role-title">${esc(roleName)}</h4><div class="mrev-grid">${entries}</div></div>`;
      }).join('');
      if(revs.length > 1){
        rolesHtml = `<div class="mrev-section">
          <div class="mrev-banner"><span>${revs.length} model reviews recorded (shown side-by-side so disagreements stay visible):</span>${bannerChips}</div>
          ${roleBlocks}
        </div>`;
      } else {
        rolesHtml = `<details class="mrev-details">
          <summary>Role extraction (${esc(revs[0].model)} · ${esc(revs[0].pass_kind)})</summary>
          ${roleBlocks}
        </details>`;
      }
    }
    const trBadge = p.tripod ? `<span class="chip amber">TRIPOD ${p.tripod.score}/8</span>` : '';
    const adjBadge = p.frontier ? `<span class="cell-pill ${p.adjudication==='verified'?'lvl-good':'lvl-warn'}" style="font-size:.82rem">${p.adjudication==='verified'?'HUMAN VERIFIED':'UNVERIFIED AI DRAFT'}</span>` : '';
    const revBadge = revs.length > 1
      ? `<span class="chip purple">${revs.length} Model Reviews</span>`
      : (p.frontier ? '<span class="chip purple">Frontier Review</span>' : '');
    return `<details class="paper-card">
      <summary>
        <div class="paper-meta">
          <span>${esc(p.year || 'n/a')}</span><span>PMID ${esc(p.pmid)}</span>
          ${p.cites ? `<span>${p.cites} cites</span>` : ''}
          ${p.has_xml ? '<span class="chip">XML</span>' : ''}
          ${revBadge}
          ${adjBadge}
          ${trBadge}
          ${p.tracks.map(t => `<span class="chip blue">${esc(t.replace('_',' '))}</span>`).join('')}
        </div>
        ${esc(p.title)}
      </summary>
      ${pe}
      <p style="font-size:.91rem;color:var(--muted);margin:.6rem 0">${esc(p.abstract)}</p>
      ${rolesHtml}
      <div class="paper-actions">
        <a class="chip" href="https://europepmc.org/article/MED/${esc(p.pmid)}" target="_blank" rel="noopener">Read Source on Europe PMC &nearr;</a>
        <button type="button" class="btn-ghost art-paper-btn" data-pmid="${esc(p.pmid)}">Convert Paper &rarr; Article Draft</button>
      </div>
    </details>`;
  }).join('');
  document.querySelectorAll('.art-paper-btn').forEach(btn => {
    btn.onclick = () => {
      const p = D.papers.find(x => x.pmid === btn.dataset.pmid);
      if(!p) return;
      const revs = (p.reviews && p.reviews.length) ? p.reviews : (p.roles ? [{model:'Primary review', pass_kind:'review', day:'', plain:p.plain, roles:p.roles}] : []);
      const revMd = revs.map(rv => {
        const head = `## Model Review: ${rv.model} (${rv.pass_kind}${rv.day ? ' · ' + rv.day : ''})`;
        const plMd = rv.plain ? `### Plain-English Summary\n${rv.plain.summary}\n\n**Why it matters:** ${rv.plain.why_it_matters}\n\n**Main caveats:** ${rv.plain.limitations_plain}\n\n` : '';
        const rMd = rv.roles ? Object.entries(rv.roles).map(([k,v]) => `### ${k}\n${v}`).join('\n\n') : '';
        return `${head}\n\n${plMd}${rMd}`;
      }).join('\n\n');
      const md = `# ${p.title}\n\n- **Source:** PMID ${p.pmid} (${p.year}${p.journal ? ', ' + p.journal : ''}) — https://europepmc.org/article/MED/${p.pmid}\n- **Citations:** ${p.cites} · **Full-text XML:** ${p.has_xml ? 'Yes' : 'Abstract only'}\n\n## Abstract\n${p.abstract}\n\n${revMd}\n`;
      openArticle('PMID ' + p.pmid, md, `sclero37-pmid-${p.pmid}.md`);
    };
  });
}
renderLibrary();

// Global Convert Current View -> Article button
document.getElementById('btn-article-global').onclick = () => {
  if(currentView === 'mindmap'){
    openArticle(selectedNode.title, makeNodeArticle(selectedNode), `sclero37-${selectedNode.id}-article.md`);
  } else if(currentView === 'council'){
    const md = `# SCLERO37 Multi-Model Council Synthesis (${D.generated})\n\n> Independent multi-family scientific cross-examination (Gemini, Claude, GPT, Grok). Research only.\n\n${(D.council||[]).map(c=>`## ${c.model} (${c.lens})\n### ${c.headline}\n${c.plain}\n\n**Discoveries:**\n${(c.discoveries||[]).map(x=>'- '+x).join('\n')}\n\n**Blind Spots Flagged:**\n${(c.blind_spots||[]).map(x=>'- '+x).join('\n')}\n\n**Testable Hypotheses:**\n${(c.hypotheses||[]).map(x=>'- '+x).join('\n')}\n`).join('\n')}`;
    openArticle('Multi-Model Council Synthesis', md, 'sclero37-council-synthesis.md');
  } else if(currentView === 'breakthroughs'){
    const gl2 = D.global_landscape || {};
    const md = `# Systemic Sclerosis Global Research & Pipeline Landscape (${D.generated})\n\n## Top Research Countries (OpenAlex 2024-2026)\n\n${(gl2.countries||[]).slice(0,10).map((c,i)=>`${i+1}. **${c.country}**: ${c.count.toLocaleString()} works`).join('\n')}\n\n## Latest bioRxiv / medRxiv Preprints\n\n${(D.preprints||[]).slice(0,8).map(p=>`- **${p.date}** — [${p.title}](${p.url})`).join('\n')}\n\n## Most Recently Updated ClinicalTrials.gov SSc Trials\n\n${(D.latest_trials||[]).slice(0,8).map(t=>`- **${t.nct}** (${t.status}, updated ${t.updated}) — ${t.title} — ${t.url}`).join('\n')}\n`;
    openArticle('Global Research & Pipeline Landscape', md, 'sclero37-breakthroughs-global.md');
  } else if(currentView === 'omni'){
    const md = `# SCLERO37 Multi-Omic Network, Tissue & Drug-Repurposing Synthesis (${D.generated})\n\n> Research hypothesis prioritization only — zero clinical advice.\n\n## Top Drug-Repurposing White-Space & Frontier Candidates\n\n${(D.repurposing||[]).map(r => `- **${r.drug}** (${r.target} · ${r.opportunity_tier}): ${r.total} SSc trials (${r.active} active) — ${r.rationale}`).join('\n')}\n\n## Top Reactome Enriched SSc Signaling Pathways\n\n${(D.pathways||[]).slice(0,8).map(p => `- **${p.name}** (\`${p.id}\`): ${p.found}/${p.total} genes, FDR=${p.fdr}`).join('\n')}\n\n## GTEx Human Organ Expression Highlights (TPM — Bulk Tissue Reference Only)\n\n| Gene | Artery | Lung | Skin | Esophagus | Liver |\n|---|---:|---:|---:|---:|---:|\n${(D.tissues||[]).map(t => `| ${t.symbol} | ${t.artery} | ${t.lung} | ${t.skin} | ${t.esophagus} | ${t.liver} |`).join('\n')}\n\n## openFDA FAERS 2x2 Reporting Odds Ratios (ROR + 95% CI)\n\n${(D.faers_ror||[]).map(r => `- **${r.drug}** · ${r.endpoint}: ROR **${r.ror}** [${r.ci_low}–${r.ci_high}] (n=${r.a.toLocaleString()}, ${r.signal})`).join('\n')}\n`;
    openArticle('Multi-Omic & Repurposing Synthesis', md, 'sclero37-multi-omic-synthesis.md');
  } else if(currentView === 'viewer3d' && (activeComplex || activeStruct)){
    document.getElementById('btn-struct-art')?.click();
  } else if(currentView === 'radar'){
    const md = `# SCLERO37 Frontier Research Radar (${D.generated})\n\n> Research prioritization & cross-database roadmap (zero clinical claims).\n\n${(D.suggestions||[]).map(s => `## ${s.area} [${s.status}]\n- **Tool/Source:** ${s.source_tool}\n- **Plain English:** ${s.plain}\n- **Why it matters:** ${s.why}\n- **Next step:** ${s.next_action}\n`).join('\n')}`;
    openArticle('Frontier Research Radar', md, 'sclero37-research-radar.md');
  } else if(currentView === 'forest'){
    const md = `# Systemic Sclerosis Vascular Therapy Evidence Synthesis\n\n> Generated ${D.generated} from SCLERO37 (${D.stats.docs} papers). Research synthesis only.\n\n## Key Trial Effect Benchmarks\n\n${D.effect_benchmarks.map(b => `- **${b.label}** (PMID ${b.pmid}): ${b.metric} — ${b.note}`).join('\n')}\n\n## Therapy Comparison Matrix\n\n| Therapy | Step | Raynaud's | Prevent NEW DU | Heal Active DU | Safety |\n|---|---|---|---|---|---|\n${D.matrix_rows.map(r => `| ${r.agent} | ${r.line} | ${r.raynaud.text} | ${r.new_du.text} | ${r.heal_du.text} | ${r.safety.text} |`).join('\n')}\n`;
    openArticle('Vascular Therapy Synthesis', md, 'sclero37-vascular-synthesis.md');
  } else if(currentView === 'targets'){
    const md = `# Systemic Sclerosis Molecular Targets & AlphaFold 3D Structural Profile\n\n| Gene | UniProt | Mean pLDDT | Very High (>90) | Disordered (<50) | Linked Drugs |\n|---|---|---:|---:|---:|---|\n${D.alphafold.map(a => `| ${a.symbol} | ${a.uniprot} | ${a.plddt} | ${a.very_high}% | ${a.disordered}% | ${a.drugs.join(', ')} |`).join('\n')}\n`;
    openArticle('SSc Targets & AlphaFold', md, 'sclero37-targets-alphafold.md');
  } else if(currentView === 'traditions'){
    const md = `# Cross-Tradition (TCM & Ayurveda) Molecular Crossovers in Systemic Sclerosis\n\n> Strictly separated by evidence tier with mandatory harms & interaction warnings. Zero clinical advice.\n\n${D.traditions.map(t => `## ${t.compound} (${t.botanical} · ${t.tradition})\n- **IDs:** CID ${t.cid} / ${t.chembl} · **Evidence tier:** \`${t.tier}\` · **Europe PMC SSc hits:** ${t.epmc_hits}\n- **Plain English:** ${t.plain}\n- **Harms & Interactions:** ${t.harms}\n- **Unanswered:** ${t.unanswered}\n`).join('\n')}`;
    openArticle('TCM & Ayurveda Crossovers', md, 'sclero37-cross-tradition.md');
  } else {
    const md = `# SCLERO37 Research Landscape Snapshot (${D.generated})\n\n- **Primary Question:** ${D.question}\n- **Corpus:** ${D.stats.docs} papers (${D.stats.xml} full-text XML), ${D.stats.targets} Open Targets SSc genes, ${D.stats.alphafold} AlphaFold structures, ${D.stats.traditions} cross-tradition compounds.\n- **Publication Bias Flag:** ${D.stats.pub_bias} of ${D.stats.completed_trials} completed SSc trials (>1 yr) have no posted results on ClinicalTrials.gov.\n`;
    openArticle('Research Landscape Snapshot', md, 'sclero37-landscape.md');
  }
};

// Honour deep links like #targets or #viewer3d on initial page load
const initHash = location.hash.replace(/^#/, '');
if(validViews.has(initHash) && initHash !== currentView){
  showView(initHash, {scroll:false, hash:false});
}
</script>
__COUNT_SNIPPET__</body>
</html>
"""


def _load_glossary():
    """Plain-English definitions shown in the reader glossary. Optional file."""
    f = Path("glossary.json")
    if not f.exists():
        return []
    try:
        terms = json.loads(f.read_text())
    except (ValueError, OSError):
        return []
    return sorted(terms, key=lambda t: t.get("term", "").lower())


SERVICE_WORKER = """/* SCLERO37 offline support. Version: __VERSION__
   The page and its data are always fetched fresh when online, so a clinician
   never reads stale research from cache. Only large immutable assets
   (3Dmol.js, RCSB PDB files) are cached, and those never change in place. */
const VERSION = '__VERSION__';
const ASSETS = 'sclero37-assets-v1';
const PAGES  = 'sclero37-pages-' + VERSION;
const IMMUTABLE = /\\.(pdb|js|woff2?|png|svg|jpg)$/i;

// Precache the page shell on install, so the very first visit survives going offline.
self.addEventListener('install', e => {
  e.waitUntil((async () => {
    try {
      const c = await caches.open(PAGES);
      await c.addAll(['./', './assets/3Dmol-min.js']);
    } catch (_) { /* a missing asset must not block installation */ }
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', e => e.waitUntil((async () => {
  const keep = new Set([ASSETS, PAGES]);
  for (const k of await caches.keys()) if (!keep.has(k)) await caches.delete(k);
  await self.clients.claim();
})()));

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  // Immutable assets: serve from cache, fall back to network.
  if (IMMUTABLE.test(url.pathname)) {
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) (await caches.open(ASSETS)).put(req, res.clone());
      return res;
    })());
    return;
  }

  // Everything else (HTML, PDFs, reports): network first, cache only as a fallback.
  event.respondWith((async () => {
    try {
      const res = await fetch(req);
      if (res.ok) (await caches.open(PAGES)).put(req, res.clone());
      return res;
    } catch (err) {
      const hit = await caches.match(req);
      if (hit) return hit;
      // A navigation with a query string or hash still maps to the cached shell.
      if (req.mode === 'navigate') {
        const shell = await caches.match('./') || await caches.match('index.html');
        if (shell) return shell;
      }
      throw err;
    }
  })());
});
"""


def _csp_hash(text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def _count_notice():
    """The plain-English notice on the Checks view. Empty when counting is off."""
    if not counting.enabled():
        return ""
    return ('<div class="card" id="count-notice" style="margin-top:1rem"><h2>Privacy</h2>'
            f'<p class="sub" style="margin:0">{counting.NOTICE_HTML}</p></div>')


def _count_footer():
    if not counting.enabled():
        return ""
    return f"<span>{counting.NOTICE_SHORT} Details are on the Checks &amp; Sign-off view.</span>"


def inject_csp(page):
    """Build a hash-based Content-Security-Policy for this exact page.

    GitHub Pages cannot set response headers, so the policy ships as a meta tag.
    Hashing the inline script means no 'unsafe-inline' is needed for script: the
    browser will run exactly the code we shipped and nothing injected later.
    Note that frame-ancestors cannot be enforced from a meta tag, so clickjacking
    protection still needs a real header if this is ever served from our own host.
    """
    sources = []
    for m in re.finditer(r"<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>", page, re.S):
        attrs, body = m.group(1), m.group(2)
        if 'type="application/json"' in attrs:
            continue  # data, never executed, so not covered by script-src
        sources.append(_csp_hash(body))
    policy = "; ".join([
        "default-src 'self'",
        "base-uri 'none'",
        "object-src 'none'",
        "form-action 'none'",
        "frame-src 'none'",
        "img-src 'self' data:",
        "font-src 'self'",
        # The visit counter, when switched on, may reach its one endpoint and nothing else.
        "connect-src 'self'" + (" " + counting.origin() if counting.enabled() else ""),
        # 'self' for the service worker; blob: because 3Dmol.js computes molecular
        # surfaces in a Blob-backed worker.
        "worker-src 'self' blob:",
        # Script stays hash-locked: only the exact code shipped in this build runs.
        "script-src 'self' " + " ".join(sources),
        # Style must allow inline attributes. CSP hashes cover <style> elements but
        # not style="..." attributes, which this interface uses throughout, and
        # adding any hash here would silently disable 'unsafe-inline'. Style
        # injection is a far smaller risk than script injection, which stays locked.
        "style-src 'self' 'unsafe-inline'",
        "upgrade-insecure-requests",
    ])
    tag = f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    return page.replace("<!--__CSP__-->", tag)


def render_workbench(c, g, out_path="Workbench.html"):
    data = build_workbench_data(c, g)
    safe_json = json.dumps(data).replace("</", "<\\/")
    page = HTML_SHELL.replace("__DATA_JSON__", safe_json)
    page = (page.replace("__COUNT_SNIPPET__", counting.snippet())
                .replace("__COUNT_NOTICE__", _count_notice())
                .replace("__COUNT_FOOTER__", _count_footer()))
    page = inject_csp(page)
    tmp = Path(out_path + ".tmp")
    tmp.write_text(page)
    tmp.replace(out_path)

    version = hashlib.sha256(page.encode()).hexdigest()[:12]
    sw = Path(out_path).parent / "sw.js"
    sw.write_text(SERVICE_WORKER.replace("__VERSION__", version))

    return {
        "path": str(out_path),
        "papers": len(data["papers"]),
        "nodes": len(data["mindmap"]["nodes"]),
        "glossary": len(data.get("glossary", [])),
        "sw_version": version,
    }


if __name__ == "__main__":
    import engine as e

    g = json.loads(Path("goals/sclero.json").read_text())
    c = e.connect("db/research.sqlite")
    try:
        print(json.dumps(render_workbench(c, g), indent=2))
    finally:
        c.close()
