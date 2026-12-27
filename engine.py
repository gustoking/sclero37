import argparse
import fcntl
import html
import json
import os
import re
import sqlite3
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET

import counting
from breakthroughs import COCRYSTAL_COMPLEXES, fetch_breakthroughs
from dossier import build_clinician_dossier
from genomics import run_alphagenome_ssc_panel
from lifesciences import (
    audit_trial_gaps,
    detect_cohort_overlaps,
    fetch_opentargets_ssc,
    list_targets,
    refresh_retractions,
)
from meta import compute_sclero_meta_analyses
from omniscience import fetch_faers_ror, fetch_faers_ror_stratified, run_all_omniscience
from reviewer import audit_draft, extract_evidence_passage, review
from structures import add_suggestion, fetch_all_3d_structures
from translational import run_translational_pipeline
from workbench import render_workbench

ROOT = Path(__file__).resolve().parent
INTAKE_PAUSE = ROOT / "state" / "intake-paused"


def intake_paused():
    """True while scheduled paper intake is switched off.

    The project's bottleneck is clinician adjudication, not acquisition: adding
    unreviewed papers makes the checked-to-unchecked ratio worse while looking
    like progress. Pause with a dated note in state/intake-paused; delete the
    file to resume. Applies to `daily` and `sweep`, never to a manual `run`.
    """
    return INTAKE_PAUSE.is_file()
BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
today = lambda: date.today().isoformat()
now = lambda: datetime.now().astimezone().isoformat(timespec="seconds")

VALID_CLAIM_STATUSES = (
    "established",
    "preliminary",
    "hypothesis",
    "contradiction",
    "unsupported",
)
VALID_QUEUE_STATUSES = (
    "pending",
    "human review",
    "approved",
    "rejected",
    "hold",
    "archived",
)
VALID_PASS_KINDS = ("full", "reader", "adversarial_critic", "reassessment")
VALID_TRIAGE_OUTCOMES = ("provenance_ok", "provenance_failed", "escalate_to_clinician")
ROB_TOOL_SCALES = {
    "PROBAST": ("low", "some_concerns", "high", "unclear"),
    "RoB-2": ("low", "some_concerns", "high", "unclear"),
    "AMSTAR-2": ("low", "some_concerns", "high", "unclear"),
    "ROBIS": ("low", "some_concerns", "high", "unclear"),
    "ROBINS-I": ("low", "moderate", "serious", "critical", "unclear"),
    "COSMIN": ("very_good", "adequate", "doubtful", "inadequate", "unclear"),
    "not_applicable": ("low", "some_concerns", "high", "unclear"),
}
ROB_ORDINAL = {
    "low": 0,
    "very_good": 0,
    "moderate": 1,
    "some_concerns": 1,
    "adequate": 1,
    "high": 2,
    "serious": 2,
    "doubtful": 2,
    "critical": 3,
    "inadequate": 3,
}
VERDICT_FAVORABILITY = {
    "insufficient": 0,
    "null": 0,
    "association_only": 1,
    "supports_incremental": 2,
}


def _normalize_rob_label(tool, label):
    """Align RoB vocabulary cleanly against the declared tool to prevent scale artefacts."""
    lbl = str(label or "unclear").strip().lower()
    t = str(tool or "not_applicable").strip()
    if t == "ROBINS-I":
        if lbl == "high":
            return "serious"
        if lbl == "some_concerns":
            return "moderate"
    return lbl


def connect(file):
    c = sqlite3.connect(file)
    c.executescript("""
    pragma foreign_keys=on;
    create table if not exists docs(id integer primary key,pmid text unique,doi text unique,pmcid text unique,title text,abstract text,metadata text,added text,body text);
    create virtual table if not exists ft using fts5(title,abstract,body);
    create table if not exists edges(doc integer references docs,target text,source text,primary key(doc,target));
    create table if not exists resources(id text primary key,kind text,metadata text,source text,added text);
    create table if not exists runs(id integer primary key,started text,goal text,status text);
    create table if not exists state(key text primary key,value text);
    create table if not exists queue(doc integer primary key references docs,status text);
    create table if not exists reviews(doc integer references docs,day text unique,model text,roles text,seconds real,peak_bytes integer,passage text,audit text);
    create table if not exists claims(doc integer references docs,claim text,evidence_type text,limitations text,day text,status text);
    create table if not exists verdict(doc integer references docs,day text,reviewer text,decision text);
    create table if not exists usage_ledger(
        id integer primary key,
        run_id integer,
        doc integer references docs,
        day text,
        role text,
        provider text,
        model text,
        prompt_tokens integer,
        completion_tokens integer,
        total_tokens integer,
        seconds real,
        cost_usd real,
        stop_type text,
        loop_detected integer,
        retries integer,
        created text
    );
    create table if not exists contradictions(
        id integer primary key,
        doc_a integer references docs,
        doc_b integer references docs,
        topic text,
        summary text,
        quote_a text,
        quote_b text,
        reviewer text,
        day text,
        status text
    );
    create table if not exists eval_runs(
        id integer primary key,
        created text,
        suite text,
        model text,
        passed integer,
        total integer,
        score real,
        metrics text,
        report_path text
    );
    create table if not exists model_reviews(
        id integer primary key,
        doc integer references docs,
        day text,
        created text,
        provider text,
        model text,
        pass_kind text,
        roles text,
        audit text,
        passage text,
        source_kind text,
        prompt_tokens integer,
        completion_tokens integer,
        cost_usd real
    );
    create table if not exists study_metrics(
        id integer primary key,
        doc integer references docs,
        review_id integer references model_reviews,
        provider text,
        model text,
        study_design text,
        cohort_name text,
        centres text,
        recruitment_period text,
        n_total integer,
        n_limited_ssc integer,
        n_diffuse_ssc integer,
        serial_nvc integer,
        followup_months real,
        baseline_ulcer_adjusted integer,
        primary_endpoint text,
        metric_type text,
        effect_size text,
        ci_95 text,
        p_value text,
        external_validation integer,
        verdict_signal text,
        verbatim_quote text,
        created text
    );
    create table if not exists targets(
        id text primary key,
        symbol text,
        name text,
        disease_id text,
        overall_score real,
        genetic_score real,
        drug_score real,
        literature_score real,
        known_drugs text,
        source text,
        updated text
    );
    create table if not exists trial_audit(
        nct_id text primary key,
        title text,
        status text,
        phase text,
        countries text,
        enrollment integer,
        has_results integer,
        completion_date text,
        interventions text,
        conditions text,
        publication_bias_flag integer,
        source_url text,
        updated text
    );
    create table if not exists traditions(
        id integer primary key,
        tradition text,
        country_region text,
        botanical_or_modality text,
        active_compound text unique,
        pubchem_cid text,
        chembl_id text,
        human_targets text,
        ssc_target_overlap text,
        evidence_tier text,
        clinical_findings text,
        plain_english text,
        harms_and_interactions text not null,
        unanswered_questions text,
        epmc_hits integer,
        source_pmids text,
        updated text
    );
    create table if not exists protein_structures(
        uniprot_id text primary key,
        gene_symbol text,
        target_id text,
        model_id text,
        mean_plddt real,
        frac_very_high real,
        frac_disordered real,
        seq_length integer,
        alphafold_url text,
        updated text
    );
    create table if not exists doc_tracks(
        doc integer references docs,
        track text,
        primary key(doc, track)
    );
    create table if not exists structures_3d(
        id text primary key,
        kind text,
        name text,
        subtitle text,
        geometry_json text,
        meta_json text,
        source_url text,
        updated text
    );
    create table if not exists research_suggestions(
        id integer primary key,
        slug text unique,
        area text,
        category text,
        status text,
        source_tool text,
        plain_english text,
        why_it_adds_value text,
        next_action text,
        suggested_by text,
        created text
    );
    create table if not exists faers_safety(
        drug text primary key,
        role_label text,
        total_reports integer,
        ssc_reports integer,
        top_reactions text,
        source_url text,
        updated text
    );
    create table if not exists pathway_enrichment(
        st_id text primary key,
        name text,
        found_genes integer,
        total_genes integer,
        p_value real,
        fdr real,
        source_url text,
        updated text
    );
    create table if not exists ppi_edges(
        gene_a text,
        gene_b text,
        score real,
        source text,
        updated text,
        primary key(gene_a, gene_b)
    );
    create table if not exists tissue_expression(
        symbol text primary key,
        gencode_id text,
        artery_tpm real,
        lung_tpm real,
        skin_tpm real,
        esophagus_tpm real,
        heart_tpm real,
        liver_tpm real,
        source_url text,
        updated text
    );
    create table if not exists kinome_repurposing(
        drug text primary key,
        target text,
        drug_class text,
        approved_for text,
        ssc_trials_total integer,
        ssc_trials_active integer,
        sample_ncts text,
        opportunity_tier text,
        rationale text,
        updated text
    );
    create table if not exists preprints(
        id text primary key,
        title text,
        authors text,
        pub_date text,
        source text,
        doi text,
        abstract text,
        url text,
        updated text
    );
    create table if not exists latest_trials(
        nct_id text primary key,
        title text,
        status text,
        phase text,
        updated_date text,
        enrollment integer,
        interventions text,
        countries text,
        url text,
        fetched text
    );
    create table if not exists council_insights(
        id integer primary key,
        provider text,
        model text,
        role_lens text,
        topic text,
        headline text,
        plain_english text,
        key_discoveries text,
        blind_spots_flagged text,
        proposed_hypotheses text,
        cited_pmids text,
        created text
    );
    create table if not exists chem_screening(
        name text primary key,
        category text,
        smiles text,
        mw real,
        clogp real,
        tpsa real,
        hbd integer,
        hba integer,
        rotb integer,
        qed real,
        lipinski_violations integer,
        pains_alerts text,
        brenk_alerts text,
        druggability_grade text,
        updated text
    );
    create table if not exists faers_ror(
        drug text,
        endpoint text,
        a_count integer,
        drug_total integer,
        total_faers integer,
        ror real,
        ci_low real,
        ci_high real,
        signal_flag text,
        updated text,
        primary key(drug, endpoint)
    );
    create table if not exists faers_ror_stratified(
        drug text,
        stratum text,
        endpoint text,
        a_count integer,
        drug_total integer,
        total_faers integer,
        ror real,
        ci_low real,
        ci_high real,
        signal_flag text,
        updated text,
        primary key(drug, stratum, endpoint)
    );
    create table if not exists search_log(
        id integer primary key,
        run_date text,
        database_name text,
        track text,
        query_string text,
        sort_order text,
        hits_returned integer,
        new_ingested integer,
        duplicates_skipped integer,
        notes text
    );
    create table if not exists disagreements(
        id integer primary key,
        doc integer references docs,
        field_name text,
        review_a_id integer references model_reviews,
        provider_a text,
        value_a text,
        review_b_id integer references model_reviews,
        provider_b text,
        value_b text,
        status text,
        resolution text,
        resolved_by text,
        created text,
        resolved_at text,
        unique(doc, field_name, review_a_id, review_b_id)
    );
    create table if not exists owner_triage(
        id integer primary key,
        doc integer references docs,
        reviewer text,
        relevance text,
        provenance_checked integer,
        notes text,
        day text,
        unique(doc, reviewer)
    );
    create table if not exists alphagenome_variants(
        rsid text primary key,
        gene text,
        locus_role text,
        variant_grch38 text,
        gwas_pmid text,
        avi_phred real,
        avi_raw real,
        avi_quantile real,
        top_percentile real,
        top_modality text,
        top_feature_importance real,
        feature_json text,
        track_json text,
        atlas_url text,
        status text,
        updated text
    );
    """)
    cols = {r[1] for r in c.execute("pragma table_info(reviews)")}
    if "audit" not in cols:
        c.execute("alter table reviews add column audit text")
    mcols = {r[1] for r in c.execute("pragma table_info(model_reviews)")}
    if "plain_english" not in mcols:
        c.execute("alter table model_reviews add column plain_english text")
    if "tripod" not in mcols:
        c.execute("alter table model_reviews add column tripod text")
    if "usage_source" not in mcols:
        c.execute("alter table model_reviews add column usage_source text")
    ucols = {r[1] for r in c.execute("pragma table_info(usage_ledger)")}
    if "usage_source" not in ucols:
        c.execute("alter table usage_ledger add column usage_source text")
    qcols = {r[1] for r in c.execute("pragma table_info(queue)")}
    if "exclusion_reason" not in qcols:
        c.execute("alter table queue add column exclusion_reason text")
    vcols = {r[1] for r in c.execute("pragma table_info(verdict)")}
    if "credential" not in vcols:
        c.execute("alter table verdict add column credential text")
    tcols = {r[1] for r in c.execute("pragma table_info(owner_triage)")}
    if "outcome" not in tcols:
        c.execute("alter table owner_triage add column outcome text")
    scols = {r[1] for r in c.execute("pragma table_info(study_metrics)")}
    for col_name, col_type in (
        ("hand_disability_scale", "text"),
        ("hand_disability_result", "text"),
        ("events_n", "integer"),
        ("n_at_risk", "integer"),
        ("effect_value", "real"),
        ("ci_low", "real"),
        ("ci_high", "real"),
        ("p_numeric", "real"),
        ("auc_apparent", "real"),
        ("auc_corrected", "real"),
        ("calibration_slope", "real"),
        ("calibration_intercept", "real"),
        ("outcome_domain", "text"),
        ("rob_tool", "text"),
        ("rob_overall", "text"),
        ("rob_domains", "text"),
    ):
        if col_name not in scols:
            c.execute(f"alter table study_metrics add column {col_name} {col_type}")
    return c


