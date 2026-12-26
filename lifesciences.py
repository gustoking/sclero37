import json
import re
import time
from datetime import date, datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
OPENTARGETS_URL = "https://api.platform.opentargets.org/api/v4/graphql"
SSC_EFO_ID = "MONDO_0005100"

KNOWN_REGISTRIES = (
    "eustar",
    "cap",
    "vsl",
    "genisos",
    "csrg",
    "ascs",
    "manchester",
    "salford",
    "royal free",
    "press",
    "conquer",
    "dnss",
    "rescle",
    "scleroderma",
)


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _today():
    return date.today().isoformat()


def _parse_years(period):
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", str(period or ""))]
    if not years:
        return None
    return (min(years), max(years))


def _norm_tokens(text):
    return {
        w
        for w in re.findall(r"[a-z]{3,}", str(text or "").lower())
        if w not in ("unknown", "center", "centre", "single", "multi", "multicenter", "hospital", "university", "study", "cohort", "the", "and")
    }


def detect_cohort_overlaps(c):
    """Build structured quantitative evidence table and flag potential patient double-counting."""
    rows = c.execute(
        """select m.id, d.pmid, d.title, m.provider, m.model, m.study_design,
                  m.cohort_name, m.centres, m.recruitment_period,
                  m.n_total, m.n_limited_ssc, m.n_diffuse_ssc,
                  m.serial_nvc, m.followup_months, m.baseline_ulcer_adjusted,
                  m.primary_endpoint, m.metric_type, m.effect_size, m.ci_95,
                  m.p_value, m.external_validation, m.verdict_signal, m.created
           from study_metrics m
           join docs d on d.id = m.doc
           order by m.id desc"""
    ).fetchall()

    # Keep latest extraction per PMID for matrix view
    latest_by_pmid = {}
    for r in rows:
        pmid = r[1]
        if pmid not in latest_by_pmid:
            latest_by_pmid[pmid] = {
                "pmid": pmid,
                "title": r[2],
                "provider": r[3],
                "model": r[4],
                "study_design": r[5],
                "cohort_name": r[6],
                "centres": r[7],
                "recruitment_period": r[8],
                "n_total": r[9],
                "n_limited_ssc": r[10],
                "n_diffuse_ssc": r[11],
                "serial_nvc": r[12],
                "followup_months": r[13],
                "baseline_ulcer_adjusted": r[14],
                "primary_endpoint": r[15],
                "metric_type": r[16],
                "effect_size": r[17],
                "ci_95": r[18],
                "p_value": r[19],
                "external_validation": r[20],
                "verdict_signal": r[21],
                "created": r[22],
            }

    studies = list(latest_by_pmid.values())
    overlaps = []
    cannot_assess = []
    for i in range(len(studies)):
        for j in range(i + 1, len(studies)):
            a, b = studies[i], studies[j]
            reasons = []
            ca = (a["cohort_name"] or "").strip().lower()
            cb = (b["cohort_name"] or "").strip().lower()
            if ca and cb and ca != "unknown" and cb != "unknown":
                if ca == cb or (ca in cb and len(ca) >= 3) or (cb in ca and len(cb) >= 3):
                    reasons.append(f"shared_cohort:{a['cohort_name']}")
                for reg in KNOWN_REGISTRIES:
                    if reg != "scleroderma" and reg in ca and reg in cb:
                        reasons.append(f"shared_registry:{reg.upper()}")
            ta = _norm_tokens(a["centres"])
            tb = _norm_tokens(b["centres"])
            shared_places = sorted(ta & tb)
            ya = _parse_years(a["recruitment_period"])
            yb = _parse_years(b["recruitment_period"])
            years_overlap = bool(ya and yb and ya[0] <= yb[1] and yb[0] <= ya[1])
            if shared_places and years_overlap:
                reasons.append(
                    f"shared_centre_and_window:{','.join(shared_places[:3])} ({a['recruitment_period']} vs {b['recruitment_period']})"
                )
            elif len(shared_places) >= 2:
                reasons.append(f"shared_centres:{','.join(shared_places[:4])}")
            if reasons:
                overlaps.append(
                    {
                        "pmid_a": a["pmid"],
                        "pmid_b": b["pmid"],
                        "reasons": sorted(set(reasons)),
                    }
                )
            elif not ya or not yb:
                cannot_assess.append(
                    {
                        "pmid_a": a["pmid"],
                        "pmid_b": b["pmid"],
                        "reason": "missing_recruitment_period_cannot_exclude_overlap",
                    }
                )

    return {
        "studies_extracted": len(studies),
        "potential_overlaps": overlaps,
        "cannot_assess_overlaps": len(cannot_assess),
        "matrix": studies,
    }


