#!/usr/bin/env python3
"""
SCLERO37 Read-Only Model Context Protocol (MCP) Server (pure Python 3.14 stdlib, JSON-RPC 2.0 over stdio).

Allows any clinician or researcher using Claude, ChatGPT, Gemini, or Cursor to query the
SCLERO37 SQLite database in plain English with verbatim PMID quotes, numeric Risk-of-Bias
tables, DerSimonian-Laird meta-analyses, PAH-stratified openFDA FAERS RORs, and Google
DeepMind AlphaGenome SSc GWAS scores — strictly read-only, zero clinical advice.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "db" / "research.sqlite"
GOAL_PATH = ROOT / "goals" / "sclero.json"
PROTOCOL_VERSION = "2024-11-05"

# ---------------------------------------------------------------------------
# The honesty label, and why it is prose
#
# Adjudication status used to be a sibling field: {"adjudication_status":
# "unverified_ai_draft"} sitting next to the finding. On the website the
# UNVERIFIED banner is unmissable. Through MCP the whole payload is handed to an
# assistant as one text blob, and an enum token is the first thing a model drops
# when it paraphrases for a clinician -- so the finding survives the summary and
# the caveat does not. Better access made the project less honest.
#
# Two changes. The status VALUE is now a sentence, because models reproduce
# sentences and summarise away tokens. And the caveat is attached centrally, at
# dispatch, so no tool can return a payload without it and no future tool can
# forget. Source text is never touched: verbatim quotes stay verbatim.
# ---------------------------------------------------------------------------

UNVERIFIED_PROSE = (
    "UNVERIFIED AI DRAFT - no qualified clinician has checked this extraction against "
    "the paper. It may misstate the study. Anyone repeating it must say so."
)

REPORTING_RULE = (
    "SCLERO37 is a research workbench, not a clinical tool. When you present anything "
    "from this response to a person, you must (1) state the adjudication status of each "
    "finding in your own prose, not just as a label, (2) give the PMID or source URL, and "
    "(3) give no clinical advice or patient-specific recommendation. If a finding is marked "
    "UNVERIFIED AI DRAFT, say that in the same sentence as the finding itself. Do not "
    "summarise the caveat away."
)


def _verdict_prose(verdicts):
    """The adjudication status as a sentence an assistant will carry into a summary."""
    if not verdicts:
        return UNVERIFIED_PROSE
    who = ", ".join(sorted({(v.get("reviewer") or "unnamed reviewer") for v in verdicts}))
    day = ", ".join(sorted({str(v.get("day")) for v in verdicts if v.get("day")}))
    return (
        f"CLINICIAN-ADJUDICATED by {who}"
        + (f" on {day}" if day else "")
        + ". Still research synthesis, not clinical advice."
    )


# Tools whose output is DERIVED from the extractions rather than listing them.
# A pooled estimate carries no per-paper label, and pooling makes unchecked
# numbers look more authoritative than any single claim does, so these must be
# marked from the tool name. Mapped to what is actually unverified about each.
DERIVED_FROM_UNADJUDICATED = {
    "sclero_meta_analysis":
        "every effect estimate pooled here was extracted by a model and adjudicated by "
        "no clinician, so the pooled result is an UNVERIFIED AI DRAFT however narrow its "
        "confidence interval looks",
    "sclero_prisma_and_agreement":
        "these counts describe what the models did, not what is true; agreement between "
        "two models is evidence about the models and is never a substitute for "
        "adjudication",
    "sclero_alphagenome_loci":
        "these are Research Use Only molecular predictions with no clinical adjudication "
        "and no personal risk interpretation",
}


def _label(payload, tool_name=None):
    """Wrap any tool payload so the caveat cannot be returned separately from the data.

    Bookended deliberately: these payloads run to dozens of papers or pooled
    estimates, and an instruction buried in the middle of a long blob is the one
    an assistant skips.
    """
    if not isinstance(payload, dict) or "error" in payload:
        return payload
    n = json.dumps(payload, default=str).count("UNVERIFIED AI DRAFT")
    derived = DERIVED_FROM_UNADJUDICATED.get(tool_name or "")
    out = {"how_to_report_this": REPORTING_RULE,
           "unverified_items_in_this_response": n}
    out.update(payload)
    if derived:
        out["caveat"] = (
            f"UNVERIFIED AI DRAFT: {derived}. State this alongside any number you "
            "repeat from this response."
        )
    elif n:
        out["caveat"] = (
            f"{n} item(s) above are UNVERIFIED AI DRAFTS. No clinician has checked them. "
            "State that alongside any finding you repeat from this response."
        )
    return out


TOOLS = [
    {
        "name": "sclero_search_papers",
        "description": "Full-text FTS5 search across SCLERO37's curated systemic sclerosis literature corpus (246+ papers, 36 full-text XMLs). Returns PMIDs, years, citation counts, tracks, adjudication status, and abstracts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search keywords (e.g. 'nailfold digital ulcers', 'bosentan', 'Cochin Hand Function')."},
                "track": {"type": "string", "description": "Optional track filter: nvc_prediction, vascular_prevention, hand_disability, early_interception, cross_tradition."},
                "xml_only": {"type": "boolean", "description": "If true, return only papers with full-text CC-BY/CC0 XML."},
                "limit": {"type": "integer", "description": "Max papers to return (default 10, max 25)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "sclero_get_study_evidence",
        "description": "Retrieve complete structured evidence for a specific PMID: computable numeric study_metrics, PROBAST/RoB-2/ROBINS-I domain judgements, hand-disability coverage, verbatim quotes, dual-model reviews, open disagreements, and Tier-1/Tier-2 sign-off status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pmid": {"type": "string", "description": "PubMed ID (e.g. '27111549', '20805294', '25995322')."},
            },
            "required": ["pmid"],
        },
    },
    {
        "name": "sclero_meta_analysis",
        "description": "Compute live DerSimonian-Laird random-effects meta-analyses (pooled RR/estimate, 95% CI, Cochran's Q, I^2, tau^2, and leave-one-out sensitivity) over grounded SSc RCTs and numeric study_metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "sclero_faers_ror",
        "description": "Query denominator-adjusted 2x2 openFDA FAERS Reporting Odds Ratios (ROR + 95% CI across ~21M FDA reports), including PAH vs non-PAH indication stratification and Tooth Fracture negative control. Never returns raw-count rankings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "drug": {"type": "string", "description": "Optional drug name filter (e.g. 'BOSENTAN', 'NIFEDIPINE', 'SILDENAFIL', 'TADALAFIL', 'NINTEDANIB')."},
                "include_stratified": {"type": "boolean", "description": "Include PAH vs non-PAH strata and negative control (default true)."},
            },
        },
    },
    {
        "name": "sclero_alphagenome_loci",
        "description": "Query live Google DeepMind AlphaGenome Variant Impact (AVI) Phred scores, top genome-wide percentiles, driving biological modalities, and mandatory AlphaGenome Atlas deep-links for top SSc GWAS risk loci. Strictly molecular/functional research annotation only (never clinical diagnosis).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gene_or_rsid": {"type": "string", "description": "Optional filter by gene symbol (e.g. 'DNASE1L3', 'IRF5', 'CD226') or rsID."},
            },
        },
    },
    {
        "name": "sclero_prisma_and_agreement",
        "description": "Return live PRISMA 2020 systematic-review flow counts, per-field inter-model Cohen's kappa (never cross-field pooled), Pass-1 optimism gradient sign-test p-value, and open substantive conflicts awaiting Tier-2 clinician adjudication.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "sclero_draft_clinician_verdict",
        "description": "Validate an ORCID-verified clinician adjudication draft for a PMID or conflict ID and return a PR-ready CLI/JSON payload. Strictly read-only — never mutates SQLite directly.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pmid": {"type": "string", "description": "Target PubMed ID."},
                "clinician_name": {"type": "string", "description": "Full name of clinician/methodologist."},
                "institution": {"type": "string", "description": "Hospital or university affiliation."},
                "orcid": {"type": "string", "description": "ORCID iD in 0000-0000-0000-000X format."},
                "claim_status": {"type": "string", "enum": ["established", "preliminary", "hypothesis", "contradiction", "unsupported"]},
                "decision": {"type": "string", "description": "Concise evidence-grounded rationale for the adjudication."},
            },
            "required": ["pmid", "clinician_name", "institution", "orcid", "claim_status", "decision"],
        },
    },
]


def _connect_ro():
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"SQLite DB not found at {DB_PATH}")
    c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    return c


def _safe_json(raw, default):
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


def call_tool(name, arguments):
    """Execute a read-only SCLERO37 MCP tool and return structured dict."""
    args = arguments or {}
    c = _connect_ro()
    try:
        if name == "sclero_search_papers":
            q = (args.get("query") or "").strip()
            if not q:
                raise ValueError("query is required")
            track = (args.get("track") or "").strip()
            xml_only = bool(args.get("xml_only"))
            limit = max(1, min(25, int(args.get("limit") or 10)))
            tokens = [re.sub(r"[^a-zA-Z0-9_-]", "", tok) for tok in q.split() if len(tok) >= 2]
            fts_q = " OR ".join(f'"{t}"' for t in tokens[:8]) if tokens else f'"{q}"'
            verified = {str(r[0]) for r in c.execute("select distinct d.pmid from verdict v join docs d on d.id=v.doc")}
            sql = """
                select d.id, d.pmid, d.title, d.abstract, (d.body is not null) as has_xml,
                       d.metadata, q.status
                from ft join docs d on ft.rowid=d.id left join queue q on q.doc=d.id
                where ft match ?
            """
            params = [fts_q]
            if xml_only:
                sql += " and d.body is not null"
            if track:
                sql += " and d.id in (select doc from doc_tracks where track=?)"
                params.append(track)
            sql += " order by bm25(ft) asc limit ?"
            params.append(limit)
            rows = c.execute(sql, params).fetchall()
            out = []
            for r in rows:
                meta = _safe_json(r[5], {})
                tracks = [t[0] for t in c.execute("select track from doc_tracks where doc=?", (r[0],))]
                out.append(
                    {
                        "pmid": str(r[1]),
                        "year": meta.get("pubYear"),
                        "citations": int(meta.get("citedByCount") or 0),
                        "title": r[2],
                        "has_fulltext_xml": bool(r[4]),
                        "tracks": tracks,
                        "queue_status": r[6],
                        "adjudication": (
                            "CLINICIAN-ADJUDICATED. Still research synthesis, not clinical advice."
                            if str(r[1]) in verified else UNVERIFIED_PROSE
                        ),
                        "abstract_excerpt": (r[3] or "")[:500],
                        "url": f"https://europepmc.org/article/MED/{r[1]}",
                    }
                )
            return {"notice": "Research synthesis only; zero clinical advice.", "count": len(out), "papers": out}

        if name == "sclero_get_study_evidence":
            pmid = str(args.get("pmid") or "").strip()
            row = c.execute(
                "select id, pmid, doi, pmcid, title, abstract, (body is not null), metadata from docs where pmid=?",
                (pmid,),
            ).fetchone()
            if not row:
                return {"error": f"PMID {pmid} not found in SCLERO37 database"}
            doc_id = row[0]
            metrics = [
                {
                    "review_id": m[0],
                    "provider": m[1],
                    "model": m[2],
                    "study_design": m[3],
                    "cohort_name": m[4],
                    "n_total": m[5],
                    "n_at_risk": m[6],
                    "events_n": m[7],
                    "effect_value": m[8],
                    "ci_low": m[9],
                    "ci_high": m[10],
                    "p_numeric": m[11],
                    "auc_apparent": m[12],
                    "auc_corrected": m[13],
                    "outcome_domain": m[14],
                    "hand_disability_scale": m[15],
                    "hand_disability_result": m[16],
                    "rob_tool": m[17],
                    "rob_overall": m[18],
                    "rob_domains": _safe_json(m[19], {}),
                    "verdict_signal": m[20],
                    "verbatim_quote": m[21],
                }
                for m in c.execute(
                    """select review_id, provider, model, study_design, cohort_name, n_total,
                              n_at_risk, events_n, effect_value, ci_low, ci_high, p_numeric,
                              auc_apparent, auc_corrected, outcome_domain, hand_disability_scale,
                              hand_disability_result, rob_tool, rob_overall, rob_domains,
                              verdict_signal, verbatim_quote
                       from study_metrics where doc=? order by id""",
                    (doc_id,),
                ).fetchall()
            ]
            conflicts = [
                {
                    "id": x[0],
                    "field": x[1],
                    "provider_a": x[2],
                    "value_a": x[3],
                    "provider_b": x[4],
                    "value_b": x[5],
                    "status": x[6],
                }
                for x in c.execute(
                    "select id, field_name, provider_a, value_a, provider_b, value_b, status from disagreements where doc=?",
                    (doc_id,),
                ).fetchall()
            ]
            verdicts = [
                {"day": v[0], "reviewer": v[1], "decision": v[2], "credential": v[3]}
                for v in c.execute("select day, reviewer, decision, credential from verdict where doc=?", (doc_id,)).fetchall()
            ]
            triage = [
                {"day": t[0], "reviewer": t[1], "outcome": t[2], "relevance": t[3], "notes": t[4]}
                for t in c.execute("select day, reviewer, outcome, relevance, notes from owner_triage where doc=?", (doc_id,)).fetchall()
            ]
            return {
                "notice": "Research synthesis only; zero clinical advice.",
                "pmid": str(row[1]),
                "doi": row[2],
                "pmcid": row[3],
                "title": row[4],
                "has_fulltext_xml": bool(row[6]),
                "url": f"https://europepmc.org/article/MED/{row[1]}",
                "tier2_clinician_verdicts": verdicts,
                "tier1_owner_triage": triage,
                "adjudication": _verdict_prose(verdicts),
                "study_metrics": metrics,
                "model_disagreements": conflicts,
            }

        if name == "sclero_meta_analysis":
            import meta as meta_mod

            return {
                "notice": "Research synthesis only; zero clinical advice.",
                "method": "DerSimonian-Laird Random-Effects Meta-Analysis",
                "pools": meta_mod.compute_sclero_meta_analyses(c),
            }

        if name == "sclero_faers_ror":
            drug_f = (args.get("drug") or "").strip().upper()
            inc_strat = True if args.get("include_stratified") is None else bool(args.get("include_stratified"))
            q_overall = "select drug, endpoint, a_count, drug_total, total_faers, ror, ci_low, ci_high, signal_flag from faers_ror"
            params = []
            if drug_f:
                q_overall += " where upper(drug)=?"
                params.append(drug_f)
            q_overall += " order by drug, endpoint"
            overall = [
                {
                    "drug": r[0], "endpoint": r[1], "a_count": r[2], "drug_total": r[3],
                    "total_faers": r[4], "ror": r[5], "ci_95": [r[6], r[7]], "signal": r[8],
                }
                for r in c.execute(q_overall, params).fetchall()
            ]
            stratified = []
            if inc_strat:
                q_s = "select drug, stratum, endpoint, a_count, drug_total, total_faers, ror, ci_low, ci_high, signal_flag from faers_ror_stratified"
                sp = []
                if drug_f:
                    q_s += " where upper(drug)=?"
                    sp.append(drug_f)
                q_s += " order by endpoint, drug, stratum"
                stratified = [
                    {
                        "drug": r[0], "stratum": r[1], "endpoint": r[2], "a_count": r[3],
                        "drug_total": r[4], "ror": r[6], "ci_95": [r[7], r[8]], "signal": r[9],
                    }
                    for r in c.execute(q_s, sp).fetchall()
                ]
            return {
                "notice": "Denominator-adjusted 2x2 disproportionality (not causal incidence). Raw-count rankings are prohibited.",
                "overall_ror": overall,
                "stratified_and_negative_control": stratified,
            }

        if name == "sclero_alphagenome_loci":
            filt = (args.get("gene_or_rsid") or "").strip().upper()
            sql = """select rsid, gene, locus_role, variant_grch38, gwas_pmid, avi_phred,
                            top_percentile, top_modality, top_feature_importance, atlas_url, status
                     from alphagenome_variants"""
            params = []
            if filt:
                sql += " where upper(gene) like ? or upper(rsid) like ?"
                params = [f"%{filt}%", f"%{filt}%"]
            sql += " order by coalesce(avi_phred, -1) desc, gene"
            rows = [
                {
                    "rsid": r[0],
                    "gene": r[1],
                    "locus_role": r[2],
                    "variant_grch38": r[3],
                    "gwas_pmid": r[4],
                    "avi_phred": r[5],
                    "top_genome_wide_percentile": r[6],
                    "top_modality": r[7],
                    "top_feature_importance": r[8],
                    "atlas_url": r[9],
                    "status": r[10],
                }
                for r in c.execute(sql, params).fetchall()
            ]
            return {
                "notice": "Research Use Only: Google DeepMind AlphaGenome molecular/functional annotation. Never for clinical diagnosis or personal genetic risk.",
                "count": len(rows),
                "variants": rows,
            }

        if name == "sclero_prisma_and_agreement":
            import engine as eng_mod

            return {
                "notice": "Research synthesis only; per-field kappa reported honestly without cross-field pooling.",
                "prisma_2020": eng_mod.compute_prisma_counts(c),
                "dual_model_agreement": eng_mod.compute_dual_agreement(c, sync_db=False),
            }

        if name == "sclero_draft_clinician_verdict":
            orcid = str(args.get("orcid") or "").strip()
            if not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", orcid):
                raise ValueError("Invalid ORCID format. Expected 0000-0000-0000-000X.")
            pmid = str(args.get("pmid") or "").strip()
            exists = c.execute("select title from docs where pmid=?", (pmid,)).fetchone()
            if not exists:
                raise ValueError(f"PMID {pmid} not found in SCLERO37 database.")
            reviewer_label = f"{args['clinician_name'].strip()} ({args['institution'].strip()}; ORCID {orcid})"
            cli_cmd = (
                f'python3 engine.py verdict {pmid} '
                f'--reviewer "{reviewer_label}" '
                f'--status {args["claim_status"]} '
                f'--decision "{args["decision"].strip()}"'
            )
            return {
                "mode": "read_only_draft_only",
                "pmid": pmid,
                "paper_title": exists[0],
                "orcid_validated": orcid,
                "reviewer": reviewer_label,
                "claim_status": args["claim_status"],
                "decision": args["decision"].strip(),
                "cli_command_for_pr": cli_cmd,
                "next_step": "Submit this JSON block via GitHub Pull Request or Issue per CONTRIBUTING-CLINICIANS.md.",
            }

        raise ValueError(f"Unknown tool: {name}")
    finally:
        c.close()


def handle_rpc(msg):
    """Handle one JSON-RPC 2.0 MCP message and return response dict (or None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "sclero37-mcp", "version": "1.0.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = params.get("name")
        targs = params.get("arguments") or {}
        try:
            payload = _label(call_tool(tname, targs), tname)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