def ingest(c, p):
    ids = [
        p.get("pmid") or None,
        (p.get("doi") or "").strip().lower() or None,
        p.get("pmcid") or None,
    ]
    if not any(ids):
        return False
    old = c.execute(
        "select id from docs where pmid=? or doi=? or pmcid=?", ids
    ).fetchall()
    if len(old) > 1:
        raise ValueError("Conflicting document identifiers")
    if old:
        c.execute(
            "update docs set pmid=coalesce(pmid,?),doi=coalesce(doi,?),pmcid=coalesce(pmcid,?) where id=?",
            ids + [old[0][0]],
        )
        return False
    title = p["title"]
    abstract = html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", " ", p.get("abstractText", "")))
    abstract = re.sub(r"\s+", " ", abstract).strip()
    n = c.execute(
        "insert into docs(pmid,doi,pmcid,title,abstract,metadata,added) values(?,?,?,?,?,?,?)",
        ids + [title, abstract, json.dumps(p), now()],
    ).lastrowid
    c.execute(
        "insert into ft(rowid,title,abstract) values(?,?,?)", (n, title, abstract)
    )
    flag = (
        "hold"
        if "retract"
        in (
            title + str(p.get("pubTypeList")) + str(p.get("commentCorrectionList"))
        ).lower()
        else "pending"
    )
    c.execute("insert into queue(doc,status) values(?,?)", (n, flag))
    return True


def backup(c, folder, day):
    tmp = folder / (day + ".tmp")
    dst = sqlite3.connect(tmp)
    c.backup(dst)
    if dst.execute("pragma integrity_check").fetchone() != ("ok",):
        raise RuntimeError("Failed snapshot")
    dst.close()
    tmp.replace(folder / (day + ".sqlite"))
    for f in sorted(folder.glob("????-??-??.sqlite"))[:-7]:
        f.unlink()


def get(url, xml=False):
    for i in range(3):
        time.sleep(1 + i * 3)
        try:
            with urlopen(url, timeout=25) as r:
                data = r.read(12000000)
            return data.decode() if xml else json.loads(data)
        except HTTPError as x:
            if x.code == 429 or x.code < 500 or x.headers.get("Retry-After"):
                raise
            if i == 2:
                raise
        except OSError:
            if i == 2:
                raise


def discover(c, g, run):
    cursor = c.execute("select value from state where key='cursor'").fetchone()
    marks = list(dict.fromkeys(["*", cursor[0] if cursor else "*"]))
    for mark in marks:
        url = (
            BASE
            + "search?"
            + urlencode(
                dict(
                    query=g["query"],
                    format="json",
                    resultType="core",
                    pageSize=15,
                    cursorMark=mark,
                )
            )
        )
        data = get(url)
        items = data["resultList"]["result"]
        n_added = 0
        with c:
            for p in items:
                if ingest(c, p):
                    n_added += 1
                    Path("publications", p["pmid"] + ".md").write_text(
                        f"# {p['title']}\n\n[Europe PMC](https://europepmc.org/article/MED/{p['pmid']}) · {now()} · Run {run}\n"
                    )
            if mark == marks[-1]:
                c.execute(
                    "replace into state values('cursor',?)",
                    (data.get("nextCursorMark") or "*",),
                )
            c.execute(
                "replace into state values(?,?)",
                (
                    f"search-{run}-{marks.index(mark)}",
                    json.dumps([url, [p["id"] for p in items]]),
                ),
            )
            c.execute(
                """insert into search_log(
                    run_date, database_name, track, query_string, sort_order,
                    hits_returned, new_ingested, duplicates_skipped, notes
                ) values(?,?,?,?,?,?,?,?,?)""",
                (
                    today(),
                    "Europe PMC (MEDLINE/PMC)",
                    "core",
                    g["query"],
                    f"cursor:{mark}",
                    len(items),
                    n_added,
                    max(0, len(items) - n_added),
                    f"Run {run} automated discovery",
                ),
            )
    for n, pmid, pmcid, meta in c.execute(
        "select id,pmid,pmcid,metadata from docs where id not in (select cast(substr(key,5) as integer) from state where key like 'ref-%') order by id limit 4"
    ).fetchall():
        url = BASE + f"MED/{pmid}/references?format=json&pageSize=100"
        refs = get(url).get("referenceList", {}).get("reference", [])
        with c:
            for r in refs:
                if r.get("source") == "MED" and r.get("id"):
                    c.execute(
                        "insert or ignore into edges values(?,?,?)",
                        (n, "PMID:" + str(r["id"]), url),
                    )
            c.execute("replace into state values(?,?)", (f"ref-{n}", now()))
    for n, pmcid in c.execute(
        """select id,pmcid from docs where body is null and pmcid is not null and lower(json_extract(metadata,'$.license')) in ('cc by','cc0') and json_extract(metadata,'$.isOpenAccess')='Y' limit 1"""
    ):
        xml = get(BASE + pmcid + "/fullTextXML", True)
        tree = ET.fromstring(xml)
        body = " ".join("".join(p.itertext()) for p in tree.findall(".//body//p"))
        if body:
            with c:
                c.execute("update docs set body=? where id=?", (xml, n))
                c.execute("update ft set body=? where rowid=?", (body, n))


def sweep_tracks(c, g, selected_track=None, per_track=30, xml_limit=5):
    """Multi-track polite Europe PMC sweep fetching BOTH top-cited landmarks AND newest papers + CC-BY/CC0 XML."""
    tracks = g.get("tracks") or {"core": g["query"]}
    if selected_track and selected_track != "all":
        if selected_track not in tracks:
            raise ValueError(f"Unknown track: {selected_track}. Choose from {list(tracks)}")
        tracks = {selected_track: tracks[selected_track]}

    half = max(10, int(per_track) // 2)
    summary = {"tracks": {}, "new_docs": 0, "tagged": 0, "xml_fetched": 0}

    for tname, base_query in tracks.items():
        t_new = 0
        t_seen = 0
        for sort_expr in ("CITED desc", "P_PDATE_D desc"):
            url = BASE + "search?" + urlencode(
                dict(
                    query=base_query,
                    format="json",
                    resultType="core",
                    pageSize=half,
                    sort=sort_expr,
                )
            )
            data = get(url)
            items = data.get("resultList", {}).get("result", [])
            batch_seen = 0
            batch_new = 0
            with c:
                for p in items:
                    if not p.get("pmid"):
                        continue
                    t_seen += 1
                    batch_seen += 1
                    added = ingest(c, p)
                    if added:
                        t_new += 1
                        batch_new += 1
                        summary["new_docs"] += 1
                        Path("publications", p["pmid"] + ".md").write_text(
                            f"# {p['title']}\n\n[Europe PMC](https://europepmc.org/article/MED/{p['pmid']}) · {now()} · Track {tname}\n"
                        )
                    row = c.execute("select id from docs where pmid=?", (str(p["pmid"]),)).fetchone()
                    if row:
                        c.execute("insert or ignore into doc_tracks values(?,?)", (row[0], tname))
                        summary["tagged"] += 1
                c.execute(
                    """insert into search_log(
                        run_date, database_name, track, query_string, sort_order,
                        hits_returned, new_ingested, duplicates_skipped, notes
                    ) values(?,?,?,?,?,?,?,?,?)""",
                    (
                        today(),
                        "Europe PMC (MEDLINE/PMC)",
                        tname,
                        base_query,
                        sort_expr,
                        batch_seen,
                        batch_new,
                        max(0, batch_seen - batch_new),
                        "Multi-track sweep",
                    ),
                )
        summary["tracks"][tname] = {"seen": t_seen, "new_docs": t_new}
        print(f"Track {tname}: seen={t_seen} new={t_new}", flush=True)

    # Fetch eligible CC-BY / CC0 full-text XML bodies prioritizing vascular_prevention & nvc_prediction
    xml_rows = c.execute(
        """select d.id, d.pmcid, d.pmid from docs d
           where d.body is null and d.pmcid is not null
             and lower(json_extract(d.metadata,'$.license')) in ('cc by','cc0')
             and json_extract(d.metadata,'$.isOpenAccess')='Y'
           order by (d.id in (select doc from doc_tracks where track='vascular_prevention')) desc,
                    (d.id in (select doc from doc_tracks where track='nvc_prediction')) desc,
                    d.id desc
           limit ?""",
        (int(xml_limit),),
    ).fetchall()
    for doc_id, pmcid, pmid in xml_rows:
        try:
            time.sleep(1.0)
            with urlopen(BASE + pmcid + "/fullTextXML", timeout=15) as r:
                xml = r.read(12000000).decode()
            tree = ET.fromstring(xml)
            body = " ".join("".join(p.itertext()) for p in tree.findall(".//body//p"))
            if body:
                with c:
                    c.execute("update docs set body=? where id=?", (xml, doc_id))
                    c.execute("update ft set body=? where rowid=?", (body, doc_id))
                summary["xml_fetched"] += 1
        except Exception as exc:
            print(f"XML skip {pmcid}/{pmid}: {type(exc).__name__}", flush=True)
    return summary


def extra(c, g, kind):
    if kind == "trial":
        url = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
            {"query.term": g[kind], "pageSize": 10}
        )
        pairs = [
            (x["protocolSection"]["identificationModule"]["nctId"], x)
            for x in get(url)["studies"]
        ]
    else:
        url = "https://api.datacite.org/dois?" + urlencode(
            {
                "query": g[kind] + " AND types.resourceTypeGeneral:Dataset",
                "page[size]": 10,
            }
        )
        pairs = [
            (x["id"], x)
            for x in get(url)["data"]
            if x["attributes"]["types"]["resourceTypeGeneral"] == "Dataset"
        ]
    with c:
        for key, x in pairs:
            c.execute(
                "insert or replace into resources values(?,?,?,?,?)",
                (key, kind, json.dumps(x), url, now()),
            )
    print(kind, len(pairs))


def usage_summary(c, days=None):
    where = ""
    params = ()
    if days is not None:
        where = " where day >= date('now', ?)"
        params = (f"-{int(days)} days",)
    row = c.execute(
        f"""select
            coalesce(sum(prompt_tokens), 0),
            coalesce(sum(completion_tokens), 0),
            coalesce(sum(total_tokens), 0),
            round(coalesce(sum(cost_usd), 0.0), 6),
            coalesce(sum(loop_detected), 0),
            coalesce(sum(retries), 0),
            round(coalesce(sum(seconds), 0.0), 2),
            count(*)
        from usage_ledger{where}""",
        params,
    ).fetchone()
    by_role = [
        {
            "role": r[0],
            "calls": r[1],
            "prompt_tokens": r[2],
            "completion_tokens": r[3],
            "cost_usd": r[4],
            "loops": r[5],
            "avg_seconds": r[6],
        }
        for r in c.execute(
            f"""select role, count(*), coalesce(sum(prompt_tokens),0),
                coalesce(sum(completion_tokens),0), round(coalesce(sum(cost_usd),0.0),6),
                coalesce(sum(loop_detected),0), round(avg(seconds),2)
            from usage_ledger{where} group by role order by role""",
            params,
        )
    ]
    by_day = [
        {
            "day": r[0],
            "model": r[1],
            "calls": r[2],
            "total_tokens": r[3],
            "cost_usd": r[4],
            "loops": r[5],
        }
        for r in c.execute(
            f"""select day, model, count(*), coalesce(sum(total_tokens),0),
                round(coalesce(sum(cost_usd),0.0),6), coalesce(sum(loop_detected),0)
            from usage_ledger{where} group by day, model order by day desc""",
            params,
        )
    ]
    # Honesty counters: a summed cost of $0.00 means nothing unless you also know
    # how many calls had no price at all, and how many token counts were estimated
    # rather than metered.
    acc = c.execute(
        f"""select
            sum(case when cost_usd is null then 1 else 0 end),
            sum(case when coalesce(usage_source,'unknown')='estimated' then 1 else 0 end),
            sum(case when coalesce(usage_source,'unknown')='reported' then 1 else 0 end),
            sum(case when usage_source is null then 1 else 0 end)
        from usage_ledger{where}""",
        params,
    ).fetchone()
    return {
        "prompt_tokens": row[0],
        "completion_tokens": row[1],
        "total_tokens": row[2],
        "cost_usd": row[3],
        "calls_cost_unknown": acc[0] or 0,
        "calls_tokens_estimated": acc[1] or 0,
        "calls_tokens_reported": acc[2] or 0,
        "calls_usage_unrecorded": acc[3] or 0,
        "cost_complete": (acc[0] or 0) == 0,
        "cost_note": (
            "Complete: every call has a known price."
            if (acc[0] or 0) == 0
            else f"INCOMPLETE: {acc[0]} of {row[7]} calls have no published price, so the "
                 f"${row[3]} figure is a lower bound, not total spend. Add rates to model_prices.json."
        ),
        "loops": row[4],
        "retries": row[5],
        "seconds": row[6],
        "calls": row[7],
        "by_role": by_role,
        "by_day": by_day,
    }


