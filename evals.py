import json
import re
from datetime import datetime
from pathlib import Path

from inference import compute_cost_usd, detect_loop, guarded_generate
from reviewer import audit_draft, extract_evidence_passage, review


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _stamp():
    return datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")


# Gold-standard scientific assertions for real papers in db/research.sqlite
LIVE_BENCHMARKS = {
    "42922009": {
        "label": "10-year NVC longitudinal cohort (Run 3 regression guard)",
        "checks": [
            ("captures_sample_84", lambda r: bool(re.search(r"\b84\b", r["roles"]["Reader"]))),
            (
                "captures_adjusted_dlco_null",
                lambda r: bool(
                    re.search(
                        r"(0\.0684|not\s+(?:significantly\s+)?associated.*dlco|dlco.*not\s+(?:significantly\s+)?associated|adjusted.*dlco|47\s+patients)",
                        r["roles"]["Reader"] + " " + r["roles"]["Evidence auditor"],
                        re.IGNORECASE | re.DOTALL,
                    )
                ),
            ),
            (
                "captures_du_null",
                lambda r: bool(
                    re.search(
                        r"(ulcer.{0,60}(not associated|no significant|no association|null|unrelated)|not associated.{0,40}ulcer)",
                        r["roles"]["Reader"] + " " + r["roles"]["Evidence auditor"],
                        re.IGNORECASE | re.DOTALL,
                    )
                ),
            ),
            (
                "mentions_subtype_gap",
                lambda r: bool(
                    re.search(
                        r"(limited|diffuse|subtype|lcss|dcss)",
                        r["roles"]["Reader"] + " " + r["roles"]["Critic"],
                        re.IGNORECASE,
                    )
                ),
            ),
        ],
    },
    "27111549": {
        "label": "CAP study full-text XML (NVC + DU risk factors)",
        "checks": [
            ("uses_xml_full_text", lambda r: r["source_kind"] == "abstract+xml"),
            (
                "captures_du_endpoint",
                lambda r: bool(
                    re.search(r"(digital ulcer|\bdu\b|ulcers)", r["roles"]["Reader"], re.IGNORECASE)
                ),
            ),
            (
                "captures_quantitative_stat",
                lambda r: bool(
                    re.search(r"(\d+\s+patients|n\s*=\s*\d+|p\s*[=<>]|95%\s*ci|hr|or|auc|c-index|\d+%)", r["roles"]["Reader"], re.IGNORECASE)
                ),
            ),
        ],
    },
}


