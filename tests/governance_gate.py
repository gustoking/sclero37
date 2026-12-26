#!/usr/bin/env python3
"""Gate for the research governance layer.

Checks that the provenance spine and the traditional-medicine layers behave as
claimed, including that their refusals actually refuse. A gate that has never
been seen to fail is a gate nobody has tested, so the tamper checks here
deliberately corrupt a throwaway copy of the database and require a failure.
"""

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

    shutil.rmtree(tmpdir, ignore_errors=True)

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