def status(c):
    d = {
        t: c.execute("select count(*) from " + t).fetchone()[0]
        for t in (
            "docs",
            "edges",
            "reviews",
            "model_reviews",
            "study_metrics",
            "resources",
            "targets",
            "protein_structures",
            "traditions",
            "trial_audit",
            "claims",
            "runs",
            "contradictions",
        )
    }
    d["pub_bias_trials"] = c.execute(
        "select count(*) from trial_audit where publication_bias_flag=1"
    ).fetchone()[0]
    d["verdicts"] = c.execute("select count(*) from verdict").fetchone()[0]
    for qstate, key in (
        ("pending", "pending"),
        ("human review", "human_review"),
        ("approved", "approved"),
        ("archived", "archived"),
    ):
        d[key] = c.execute(
            "select count(*) from queue where status=?", (qstate,)
        ).fetchone()[0]
    d["xml"] = c.execute("select count(body) from docs").fetchone()[0]
    u = usage_summary(c)
    d["tokens"] = u["total_tokens"]
    d["cost_usd"] = u["cost_usd"]
    d["loops"] = u["loops"]
    return d


def record_verdict(
    c, pmid, reviewer, decision, claim_status, queue_status=None, claim_text=None, limitations=None
):
    if claim_status not in VALID_CLAIM_STATUSES:
        raise ValueError(f"Invalid claim status: {claim_status}")
    if not (reviewer or "").strip() or not (decision or "").strip():
        raise ValueError("Reviewer and decision are required")
    doc_row = c.execute("select id, title from docs where pmid=?", (str(pmid),)).fetchone()
    if not doc_row:
        raise ValueError(f"PMID {pmid} not found")
    doc_id, title = doc_row
    default_queue = {
        "established": "approved",
        "preliminary": "approved",
        "hypothesis": "approved",
        "contradiction": "human review",
        "unsupported": "rejected",
    }[claim_status]
    q_next = queue_status or default_queue
    if q_next not in VALID_QUEUE_STATUSES:
        raise ValueError(f"Invalid queue status: {q_next}")

    d = today()
    with c:
        c.execute(
            "insert into verdict(doc,day,reviewer,decision) values(?,?,?,?)",
            (doc_id, d, reviewer.strip(), decision.strip()),
        )
        existing = c.execute(
            "select rowid from claims where doc=? order by rowid desc limit 1", (doc_id,)
        ).fetchone()
        if existing and not claim_text:
            c.execute(
                "update claims set status=?, day=? where rowid=?",
                (claim_status, d, existing[0]),
            )
            if limitations is not None:
                c.execute(
                    "update claims set limitations=? where rowid=?",
                    (limitations.strip(), existing[0]),
                )
        else:
            c.execute(
                "insert into claims(doc,claim,evidence_type,limitations,day,status) values(?,?,?,?,?,?)",
                (
                    doc_id,
                    (claim_text or decision).strip(),
                    "human adjudicated",
                    (limitations or "").strip(),
                    d,
                    claim_status,
                ),
            )
        c.execute("update queue set status=? where doc=?", (q_next, doc_id))
    return {
        "pmid": str(pmid),
        "title": title,
        "day": d,
        "reviewer": reviewer.strip(),
        "claim_status": claim_status,
        "queue_status": q_next,
    }


def log_contradiction(c, pmid_a, pmid_b, topic, summary, quote_a, quote_b, reviewer):
    if str(pmid_a) == str(pmid_b):
        raise ValueError("Contradiction requires two distinct PMIDs")
    a = c.execute("select id, title from docs where pmid=?", (str(pmid_a),)).fetchone()
    b = c.execute("select id, title from docs where pmid=?", (str(pmid_b),)).fetchone()
    if not a or not b:
        raise ValueError("Both PMIDs must exist in docs")
    d = today()
    with c:
        cid = c.execute(
            """insert into contradictions(
                doc_a,doc_b,topic,summary,quote_a,quote_b,reviewer,day,status
            ) values(?,?,?,?,?,?,?,?,?)""",
            (
                a[0],
                b[0],
                topic.strip(),
                summary.strip(),
                quote_a.strip(),
                quote_b.strip(),
                reviewer.strip(),
                d,
                "open",
            ),
        ).lastrowid
    return {
        "id": cid,
        "pmid_a": str(pmid_a),
        "pmid_b": str(pmid_b),
        "topic": topic.strip(),
        "day": d,
        "reviewer": reviewer.strip(),
    }


def set_queue_status(c, pmid, new_status, exclusion_reason=None):
    if new_status not in VALID_QUEUE_STATUSES:
        raise ValueError(f"Invalid queue status: {new_status}")
    row = c.execute("select id, title from docs where pmid=?", (str(pmid),)).fetchone()
    if not row:
        raise ValueError(f"PMID {pmid} not found")
    with c:
        if exclusion_reason is not None:
            c.execute(
                "update queue set status=?, exclusion_reason=? where doc=?",
                (new_status, exclusion_reason.strip(), row[0]),
            )
        else:
            c.execute("update queue set status=? where doc=?", (new_status, row[0]))
    return {
        "pmid": str(pmid),
        "title": row[1],
        "status": new_status,
        "exclusion_reason": exclusion_reason,
    }


def compute_prisma_counts(c):
    """Deterministically generate PRISMA 2020 systematic-review flow counts from SQLite."""
    log_rows = c.execute(
        """select database_name, coalesce(sum(hits_returned),0),
                  coalesce(sum(new_ingested),0), coalesce(sum(duplicates_skipped),0),
                  count(*)
           from search_log group by database_name order by database_name"""
    ).fetchall()
    db_hits = sum(r[1] for r in log_rows)
    dups_removed = sum(r[3] for r in log_rows)
    total_docs = c.execute("select count(*) from docs").fetchone()[0]
    trials_n = c.execute("select count(*) from trial_audit").fetchone()[0]
    preprints_n = c.execute("select count(*) from preprints").fetchone()[0]
    xml_n = c.execute("select count(body) from docs").fetchone()[0]

    q_counts = dict(c.execute("select status, count(*) from queue group by status").fetchall())
    excluded_rows = c.execute(
        """select coalesce(nullif(trim(exclusion_reason),''), 'unspecified_archived_or_rejected'), count(*)
           from queue where status in ('archived','rejected')
           group by 1 order by 2 desc"""
    ).fetchall()
    excluded_total = sum(r[1] for r in excluded_rows)

    ai_extracted_docs = c.execute("select count(distinct doc) from model_reviews").fetchone()[0]
    # "Dual-model reviewed" must mean two raters did THE SAME TASK. Counting any
    # two distinct provider/model rows per doc also counts a full extraction
    # paired with an adversarial critic, which is one rater plus its designated
    # opponent. That inflated this figure to 7 when only 1 paper had ever been
    # genuinely dual-reviewed, and it is the same defect as the kappa pairing
    # (known issue: agreement-pairs-critic-as-rater). Count within pass_kind.
    dual_reviewed_docs = c.execute(
        """select count(*) from (
               select doc from model_reviews
                group by doc, pass_kind
               having count(distinct provider || '/' || model) >= 2
           )"""
    ).fetchone()[0]
    human_verdicts_docs = c.execute("select count(distinct doc) from verdict").fetchone()[0]
    open_disagreements = c.execute(
        "select count(*) from disagreements where status='open'"
    ).fetchone()[0]
    search_dates = c.execute(
        "select min(run_date), max(run_date), count(*) from search_log"
    ).fetchone()

    return {
        "protocol_file": "PROTOCOL.md",
        "search_window": {
            "first_search": search_dates[0] if search_dates else None,
            "last_search": search_dates[1] if search_dates else None,
            "logged_queries": search_dates[2] if search_dates else 0,
        },
        "identification": {
            "database_hits_logged": db_hits,
            "registers_clinicaltrials": trials_n,
            "preprints_biorxiv_medrxiv": preprints_n,
            "duplicates_removed": dups_removed,
            "by_source": [
                {
                    "database": r[0],
                    "hits": r[1],
                    "new_ingested": r[2],
                    "duplicates_skipped": r[3],
                    "queries": r[4],
                }
                for r in log_rows
            ],
        },
        "screening": {
            "unique_records_in_db": total_docs,
            "pending_screening": q_counts.get("pending", 0),
            "excluded_archived_or_rejected": excluded_total,
            "exclusion_reasons": [{"reason": r[0], "count": r[1]} for r in excluded_rows],
        },
        "eligibility_and_synthesis": {
            "full_text_xml_available": xml_n,
            "abstract_only_records": max(0, total_docs - xml_n),
            "in_human_review_queue": q_counts.get("human review", 0),
            "studies_extracted_ai": ai_extracted_docs,
            "studies_dual_model_reviewed": dual_reviewed_docs,
            "studies_human_adjudicated": human_verdicts_docs,
            "open_model_disagreements": open_disagreements,
        },
    }


def _field_kappa(vals_a, vals_b, ordinal_map=None):
    """Compute per-field unweighted Cohen's kappa (and linear weighted kappa if ordinal_map given)."""
    n = len(vals_a)
    if n == 0:
        return {"agree": 0, "total": 0, "po": None, "pe": None, "kappa": None, "weighted_kappa": None, "note": "empty"}
    agree = sum(1 for a, b in zip(vals_a, vals_b) if a == b)
    po = agree / n
    cats = sorted(set(vals_a) | set(vals_b))
    pe = sum((vals_a.count(k) / n) * (vals_b.count(k) / n) for k in cats)
    if abs(1.0 - pe) < 1e-9:
        kappa = None
        note = "constant_marginal" if po == 1.0 else "degenerate_pe"
    else:
        kappa = round((po - pe) / (1.0 - pe), 4)
        note = "ok"

    w_kappa = None
    if ordinal_map is not None:
        mapped = [
            (ordinal_map[a], ordinal_map[b])
            for a, b in zip(vals_a, vals_b)
            if a in ordinal_map and b in ordinal_map
        ]
        m = len(mapped)
        if m > 0:
            obs_dist = sum(abs(x - y) for x, y in mapped) / m
            ma = [x for x, _ in mapped]
            mb = [y for _, y in mapped]
            levels = sorted(set(ma) | set(mb))
            exp_dist = sum(
                abs(u - v) * (ma.count(u) / m) * (mb.count(v) / m)
                for u in levels
                for v in levels
            )
            if exp_dist > 1e-9:
                w_kappa = round(1.0 - (obs_dist / exp_dist), 4)
            else:
                w_kappa = None
    return {
        "agree": agree,
        "total": n,
        "po": round(po, 4),
        "pe": round(pe, 4),
        "kappa": kappa,
        "weighted_kappa": w_kappa,
        "note": note,
    }


def _sign_test_two_sided(pos, neg):
    import math
    n = pos + neg
    if n == 0:
        return None
    k = min(pos, neg)
    p = 2.0 * sum(math.comb(n, i) * (0.5 ** n) for i in range(k + 1))
    return round(min(1.0, p), 5)