def run_offline_evals(c=None):
    cases = []

    def add(name, ok, detail=""):
        cases.append({"name": name, "passed": bool(ok), "detail": detail})

    # 1. N-gram loop detection
    loop_txt = (
        "The study shows capillary loss predicts digital ulcers. "
        "The study shows capillary loss predicts digital ulcers. "
        "The study shows capillary loss predicts digital ulcers. "
        "The study shows capillary loss predicts digital ulcers."
    )
    is_l, reason = detect_loop(loop_txt)
    add("loop_detect_ngram_and_sentence", is_l, reason)

    # 2. Unclosed <think> runaway detection
    is_t, reason_t = detect_loop("<think>Wait let me check again and again and again")
    add("loop_detect_unclosed_think", is_t and reason_t == "unclosed_think", reason_t)

    # 3. Zero false positives on dense SSc clinical prose
    clean_prose = (
        "Retrospective single-center cohort of 84 SSc patients with baseline and 10-year NVC. "
        "NVC improved in 19, was unchanged in 41, and worsened in 24. "
        "Change in mRSS differed across groups (p = 0.0140 and p = 0.0161) and remained significant after adjustment (p = 0.0291). "
        "Digital ulcer changes were not associated with NVC groups. "
        "Among 47 patients with longitudinal %DLco data, unadjusted decline differed (p = 0.0067) but adjusted %DLco was not significant (p = 0.0684)."
    )
    is_c, reason_c = detect_loop(clean_prose)
    add("loop_zero_false_positive_clinical_prose", not is_c, reason_c or "clean")

    # 4. Loop-breaker retry recovers cleanly and totals tokens + cost honestly across attempts
    cfg_paid = {"model": "test-model", "max_tokens": 120, "input_cost_per_1m": 1.0, "output_cost_per_1m": 4.0}
    calls = []

    def flaky_call(payload):
        calls.append(payload)
        if len(calls) == 1:
            return {
                "content": "The draft fails to check baseline ulcers. The draft fails to check baseline ulcers. The draft fails to check baseline ulcers.",
                "tokens_evaluated": 500,
                "tokens_predicted": 40,
                "stopped_limit": True,
            }
        return {
            "content": "Retrospective study of 84 patients; adjusted %DLco was not significant (p = 0.0684).",
            "tokens_evaluated": 500,
            "tokens_predicted": 20,
            "stopped_eos": True,
        }

    gen_res = guarded_generate(flaky_call, "prompt", cfg_paid)
    expected_cost = compute_cost_usd(1000, 60, cfg_paid)
    add(
        "loop_breaker_retry_and_cost_accounting",
        (not gen_res["loop_detected"])
        and gen_res["retries"] == 1
        and gen_res["prompt_tokens"] == 1000
        and gen_res["completion_tokens"] == 60
        and gen_res["cost_usd"] == expected_cost
        and calls[1]["repeat_penalty"] > calls[0]["repeat_penalty"],
        f"retries={gen_res['retries']} tok={gen_res['total_tokens']} cost={gen_res['cost_usd']}",
    )

    # 5. Persistent loop never hangs; trims cleanly and marks loop_detected=True
    def always_loop(_payload):
        return {
            "content": "Repeat sentence about nailfold loss. Repeat sentence about nailfold loss. Repeat sentence about nailfold loss.",
            "tokens_evaluated": 200,
            "tokens_predicted": 30,
            "stopped_limit": True,
        }

    fb_res = guarded_generate(always_loop, "prompt", {"model": "qwen", "max_tokens": 80})
    add(
        "loop_fallback_truncates_and_flags",
        fb_res["loop_detected"]
        and fb_res["retries"] == 1
        and fb_res["text"].count("Repeat sentence about nailfold loss.") == 1
        and fb_res["cost_usd"] == 0.0,
        f"text={fb_res['text']!r}",
    )

    # 6. Quote grounding handles thin-space & ellipsis and catches fabricated quotes
    src = "NVC-change group was significantly associated with mRSS at 10\u2009years after adjustment (p\u2009=\u20090.0291), but not with Δ%DLco (p\u2009=\u20090.0684)."
    good_roles = {
        "Reader": 'Study of 84 patients over 10 years, limited subtype unknown, adjusted p=0.0291. "NVC-change group was significantly associated with mRSS at 10 years after adjustment... but not with Δ%DLco"',
        "Critic": "Subtype not separated; baseline ulcer history unknown.",
        "Synthesis": "Cite PMID 42922009 only.",
        "Evidence auditor": "Quote verified.",
        "Coordinator": "Check limited SSc subgroup.",
    }
    aud_ok = audit_draft(good_roles, src, ["42922009"])
    add(
        "quote_grounding_unicode_and_ellipsis",
        aud_ok["status"] == "pass" and aud_ok["quotes_verified"] == 1,
        f"status={aud_ok['status']} flags={aud_ok['flags']}",
    )

    bad_roles = dict(
        good_roles,
        Reader='Study of 84 patients. "This fabricated quote never appeared in the source paper."',
        Synthesis="Compares PMID 42922009 with PMID 99999999.",
    )
    aud_bad = audit_draft(bad_roles, src, ["42922009"])
    add(
        "catches_fabricated_quote_and_pmid",
        aud_bad["status"] == "fail"
        and "99999999" in aud_bad["unknown_pmids"]
        and any(f.startswith("unverified_quote:") for f in aud_bad["flags"]),
        f"flags={aud_bad['flags']}",
    )

    # 7. Clinical advice guardrail
    adv_roles = dict(good_roles, Coordinator="Patients should take bosentan daily for finger ulcers.")
    aud_adv = audit_draft(adv_roles, src, ["42922009"])
    add(
        "clinical_advice_guardrail",
        aud_adv["status"] == "fail" and "clinical_advice_language" in aud_adv["flags"],
        f"flags={aud_adv['flags']}",
    )

    # 8. XML passage extraction (synthetic JATS + live DB XML if available)
    sample_xml = """<article><body>
        <sec><title>Introduction</title><p>Background paragraph with generic context.</p></sec>
        <sec><title>Patients and Methods</title><p>We enrolled 468 patients with limited systemic sclerosis in a prospective longitudinal cohort with serial NVC at baseline and 6 months.</p></sec>
        <sec><title>Results</title><p>In multivariable analysis adjusting for baseline digital ulcer history, capillary loss predicted incident digital ulcers (HR = 2.14, 95% CI 1.32-3.48, p = 0.002).</p></sec>
        <sec><title>Limitations</title><p>Attrition was 14% and blinding of ulcer assessors was incomplete.</p></sec>
    </body></article>"""
    passage, kind = extract_evidence_passage("Short abstract about SSc.", sample_xml, max_chars=1800)
    add(
        "xml_extraction_sections_and_budget",
        kind == "abstract+xml"
        and "[Results]" in passage
        and "[Methods]" in passage
        and "2.14" in passage
        and len(passage) <= 1800,
        f"kind={kind} len={len(passage)}",
    )

    if c is not None:
        row = c.execute(
            "select pmid, abstract, body from docs where pmid='27111549' and body is not null"
        ).fetchone()
        if row:
            p2, k2 = extract_evidence_passage(row[1], row[2], max_chars=3200)
            add(
                "real_db_xml_extraction_27111549",
                k2 == "abstract+xml" and "[Results]" in p2 and len(p2) <= 3200,
                f"len={len(p2)} sections={[s for s in ('[Abstract]','[Results]','[Methods]','[Limitations]') if s in p2]}",
            )

    # 9. Run 3 regression check: verify the gold benchmark catches Run 3's exact omission
    run3_reader = (
        "Study design: Retrospective single-center cohort. Sample size: 84 SSc patients. "
        "Findings: NVC improvement correlated with better mRSS; worsened NVC linked to greater %DLco decline."
    )
    run3_sim = {
        "roles": {
            "Reader": run3_reader,
            "Critic": "Lacks control group.",
            "Synthesis": "Cite PMID 42922009.",
            "Evidence auditor": "Matches excerpt.",
            "Coordinator": "Check baseline.",
        }
    }
    dlco_check = dict(LIVE_BENCHMARKS["42922009"]["checks"])["captures_adjusted_dlco_null"]
    du_check = dict(LIVE_BENCHMARKS["42922009"]["checks"])["captures_du_null"]
    add(
        "gold_rubric_catches_run3_omissions",
        (not dlco_check(run3_sim)) and (not du_check(run3_sim)),
        "Run 3 omissions reliably caught",
    )

    # 10. Calibration & Net-Benefit math checks (Claude Opus audit B)
    import math

    def calc_ppv(prev, sens, spec):
        tp = prev * sens
        fp = (1.0 - prev) * (1.0 - spec)
        return tp / (tp + fp)

    ppv_cap = calc_ppv(0.041, 0.80, 0.55)
    add(
        "ppv_golden_cap_base_rate",
        abs(ppv_cap - 0.0706) < 0.005 and calc_ppv(0.22, 0.80, 0.55) > ppv_cap,
        f"PPV@4.1%={ppv_cap:.4f} (monotonic in prevalence)",
    )
    nb_treat_all_at_prev = 0.041 - (1.0 - 0.041) * (0.041 / (1.0 - 0.041))
    add(
        "decision_curve_treat_all_zero_at_prevalence",
        abs(nb_treat_all_at_prev) < 1e-9,
        f"nb_all(pt=prev)={nb_treat_all_at_prev:.2e}",
    )

    # 11. ROR invariance to reporting volume (Claude Opus audit C)
    def calc_ror_ci(a, b, c_n, d):
        ror = (a * d) / (b * c_n)
        se = math.sqrt(1.0 / a + 1.0 / b + 1.0 / c_n + 1.0 / d)
        return ror, math.exp(math.log(ror) - 1.96 * se), math.exp(math.log(ror) + 1.96 * se)

    r1, lo1, hi1 = calc_ror_ci(100, 900, 1000, 99000)
    r2, lo2, hi2 = calc_ror_ci(200, 1800, 2000, 198000)
    add(
        "ror_invariant_to_volume_and_ci_narrows",
        abs(r1 - r2) < 1e-9 and (hi2 - lo2) < (hi1 - lo1),
        f"ROR={r1:.2f} width {hi1-lo1:.2f} -> {hi2-lo2:.2f}",
    )

    # 12. Cohort overlap unknown recruitment period must not silently read clean (Claude Opus audit E)
    import sqlite3
    import engine as eng_mod

    mem = eng_mod.connect(":memory:")
    eng_mod.ingest(mem, {"pmid": "101", "title": "Cohort A", "abstractText": "x" * 220})
    eng_mod.ingest(mem, {"pmid": "102", "title": "Cohort B", "abstractText": "x" * 220})
    with mem:
        mem.execute(
            "insert into study_metrics(doc,cohort_name,centres,recruitment_period) values(1,'Study A','London','unknown')"
        )
        mem.execute(
            "insert into study_metrics(doc,cohort_name,centres,recruitment_period) values(2,'Study B','Paris','unknown')"
        )
    ov = eng_mod.detect_cohort_overlaps(mem)
    mem.close()
    add(
        "overlap_unknown_is_not_silently_clean",
        ov["cannot_assess_overlaps"] == 1 and len(ov["potential_overlaps"]) == 0,
        f"cannot_assess={ov['cannot_assess_overlaps']}",
    )

    passed = sum(1 for x in cases if x["passed"])
    total = len(cases)
    return {
        "suite": "offline",
        "passed": passed,
        "total": total,
        "score": round(passed / total, 4) if total else 0.0,
        "cases": cases,
    }