def refresh_retractions(c, batch_size=25):
    """Check stored PMIDs against Europe PMC for post-publication retractions or corrections."""
    docs = c.execute("select id, pmid, title from docs where pmid is not null order by id").fetchall()
    checked = 0
    flagged = []
    corrections = []

    for i in range(0, len(docs), batch_size):
        chunk = docs[i : i + batch_size]
        query = " OR ".join(f"EXT_ID:{r[1]}" for r in chunk)
        url = EPMC_BASE + "search?" + urlencode(
            dict(query=query, format="json", resultType="core", pageSize=len(chunk))
        )
        time.sleep(1.0)
        with urlopen(url, timeout=25) as resp:
            data = json.loads(resp.read(12_000_000))
        by_pmid = {str(item.get("pmid")): item for item in data.get("resultList", {}).get("result", [])}
        for doc_id, pmid, title in chunk:
            item = by_pmid.get(str(pmid))
            if not item:
                continue
            checked += 1
            pub_types = str(item.get("pubTypeList") or "")
            corr_list = item.get("commentCorrectionList", {}).get("commentCorrection", [])
            corr_text = str(corr_list)
            blob = (str(item.get("title") or "") + " " + pub_types + " " + corr_text).lower()
            is_retracted = "retract" in blob or "withdrawn" in blob
            has_erratum = any(
                k in corr_text.lower() for k in ("erratum", "corrigendum", "correction")
            )
            if is_retracted:
                flagged.append({"pmid": pmid, "title": title, "reason": "retraction_or_withdrawal_marker"})
                with c:
                    c.execute("update queue set status='hold' where doc=?", (doc_id,))
            elif has_erratum:
                corrections.append({"pmid": pmid, "title": title, "count": len(corr_list)})

    summary = {
        "day": _today(),
        "checked": checked,
        "total_docs": len(docs),
        "retracted_flagged": flagged,
        "errata_noted": corrections,
    }
    with c:
        c.execute("replace into state values(?,?)", ("retraction-check-" + _today(), json.dumps(summary)))
    return summary


def fetch_opentargets_ssc(c, limit=25):
    """Fetch top Systemic Sclerosis (EFO_0000717) biological targets & known drugs from Open Targets."""
    query = """
    query SScTargets($efoId: String!, $size: Int!) {
      disease(efoId: $efoId) {
        id
        name
        associatedTargets(page: {index: 0, size: $size}) {
          count
          rows {
            score
            datatypeScores {
              id
              score
            }
            target {
              id
              approvedSymbol
              approvedName
              drugAndClinicalCandidates {
                rows {
                  maxClinicalStage
                  drug {
                    name
                    drugType
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps(
        {"query": query, "variables": {"efoId": SSC_EFO_ID, "size": int(limit)}}
    ).encode()
    req = Request(
        OPENTARGETS_URL,
        payload,
        {"Content-Type": "application/json", "User-Agent": "SCLERO37-research/1.0"},
    )
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read(12_000_000))
    if data.get("errors"):
        raise RuntimeError(f"Open Targets error: {data['errors']}")

    disease = data["data"]["disease"]
    rows = disease["associatedTargets"]["rows"]
    ts = _now()
    saved = []
    with c:
        for r in rows:
            t = r["target"]
            dt_map = {d["id"]: round(float(d["score"]), 4) for d in r.get("datatypeScores") or []}
            drugs = []
            seen_drugs = set()
            for kd in ((t.get("drugAndClinicalCandidates") or {}).get("rows") or [])[:8]:
                d_info = kd.get("drug") or {}
                d_name = d_info.get("name")
                if d_name and d_name not in seen_drugs:
                    seen_drugs.add(d_name)
                    drugs.append(
                        {
                            "name": d_name,
                            "stage": kd.get("maxClinicalStage"),
                            "type": d_info.get("drugType"),
                        }
                    )
            rec = {
                "id": t["id"],
                "symbol": t["approvedSymbol"],
                "name": t["approvedName"],
                "disease_id": SSC_EFO_ID,
                "overall_score": round(float(r["score"]), 4),
                "genetic_score": dt_map.get("genetic_association", 0.0),
                "drug_score": dt_map.get("known_drug", 0.0),
                "literature_score": dt_map.get("literature", 0.0),
                "known_drugs": drugs,
                "source": f"https://platform.opentargets.org/disease/{SSC_EFO_ID}/associations",
                "updated": ts,
            }
            c.execute(
                """insert or replace into targets(
                    id,symbol,name,disease_id,overall_score,genetic_score,
                    drug_score,literature_score,known_drugs,source,updated
                ) values(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rec["id"],
                    rec["symbol"],
                    rec["name"],
                    rec["disease_id"],
                    rec["overall_score"],
                    rec["genetic_score"],
                    rec["drug_score"],
                    rec["literature_score"],
                    json.dumps(rec["known_drugs"]),
                    rec["source"],
                    rec["updated"],
                ),
            )
            saved.append(rec)
    return {
        "disease_id": disease["id"],
        "disease_name": disease["name"],
        "total_associated_targets": disease["associatedTargets"]["count"],
        "stored": len(saved),
        "top_targets": saved[:10],
    }