def compute_dual_agreement(c, sync_db=True):
    """Compute PER-FIELD inter-model agreement, weighted ordinal kappa, and Pass-1 optimism gradient."""
    rows = c.execute(
        """select sm.doc, d.pmid, d.title, sm.review_id, sm.provider, sm.model,
                  sm.verdict_signal, sm.study_design, sm.serial_nvc,
                  sm.baseline_ulcer_adjusted, sm.external_validation, sm.rob_overall,
                  mr.pass_kind, mr.tripod, sm.rob_tool
           from study_metrics sm
           join docs d on d.id=sm.doc
           left join model_reviews mr on mr.id=sm.review_id
           order by sm.doc, sm.id"""
    ).fetchall()

    by_doc = {}
    for r in rows:
        r_tool = str(r[14] or "not_applicable")
        by_doc.setdefault(r[0], []).append(
            {
                "doc": r[0],
                "pmid": str(r[1]),
                "title": r[2],
                "review_id": r[3],
                "provider_model": f"{r[4]}/{r[5]}",
                "verdict_signal": str(r[6] or "unknown"),
                "study_design": str(r[7] or "unknown"),
                "serial_nvc": str(r[8]),
                "baseline_ulcer_adjusted": str(r[9]),
                "external_validation": str(r[10]),
                "rob_tool": r_tool,
                "rob_overall": _normalize_rob_label(r_tool, r[11]),
                "rob_raw": str(r[11] or "unclear"),
                "pass_kind": str(r[12] or "full"),
                "tripod_grade": str((json.loads(r[13]) if r[13] else {}).get("grade") or "unknown"),
            }
        )

    fields = (
        "verdict_signal",
        "rob_overall",
        "study_design",
        "serial_nvc",
        "baseline_ulcer_adjusted",
        "external_validation",
        "tripod_grade",
    )
    per_field_vals = {f: ([], []) for f in fields}
    dual_papers = []
    p1_more_fav = 0
    p2_more_fav = 0
    v_unordered = 0
    ts = now()

    # Agreement has to compare like with like. A `full` extraction and an
    # `adversarial_critic` pass are not two raters doing one task: the critic is
    # built to disagree, so Cohen's kappa between them scores the design rather
    # than the reliability, and the >= 0.60 gate becomes unsatisfiable by
    # construction. Kappa therefore pairs same-pass-kind reviews from DISTINCT
    # providers. The full-versus-critic comparison is kept, but reported as the
    # optimism gradient, which is the statistic that comparison actually supports.
    pass_priority = ("full", "reassessment", "adversarial_critic")
    cross_kind_only = []
    unused_reviews = []

    for doc_id, revs in by_doc.items():
        by_kind = {}
        for rv in revs:
            by_kind.setdefault(rv["pass_kind"], {}).setdefault(rv["provider_model"], rv)

        # Optimism gradient: pass 1 (full/reassessment) against pass 2 (critic).
        p1 = next(iter(by_kind.get("full", {}).values()), None) or \
            next(iter(by_kind.get("reassessment", {}).values()), None)
        p2 = next(iter(by_kind.get("adversarial_critic", {}).values()), None)
        if p1 is not None and p2 is not None:
            fa = VERDICT_FAVORABILITY.get(p1["verdict_signal"])
            fb = VERDICT_FAVORABILITY.get(p2["verdict_signal"])
            if fa is not None and fb is not None:
                if fa > fb:
                    p1_more_fav += 1
                elif fb > fa:
                    p2_more_fav += 1
                else:
                    v_unordered += 1

        pair = None
        for kind in pass_priority:
            cand = list(by_kind.get(kind, {}).values())
            if len(cand) >= 2:
                pair = (cand[0], cand[1], kind)
                if len(cand) > 2:
                    # Never drop a reviewer silently: say how many went unused.
                    unused_reviews.append(
                        {"pmid": cand[0]["pmid"], "pass_kind": kind,
                         "unused": [x["provider_model"] for x in cand[2:]]}
                    )
                break

        if pair is None:
            distinct_providers = {rv["provider_model"] for rv in revs}
            if len(distinct_providers) >= 2:
                cross_kind_only.append(
                    {"pmid": revs[0]["pmid"],
                     "reviews": sorted(f"{rv['provider_model']} ({rv['pass_kind']})" for rv in revs),
                     "excluded_because": "no two reviews share a pass_kind, so there is no like-for-like pair"}
                )
            continue

        ra, rb, pair_kind = pair
        paper_dis = []

        for f in fields:
            va, vb = ra[f], rb[f]
            per_field_vals[f][0].append(va)
            per_field_vals[f][1].append(vb)
            if va != vb:
                paper_dis.append(
                    {
                        "pmid": ra["pmid"],
                        "field": f,
                        "provider_a": ra["provider_model"],
                        "value_a": va,
                        "provider_b": rb["provider_model"],
                        "value_b": vb,
                    }
                )
                if sync_db and ra["review_id"] and rb["review_id"]:
                    with c:
                        c.execute(
                            """insert or ignore into disagreements(
                                doc, field_name, review_a_id, provider_a, value_a,
                                review_b_id, provider_b, value_b, status, created
                            ) values(?,?,?,?,?,?,?,?,'open',?)""",
                            (
                                doc_id,
                                f,
                                ra["review_id"],
                                ra["provider_model"],
                                va,
                                rb["review_id"],
                                rb["provider_model"],
                                vb,
                                ts,
                            ),
                        )
            elif sync_db and ra["review_id"] and rb["review_id"]:
                # Auto-close stale schema/vocabulary conflicts that now agree after normalization
                with c:
                    c.execute(
                        """update disagreements set status='resolved',
                               resolution='Resolved by canonical ROB/design schema normalization',
                               resolved_by='schema-normalizer', resolved_at=?
                           where doc=? and field_name=? and status='open'""",
                        (ts, doc_id, f),
                    )
        dual_papers.append(
            {
                "pmid": ra["pmid"],
                "title": ra["title"],
                "pass_kind": pair_kind,
                "reviewer_a": ra["provider_model"],
                "reviewer_b": rb["provider_model"],
                "disagreements": paper_dis,
            }
        )

    by_field = {}
    for f in fields:
        omap = ROB_ORDINAL if f == "rob_overall" else (VERDICT_FAVORABILITY if f == "verdict_signal" else None)
        by_field[f] = _field_kappa(per_field_vals[f][0], per_field_vals[f][1], ordinal_map=omap)

    # Honest headline metric: NEVER cross-field pooled! Governed strictly by judgement fields.
    v_k = by_field["verdict_signal"]["kappa"]
    r_k = by_field["rob_overall"]["weighted_kappa"] if by_field["rob_overall"]["weighted_kappa"] is not None else by_field["rob_overall"]["kappa"]
    judgement_kappas = [x for x in (v_k, r_k) if x is not None]
    headline_kappa = min(judgement_kappas) if judgement_kappas else None
    gate_passed = (headline_kappa is not None and headline_kappa >= 0.60) if dual_papers else True

    open_rows = c.execute(
        """select g.id, d.pmid, g.field_name, g.provider_a, g.value_a,
                  g.provider_b, g.value_b, g.status, g.resolution, g.resolved_by
           from disagreements g join docs d on d.id=g.doc
           order by (g.status='open') desc, g.id desc"""
    ).fetchall()
    return {
        "dual_reviewed_papers": len(dual_papers),
        "total_field_comparisons": sum(v["total"] for v in by_field.values()),
        "verdict_kappa": v_k,
        "rob_weighted_kappa": r_k,
        "cohens_kappa": headline_kappa,
        "kappa_method": "per_field_minimum_judgement (never cross-field pooled)",
        "kappa_pairing": "same pass_kind, distinct providers (a full pass is never scored against an adversarial critic)",
        "kappa_threshold": 0.60,
        "gate_passed": gate_passed,
        "cross_kind_only_papers": cross_kind_only,
        "unused_extra_reviews": unused_reviews,
        "optimism_gradient": {
            "comparison": "pass 1 (full/reassessment) vs pass 2 (adversarial_critic) - a directional check, NOT an agreement statistic",
            "pass1_more_favorable": p1_more_fav,
            "pass2_more_favorable": p2_more_fav,
            "tied_or_unordered": v_unordered,
            "sign_test_p": _sign_test_two_sided(p1_more_fav, p2_more_fav),
        },
        "by_field": by_field,
        "papers": dual_papers,
        "queue": [
            {
                "id": r[0],
                "pmid": str(r[1]),
                "field": r[2],
                "provider_a": r[3],
                "value_a": r[4],
                "provider_b": r[5],
                "value_b": r[6],
                "status": r[7],
                "resolution": r[8],
                "resolved_by": r[9],
            }
            for r in open_rows
        ],
    }


def resolve_disagreement(c, conflict_id, resolution, resolved_by):
    if not (resolution or "").strip() or not (resolved_by or "").strip():
        raise ValueError("resolution and resolved_by are required")
    row = c.execute("select id, doc, field_name from disagreements where id=?", (int(conflict_id),)).fetchone()
    if not row:
        raise ValueError(f"Disagreement id {conflict_id} not found")
    with c:
        c.execute(
            "update disagreements set status='resolved', resolution=?, resolved_by=?, resolved_at=? where id=?",
            (resolution.strip(), resolved_by.strip(), now(), int(conflict_id)),
        )
    return {"id": int(conflict_id), "field": row[2], "status": "resolved", "resolved_by": resolved_by.strip()}


def list_queue(c, filter_status=None, limit=50):
    if filter_status:
        if filter_status not in VALID_QUEUE_STATUSES:
            raise ValueError(f"Invalid queue status: {filter_status}")
        rows = c.execute(
            """select docs.pmid, queue.status, docs.body is not null, docs.title
            from docs join queue on docs.id=queue.doc
            where queue.status=? order by docs.id desc limit ?""",
            (filter_status, limit),
        ).fetchall()
    else:
        rows = c.execute(
            """select docs.pmid, queue.status, docs.body is not null, docs.title
            from docs join queue on docs.id=queue.doc
            order by queue.status, docs.id desc limit ?""",
            (limit,),
        ).fetchall()
    return [
        {"pmid": r[0], "status": r[1], "has_xml": bool(r[2]), "title": r[3]}
        for r in rows
    ]


def inspect_paper(c, pmid):
    row = c.execute(
        """select d.id, d.pmid, d.doi, d.pmcid, d.title, d.abstract, d.body is not null,
                  q.status, d.metadata
        from docs d left join queue q on d.id=q.doc where d.pmid=?""",
        (str(pmid),),
    ).fetchone()
    if not row:
        raise ValueError(f"PMID {pmid} not found")
    doc_id = row[0]
    rev = c.execute(
        "select day, model, roles, seconds, peak_bytes, audit from reviews where doc=? order by day desc limit 1",
        (doc_id,),
    ).fetchone()
    claims = c.execute(
        "select day, evidence_type, status, claim, limitations from claims where doc=? order by rowid desc",
        (doc_id,),
    ).fetchall()
    verdicts = c.execute(
        "select day, reviewer, decision from verdict where doc=? order by rowid desc",
        (doc_id,),
    ).fetchall()
    contras = c.execute(
        """select c.id, da.pmid, db.pmid, c.topic, c.summary, c.day, c.status
        from contradictions c
        join docs da on da.id=c.doc_a
        join docs db on db.id=c.doc_b
        where c.doc_a=? or c.doc_b=?""",
        (doc_id, doc_id),
    ).fetchall()
    edges_n = c.execute("select count(*) from edges where doc=?", (doc_id,)).fetchone()[0]
    meta = json.loads(row[8] or "{}")
    return {
        "pmid": row[1],
        "doi": row[2],
        "pmcid": row[3],
        "year": meta.get("pubYear", ""),
        "title": row[4],
        "abstract": row[5],
        "has_xml": bool(row[6]),
        "queue_status": row[7],
        "citations_out": edges_n,
        "evidence_flag": review_flag(row[1]),
        "review": (
            {
                "day": rev[0],
                "model": rev[1],
                "roles": json.loads(rev[2] or "{}"),
                "seconds": rev[3],
                "peak_bytes": rev[4],
                "audit": json.loads(rev[5]) if rev[5] else None,
            }
            if rev
            else None
        ),
        "claims": [
            {"day": x[0], "evidence_type": x[1], "status": x[2], "claim": x[3], "limitations": x[4]}
            for x in claims
        ],
        "verdicts": [{"day": x[0], "reviewer": x[1], "decision": x[2]} for x in verdicts],
        "contradictions": [
            {"id": x[0], "pmid_a": x[1], "pmid_b": x[2], "topic": x[3], "summary": x[4], "day": x[5], "status": x[6]}
            for x in contras
        ],
    }


def compute_tripod(raw_tripod):
    """Deterministically score an 8-point TRIPOD clinical prediction checklist."""
    if not isinstance(raw_tripod, dict) or not raw_tripod:
        return None
    val_map = {"external": 1.0, "internal_bootstrap": 0.5, "internal_split": 0.5, "none": 0.0}
    bool_fields = (
        "blinding",
        "subtype_separated",
        "baseline_adjusted",
        "calibration_reported",
        "missing_data_handled",
        "cohort_overlap_checked",
        "serial_timing",
    )
    score = 0.0
    out = {}
    for k in bool_fields:
        v = bool(raw_tripod.get(k))
        out[k] = v
        if v:
            score += 1.0
    vtype = str(raw_tripod.get("validation_type") or "none").lower()
    if vtype not in val_map:
        vtype = "none"
    out["validation_type"] = vtype
    score += val_map[vtype]
    out["score"] = round(score, 1)
    out["max_score"] = 8.0
    out["grade"] = "high" if score >= 6.0 else ("moderate" if score >= 4.0 else "low")
    return out


def _bundle_known_issues(c):
    """Agent-facing entries from the known-issues register, if it is populated.

    Never fails the bundle: a missing register is reported as such rather than
    silently omitted, because an agent that sees no warnings should be able to
    tell "none recorded" from "register not loaded".
    """
    try:
        import issues as issues_mod
        if not c.execute(
            "select count(*) from sqlite_master where type='table' and name='known_issues'"
        ).fetchone()[0]:
            return {"status": "register_not_initialised",
                    "note": "Run: python3 issues.py seed"}
        notes = issues_mod.bundle_notes(c)
        return {
            "status": "loaded",
            "count": len(notes),
            "note": "These have each already caused a wrong result in this repository. "
                    "Apply them to your own output before returning it.",
            "entries": notes,
        }
    except Exception as e:
        return {"status": "unavailable", "note": f"{type(e).__name__}: {e}"}