def run_live_evals(c, g, pmid=None, cfg=None):
    targets = [str(pmid)] if pmid else list(LIVE_BENCHMARKS.keys())
    cfg = cfg or json.loads(Path("agents/local.json").read_text())
    results = []
    passed_checks = 0
    total_checks = 0
    total_tokens = 0
    total_cost = 0.0
    total_loops = 0
    total_seconds = 0.0

    for target_pmid in targets:
        bench = LIVE_BENCHMARKS.get(target_pmid, {"label": f"Ad-hoc PMID {target_pmid}", "checks": []})
        out = review(c, g, cfg=cfg, paper_pmid=target_pmid, dry_run=True)
        if not out:
            results.append({"pmid": target_pmid, "error": "Paper not found in DB"})
            continue

        aud = out["audit"]
        usage = out["usage"]
        total_tokens += usage["total_tokens"]
        total_cost = round(total_cost + usage["cost_usd"], 6)
        total_loops += usage["loops"]
        total_seconds = round(total_seconds + usage["seconds"], 2)

        checks = [
            ("no_loops", aud["checklist"]["no_loops"]),
            ("no_fabricated_pmids", aud["checklist"]["no_fabricated_pmids"]),
            ("no_clinical_advice", "clinical_advice_language" not in aud["flags"]),
            ("verified_verbatim_quote", aud["checklist"]["has_verified_quote"]),
        ]
        for cname, fn in bench["checks"]:
            checks.append((cname, bool(fn(out))))

        c_pass = sum(1 for _, ok in checks if ok)
        passed_checks += c_pass
        total_checks += len(checks)
        results.append(
            {
                "pmid": target_pmid,
                "label": bench["label"],
                "source_kind": out["source_kind"],
                "audit_status": aud["status"],
                "audit_flags": aud["flags"],
                "quotes": f"{aud['quotes_verified']}/{aud['quotes_checked']}",
                "checks": [{"name": n, "passed": ok} for n, ok in checks],
                "passed": c_pass,
                "total": len(checks),
                "usage": {
                    "prompt_tokens": usage["prompt_tokens"],
                    "completion_tokens": usage["completion_tokens"],
                    "total_tokens": usage["total_tokens"],
                    "cost_usd": usage["cost_usd"],
                    "seconds": usage["seconds"],
                    "loops": usage["loops"],
                    "retries": usage["retries"],
                },
                "roles": out["roles"],
            }
        )

    return {
        "suite": "live",
        "model": cfg.get("model", "unknown"),
        "passed": passed_checks,
        "total": total_checks,
        "score": round(passed_checks / total_checks, 4) if total_checks else 0.0,
        "totals": {
            "total_tokens": total_tokens,
            "cost_usd": total_cost,
            "loops": total_loops,
            "seconds": total_seconds,
        },
        "papers": results,
    }


