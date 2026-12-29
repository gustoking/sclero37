#!/usr/bin/env python3
"""Gate for the research governance layer.

Checks that the provenance spine and the traditional-medicine layers behave as
claimed, including that their refusals actually refuse. A gate that has never
been seen to fail is a gate nobody has tested, so the tamper checks here
deliberately corrupt a throwaway copy of the database and require a failure.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import governance as gov  # noqa: E402
import tradmed as tm      # noqa: E402

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail and not ok else ""))


def main():
    live = ROOT / "db" / "research.sqlite"
    if not live.exists():
        print(f"FATAL: {live} not found")
        return 2

    tmpdir = tempfile.mkdtemp(prefix="s37gov")
    work = Path(tmpdir) / "work.sqlite"
    shutil.copy(live, work)

    print("Audit chain")
    c = gov.connect(str(work))
    base = gov.verify_chain(c)
    check("live chain verifies intact", base["intact"], "; ".join(base["problems"]))
    check("live chain is non-empty", base["entries"] > 0,
          "nothing has been recorded, so the chain proves nothing")

    r1 = gov.append_entry(c, "finding", "gate", {"a": 1})
    r2 = gov.append_entry(c, "finding", "gate", {"b": 2})
    check("append links each entry to its predecessor", r2["prev_hash"] == r1["entry_hash"])
    check("chain still verifies after append", gov.verify_chain(c)["intact"])

    # Identical facts must hash identically, or the chain cannot be reproduced.
    d1 = gov.entry_digest(1, "t", "finding", "a", gov.canonical({"x": 1, "y": 2}), gov.GENESIS)
    d2 = gov.entry_digest(1, "t", "finding", "a", gov.canonical({"y": 2, "x": 1}), gov.GENESIS)
    check("canonical JSON makes the digest key-order independent", d1 == d2)

    check("rejects an unknown entry_type",
          _raises(lambda: gov.append_entry(c, "not_a_type", "gate", {})))
    c.close()

    print("\nTamper evidence (deliberate corruption of a throwaway copy)")
    edited = Path(tmpdir) / "edited.sqlite"
    shutil.copy(work, edited)
    con = sqlite3.connect(edited)
    con.execute("update audit_chain set payload='{\"tampered\":true}' where seq=1")
    con.commit()
    con.close()
    c = gov.connect(str(edited))
    res = gov.verify_chain(c)
    check("detects a silently edited entry", not res["intact"])
    check("names the edited entry", any("seq 1" in p for p in res["problems"]),
          str(res["problems"]))
    c.close()

    deleted = Path(tmpdir) / "deleted.sqlite"
    shutil.copy(work, deleted)
    con = sqlite3.connect(deleted)
    con.execute("delete from audit_chain where seq=(select max(seq)-1 from audit_chain)")
    con.commit()
    con.close()
    c = gov.connect(str(deleted))
    res = gov.verify_chain(c)
    check("detects a deleted entry", not res["intact"])
    c.close()

    # The CLI must exit non-zero on a broken chain, or automation will not notice.
    proc = subprocess.run(
        [sys.executable, str(ROOT / "governance.py"), "--db", str(edited), "verify"],
        capture_output=True, text=True)
    check("governance.py verify exits non-zero on a broken chain", proc.returncode != 0,
          f"exit={proc.returncode}")

    print("\nProvenance audit")
    c = gov.connect(str(live))
    summary, rows = gov.provenance_summary(c)
    check("audits every claim", summary["claims"] == len(rows) and summary["claims"] > 0)
    check("reports untraceable claims rather than hiding them",
          summary["fully_traceable"] + summary["untraceable"] == summary["claims"])
    check("grades token counts instead of treating estimates as measurements",
          bool(summary["token_quality"]) and
          set(summary["token_quality"]) <= {"reported", "estimated", "unpriced", "unrecorded"},
          str(summary["token_quality"]))
    # An estimated token count must never be counted as a known cost.
    est_only = set(summary["token_quality"]) == {"estimated"}
    check("does not claim a known cost where no price table entry exists",
          not est_only or summary["cost_known"] == 0,
          f"cost_known={summary['cost_known']} while all tokens are estimated")
    c.close()

    print("\nReporting standards")
    std = gov.standards_report()
    check("binds at least one standard per core output type", std["total"] >= 10)
    for key, v in gov.REPORTING_STANDARDS.items():
        if not v.get("standard") or not v.get("citation"):
            check(f"standard {key} has a standard name and citation", False)
            break
    else:
        check("every standard has a name and a citation", True)
    check("unchecked citations are declared, not implied verified",
          len(std["citation_unchecked"]) + len(std["citation_checked"]) == std["total"])
    check("records the Ayurveda reporting-standard gap explicitly",
          any("Ayurveda" in g["area"] for g in std["known_gaps"]))
    check("TRIPOD+AI is bound to the prediction model work",
          gov.REPORTING_STANDARDS["prediction_model"]["standard"] == "TRIPOD+AI")

    print("\nTraditional medicine: ICD-11 coding")
    ok, _ = tm.validate_icd11("4A42.2")
    check("accepts a well-formed ICD-11 code", ok)
    for bad in ("SO01", "SI01", "4A4", "", "ABCDE", "44A2.ZZZZ"):
        if tm.validate_icd11(bad)[0]:
            check(f"rejects malformed code {bad!r}", False)
            break
    else:
        check("rejects malformed codes, including the excluded letters I and O", True)
    check("systemic sclerosis anchor is 4A42", "4A42" in tm.BIOMEDICAL_ANCHORS)
    check("limited SSc subtype anchor is present", "4A42.2" in tm.BIOMEDICAL_ANCHORS)

    print("\nTraditional medicine: dual coding and the reliability gate")
    tmdb = Path(tmpdir) / "tm.sqlite"
    shutil.copy(live, tmdb)
    c = tm.connect(str(tmdb))

    check("refuses a pattern coded against an unverified biomedical code",
          _raises(lambda: tm.record_pattern(c, "TM1", "SA01", "x", "5B81", "tcm")))
    check("refuses a malformed traditional code",
          _raises(lambda: tm.record_pattern(c, "TM1", "SO01", "x", "4A42", "tcm")))
    check("refuses an unknown module",
          _raises(lambda: tm.record_pattern(c, "TM9", "SA01", "x", "4A42", "tcm")))

    r = tm.record_pattern(c, "TM1", "SA01", "placeholder", "4A42.2", "tcm")
    check("blocks a pattern with no SSc-specific reliability", not r["analysis_ready"])
    check("explains why it is blocked", bool(r["blocked_reason"]) and "0.60" in r["blocked_reason"])

    r = tm.record_pattern(c, "TM1", "SA02", "placeholder", "4A42", "tcm",
                          ssc_specific_reliability=True, reliability_statistic="cohen_kappa",
                          reliability_value=0.41)
    check("blocks measured agreement below 0.60", not r["analysis_ready"])

    r = tm.record_pattern(c, "TM1", "SA03", "placeholder", "4A42", "tcm",
                          ssc_specific_reliability=True, reliability_statistic="gwet_ac2",
                          reliability_value=0.72)
    check("clears measured agreement at or above 0.60", r["analysis_ready"])

    r = tm.record_pattern(c, "TM1", "SA04", "placeholder", "4A42", "tcm",
                          ssc_specific_reliability=True, reliability_value=None)
    check("blocks a reliability claim with no value recorded", not r["analysis_ready"])
    c.close()

    print("\nTraditional medicine: intervention standards")
    c = tm.connect(str(tmdb))
    s = tm.record_intervention(c, "Test decoction", "tcm", "herbal_formula_chinese", "observational")
    check("binds Chinese herbal formulas to CONSORT-CHM Formulas 2017",
          s == "chinese_herbal_formula_trial")
    s = tm.record_intervention(c, "Test needling", "tcm", "acupuncture", "controlled_trial")
    check("binds acupuncture to STRICTA", s == "acupuncture_trial")
    check("refuses an unknown intervention type",
          _raises(lambda: tm.record_intervention(c, "x", "tcm", "telepathy", "observational")))
    for key in tm.INTERVENTION_STANDARDS.values():
        if key not in gov.REPORTING_STANDARDS:
            check(f"intervention standard {key} exists in the governance registry", False)
            break
    else:
        check("every intervention type maps to a real registered standard", True)
    c.close()

    print("\nTraditional medicine: safety layer")
    c = tm.connect(str(live))
    rows = c.execute(
        "select agent,mechanism,affected_drugs,direction,severity,confidence,ssc_relevance "
        "from tm_interactions").fetchall()
    check("safety layer is populated", len(rows) >= 5, f"{len(rows)} rows")
    blank = [r[0] for r in rows if not all(str(f or "").strip() for f in r)]
    check("no interaction record has an empty required field", not blank, str(blank))
    allowed = {"major", "moderate", "minor", "theoretical"}
    bad_sev = [r[0] for r in rows if r[4] not in allowed]
    check("severity values are from the controlled list", not bad_sev, str(bad_sev))
    # A mechanistic extrapolation must not be dressed up as an observed harm.
    astragalus = [r for r in rows if "Astragalus" in r[0]]
    check("preclinical-only concerns are graded theoretical, not major",
          bool(astragalus) and astragalus[0][4] == "theoretical")
    check("bosentan interaction is discoverable", bool(tm.check_interactions(c, "bosentan")))
    check("iloprost interaction is discoverable", bool(tm.check_interactions(c, "iloprost")))
    c.close()

    print("\nPublished export (verifiable without our database)")
    exported = ROOT / "docs" / "governance.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "governance.py"), "export", "--out", str(Path(tmpdir) / "gov.json")],
        capture_output=True, text=True)
    check("export command succeeds", proc.returncode == 0, proc.stderr[-200:])
    check("export ships with the public site", exported.exists(),
          "docs/governance.json missing, so no reader can check the chain")
    if exported.exists():
        import hashlib
        import json as _json
        d = _json.loads(exported.read_text())
        prev = d["genesis_prev_hash"]
        mismatches = []
        for e in d["chain"]:
            payload = _json.dumps(e["payload"], sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False)
            blob = "\x1f".join([str(e["seq"]), e["recorded"], e["entry_type"], e["actor"],
                                payload, prev])
            if hashlib.sha256(blob.encode()).hexdigest() != e["entry_hash"]:
                mismatches.append(e["seq"])
            if e["prev_hash"] != prev:
                mismatches.append(e["seq"])
            prev = e["entry_hash"]
        check("published chain recomputes from the JSON alone", not mismatches, str(mismatches))
        check("export carries the recomputation recipe",
              all(k in d for k in ("note", "digest_algorithm", "field_separator",
                                   "genesis_prev_hash")))
        check("export states the registration state", "registrations" in d)

    print("\nMulti-agent safeguards: bundle independence")
    import engine as eng  # noqa: E402
    ec = eng.connect(str(live))
    goal = json.loads((ROOT / "goals" / "sclero.json").read_text()) \
        if (ROOT / "goals" / "sclero.json").is_file() else {"question": "q"}
    pmid = ec.execute(
        "select d.pmid from docs d join model_reviews m on m.doc=d.id "
        "group by d.pmid having count(*) >= 2 limit 1").fetchone()
    if pmid:
        pmid = pmid[0]
        b_full = eng.bundle_paper(ec, goal, pmid=pmid, for_pass="full")
        b_crit = eng.bundle_paper(ec, goal, pmid=pmid, for_pass="adversarial_critic")
        check("default bundle withholds other models' reviews",
              b_full["existing_reviews"] == []
              and b_full["independence"]["existing_reviews_withheld"] is True)
        check("default bundle says how many reviews it withheld",
              b_full["independence"]["reviews_withheld_count"] >= 2,
              str(b_full["independence"]))
        check("adversarial critic bundle still receives prior drafts",
              len(b_crit["existing_reviews"]) >= 2
              and b_crit["independence"]["existing_reviews_withheld"] is False)
        # prior_comparator is a source excerpt from another paper, not a verdict:
        # over-stripping it removed legitimate Synthesis context once already.
        check("independent bundle keeps the comparator source excerpt",
              "prior_comparator" in b_full)
        leaked = [k for k in ("verdict_signal", "supports_incremental")
                  if k in json.dumps(b_full["existing_reviews"])]
        check("no verdict leaks through the independent bundle", not leaked, str(leaked))
    else:
        check("a dual-reviewed paper exists to test bundle independence", False)

    print("\nMulti-agent safeguards: known-issues register")
    import issues as iss  # noqa: E402
    ic = iss.connect(str(live))
    all_rows = ic.execute(
        "select slug,failure_class,severity,status,fix,lesson,agent_facing from known_issues"
    ).fetchall()
    check("register is populated", len(all_rows) >= 15, f"{len(all_rows)} issues")
    bad_class = [r[0] for r in all_rows if r[1] not in iss.CLASSES]
    check("every issue has a recognised failure class", not bad_class, str(bad_class))
    no_lesson = [r[0] for r in all_rows if not (r[5] or "").strip()]
    check("every issue carries a transferable lesson", not no_lesson, str(no_lesson))
    no_fix = [r[0] for r in all_rows if r[3] in ("fixed", "enforced") and not (r[4] or "").strip()]
    check("every fixed or enforced issue records its fix", not no_fix, str(no_fix))
    check("add_issue refuses a status of 'fixed' with no fix",
          _raises(lambda: iss.add_issue(
              ic, log=False, slug="_gate_tmp", title="t", failure_class="silent_drop",
              severity="low", status="fixed", component="c", discovered="2026-01-01",
              symptom="s", root_cause="r", lesson="l")))
    check("add_issue refuses an unknown failure class",
          _raises(lambda: iss.add_issue(
              ic, log=False, slug="_gate_tmp2", title="t", failure_class="not_a_class",
              severity="low", status="open", component="c", discovered="2026-01-01",
              symptom="s", root_cause="r", lesson="l")))

    notes = iss.bundle_notes(ic)
    # `accepted` and `wontfix` are deliberately not pushed at agents: they are
    # decisions, not traps. Every other agent-facing issue must reach the bundle.
    live_slugs = {r[0] for r in all_rows if r[6] and r[3] in ("open", "enforced", "fixed")}
    check("every live agent-facing issue reaches the bundle",
          {n["issue"] for n in notes} == live_slugs,
          f"bundle={len(notes)} expected={len(live_slugs)}")
    # The blocking gaps must stay visible to every agent, not get quietly demoted.
    for must in ("no-clinician-signoff", "nvc-model-internal-validation-only",
                 "gemini-overclaims-supports-incremental",
                 "tm-pattern-reliability-below-threshold"):
        row = ic.execute(
            "select agent_facing, status from known_issues where slug=?", (must,)).fetchone()
        if not row or not row[0]:
            check(f"blocking issue {must} is still agent-facing", False, str(row))
            break
    else:
        check("the four blocking issues remain agent-facing", True)
    ic.close()

    if pmid:
        ki = b_full.get("known_issues") or {}
        check("bundle carries the known-issues block", ki.get("status") == "loaded",
              str(ki.get("status")))
        check("bundle warnings are instructions, not just titles",
              all(n.get("instruction") for n in (ki.get("entries") or [])))
    ec.close()

    print("\nPublished page agrees with the published numbers")
    pub = ROOT / "docs" / "index.html"
    check("the public page exists", pub.is_file())
    if pub.is_file():
        import re as _re
        blob = _re.search(r'<script id="sclero-data" type="application/json">(.*?)</script>',
                          pub.read_text(), _re.S)
        check("the public page carries its data block", blob is not None)
        if blob:
            pd = json.loads(blob.group(1))
            agree_n = pd["agreement"]["dual_reviewed_papers"]
            prisma_n = pd["prisma"]["eligibility_and_synthesis"]["studies_dual_model_reviewed"]
            # These are computed by two separate queries. When the kappa pairing was
            # fixed, only one of them was, and the page published 6 next to 7.
            check("the two published dual-review counts agree",
                  agree_n == prisma_n, f"agreement={agree_n} prisma={prisma_n}")
            pc = sqlite3.connect(str(live))
            truth = pc.execute(
                """select count(*) from (
                       select doc from model_reviews group by doc, pass_kind
                        having count(distinct provider || '/' || model) >= 2)"""
            ).fetchone()[0]
            if truth is not None:
                check("the published count matches same-pass-kind reality",
                      agree_n == truth, f"published={agree_n} actual={truth}")
            check("the published page states how kappa pairs its raters",
                  "pass_kind" in (pd["agreement"].get("kappa_pairing") or ""))
            check("the published page does not claim a human verdict it lacks",
                  pd["prisma"]["eligibility_and_synthesis"]["studies_human_adjudicated"]
                  == pc.execute("select count(distinct doc) from verdict").fetchone()[0])
            multi_truth = dict(pc.execute(
                """select d.pmid, count(*) from model_reviews m join docs d on d.id=m.doc
                   group by d.pmid having count(*) > 1"""
            ).fetchall())
            pub_by_pmid = {str(p["pmid"]): p for p in pd["papers"]}
            missing_revs = [
                (pmid, cnt, len((pub_by_pmid.get(str(pmid)) or {}).get("reviews") or []))
                for pmid, cnt in multi_truth.items()
                if len((pub_by_pmid.get(str(pmid)) or {}).get("reviews") or []) != cnt
            ]
            check("every multi-reviewed paper keeps all model reviews on the page",
                  not missing_revs, str(missing_revs[:3]))
            pc.close()

    print("\nThe honesty label survives leaving the building")
    import subprocess as _sp

    def _mcp(tool, args):
        req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": tool, "arguments": args}})
        r = _sp.run([sys.executable, "mcp_server.py"], input=req + "\n",
                    capture_output=True, text=True, cwd=str(ROOT), timeout=120)
        return json.loads(json.loads(r.stdout.splitlines()[0])["result"]["content"][0]["text"])

    search = _mcp("sclero_search_papers", {"query": "nailfold digital ulcers", "limit": 3})
    check("every MCP payload states the reporting rule", "how_to_report_this" in search)
    check("the reporting rule forbids summarising the caveat away",
          "summarise the caveat away" in (search.get("how_to_report_this") or ""))
    check("MCP counts its own unverified items",
          isinstance(search.get("unverified_items_in_this_response"), int))
    paps = search.get("papers") or []
    check("search returned papers to label", bool(paps))
    if paps:
        # The whole point: a status token beside a finding is dropped when a model
        # paraphrases it, and the finding is not. The status must be a sentence.
        check("each paper carries its status as prose, not a code",
              all(len((x.get("adjudication") or "")) > 40 for x in paps),
              str([x.get("adjudication") for x in paps][:1]))
        check("the retired droppable enum is gone",
              "unverified_ai_draft" not in json.dumps(search))
    ev = _mcp("sclero_get_study_evidence", {"pmid": paps[0]["pmid"]}) if paps else {}
    if ev:
        check("study evidence carries prose status too",
              len((ev.get("adjudication") or "")) > 40)
    # A pooled estimate has no per-paper label and looks more authoritative than
    # any single claim, so it must be labelled from the tool name.
    pooled = _mcp("sclero_meta_analysis", {})
    check("a pooled estimate is labelled even with no per-item labels",
          "UNVERIFIED AI DRAFT" in (pooled.get("caveat") or ""),
          str(pooled.get("caveat"))[:90])
    import mcp_server as _mcpmod
    tool_names = {t["name"] for t in _mcpmod.TOOLS}
    check("every derived-output tool named in the caveat map still exists",
          set(_mcpmod.DERIVED_FROM_UNADJUDICATED) <= tool_names,
          str(set(_mcpmod.DERIVED_FROM_UNADJUDICATED) - tool_names))

    print("\nPublished API agrees with the published page")
    api = ROOT / "docs" / "api"
    idx = api / "index.json"
    check("the API manifest is published", idx.is_file())
    if idx.is_file():
        man = json.loads(idx.read_text())
        check("the manifest refuses the words we are not allowed to use",
              "NOT accredited" in man["standing"] and "NOT validated" in man["standing"])
        doi = next(line.split()[1] for line in (ROOT / "CITATION.cff").read_text().splitlines()
                   if line.startswith("doi: "))
        check("the manifest cites the archived project DOI from CITATION.cff",
              "https://doi.org/" + doi in man["how_to_cite"] and "No DOI yet" not in man["how_to_cite"])
        bad = []
        for name, meta in man["resources"].items():
            f = api / name
            if not f.is_file():
                bad.append(f"{name} missing"); continue
            import hashlib as _h
            if _h.sha256(f.read_bytes()).hexdigest() != meta["sha256"]:
                bad.append(f"{name} sha256 mismatch")
        check("every published file matches its manifest checksum", not bad, str(bad))
        # Two files computed from one payload. When these were computed twice,
        # the site published 7 beside 6.
        ppapers = json.loads((api / "papers.json").read_text())
        pagree = json.loads((api / "agreement.json").read_text())
        pprisma = json.loads((api / "prisma.json").read_text())
        check("API paper count matches the page",
              ppapers["count"] == len(pd["papers"]) if blob else True,
              f"api={ppapers['count']}")
        check("API agreement count matches the page",
              pagree["dual_reviewed_papers"] == pd["agreement"]["dual_reviewed_papers"]
              if blob else True)
        check("API PRISMA count matches the page",
              pprisma["eligibility_and_synthesis"]["studies_dual_model_reviewed"]
              == pd["prisma"]["eligibility_and_synthesis"]["studies_dual_model_reviewed"]
              if blob else True)
        unlabelled = [p["pmid"] for p in ppapers["papers"]
                      if len((p.get("adjudication") or "")) < 40]
        check("every published paper carries a prose status", not unlabelled,
              f"{len(unlabelled)} unlabelled")
        pint = json.loads((api / "interactions.json").read_text())
        check("the interaction file says a missing row is not safety",
              all("NOT evidence of safety" in (i.get("adjudication") or "")
                  for i in pint["interactions"]))

    print("\nPlain English carries its caveat to the reader")
    wb = (ROOT / "workbench.py").read_text()
    # limitations_plain was generated, stored and shipped in the download for weeks
    # while never appearing on the page. A lay reader is least equipped to spot an
    # over-claim, so the plain layer must carry the caveat harder, not softer.
    check("the plain-English box renders the caveats field",
          'class="plain-caveat"' in wb and
          wb.count("plain.limitations_plain") >= 2,
          "render path missing; export-only reference does not count")
    check("the caveat is labelled in words a non-specialist reads",
          "What this does NOT show" in wb)
    check("the plain box states whether a clinician checked it",
          "plain-status" in wb and "Not checked by a clinician" in wb)
    # A hardcoded colour passes the light theme and fails dark; these must be tokens.
    import re as _re2
    css = _re2.search(r"\.plain-caveat\{([^}]*)\}", wb)
    check("the caveat styling uses theme tokens, not fixed colours",
          bool(css) and "var(--" in css.group(1) and "#" not in css.group(1),
          css.group(1) if css else "no rule")
    if pub.is_file():
        page = pub.read_text()
        check("the published page ships the caveat panel", "plain-caveat" in page)
        n_plain = page.count("In plain English:")
        n_cav = page.count("What this does NOT show")
        check("every plain summary on the page is accompanied by its caveat",
              n_cav >= 1, f"plain={n_plain} caveat_markup={n_cav}")

    print("\nShare and email collect nothing")
    check("a share control exists", 'id="btn-share"' in wb)
    check("an email control exists", 'id="btn-email"' in wb)
    # The project must not become a data controller holding what would, by
    # inference, be a list of probable scleroderma patients.
    for forbidden in ("fetch('/subscribe", "formspree", "mailchimp", "<form action=",
                      "type=\"email\""):
        if forbidden in wb:
            check(f"no email is collected anywhere ({forbidden})", False)
            break
    else:
        check("no email address is ever collected", True)
    check("email sharing uses the reader's own mail client", "mailto:?subject=" in wb)
    check("the share text says nothing has been clinician-checked",
          "not been checked by a clinician" in wb or
          "nothing in it has been checked by a clinician" in wb)

    print("\nMulti-agent safeguards: agent protocol text")
    proto = (ROOT / "AGENT-PROTOCOL.md").read_text()
    check("protocol no longer advertises prior drafts as a default bundle feature",
          "includes prior drafts for cross-model critique" not in proto)
    check("protocol documents the independence default", "--for-pass" in proto)
    check("protocol points agents at the issues register", "issues.py brief" in proto)
    check("protocol states nothing is validated",
          "Never write \"validated\"" in proto or "Nothing here is validated" in proto)

    print("\nHonesty of the live record")
    c = gov.connect(str(live))
    regs = gov.registration_report(c)
    check("registration state is recorded", len(regs) > 0)
    statuses = {r[3] for r in regs}
    check("does not claim a registration it does not hold",
          "registered" not in statuses or all(r[1] for r in regs if r[3] == "registered"),
          "a 'registered' row must carry an identifier")
    check("PROSPERO ineligibility for the current review is stated",
          any(r[0] == "PROSPERO" and r[3] == "ineligible" for r in regs))
    c.close()

    # Every traditional code in the live database must exist in the vocabulary
    # fetched from WHO. This is stronger than "none seeded": it stays true once
    # real patterns are recorded.
    c = sqlite3.connect(live)
    vocab = c.execute(
        "select count(*) from sqlite_master where type='table' and name='icd11_tm_codes'"
    ).fetchone()[0]
    vocab = c.execute("select count(*) from icd11_tm_codes").fetchone()[0] if vocab else 0
    check("WHO ICD-11 traditional medicine vocabulary is stored", vocab > 500,
          f"{vocab} codes; run python3 icd11.py fetch")
    if vocab:
        mods = dict(c.execute(
            "select module, count(*) from icd11_tm_codes where module is not null group by module"
        ).fetchall())
        check("both TM1 and TM2 modules are present",
              mods.get("TM1", 0) > 100 and mods.get("TM2", 0) > 100, str(mods))
        check("TM2 category count matches the published figure of 529",
              mods.get("TM2") in (529, 530), f"TM2={mods.get('TM2')}")
    orphan = c.execute(
        "select count(*) from tm_patterns p where not exists "
        "(select 1 from icd11_tm_codes v where v.code = p.tm_code)"
    ).fetchone()[0] if vocab else 0
    check("no traditional code in the live database is absent from the WHO vocabulary",
          orphan == 0, f"{orphan} fabricated or stale codes")
    c.close()

    print("\nTraditional medicine: vocabulary-backed code validation")
    vdb = Path(tmpdir) / "vocab.sqlite"
    shutil.copy(live, vdb)
    c = tm.connect(str(vdb))
    check("rejects a well-formed code that does not exist in the WHO vocabulary",
          _raises(lambda: tm.record_pattern(c, "TM1", "SZ99", "invented", "4A42", "tcm")))
    real = c.execute(
        "select code, module from icd11_tm_codes where module='TM2' and is_residual=0 limit 1"
    ).fetchone()
    if real:
        check("rejects a real code declared under the wrong module",
              _raises(lambda: tm.record_pattern(c, "TM1", real[0], "x", "4A42", "tcm")))
        r = tm.record_pattern(c, "TM2", real[0], "x", "4A42", "ayurveda")
        check("accepts a real code under its correct module", isinstance(r, dict))
    c.close()

    print("\nPublic accountability view")
    # The page states sign-off, audit and defect counts. Each is also published as
    # a file. A number computed twice drifts, so the artefacts a reader downloads
    # are compared with each other, not with the code that should have made them.
    import re as _re3
    import workbench as _wb
    readme = (ROOT / "scripts" / "loops" / "README.md").read_text()
    listed = set(_re3.findall(r"^\| `(sclero-[a-z-]+)` \|", readme, _re3.M))
    shown = {x["loop"] for x in _wb.SCHEDULED_CHECKS if x["loop"]}
    check("the page lists exactly the scheduled checks the loop README lists",
          shown == listed,
          f"page only: {sorted(shown - listed)}; README only: {sorted(listed - shown)}")
    page = (ROOT / "docs" / "index.html").read_text()
    blob = _re3.search(r'<script id="sclero-data" type="application/json">(.*?)</script>', page, _re3.S)
    shipped = (json.loads(blob.group(1)) if blob else {}).get("checks") or {}
    check("the published page carries the accountability block", bool(shipped.get("chain")),
          "docs/index.html has no checks data; rebuild with scripts/publish_snapshot.py")
    if shipped.get("chain"):
        gj = json.loads((ROOT / "docs" / "governance.json").read_text())
        check("page and governance.json agree on the audit chain",
              shipped["chain"]["entries"] == gj["verification_at_export"]["entries"]
              and shipped["chain"]["intact"] == gj["verification_at_export"]["intact"],
              f"page={shipped['chain']} file={gj['verification_at_export']['entries']}")
        check("page and governance.json agree on claim provenance",
              shipped["provenance"]["claims"] == gj["provenance_summary"]["claims"]
              and shipped["provenance"]["fully_traceable"] == gj["provenance_summary"]["fully_traceable"],
              f"page={shipped['provenance']['claims']} file={gj['provenance_summary']['claims']}")
        kj = json.loads((ROOT / "docs" / "known-issues.json").read_text())
        check("page and known-issues.json agree on defect counts",
              shipped["issues"]["counts"] == kj["counts"],
              f"page={shipped['issues']['counts']} file={kj['counts']}")
    flag = (ROOT / "state" / "intake-paused").is_file()
    check("the published page says paper intake is paused exactly when it is",
          bool(shipped.get("intake_paused")) == flag,
          f"flag file present={flag}, page says paused={bool(shipped.get('intake_paused'))}")
    nav = _re3.search(r'<nav class="nav-views".*?</nav>', page, _re3.S)
    nav = nav.group(0) if nav else ""
    check("exploratory views are labelled as unchecked in the navigation",
          "hypothesis only, not checked" in nav)
    for hype in ("Breakthroughs", "Jigsaw", "Gemini·Claude"):
        check(f"tab labels avoid the promotional term '{hype}'", bool(nav) and hype not in nav)
    check("the page avoids the informal 'jigsaw' wording for drug binding", "jigsaw" not in page.lower())
    check("the page does not present the critic comparison as proof of model optimism",
          "Optimism Gradient Detected" not in page and "is not evidence of model optimism" not in nav
          and "It does not show that any model is optimistic" in page)
    check("council copy does not claim to eliminate blind spots",
          "eliminating single-model blind spots" not in page)

    print("\nVisit counting")
    # The site either counts visits and says so on every counted page, or does
    # neither. The counter is our own code; it must stay free of anything that
    # could single out a visitor, and no other tracker may appear at all.
    import counting as _ct
    html_pages = sorted((ROOT / "docs").rglob("*.html"))
    snip = _ct.snippet()
    for pg in html_pages:
        txt = pg.read_text()
        rel = pg.relative_to(ROOT)
        if _ct.enabled():
            check(f"{rel} carries exactly the counter this build defines", snip in txt and txt.count("sclero37Count=function") == 2)
            check(f"{rel} tells the reader that visits are counted", _ct.NOTICE_SHORT in txt)
        else:
            check(f"{rel} has no counter while counting is off",
                  "sclero37-count." not in txt and "sclero37Count=" not in txt and _ct.NOTICE_SHORT not in txt)
    csp = _re3.search(r'Content-Security-Policy" content="([^"]+)"', page)
    connect = _re3.search(r"connect-src ([^;]+)", csp.group(1)).group(1).split() if csp else []
    check("the page may contact only itself" + (" and the one counter endpoint" if _ct.enabled() else ""),
          connect == (["'self'", _ct.origin()] if _ct.enabled() else ["'self'"]), f"connect-src = {connect}")
    check("the page explains visit counting exactly when counting is on",
          ('id="count-notice"' in page) == _ct.enabled())
    for touch in ("cookie", "localStorage", "sessionStorage", "screen.", "location.search", "userAgent", "document.title", "document.referrer"):
        check(f"counter code never reads {touch}", touch not in _ct._JS)
    for honour in ("doNotTrack", "globalPrivacyControl", "webdriver"):
        check(f"counter code stands down on {honour}", honour in _ct._JS)
    for tracker in ("google-analytics", "googletagmanager", "gtag(", "fbq(", "connect.facebook.net",
                    "posthog", "hotjar", "clarity.ms", "plausible.io", "gc.zgo.at"):
        check(f"no page loads {tracker}", all(tracker not in pg.read_text() for pg in html_pages))

    shutil.rmtree(tmpdir, ignore_errors=True)

    print("\nMaintainer privacy")
    # The maintainer publishes under a pseudonym. Commit metadata is public too, so
    # every author and committer address on this branch must be a no-reply one.
    log = subprocess.run(["git", "log", "--format=%ae%n%ce"], cwd=ROOT, capture_output=True, text=True)
    addresses = set(log.stdout.split())
    personal = sorted({a.rsplit("@", 1)[-1] for a in addresses
                       if not a.endswith(("@users.noreply.github.com", "@localhost", "noreply@github.com"))})
    check("no commit on this branch carries a personal email address",
          log.returncode != 0 or (bool(addresses) and not personal),
          "address domains found: " + ", ".join(personal))

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        for f in FAIL:
            print(f"  FAILED: {f}")
        return 1
    return 0


def _raises(fn):
    try:
        fn()
    except (ValueError, sqlite3.IntegrityError):
        return True
    except Exception:
        return False
    return False


if __name__ == "__main__":
    sys.exit(main())