def bundle_paper(c, g, pmid=None, max_chars=6000, for_pass="full"):
    """Export a provider-agnostic evidence packet for ANY CircleBot or local agent.

    `for_pass` decides whether the packet may reveal what other models concluded:

      full / reader / reassessment -> `existing_reviews` is WITHHELD.
          These are independent extractions. PROTOCOL.md computes inter-rater
          agreement between them, and a reviewer who can see the other reviewer's
          verdict is anchored to it. That inflates kappa while looking like a
          genuine improvement, which is the worst kind of measurement error.

      adversarial_critic -> `existing_reviews` is INCLUDED.
          Critiquing a prior draft is the whole job, and this pass is explicitly
          excluded from the kappa pairing, so there is nothing to contaminate.

    `prior_comparator` is always included: it is a SOURCE EXCERPT from a different
    paper, supplied for the Synthesis role, not another model's conclusion.
    """
    independent = for_pass in ("full", "reader", "reassessment")
    if pmid:
        row = c.execute(
            """select d.id, d.pmid, d.doi, d.pmcid, d.title, d.abstract, d.body, d.metadata, q.status
               from docs d left join queue q on d.id=q.doc where d.pmid=?""",
            (str(pmid),),
        ).fetchone()
    else:
        row = c.execute(
            """select d.id, d.pmid, d.doi, d.pmcid, d.title, d.abstract, d.body, d.metadata, q.status
               from docs d join queue q on d.id=q.doc
               where q.status='pending' and length(d.abstract)>200
               order by (lower(d.title) like '%longitudinal%' and lower(d.title) like '%nailfold%') desc,
                        (lower(d.title) like '%ulcer%' and lower(d.title) like '%capillar%') desc,
                        (d.body is not null) desc, d.id limit 1"""
        ).fetchone()
    if not row:
        raise ValueError(f"Paper not found (pmid={pmid})")
    doc_id, pid, doi, pmcid, title, abstract, body_xml, meta_raw, q_status = row
    meta = json.loads(meta_raw or "{}")
    passage, source_kind = extract_evidence_passage(abstract, body_xml, max_chars=int(max_chars))

    prior = c.execute(
        """select d.pmid, r.passage from (
               select doc, passage, created as ts from model_reviews
               union all
               select doc, passage, day as ts from reviews
           ) r join docs d on d.id=r.doc where d.id!=? order by r.ts desc limit 1""",
        (doc_id,),
    ).fetchone()

    existing = []
    for r in c.execute(
        "select day, model, roles, audit from reviews where doc=? order by day desc", (doc_id,)
    ):
        existing.append(
            {
                "source": "legacy_reviews",
                "day": r[0],
                "provider": "local:llama.cpp",
                "model": r[1],
                "pass_kind": "full",
                "roles": json.loads(r[2] or "{}"),
                "audit": json.loads(r[3]) if r[3] else None,
            }
        )
    for r in c.execute(
        "select id, day, provider, model, pass_kind, roles, audit from model_reviews where doc=? order by id desc",
        (doc_id,),
    ):
        existing.append(
            {
                "source": "model_reviews",
                "id": r[0],
                "day": r[1],
                "provider": r[2],
                "model": r[3],
                "pass_kind": r[4],
                "roles": json.loads(r[5] or "{}"),
                "audit": json.loads(r[6]) if r[6] else None,
            }
        )

    allowed_pmids = [pid] + ([prior[0]] if prior else [])
    return {
        "question": g["question"],
        "paper": {
            "pmid": pid,
            "doi": doi,
            "pmcid": pmcid,
            "year": meta.get("pubYear", ""),
            "journal": (meta.get("journalInfo") or {}).get("journal", {}).get("title", ""),
            "title": title,
            "queue_status": q_status,
            "source_kind": source_kind,
            "passage": passage,
        },
        "prior_comparator": (
            {"pmid": prior[0], "excerpt": prior[1][:600]} if prior else None
        ),
        # Withheld for independent passes so inter-rater agreement stays meaningful.
        "existing_reviews": [] if independent else existing,
        "independence": {
            "for_pass": for_pass,
            "existing_reviews_withheld": independent,
            "reviews_withheld_count": len(existing) if independent else 0,
            "why": (
                "You are an INDEPENDENT reviewer. Other models' reviews of this paper exist "
                "but are deliberately withheld so that agreement between you can be measured. "
                "Do not speculate about what they concluded."
                if independent else
                "You are critiquing prior drafts, which are included below. This pass is "
                "excluded from the inter-rater agreement calculation."
            ),
        },
        "allowed_pmids": allowed_pmids,
        # Known defects and limits of this workbench, injected so an agent does not
        # have to know issues.py exists. Agents share no memory: a trap one agent
        # reasoned past is invisible to the next unless it is carried here.
        "known_issues": _bundle_known_issues(c),
        "output_schema": {
            "roles": {
                "Reader": "Required for full/reader/reassessment. Include exact verbatim quote in double quotes.",
                "Critic": "Critique strictly against source excerpt; flag omissions, subtype, baseline ulcer adjustment, confounding.",
                "Synthesis": "Compare with prior comparator using allowed_pmids only.",
                "Evidence auditor": "Verify statistics, exact quote, unknown cohort overlap and unknown retraction status.",
                "Coordinator": "Two human-review questions and one next Europe PMC search. No clinical advice.",
            },
            "study_metrics": {
                "study_design": "prospective_cohort|retrospective_cohort|rct|single_arm_trial|cross_sectional|review|unknown",
                "cohort_name": "e.g. CAP, EUSTAR, Single-center Japan, or unknown",
                "centres": "country/centres string or unknown",
                "recruitment_period": "e.g. 2008-2012 or unknown",
                "n_total": 0,
                "n_limited_ssc": None,
                "n_diffuse_ssc": None,
                "serial_nvc": 1,
                "followup_months": 12.0,
                "baseline_ulcer_adjusted": 0,
                "primary_endpoint": "incident_digital_ulcer|hand_disability|mRSS|mixed|unknown",
                "metric_type": "HR|OR|C-index|AUC|p_only|null|unknown",
                "effect_size": "string summary or null",
                "ci_95": "string summary or unknown",
                "p_value": "string summary or unknown",
                "events_n": None,
                "n_at_risk": None,
                "effect_value": None,
                "ci_low": None,
                "ci_high": None,
                "p_numeric": None,
                "auc_apparent": None,
                "auc_corrected": None,
                "calibration_slope": None,
                "calibration_intercept": None,
                "outcome_domain": "digital_ulcer_incidence|digital_ulcer_healing|hand_disability|mrss|raynaud|mixed|other",
                "hand_disability_scale": "HAQ-DI|CHFS|SSiDU|WHO Functional Class|Not measured",
                "hand_disability_result": "Explicit result or 'Not measured'",
                "rob_tool": "PROBAST|RoB-2|ROBINS-I|AMSTAR-2|not_applicable",
                "rob_overall": "low|some_concerns|high|unclear",
                "rob_domains": {"domain_name": "low|some_concerns|high|unclear"},
                "external_validation": 0,
                "verdict_signal": "supports_incremental|null|association_only|insufficient",
                "verbatim_quote": "Exact substring from paper.passage",
            },
            "plain_english": {
                "summary": "2-3 plain-English sentences explaining what this study actually tested and found without medical jargon.",
                "why_it_matters": "1-2 sentences on what this means for limited SSc finger ulcers / hand function.",
                "limitations_plain": "1-2 plain-English sentences on the biggest flaws or caveats.",
                "glossary": {"acronym_or_term": "Short plain-English definition"},
            },
            "tripod": {
                "blinding": False,
                "subtype_separated": False,
                "baseline_adjusted": False,
                "calibration_reported": False,
                "validation_type": "none|internal_bootstrap|internal_split|external",
                "missing_data_handled": False,
                "cohort_overlap_checked": False,
                "serial_timing": False,
            },
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0},
        },
    }


# Token prices in USD per million tokens, loaded from model_prices.json if present.
# A model with no published rate here is recorded as cost unknown (NULL), never as
# $0.00 -- claiming paid agent work was free would understate the real cost of the
# research. Add rates to model_prices.json to price a provider.
_PRICES_CACHE = None


def model_prices():
    global _PRICES_CACHE
    if _PRICES_CACHE is None:
        f = Path("model_prices.json")
        try:
            _PRICES_CACHE = json.loads(f.read_text()) if f.exists() else {}
        except (ValueError, OSError):
            _PRICES_CACHE = {}
    return _PRICES_CACHE


def price_for(provider, model):
    """Return (input_per_1m, output_per_1m) or None when the model has no known rate."""
    table = model_prices()
    for key in (f"{provider}/{model}", model, provider):
        hit = table.get(key)
        if isinstance(hit, dict) and ("input_cost_per_1m" in hit or "output_cost_per_1m" in hit):
            return (
                float(hit.get("input_cost_per_1m") or 0.0),
                float(hit.get("output_cost_per_1m") or 0.0),
            )
    return None


def estimate_tokens(text):
    """Rough token count for agents that do not report usage.

    Approximates the widely used ~4 characters per token for English prose. This is
    an estimate, not a measurement, which is why every row it produces is stamped
    usage_source='estimated' so it is never mistaken for metered billing data.
    """
    if not text:
        return 0
    return max(1, round(len(str(text)) / 4))


def resolve_usage(payload, provider, model, passage, roles):
    """Work out token counts and cost, and say honestly where each number came from.

    reported  - the agent supplied its own metered usage
    estimated - counted from the text we sent and received
    Cost is computed from the price table when the model has a known rate; when it
    does not, cost is None (unknown) rather than zero.
    """
    usage = payload.get("usage") or {}
    p_rep = int(usage.get("prompt_tokens") or 0)
    c_rep = int(usage.get("completion_tokens") or 0)

    if p_rep or c_rep:
        p_tok, c_tok, source = p_rep, c_rep, "reported"
    else:
        produced = json.dumps(
            {
                "roles": roles,
                "study_metrics": payload.get("study_metrics"),
                "plain_english": payload.get("plain_english"),
                "tripod": payload.get("tripod"),
            },
            default=str,
        )
        p_tok = estimate_tokens(passage) + estimate_tokens(json.dumps(payload.get("prompt") or ""))
        c_tok = estimate_tokens(produced)
        source = "estimated"

    if usage.get("cost_usd") not in (None, ""):
        return p_tok, c_tok, round(float(usage["cost_usd"]), 6), source

    rates = price_for(provider, model)
    if rates is None:
        return p_tok, c_tok, None, source
    cost = round((p_tok * rates[0] + c_tok * rates[1]) / 1_000_000.0, 6)
    return p_tok, c_tok, cost, source


def backfill_usage(c, apply=False):
    """Fill in token estimates for agent reviews recorded before usage was tracked.

    Only touches rows that have no usage at all. Reported figures are never
    overwritten. Estimated rows are stamped usage_source='estimated' so nobody
    mistakes them for metered billing data, and cost stays NULL unless the model
    has a published rate in model_prices.json.
    """
    rows = c.execute(
        """select id, provider, model, passage, roles, prompt_tokens, completion_tokens
           from model_reviews
           where coalesce(prompt_tokens,0)=0 and coalesce(completion_tokens,0)=0"""
    ).fetchall()
    planned, unpriced = [], set()
    for rid, provider, model, passage, roles_json, _p, _c in rows:
        try:
            roles = json.loads(roles_json) if roles_json else {}
        except ValueError:
            roles = {}
        p_tok = estimate_tokens(passage)
        c_tok = estimate_tokens(json.dumps(roles, default=str))
        rates = price_for(provider or "", model or "")
        cost = None
        if rates is not None:
            cost = round((p_tok * rates[0] + c_tok * rates[1]) / 1_000_000.0, 6)
        else:
            unpriced.add(f"{provider}/{model}")
        planned.append((rid, p_tok, c_tok, cost))

    if apply and planned:
        with c:
            for rid, p_tok, c_tok, cost in planned:
                c.execute(
                    """update model_reviews
                       set prompt_tokens=?, completion_tokens=?, cost_usd=?, usage_source='estimated'
                       where id=?""",
                    (p_tok, c_tok, cost, rid),
                )
            # Keep the spend ledger consistent with the reviews it mirrors.
            c.execute(
                """update usage_ledger set
                       prompt_tokens=(select prompt_tokens from model_reviews mr
                                      where mr.doc=usage_ledger.doc and mr.created=usage_ledger.created),
                       completion_tokens=(select completion_tokens from model_reviews mr
                                      where mr.doc=usage_ledger.doc and mr.created=usage_ledger.created),
                       total_tokens=(select prompt_tokens+completion_tokens from model_reviews mr
                                      where mr.doc=usage_ledger.doc and mr.created=usage_ledger.created),
                       cost_usd=(select cost_usd from model_reviews mr
                                      where mr.doc=usage_ledger.doc and mr.created=usage_ledger.created),
                       usage_source='estimated'
                   where coalesce(prompt_tokens,0)=0 and coalesce(completion_tokens,0)=0
                     and exists(select 1 from model_reviews mr
                                where mr.doc=usage_ledger.doc and mr.created=usage_ledger.created)"""
            )

    return {
        "rows_without_usage": len(rows),
        "rows_updated": len(planned) if apply else 0,
        "applied": bool(apply),
        "estimated_prompt_tokens": sum(x[1] for x in planned),
        "estimated_completion_tokens": sum(x[2] for x in planned),
        "models_with_no_published_price": sorted(unpriced),
        "note": (
            "Token counts are ESTIMATED from stored text at ~4 chars/token, not metered. "
            "Cost stays unknown (null) for any model absent from model_prices.json."
        ),
    }