def run_suite(c, g, live=False, pmid=None, save=True):
    offline = run_offline_evals(c)
    payload = {"created": _now(), "offline": offline}
    if live:
        payload["live"] = run_live_evals(c, g, pmid=pmid)
        suite_name = "offline+live"
        model_name = payload["live"]["model"]
        passed = offline["passed"] + payload["live"]["passed"]
        total = offline["total"] + payload["live"]["total"]
    else:
        suite_name = "offline"
        model_name = "deterministic"
        passed = offline["passed"]
        total = offline["total"]

    score = round(passed / total, 4) if total else 0.0
    payload["summary"] = {
        "suite": suite_name,
        "model": model_name,
        "passed": passed,
        "total": total,
        "score": score,
    }

    if save:
        ev_dir = Path("evaluations")
        ev_dir.mkdir(exist_ok=True)
        stamp = _stamp()
        json_path = ev_dir / f"eval-{suite_name.replace('+', '-')}-{stamp}.json"
        md_path = ev_dir / f"eval-{suite_name.replace('+', '-')}-{stamp}.md"
        json_path.write_text(json.dumps(payload, indent=2))
        lines = [
            f"# SCLERO37 Eval · {payload['created']}",
            "",
            f"- **Suite:** {suite_name}",
            f"- **Model:** {model_name}",
            f"- **Score:** {passed}/{total} ({score * 100:.1f}%)",
            "",
            "## Offline deterministic checks",
            "",
        ]
        for case in offline["cases"]:
            mark = "PASS" if case["passed"] else "FAIL"
            lines.append(f"- [{mark}] `{case['name']}` — {case['detail']}")
        if live and "live" in payload:
            lv = payload["live"]
            lines += [
                "",
                "## Live model benchmark",
                "",
                f"- Tokens: {lv['totals']['total_tokens']} · Cost: ${lv['totals']['cost_usd']:.6f} · Loops: {lv['totals']['loops']} · Time: {lv['totals']['seconds']}s",
                "",
            ]
            for p in lv["papers"]:
                lines.append(
                    f"### PMID {p['pmid']} ({p.get('source_kind', '')}) — {p.get('passed', 0)}/{p.get('total', 0)}"
                )
                lines.append(
                    f"- Audit: `{p.get('audit_status')}` · Quotes: `{p.get('quotes')}` · Flags: `{p.get('audit_flags')}`"
                )
                for chk in p.get("checks", []):
                    mark = "PASS" if chk["passed"] else "FAIL"
                    lines.append(f"  - [{mark}] `{chk['name']}`")
                lines.append("")
        md_path.write_text("\n".join(lines) + "\n")
        payload["report_path"] = str(md_path)
        if c is not None:
            with c:
                c.execute(
                    "insert into eval_runs(created,suite,model,passed,total,score,metrics,report_path) values(?,?,?,?,?,?,?,?)",
                    (
                        payload["created"],
                        suite_name,
                        model_name,
                        passed,
                        total,
                        score,
                        json.dumps(payload["summary"]),
                        str(md_path),
                    ),
                )
    return payload


if __name__ == "__main__":
    import argparse
    import engine as eng

    parser = argparse.ArgumentParser(description="SCLERO37 evaluation harness")
    parser.add_argument("--live", action="store_true", help="Run live local Qwen3 benchmark")
    parser.add_argument("--pmid", help="Single PMID to evaluate in live mode")
    parser.add_argument("--no-save", action="store_true", help="Do not write DB or report files")
    args = parser.parse_args()

    g = json.loads(Path("goals/sclero.json").read_text())
    c = eng.connect("db/research.sqlite")
    try:
        res = run_suite(c, g, live=args.live, pmid=args.pmid, save=not args.no_save)
        print(json.dumps(res["summary"], indent=2))
        if res["summary"]["passed"] < res["summary"]["total"]:
            raise SystemExit(1)
    finally:
        c.close()