def audit_trial_gaps(c, limit=60):
    """Audit international ClinicalTrials.gov v2 SSc trials and flag potential publication bias (completed without results)."""
    url = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
        {
            "query.cond": '"systemic sclerosis" OR "scleroderma"',
            "filter.overallStatus": "COMPLETED,RECRUITING,ACTIVE_NOT_RECRUITING",
            "pageSize": int(limit),
        }
    )
    req = Request(url, headers={"User-Agent": "SCLERO37-research/1.0"})
    with urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read(12_000_000))
    studies = data.get("studies") or []
    ts = _now()
    cutoff_year = date.today().year - 1
    by_country = {}
    completed_total = 0
    completed_no_results = 0
    flagged_trials = []
    kept = 0

    with c:
        c.execute("delete from trial_audit")
        for st in studies:
            ps = st.get("protocolSection") or {}
            ident = ps.get("identificationModule") or {}
            nct = ident.get("nctId")
            if not nct:
                continue
            title = ident.get("briefTitle") or ident.get("officialTitle") or ""
            conds = (ps.get("conditionsModule") or {}).get("conditions") or []
            cond_blob = (title + " " + " ".join(conds)).lower()
            if not any(k in cond_blob for k in ("systemic sclerosis", "scleroderma")):
                continue
            if any(
                bad in cond_blob
                for bad in ("multiple sclerosis", "amyotrophic lateral", "tuberous sclerosis")
            ) and "systemic sclerosis" not in cond_blob:
                continue
            kept += 1
            status_mod = ps.get("statusModule") or {}
            ov_status = status_mod.get("overallStatus") or "UNKNOWN"
            comp_date = (status_mod.get("primaryCompletionDateStruct") or status_mod.get("completionDateStruct") or {}).get("date") or ""
            design = ps.get("designModule") or {}
            phases = ",".join(design.get("phases") or []) or "N/A"
            enroll = (design.get("enrollmentInfo") or {}).get("count")
            has_res = 1 if st.get("hasResults") else 0
            locs = (ps.get("contactsLocationsModule") or {}).get("locations") or []
            countries = sorted({loc.get("country") for loc in locs if loc.get("country")})
            for country in countries:
                by_country[country] = by_country.get(country, 0) + 1
            intervs = [
                f"{iv.get('type', '')}:{iv.get('name', '')}"
                for iv in ((ps.get("armsInterventionsModule") or {}).get("interventions") or [])[:6]
            ]

            pub_bias = 0
            if ov_status == "COMPLETED":
                completed_total += 1
                m_yr = re.match(r"(\d{4})", comp_date)
                if not has_res and m_yr and int(m_yr.group(1)) <= cutoff_year:
                    pub_bias = 1
                    completed_no_results += 1
                    flagged_trials.append(
                        {
                            "nct_id": nct,
                            "title": title[:110],
                            "completion_date": comp_date,
                            "countries": countries[:4],
                            "enrollment": enroll,
                        }
                    )

            c.execute(
                """insert or replace into trial_audit(
                    nct_id,title,status,phase,countries,enrollment,has_results,
                    completion_date,interventions,conditions,publication_bias_flag,
                    source_url,updated
                ) values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    nct,
                    title,
                    ov_status,
                    phases,
                    json.dumps(countries),
                    enroll,
                    has_res,
                    comp_date,
                    json.dumps(intervs),
                    json.dumps(conds),
                    pub_bias,
                    f"https://clinicaltrials.gov/study/{nct}",
                    ts,
                ),
            )

    top_countries = sorted(by_country.items(), key=lambda x: -x[1])[:12]
    return {
        "trials_audited": kept,
        "completed_trials": completed_total,
        "completed_over_1yr_without_posted_results": completed_no_results,
        "top_countries": [{"country": k, "trials": v} for k, v in top_countries],
        "publication_bias_candidates": flagged_trials[:10],
    }


def list_targets(c, limit=25):
    rows = c.execute(
        """select id, symbol, name, overall_score, genetic_score, drug_score, literature_score, known_drugs, updated
           from targets order by overall_score desc limit ?""",
        (int(limit),),
    ).fetchall()
    return [
        {
            "id": r[0],
            "symbol": r[1],
            "name": r[2],
            "overall_score": r[3],
            "genetic_score": r[4],
            "drug_score": r[5],
            "literature_score": r[6],
            "known_drugs": json.loads(r[7] or "[]"),
            "updated": r[8],
        }
        for r in rows
    ]