def record_model_review(
    c, g, pmid, provider, model, payload, pass_kind="full", max_chars=6000, force=False
):
    """Validate and persist a review + structured quantitative extraction from ANY agent."""
    if pass_kind not in VALID_PASS_KINDS:
        raise ValueError(f"Invalid pass_kind: {pass_kind}")
    roles = payload.get("roles") or {}
    if not isinstance(roles, dict) or not roles:
        raise ValueError("Payload must include non-empty 'roles' dict")
    if pass_kind in ("full", "reader", "reassessment") and "Reader" not in roles:
        raise ValueError(f"pass_kind={pass_kind} requires a 'Reader' role")

    row = c.execute(
        "select id, pmid, abstract, body from docs where pmid=?", (str(pmid),)
    ).fetchone()
    if not row:
        raise ValueError(f"PMID {pmid} not found")
    doc_id, pid, abstract, body_xml = row
    passage, source_kind = extract_evidence_passage(abstract, body_xml, max_chars=int(max_chars))

    reviewed_pmids = [
        str(r[0])
        for r in c.execute(
            """select distinct d.pmid from docs d where d.id in (
                   select doc from model_reviews union select doc from reviews
               )"""
        )
    ]
    allowed_pmids = sorted(set([pid] + reviewed_pmids))

    # For adversarial_critic passes without Reader, skip missing_verbatim_quote check if no Reader text
    audit = audit_draft(roles, passage, allowed_pmids, source_kind=source_kind)
    if pass_kind == "adversarial_critic" and "Reader" not in roles:
        audit["flags"] = [f for f in audit["flags"] if f != "missing_verbatim_quote"]
        if not audit["flags"] and audit["status"] == "warn":
            audit["status"] = "pass"

    metrics = payload.get("study_metrics")
    if isinstance(metrics, dict) and metrics.get("verbatim_quote"):
        q_check = audit_draft(
            {"Reader": f'"{metrics["verbatim_quote"]}"'}, passage, allowed_pmids, source_kind=source_kind
        )
        if q_check["quotes_verified"] == 0:
            audit["flags"].append("unverified_metric_quote")
            if audit["status"] == "pass":
                audit["status"] = "warn"

    if audit["status"] == "fail" and not force:
        raise ValueError(f"Review rejected by deterministic audit: {audit['flags']}")

    p_tok, c_tok, cost, usage_source = resolve_usage(payload, provider, model, passage, roles)
    plain_en = payload.get("plain_english")
    tripod = compute_tripod(payload.get("tripod"))
    d = today()
    ts = now()

    with c:
        rev_id = c.execute(
            """insert into model_reviews(
                doc,day,created,provider,model,pass_kind,roles,audit,passage,
                source_kind,prompt_tokens,completion_tokens,cost_usd,plain_english,tripod,usage_source
            ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                doc_id,
                d,
                ts,
                provider.strip(),
                model.strip(),
                pass_kind,
                json.dumps(roles),
                json.dumps(audit),
                passage,
                source_kind,
                p_tok,
                c_tok,
                cost,
                json.dumps(plain_en) if isinstance(plain_en, dict) else None,
                json.dumps(tripod) if tripod else None,
                usage_source,
            ),
        ).lastrowid

        if isinstance(metrics, dict) and metrics:
            def _opt_float(val):
                if val is None or val == "":
                    return None
                try:
                    return float(val)
                except (TypeError, ValueError):
                    return None

            def _opt_int(val):
                if val is None or val == "":
                    return None
                try:
                    return int(val)
                except (TypeError, ValueError):
                    return None

            ev_val = _opt_float(metrics.get("effect_value"))
            ci_lo = _opt_float(metrics.get("ci_low"))
            ci_hi = _opt_float(metrics.get("ci_high"))
            auc_app = _opt_float(metrics.get("auc_apparent"))
            auc_cor = _opt_float(metrics.get("auc_corrected"))
            if auc_app is not None and auc_cor is not None and auc_cor > auc_app + 1e-9:
                raise ValueError(f"Invalid AUC optimism: auc_corrected ({auc_cor}) > auc_apparent ({auc_app})")
            if ev_val is not None and ci_lo is not None and ci_hi is not None:
                if not (ci_lo - 1e-9 <= ev_val <= ci_hi + 1e-9):
                    raise ValueError(f"Point estimate {ev_val} outside 95% CI [{ci_lo}, {ci_hi}]")
            rob_dom = metrics.get("rob_domains")
            c.execute(
                """insert into study_metrics(
                    doc,review_id,provider,model,study_design,cohort_name,centres,
                    recruitment_period,n_total,n_limited_ssc,n_diffuse_ssc,serial_nvc,
                    followup_months,baseline_ulcer_adjusted,primary_endpoint,metric_type,
                    effect_size,ci_95,p_value,external_validation,verdict_signal,
                    verbatim_quote,created,hand_disability_scale,hand_disability_result,
                    events_n,n_at_risk,effect_value,ci_low,ci_high,p_numeric,
                    auc_apparent,auc_corrected,calibration_slope,calibration_intercept,
                    outcome_domain,rob_tool,rob_overall,rob_domains
                ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    doc_id,
                    rev_id,
                    provider.strip(),
                    model.strip(),
                    str(metrics.get("study_design") or "unknown"),
                    str(metrics.get("cohort_name") or "unknown"),
                    str(metrics.get("centres") or "unknown"),
                    str(metrics.get("recruitment_period") or "unknown"),
                    metrics.get("n_total"),
                    metrics.get("n_limited_ssc"),
                    metrics.get("n_diffuse_ssc"),
                    metrics.get("serial_nvc", -1),
                    metrics.get("followup_months"),
                    metrics.get("baseline_ulcer_adjusted", -1),
                    str(metrics.get("primary_endpoint") or "unknown"),
                    str(metrics.get("metric_type") or "unknown"),
                    str(metrics.get("effect_size") or "unknown"),
                    str(metrics.get("ci_95") or "unknown"),
                    str(metrics.get("p_value") or "unknown"),
                    metrics.get("external_validation", -1),
                    str(metrics.get("verdict_signal") or "insufficient"),
                    str(metrics.get("verbatim_quote") or ""),
                    ts,
                    str(metrics.get("hand_disability_scale") or "Not measured"),
                    str(metrics.get("hand_disability_result") or "Not measured"),
                    _opt_int(metrics.get("events_n")),
                    _opt_int(metrics.get("n_at_risk")),
                    ev_val,
                    ci_lo,
                    ci_hi,
                    _opt_float(metrics.get("p_numeric")),
                    auc_app,
                    auc_cor,
                    _opt_float(metrics.get("calibration_slope")),
                    _opt_float(metrics.get("calibration_intercept")),
                    str(metrics.get("outcome_domain") or "other"),
                    str(metrics.get("rob_tool") or "not_applicable"),
                    _normalize_rob_label(metrics.get("rob_tool"), metrics.get("rob_overall")),
                    json.dumps(rob_dom) if isinstance(rob_dom, dict) else None,
                ),
            )

        c.execute(
            """insert into usage_ledger(
                run_id,doc,day,role,provider,model,prompt_tokens,completion_tokens,
                total_tokens,seconds,cost_usd,stop_type,loop_detected,retries,created,usage_source
            ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                None,
                doc_id,
                d,
                f"agent:{pass_kind}",
                provider.strip(),
                model.strip(),
                p_tok,
                c_tok,
                p_tok + c_tok,
                0.0,
                cost,
                "agent",
                1 if audit["loops"] else 0,
                0,
                ts,
                usage_source,
            ),
        )

        if "Reader" in roles:
            ev_type = (
                f"{provider}/{model} ({'full-text XML + abstract' if source_kind == 'abstract+xml' else 'abstract'})"
            )
            c.execute(
                "insert into claims(doc,claim,evidence_type,limitations,day,status) values(?,?,?,?,?,?)",
                (doc_id, roles["Reader"], ev_type, roles.get("Critic", ""), d, "unverified"),
            )
        cur_q = c.execute("select status from queue where doc=?", (doc_id,)).fetchone()
        if cur_q and cur_q[0] == "pending":
            c.execute("update queue set status='human review' where doc=?", (doc_id,))

    agreement_snapshot = compute_dual_agreement(c, sync_db=True)

    return {
        "review_id": rev_id,
        "pmid": pid,
        "provider": provider.strip(),
        "model": model.strip(),
        "pass_kind": pass_kind,
        "source_kind": source_kind,
        "audit": audit,
        "tripod": tripod,
        "has_plain_english": bool(isinstance(plain_en, dict)),
        "metrics_recorded": bool(isinstance(metrics, dict) and metrics),
        "open_disagreements": sum(1 for x in agreement_snapshot["queue"] if x["status"] == "open"),
    }


def review_flag(pmid):
    path = Path("evidence", str(pmid) + ".md")
    return path.read_text().strip() if str(pmid).isdigit() and path.is_file() else ""


def render(c, g):
    esc = html.escape
    verdicts_map = {}
    for doc_id, day_v, reviewer_v, decision_v in c.execute(
        "select doc, day, reviewer, decision from verdict order by rowid desc"
    ):
        verdicts_map.setdefault(doc_id, []).append((day_v, reviewer_v, decision_v))

    claims_map = {}
    for doc_id, status_c in c.execute(
        "select doc, status from claims order by rowid desc"
    ):
        claims_map.setdefault(doc_id, status_c)

    mrev_map = {}
    for doc_id, m_day, m_prov, m_model, m_kind, m_roles, m_audit, m_plain, m_tripod in c.execute(
        "select doc, day, provider, model, pass_kind, roles, audit, plain_english, tripod from model_reviews order by id desc"
    ):
        mrev_map.setdefault(doc_id, []).append(
            (m_day, m_prov, m_model, m_kind, m_roles, m_audit, m_plain, m_tripod)
        )

    metrics_map = {}
    for (
        doc_id,
        s_design,
        cohort,
        n_tot,
        n_lim,
        s_nvc,
        b_adj,
        endpoint,
        m_type,
        eff,
        pval,
        sig,
    ) in c.execute(
        """select doc, study_design, cohort_name, n_total, n_limited_ssc, serial_nvc,
                  baseline_ulcer_adjusted, primary_endpoint, metric_type, effect_size,
                  p_value, verdict_signal
           from study_metrics order by id desc"""
    ):
        metrics_map.setdefault(
            doc_id,
            (s_design, cohort, n_tot, n_lim, s_nvc, b_adj, endpoint, m_type, eff, pval, sig),
        )

    tracks_map = {}
    for doc_id, tname in c.execute("select doc, track from doc_tracks"):
        tracks_map.setdefault(doc_id, []).append(tname)

    rows = []
    for doc_id, pmid, title, abstract, has_xml, state, roles, audit_raw, meta in c.execute(
        """select docs.id, pmid, title, abstract, body is not null, status, roles, audit, metadata
        from docs join queue on docs.id=queue.doc
        left join reviews on reviews.doc=docs.id
        order by (roles is null and docs.id not in (select doc from model_reviews)), docs.id desc"""
    ):
        p = json.loads(meta)
        tags = [p.get("pubYear", ""), "PMID " + str(pmid), state]
        if has_xml:
            tags.append("XML")
        if doc_id in mrev_map:
            tags.append(f"{len(mrev_map[doc_id])} frontier review(s)")
            for item_m in mrev_map[doc_id]:
                if item_m[7]:
                    tr_top = json.loads(item_m[7])
                    tags.append(f"TRIPOD {tr_top.get('score')}/8 ({tr_top.get('grade')})")
                    break
        if doc_id in claims_map:
            tags.append("claim: " + claims_map[doc_id])
        note = ""
        if doc_id in verdicts_map:
            v_day, v_rev, v_dec = verdicts_map[doc_id][0]
            note += f"<p><b>Human verdict ({esc(v_day)} · {esc(v_rev)}):</b> {esc(v_dec)}</p>"
        for item_m in mrev_map.get(doc_id, []):
            if item_m[6]:
                pe = json.loads(item_m[6])
                gloss = " · ".join(f"{k}: {v}" for k, v in (pe.get("glossary") or {}).items())
                note += (
                    f'<div class="pe-box"><h3>Plain-English Brief</h3>'
                    f"<p>{esc(pe.get('summary', ''))}\n\n"
                    f"Why it matters: {esc(pe.get('why_it_matters', ''))}\n"
                    f"Main caveats: {esc(pe.get('limitations_plain', ''))}"
                    + (f"\nGlossary: {esc(gloss)}" if gloss else "")
                    + "</p></div>"
                )
                break
        if doc_id in metrics_map:
            (s_design, cohort, n_tot, n_lim, s_nvc, b_adj, endpoint, m_type, eff, pval, sig) = metrics_map[doc_id]
            adj_lbl = {1: "yes", 0: "no"}.get(b_adj, "unknown")
            nvc_lbl = {1: "yes", 0: "no"}.get(s_nvc, "unknown")
            note += (
                f'<div class="meta-box"><b>Structured extraction:</b> {esc(s_design)} · cohort: {esc(cohort)} · '
                f"n={esc(str(n_tot))} (lcSSc: {esc(str(n_lim if n_lim is not None else 'unknown'))}) · "
                f"serial NVC: {nvc_lbl} · baseline DU adj: {adj_lbl} · "
                f"endpoint: {esc(endpoint)} · {esc(m_type)}={esc(eff)} (p={esc(pval)}) · signal: {esc(sig)}</div>"
            )
        for m_day, m_prov, m_model, m_kind, m_roles, m_audit, _m_plain, m_tripod in mrev_map.get(doc_id, []):
            aud = json.loads(m_audit or "{}")
            a_flags = ", ".join(aud.get("flags") or ["clean"])
            tr_txt = ""
            if m_tripod:
                tr_d = json.loads(m_tripod)
                tr_txt = f" · TRIPOD {tr_d.get('score')}/8 ({tr_d.get('grade')})"
            note += (
                f"<p><b>{esc(m_prov)} · {esc(m_model)} ({esc(m_kind)} · {esc(m_day)}){esc(tr_txt)} — "
                f"audit {esc(aud.get('status', 'unknown'))} ({esc(aud.get('source_kind', ''))}), "
                f"quotes {aud.get('quotes_verified', 0)}/{aud.get('quotes_checked', 0)}, flags: {esc(a_flags)}</b></p>"
            )
            note += "".join(
                f"<h3>{esc(k)} ({esc(m_model)})</h3><p>{esc(v)}</p>"
                for k, v in json.loads(m_roles or "{}").items()
            )
        if audit_raw:
            aud = json.loads(audit_raw)
            a_flags = ", ".join(aud.get("flags") or ["clean"])
            note += (
                f"<p><b>Local Qwen audit ({esc(aud.get('status', 'unknown'))} · {esc(aud.get('source_kind', 'abstract'))}):</b> "
                f"quotes {aud.get('quotes_verified', 0)}/{aud.get('quotes_checked', 0)} · flags: {esc(a_flags)}</p>"
            )
        if roles and review_flag(pmid):
            note += "<p><b>" + esc(review_flag(pmid)) + "</b></p>"
        note += "".join(
            f"<h3>{esc(k)}</h3><p>{esc(v)}</p>"
            for k, v in json.loads(roles or "{}").items()
        )
        cats = ["paper"]
        if doc_id in mrev_map:
            cats.append("frontier")
        if has_xml:
            cats.append("xml")
        for trk in tracks_map.get(doc_id, []):
            cats.append(trk)
            tags.append(trk.replace("_", " "))
        rows.append(
            f"""<details data-cats="{esc(' '.join(cats))}"><summary><small>{esc(" · ".join(t for t in tags if t))}</small>{esc(title)}</summary><p>{esc(abstract)}</p><a href="https://europepmc.org/article/MED/{esc(pmid)}">Read source ↗</a>{note}</details>"""
        )
    # Append searchable Translational / Cross-Tradition / ClinicalTrials Bias summary records
    af_rows = c.execute(
        "select gene_symbol, uniprot_id, model_id, mean_plddt, frac_very_high, frac_disordered, seq_length, alphafold_url from protein_structures order by mean_plddt desc"
    ).fetchall()
    if af_rows:
        af_items = []
        for r in af_rows:
            mid = r[2] or f"AF-{r[1]}-F1"
            af_u = f"https://alphafold.ebi.ac.uk/entry/{mid}"
            up_u = f"https://www.uniprot.org/uniprotkb/{r[1]}/entry"
            af_items.append(
                f'<li><b>{esc(r[0])}</b> (UniProt <a href="{esc(up_u)}" target="_blank" rel="noopener">{esc(r[1])} &nearr;</a>): '
                f'mean pLDDT {r[3]}, very-high {r[4]*100:.0f}%, disordered {r[5]*100:.0f}%, {r[6]} AA — '
                f'<a href="{esc(af_u)}" target="_blank" rel="noopener">AlphaFold DB ({esc(mid)}) &nearr;</a> · '
                f'<a href="index.html#viewer3d">Interactive 3D Workbench &rarr;</a></li>'
            )
        rows.append(
            f'<details data-cats="translational"><summary><small>Translational · AlphaFold DB · Open Targets</small>Systemic Sclerosis Protein Targets &amp; AlphaFold 3D Structural Confidence ({len(af_rows)} structures)</summary>'
            f'<p>Research only. pLDDT measures predicted 3D folding confidence (&gt;70 structured, &lt;50 disordered).</p>'
            f'<ul style="padding-left:1.25rem;margin:.5rem 0">{"".join(af_items)}</ul></details>'
        )

    tr_rows = c.execute(
        "select tradition, botanical_or_modality, active_compound, evidence_tier, plain_english, harms_and_interactions, epmc_hits, chembl_id, pubchem_cid from traditions order by epmc_hits desc"
    ).fetchall()
    if tr_rows:
        tr_parts = []
        for r in tr_rows:
            cid_num = re.sub(r"\D+", "", str(r[8] or ""))
            cid_html = (
                f'<a href="https://pubchem.ncbi.nlm.nih.gov/compound/{esc(cid_num)}" target="_blank" rel="noopener">PubChem CID {esc(cid_num)} &nearr;</a>'
                if cid_num
                else "CID n/a"
            )
            ch_id = str(r[7] or "").strip()
            ch_html = (
                f'<a href="https://www.ebi.ac.uk/chembl/explore/compound/{esc(ch_id)}" target="_blank" rel="noopener">{esc(ch_id)} &nearr;</a>'
                if ch_id.upper().startswith("CHEMBL")
                else esc(ch_id or "n/a")
            )
            tr_parts.append(
                f"<h3>{esc(r[2])} ({esc(r[1])} · {esc(r[0])} · {esc(r[3])})</h3>"
                f"<p>Plain English: {esc(r[4])}<br>"
                f"IDs: {cid_html} · {ch_html} · Europe PMC SSc hits: {r[6]}<br>"
                f"Harms &amp; interactions: {esc(r[5])}</p>"
            )
        tr_body = "".join(tr_parts)
        rows.append(
            f'<details data-cats="translational"><summary><small>Cross-Tradition · TCM &amp; Ayurveda · Molecular Crossovers</small>Chinese Medicine &amp; Ayurvedic Bioactive Crossovers ({len(tr_rows)} compounds — strictly tiered with harms)</summary>'
            f"<p>Research only. Historical claims, preclinical signals, observational studies, controlled trials, and safety hazards are strictly separated. Zero clinical advice.</p>{tr_body}</details>"
        )

    pb_rows = c.execute(
        "select nct_id, title, completion_date, enrollment, countries, source_url from trial_audit where publication_bias_flag=1 order by completion_date desc limit 15"
    ).fetchall()
    if pb_rows:
        pb_items = "".join(
            f'<li><a href="https://clinicaltrials.gov/study/{esc(str(r[0]))}" target="_blank" rel="noopener">{esc(str(r[0]))} &nearr;</a> '
            f"(completed {esc(str(r[2] or ''))}, n={esc(str(r[3] or '?'))}, {esc(', '.join(json.loads(r[4] or '[]')[:3]) or 'n/a')}): {esc(str(r[1] or ''))}</li>"
            for r in pb_rows
        )
        rows.append(
            f'<details data-cats="trials"><summary><small>ClinicalTrials.gov · International Audit · Publication Bias</small>Completed SSc Trials (&gt;1 yr) Without Posted Registry Results ({len(pb_rows)} flagged)</summary>'
            f'<p>Completed trials without posted results on ClinicalTrials.gov are a major source of hidden negative evidence in systemic sclerosis.</p>'
            f'<ul style="padding-left:1.25rem;margin:.5rem 0">{pb_items}</ul></details>'
        )

    stats = status(c)
    last = c.execute(
        "select started,status from runs order by id desc limit 1"
    ).fetchone()
    telemetry = (
        f"Verdicts: {stats['verdicts']} · Frontier reviews: {stats['model_reviews']} · "
        f"XML full text: {stats['xml']} · SSc targets: {stats['targets']} · "
        f"AlphaFold: {stats['protein_structures']} · Cross-tradition: {stats['traditions']} · "
        f"Unpublished trials flagged: {stats['pub_bias_trials']}/{stats['trial_audit']} · "
        f"Tokens: {stats['tokens']:,} · Spend: ${stats['cost_usd']:.4f}"
    )
    page = (
        Path("dashboard.tpl")
        .read_text()
        .replace("@question", esc(g["question"]))
        .replace("@date", esc(" · ".join(last or ["Awaiting first search"])))
        .replace("@telemetry", esc(telemetry))
        .replace(
            "@metrics",
            "".join(
                f"<div><strong>{stats[k]}</strong>{label}</div>"
                for k, label in [
                    ("docs", "Publications"),
                    ("edges", "Citations"),
                    ("pending", "Queued"),
                    ("reviews", "AI drafts"),
                ]
            ),
        )
        .replace("@rows", "".join(rows))
        .replace("@count", counting.footer_note("index.html") + counting.snippet())
    )
    Path("Explore.tmp").write_text(page)
    Path("Explore.tmp").replace("Explore.html")
    render_workbench(c, g, "Workbench.html")


def _open_workspace(wait_seconds=15):
    if ROOT.parent.name == "G-DRIVE SSD" and not os.path.ismount(ROOT.parent):
        raise SystemExit("SSD unavailable")
    os.chdir(ROOT)
    os.umask(0o077)
    Path("logs").mkdir(exist_ok=True)
    Path("db").mkdir(exist_ok=True)
    lock = open("logs/job.lock", "a")
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise SystemExit("SCLERO37 already running") from None
            time.sleep(0.25)
    g = json.loads(Path("goals/sclero.json").read_text())
    c = connect("db/research.sqlite")
    if c.execute("pragma integrity_check").fetchone() != ("ok",):
        raise RuntimeError("Database integrity")
    return lock, g, c


def main(args):
    action = args.action
    lock, g, c = _open_workspace()
    try:
        with c:
            c.execute("update runs set status='interrupted' where status='running'")

        if action == "status":
            print(json.dumps(status(c), indent=2))
            return
        if action == "render":
            render(c, g)
            print(json.dumps(status(c), indent=2))
            return
        if action == "inspect":
            print(json.dumps(inspect_paper(c, args.pmid), indent=2))
            return
        if action == "verdict":
            res = record_verdict(
                c,
                args.pmid,
                args.reviewer,
                args.decision,
                args.status,
                queue_status=args.queue,
                claim_text=args.claim,
                limitations=args.limitations,
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "contradict":
            res = log_contradiction(
                c,
                args.pmid_a,
                args.pmid_b,
                args.topic,
                args.summary,
                args.quote_a,
                args.quote_b,
                args.reviewer,
            )
            md_path = Path("contradictions", f"{res['day']}-{res['id']}.md")
            md_path.write_text(
                f"# Contradiction #{res['id']} · {res['day']}\n\n"
                f"**Topic:** {args.topic}\n"
                f"**Reviewer:** {args.reviewer}\n"
                f"**Papers:** PMID {args.pmid_a} vs PMID {args.pmid_b}\n\n"
                f"## Summary\n\n{args.summary}\n\n"
                f"## PMID {args.pmid_a} quote\n\n> {args.quote_a}\n\n"
                f"## PMID {args.pmid_b} quote\n\n> {args.quote_b}\n"
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "queue":
            if args.set_pmid:
                res = set_queue_status(
                    c, args.set_pmid[0], args.set_pmid[1], exclusion_reason=args.reason
                )
                render(c, g)
                print(json.dumps(res, indent=2))
            else:
                print(json.dumps(list_queue(c, filter_status=args.status), indent=2))
            return
        if action == "prisma":
            print(json.dumps(compute_prisma_counts(c), indent=2))
            return
        if action == "agreement":
            res = compute_dual_agreement(c, sync_db=True)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "resolve-conflict":
            res = resolve_disagreement(c, args.id, args.resolution, args.reviewer)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "triage":
            row = c.execute("select id, title from docs where pmid=?", (str(args.pmid),)).fetchone()
            if not row:
                raise ValueError(f"PMID {args.pmid} not found")
            with c:
                c.execute(
                    """insert or replace into owner_triage(
                        doc, reviewer, relevance, provenance_checked, notes, day, outcome
                    ) values(?,?,?,?,?,?,?)""",
                    (
                        row[0],
                        args.reviewer.strip(),
                        args.relevance,
                        1 if args.outcome == "provenance_ok" else 0,
                        (args.notes or "").strip(),
                        today(),
                        args.outcome,
                    ),
                )
            render(c, g)
            print(
                json.dumps(
                    {
                        "pmid": str(args.pmid),
                        "tier": "tier1_owner_triage",
                        "outcome": args.outcome,
                        "relevance": args.relevance,
                        "clinical_status": "unverified (Tier 1 never blesses clinical claims)",
                        "reviewer": args.reviewer,
                    },
                    indent=2,
                )
            )
            return
        if action == "meta":
            print(json.dumps(compute_sclero_meta_analyses(c), indent=2))
            return
        if action == "genomics":
            res = run_alphagenome_ssc_panel(c)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "dossier":
            res = build_clinician_dossier(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "costs":
            print(json.dumps(usage_summary(c, days=args.days), indent=2))
            return
        if action == "backfill-usage":
            print(json.dumps(backfill_usage(c, apply=args.apply), indent=2))
            return
        if action == "eval":
            import evals as eval_mod

            res = eval_mod.run_suite(c, g, live=args.live, pmid=args.pmid)
            print(json.dumps(res, indent=2))
            return
        if action == "bundle":
            print(
                json.dumps(
                    bundle_paper(c, g, pmid=args.pmid, max_chars=args.max_chars,
                                 for_pass=args.for_pass),
                    indent=2,
                )
            )
            return
        if action == "record-review":
            import sys

            raw = (
                sys.stdin.read()
                if args.json_file == "-"
                else Path(args.json_file).read_text()
            )
            payload = json.loads(raw)
            res = record_model_review(
                c,
                g,
                args.pmid,
                args.provider,
                args.model,
                payload,
                pass_kind=args.pass_kind,
                max_chars=args.max_chars,
                force=args.force,
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "cohorts":
            print(json.dumps(detect_cohort_overlaps(c), indent=2))
            return
        if action == "retractions":
            res = refresh_retractions(c, batch_size=args.batch_size)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "targets":
            if args.show:
                print(json.dumps(list_targets(c, limit=args.limit), indent=2))
            else:
                res = fetch_opentargets_ssc(c, limit=args.limit)
                render(c, g)
                print(json.dumps(res, indent=2))
            return
        if action == "trial-gaps":
            res = audit_trial_gaps(c, limit=args.limit)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "translational":
            res = run_translational_pipeline(c, target_limit=args.limit)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "sweep":
            if intake_paused():
                print(json.dumps({"paused": True, "tracks": {}, "new_docs": 0, "tagged": 0, "xml_fetched": 0}, indent=2))
                return
            res = sweep_tracks(
                c,
                g,
                selected_track=args.track,
                per_track=args.per_track,
                xml_limit=args.xml_limit,
            )
            backup(c, Path("backups"), today())
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "structures":
            res = fetch_all_3d_structures(c)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "omni":
            res = run_all_omniscience(c)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "faers-ror":
            res = fetch_faers_ror(c)
            strat = fetch_faers_ror_stratified(c)
            render(c, g)
            print(json.dumps({"overall": res, "stratified": strat}, indent=2))
            return
        if action == "faers-stratified":
            strat = fetch_faers_ror_stratified(c)
            render(c, g)
            print(json.dumps(strat, indent=2))
            return
        if action == "breakthroughs":
            res = fetch_breakthroughs(c)
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "council":
            import sys

            raw = (
                sys.stdin.read()
                if args.json_file == "-"
                else Path(args.json_file).read_text()
            )
            p = json.loads(raw)
            ts = now()
            with c:
                cid = c.execute(
                    """insert into council_insights(
                        provider,model,role_lens,topic,headline,plain_english,
                        key_discoveries,blind_spots_flagged,proposed_hypotheses,
                        cited_pmids,created
                    ) values(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        args.provider.strip(),
                        args.model.strip(),
                        args.lens.strip(),
                        str(p.get("topic") or "SCLERO37 Full Evidence Audit"),
                        str(p.get("headline") or ""),
                        str(p.get("plain_english") or ""),
                        json.dumps(p.get("key_discoveries") or []),
                        json.dumps(p.get("blind_spots_flagged") or []),
                        json.dumps(p.get("proposed_hypotheses") or []),
                        json.dumps(p.get("cited_pmids") or []),
                        ts,
                    ),
                ).lastrowid
            render(c, g)
            print(json.dumps({"council_id": cid, "provider": args.provider, "model": args.model, "lens": args.lens}, indent=2))
            return
        if action == "suggest":
            res = add_suggestion(
                c,
                args.slug,
                args.area,
                args.category,
                args.status,
                args.source_tool,
                args.plain_english,
                args.why,
                args.next_action,
                args.by,
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return

        with c:
            rid = c.execute(
                "insert into runs(started,goal,status) values(?,?,?)",
                (now(), json.dumps(g), "running"),
            ).lastrowid
        failures = []
        jobs = []
        # While the pause flag exists the scheduled daily run adds no papers and
        # drafts no reading. It still backs up and re-renders. A manual `run`
        # is a deliberate human act and is not affected.
        paused = action == "daily" and intake_paused()
        if action in ("run", "daily") and not paused:
            jobs = [
                ("Europe PMC", lambda: discover(c, g, rid)),
                ("trials", lambda: extra(c, g, "trial")),
                ("datasets", lambda: extra(c, g, "dataset")),
            ]
        if action in ("daily", "debate") and not paused:
            jobs.append(("Qwen", lambda: review(c, g, run_id=rid)))
        for name, job in jobs:
            try:
                job()
            except Exception as x:
                c.rollback()
                failures.append(
                    name + " " + type(x).__name__ + " " + str(getattr(x, "code", ""))
                )
                print(now(), name, type(x).__name__, getattr(x, "code", ""), flush=True)
        result = ", ".join(failures) or "OK"
        if paused:
            result = "intake paused · " + result
        with c:
            c.execute(
                "update runs set status=? where id=?", (action + " · " + result, rid)
            )
        backup(c, Path("backups"), today())
        render(c, g)
        info = status(c)
        latest = c.execute(
            "select pmid,roles,audit from reviews join docs on doc=id where day=?",
            (today(),),
        ).fetchone()
        day_usage = c.execute(
            """select coalesce(sum(prompt_tokens),0), coalesce(sum(completion_tokens),0),
                      round(coalesce(sum(cost_usd),0.0),6), coalesce(sum(loop_detected),0),
                      coalesce(sum(retries),0)
            from usage_ledger where day=?""",
            (today(),),
        ).fetchone()
        report = (
            f"# Run {rid} · {now()}\n\n{g['question']}\n\n{action} · {result}\n\n{info}\n\n"
        )
        if day_usage and (day_usage[0] or day_usage[1]):
            report += (
                f"Usage · prompt={day_usage[0]} completion={day_usage[1]} "
                f"cost=${day_usage[2]:.6f} loops={day_usage[3]} retries={day_usage[4]}\n\n"
            )
        if latest:
            report += f"Unverified same-model prompts · [PMID {latest[0]}](https://europepmc.org/article/MED/{latest[0]})\n"
            if latest[2]:
                aud = json.loads(latest[2])
                report += (
                    f"\nAutomated audit · status={aud.get('status')} source={aud.get('source_kind')} "
                    f"quotes={aud.get('quotes_verified')}/{aud.get('quotes_checked')} flags={aud.get('flags')}\n"
                )
            flag_text = review_flag(latest[0])
            if flag_text:
                report += "\n" + flag_text + "\n"
            for role, value in json.loads(latest[1]).items():
                report += "\n## " + role + "\n\n" + value + "\n"
        report += "\nNext check · Verify subgroup, serial timing, baseline ulcer adjustment, cohort overlap and retraction status against original sources before interpretation.\n"
        Path("reports", f"{today()}-{rid}.md").write_text(report)
        print(info)
        if failures:
            raise SystemExit(1)
    finally:
        c.close()
        lock.close()


def build_parser():
    parser = argparse.ArgumentParser(description="SCLERO37 local research engine")
    sub = parser.add_subparsers(dest="action", required=True)

    for cmd in ("run", "daily", "debate", "status", "render"):
        p = sub.add_parser(cmd)
        p.add_argument("goal", nargs="?", choices=["sclero"])

    p_ins = sub.add_parser("inspect", help="Inspect a paper, review, audit, claims and verdicts")
    p_ins.add_argument("pmid")

    p_ver = sub.add_parser("verdict", help="Record a dated human verdict and classify claim")
    p_ver.add_argument("pmid")
    p_ver.add_argument("--reviewer", required=True)
    p_ver.add_argument("--decision", required=True)
    p_ver.add_argument("--status", required=True, choices=VALID_CLAIM_STATUSES)
    p_ver.add_argument("--queue", choices=VALID_QUEUE_STATUSES)
    p_ver.add_argument("--claim")
    p_ver.add_argument("--limitations")

    p_con = sub.add_parser("contradict", help="Log a paired-citation contradiction")
    p_con.add_argument("pmid_a")
    p_con.add_argument("pmid_b")
    p_con.add_argument("--topic", required=True)
    p_con.add_argument("--summary", required=True)
    p_con.add_argument("--quote-a", required=True)
    p_con.add_argument("--quote-b", required=True)
    p_con.add_argument("--reviewer", required=True)

    p_q = sub.add_parser("queue", help="List or update paper queue states")
    p_q.add_argument("--status", choices=VALID_QUEUE_STATUSES)
    p_q.add_argument("--set", dest="set_pmid", nargs=2, metavar=("PMID", "STATUS"))
    p_q.add_argument("--reason", help="Structured PRISMA exclusion reason when archiving/rejecting")

    sub.add_parser("prisma", help="Compute live PRISMA 2020 systematic-review flow counts from SQLite")
    sub.add_parser("agreement", help="Compute dual-model inter-rater agreement (Cohen's kappa) and sync conflicts")
    p_rc = sub.add_parser("resolve-conflict", help="Human-resolve an open inter-model disagreement")
    p_rc.add_argument("id", type=int)
    p_rc.add_argument("--resolution", required=True)
    p_rc.add_argument("--reviewer", required=True)

    p_tr1 = sub.add_parser("triage", help="Record Tier-1 Owner Provenance & Relevance Triage (can reject, never blesses clinical claims)")
    p_tr1.add_argument("pmid")
    p_tr1.add_argument("--reviewer", default="Gustoking")
    p_tr1.add_argument("--outcome", required=True, choices=VALID_TRIAGE_OUTCOMES)
    p_tr1.add_argument("--relevance", default="high", choices=["high", "medium", "low", "out_of_scope"])
    p_tr1.add_argument("--notes", default="")

    sub.add_parser("meta", help="Run DerSimonian-Laird random-effects meta-analyses over grounded numeric RCTs")
    sub.add_parser("genomics", help="Score 10 landmark SSc GWAS loci via Google DeepMind AlphaGenome Atlas AVI API")
    sub.add_parser("dossier", help="Build print-ready A4 Clinician & Methodology Research Dossier (HTML + PDF)")

    p_backfill = sub.add_parser(
        "backfill-usage",
        help="Estimate token counts for agent reviews recorded before usage tracking existed",
    )
    p_backfill.add_argument("--apply", action="store_true", help="Write the estimates (default: dry run)")
    p_cost = sub.add_parser("costs", help="Show token usage, loops and USD cost ledger")
    p_cost.add_argument("--days", type=int)

    p_eval = sub.add_parser("eval", help="Run offline or live scientific/LLM evals")
    p_eval.add_argument("--live", action="store_true")
    p_eval.add_argument("--pmid")

    p_bun = sub.add_parser("bundle", help="Export universal evidence packet for any AI agent")
    p_bun.add_argument(
        "--for-pass", default="full",
        choices=["full", "reader", "reassessment", "adversarial_critic"],
        help="Independent passes (default) withhold other models' reviews so inter-rater "
             "agreement stays meaningful; adversarial_critic receives them.")
    p_bun.add_argument("pmid", nargs="?")
    p_bun.add_argument("--next", action="store_true", help="Select highest-priority pending paper")
    p_bun.add_argument("--max-chars", type=int, default=6000)

    p_rec = sub.add_parser("record-review", help="Validate and save an agent review + structured study metrics")
    p_rec.add_argument("pmid")
    p_rec.add_argument("--provider", required=True)
    p_rec.add_argument("--model", required=True)
    p_rec.add_argument("--pass-kind", default="full", choices=VALID_PASS_KINDS)
    p_rec.add_argument("--json-file", required=True, help="Path to JSON file or '-' for stdin")
    p_rec.add_argument("--max-chars", type=int, default=6000)
    p_rec.add_argument("--force", action="store_true")

    sub.add_parser("cohorts", help="Show structured quantitative evidence matrix and cohort overlap flags")

    p_ret = sub.add_parser("retractions", help="Refresh Europe PMC retraction/errata status across all stored PMIDs")
    p_ret.add_argument("--batch-size", type=int, default=25)

    p_tgt = sub.add_parser("targets", help="Fetch or view Open Targets Systemic Sclerosis (MONDO_0005100) targets")
    p_tgt.add_argument("--limit", type=int, default=25)
    p_tgt.add_argument("--show", action="store_true", help="Show cached targets without network call")

    p_tg = sub.add_parser("trial-gaps", help="Audit international ClinicalTrials.gov SSc trials and publication bias")
    p_tg.add_argument("--limit", type=int, default=60)

    p_tr = sub.add_parser("translational", help="Run Open Targets + AlphaFold + TCM/Ayurveda ChEMBL crossover pipeline")
    p_tr.add_argument("--limit", type=int, default=40)

    p_sw = sub.add_parser("sweep", help="Multi-track Europe PMC deep sweep (landmarks + latest + CC-BY XML)")
    p_sw.add_argument("--track", default="all")
    p_sw.add_argument("--per-track", type=int, default=30)
    p_sw.add_argument("--xml-limit", type=int, default=5)

    sub.add_parser("structures", help="Fetch real 3D AlphaFold protein backbones, PubChem 3D molecules and frontier radar")
    sub.add_parser("omni", help="Run all live multi-omic engines: openFDA FAERS + ROR, Reactome, STRING PPI, GTEx tissues, Kinome repurposing")
    sub.add_parser("faers-ror", help="Compute 2x2 Reporting Odds Ratios (ROR and 95%% CI) + PAH stratification + negative control")
    sub.add_parser("faers-stratified", help="Compute PAH vs non-PAH stratified FAERS ROR and known negative control")
    sub.add_parser("breakthroughs", help="Fetch live 2026-2027 preprints (bioRxiv/medRxiv), latest ClinicalTrials updates and OpenAlex global landscape")

    p_cn = sub.add_parser("council", help="Record an independent multi-model council synthesis (Gemini/Claude/GPT/Grok)")
    p_cn.add_argument("--provider", required=True)
    p_cn.add_argument("--model", required=True)
    p_cn.add_argument("--lens", required=True)
    p_cn.add_argument("--json-file", required=True)

    p_sug = sub.add_parser("suggest", help="Log a model-proposed frontier research area or external tool check")
    p_sug.add_argument("--slug", required=True)
    p_sug.add_argument("--area", required=True)
    p_sug.add_argument("--category", required=True)
    p_sug.add_argument("--status", default="live_ready", choices=["live_ready", "needs_key", "pending_access", "in_progress"])
    p_sug.add_argument("--source-tool", required=True)
    p_sug.add_argument("--plain-english", required=True)
    p_sug.add_argument("--why", required=True)
    p_sug.add_argument("--next-action", required=True)
    p_sug.add_argument("--by", default="circlebot-agent")

    return parser


if __name__ == "__main__":
    main(build_parser().parse_args())
