#!/usr/bin/env python3
"""SCLERO37 known-issues register for a multi-agent system.

Several agents work this repository: Claude instances, gemini/antigravity,
GPT-6.3-Astra via codex, Grok. None of them share memory. A defect one agent
finds and reasons through is, to the next agent, invisible, and the next agent
will walk into it.

This register exists so that does not happen. Each entry records what broke,
WHERE it bit, how it was fixed, and - the part that actually transfers - the
generalised failure CLASS and the lesson. An agent reading the class list can
avoid the whole family of errors, not just the instance.

Two delivery routes, because a markdown file nobody opens is not a control:

  1. `engine.py bundle` injects the open, agent-relevant entries into every
     evidence packet, so a reviewing agent sees the warnings it needs without
     having to know this file exists.
  2. `issues.py brief` prints the agent-facing briefing for a prompt or handover.

Every add and resolve is appended to the governance audit chain, so the register
cannot be quietly edited after the fact.
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = str(ROOT / "db" / "research.sqlite")

# The generalised failure modes. The class is the transferable part: an agent
# that understands the class avoids instances nobody has catalogued yet.
CLASSES = {
    "measurement_contamination":
        "The measuring instrument can see the thing it is measuring. Agreement between "
        "two reviewers where reviewer 2 was shown reviewer 1's answer; a test that reads "
        "the value it is meant to derive independently. Always IMPROVES the metric, which "
        "is why it survives review.",
    "unsatisfiable_gate":
        "A threshold that cannot be met by construction, so it fails forever and is "
        "eventually ignored. Check whether passing is even possible before trusting a "
        "failing gate, and before relaxing it.",
    "silent_drop":
        "Data discarded with no record: an UPDATE matching zero rows, a list slice that "
        "ignores a third element, an exception swallowed. Nothing errors, so nothing is "
        "noticed. Count what went in and what came out.",
    "hardcoded_expectation":
        "A test pinned to a literal that encoded buggy behaviour, so fixing the bug breaks "
        "the test. When a test fails right after a correctness fix, suspect the test.",
    "honest_null_as_failure":
        "A deliberate 'unknown' (NULL cost, 'insufficient' verdict, 'no range supplied') "
        "treated as a defect or coerced to a number. Preserve the distinction between "
        "unknown and zero.",
    "stale_artifact":
        "A cache, seed or build output serving old state while the source looks correct: "
        "__pycache__, a re-seeder overwriting status, a service worker holding an old shell.",
    "path_or_asset_missing":
        "A referenced file that is not where the reference says, failing without a visible "
        "error. Absolute paths in a site served from a subdirectory; assets never copied "
        "into the published tree.",
    "policy_self_disable":
        "Adding a stronger rule silently switches off a weaker one, net reducing protection. "
        "Classic in Content-Security-Policy: one hash disables 'unsafe-inline'.",
    "extraction_bias":
        "A model systematically answering in the direction the project hopes for, rather "
        "than at random. Shows as near-total disagreement on judgement fields alongside "
        "perfect agreement on factual ones.",
    "over_correction":
        "A fix that removes legitimate signal along with the defect. Strip the contaminating "
        "field, not the whole context.",
    "unverifiable_claim":
        "A property asserted that an outside reader cannot check: a hash chain only we hold, "
        "a validation only we ran.",
    "blocking_gap":
        "A missing input that caps the value of everything downstream, where adding more "
        "upstream work makes the ratio worse rather than better.",
    "process_order":
        "The work was done in an order that forecloses an option, such as extracting data "
        "before registering the protocol that permits registration.",
    "known_limit":
        "A real, measured constraint that is not a bug and must not be engineered around: "
        "record it, enforce it, and state it.",
}

SEVERITIES = ("critical", "high", "medium", "low", "info")
STATUSES = ("open", "fixed", "enforced", "accepted", "wontfix")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(file=DB):
    c = sqlite3.connect(file)
    c.executescript("""
    create table if not exists known_issues(
        slug text primary key,
        title text not null,
        failure_class text not null,
        severity text not null,
        status text not null,
        component text not null,
        discovered text not null,
        symptom text not null,
        root_cause text not null,
        fix text,
        lesson text not null,
        agent_facing integer not null default 0,
        commit_ref text,
        updated text not null
    );
    """)
    c.commit()
    return c


# agent_facing=1 means: inject into every evidence bundle. Reserve it for things
# a reviewing agent must know to do its own task correctly.
SEED = [
    dict(slug="bundle-leaks-prior-reviews",
         title="Evidence bundle handed an independent reviewer the other model's conclusions",
         failure_class="measurement_contamination", severity="critical", status="fixed",
         component="engine.py bundle_paper", discovered="2026-12-26", agent_facing=1,
         symptom="`engine.py bundle` returned `existing_reviews` containing other models' full role "
                 "outputs, including their verdict_signal, to any agent asking for a packet. "
                 "AGENT-PROTOCOL.md documented this as a feature.",
         root_cause="One bundle shape served two different jobs. An adversarial critic SHOULD see prior "
                    "drafts; an independent reviewer 2, whose agreement with reviewer 1 is the measured "
                    "quantity, must not.",
         fix="bundle_paper takes for_pass; full/reader/reassessment withhold existing_reviews and say so "
             "in an `independence` block. adversarial_critic still receives them and is excluded from "
             "the kappa pairing anyway. Default is the safe one.",
         lesson="Before trusting any agreement number, ask what reviewer 2 could see. Contamination "
                "raises the metric, so it never looks like a bug."),

    dict(slug="agreement-pairs-critic-as-rater",
         title="Cohen's kappa was computed between a full extraction and an adversarial critic",
         failure_class="unsatisfiable_gate", severity="critical", status="fixed",
         component="engine.py compute_dual_agreement", discovered="2026-12-26", agent_facing=1,
         symptom="Headline kappa sat at -0.065 with 0/7 agreement on verdict_signal and the >=0.60 gate "
                 "never passed.",
         root_cause="Pairing took distinct[0] and distinct[1] regardless of pass_kind. A critic is "
                    "instructed to disagree, so agreement between it and the reader scores the design, "
                    "not the reliability. Passing was impossible by construction.",
         fix="Kappa pairs same-pass-kind reviews from distinct providers. The full-versus-critic "
             "comparison is retained as the optimism gradient, the statistic it actually supports.",
         lesson="A gate that has never passed is as suspect as a gate that always passes. Check whether "
                "the threshold is reachable before concluding the system is failing it."),

    dict(slug="agreement-drops-third-reviewer",
         title="A third reviewer on the same paper was silently ignored",
         failure_class="silent_drop", severity="high", status="fixed",
         component="engine.py compute_dual_agreement", discovered="2026-12-26", agent_facing=0,
         symptom="Adding a third provider to a paper changed nothing in the agreement output.",
         root_cause="`ra, rb = distinct[0], distinct[1]` discarded everything after the second reviewer "
                    "with no record.",
         fix="Extra same-kind reviews are reported in `unused_extra_reviews`; papers with no like-for-like "
             "pair are listed in `cross_kind_only_papers` with the reason.",
         lesson="When a pipeline takes the first N of something, make it say what it did not take."),

    dict(slug="gemini-overclaims-supports-incremental",
         title="gemini/antigravity systematically over-claims support for the review question",
         failure_class="extraction_bias", severity="critical", status="open",
         component="model_reviews provider=circlebot-oauth", discovered="2026-12-26", agent_facing=1,
         symptom="Across 6 papers independently re-extracted by GPT-6.3-Astra: perfect agreement on "
                 "study_design (6/6) and tripod_grade (6/6), ZERO agreement on verdict_signal (0/6). "
                 "Gemini returned supports_incremental on 4 and association_only on 2; Astra returned "
                 "insufficient on all 6. Four of the six are treatment studies that never test whether "
                 "serial nailfold capillaroscopy adds predictive value beyond prior ulcer history.",
         root_cause="Not established. The clearest instance is PMID 41501497 (CASTLE CD19 CAR-T basket "
                    "trial): gemini recorded serial_nvc=0 and baseline_ulcer_adjusted=0 in its own "
                    "extraction and still concluded supports_incremental, which is internally "
                    "contradictory rather than a judgement call. On PMID 27111549, the one paper that "
                    "genuinely tests nailfold prediction, gemini's association_only is arguably closer "
                    "than Astra's insufficient, so the bias is directional rather than general.",
         fix=None,
         lesson="If a paper does not test the review question, the correct verdict_signal is "
                "'insufficient'. A treatment trial showing a drug works is not evidence about "
                "incremental predictive value. Check your own extracted fields for contradiction "
                "before settling a verdict: serial_nvc=0 cannot support supports_incremental."),

    dict(slug="evals-hardcoded-dual-7",
         title="Two evals pinned dual_reviewed_papers to a count produced by the broken pairing",
         failure_class="hardcoded_expectation", severity="medium", status="fixed",
         component="evals.py", discovered="2026-12-26", agent_facing=0,
         symptom="Fixing the kappa pairing dropped the eval score from 1.0 to 0.931.",
         root_cause="`dual_reviewed_papers >= 7` and a synthetic fixture pairing a full pass against an "
                    "adversarial critic both encoded the defect as the expectation.",
         fix="Fixture rebuilt as two full passes from distinct providers; counts corrected to 6; a new "
             "eval asserts a full-versus-critic pair is excluded from kappa.",
         lesson="When a test fails immediately after a correctness fix, suspect the test before "
                "reverting the fix. Correct the expectation, never relax it to green."),

    dict(slug="cost-check-rejected-reported-usage",
         title="Provenance audit treated provider-metered token counts as a gap",
         failure_class="honest_null_as_failure", severity="medium", status="fixed",
         component="governance.py audit_provenance", discovered="2026-12-26", agent_facing=0,
         symptom="cost_accounting fell to 13/25 exactly when the first provider-metered reviews landed.",
         root_cause="The check allowed a null cost only when usage_source was 'estimated' or 'unpriced', "
                    "so 'reported' with no price table entry was scored as missing.",
         fix="Any recorded usage_source satisfies the check. A silent 0.00 with no source still fails.",
         lesson="Better data should never score worse. If a metric drops when quality improves, the "
                "metric is wrong."),

    dict(slug="astra-script-overstripped-comparator",
         title="Independence guard also removed legitimate comparator context",
         failure_class="over_correction", severity="low", status="fixed",
         component="scripts/astra_review.py", discovered="2026-12-26", agent_facing=0,
         symptom="Astra ran its Synthesis role without the prior_comparator excerpt.",
         root_cause="The guard stripped both existing_reviews and prior_comparator. Only the former "
                    "carries another model's conclusion; prior_comparator is a SOURCE EXCERPT from a "
                    "different paper, supplied for the Synthesis role.",
         fix="Strip existing_reviews only, now handled in bundle_paper itself.",
         lesson="Remove the contaminating field, not the surrounding context. Know which is which "
                "before stripping."),

    dict(slug="pycache-serves-sabotaged-bytecode",
         title="__pycache__ served edited bytecode after a same-length, same-second restore",
         failure_class="stale_artifact", severity="medium", status="accepted",
         component="python runtime", discovered="2026-12-26", agent_facing=0,
         symptom="After restoring tradmed.py from backup, the gate kept failing on correct source. "
                 "diff against the backup showed the file was identical.",
         root_cause="The sabotage changed '0.60' to '0.20': same byte length. The restore landed within "
                    "the same clock second, so the cached .pyc's recorded size and mtime still matched "
                    "and Python considered it valid.",
         fix="rm -rf __pycache__ before re-verifying any restore.",
         lesson="If a restore looks impossible, clear the bytecode cache before debugging the code. "
                "Equal-length edits defeat mtime-plus-size cache validation."),

    dict(slug="structures-seeder-resets-status",
         title="Re-seeding reset completed research cards back to pending",
         failure_class="stale_artifact", severity="high", status="fixed",
         component="structures.py", discovered="2026-12-26", agent_facing=0,
         symptom="The AlphaGenome card showed 'Needs API Key' for work already completed.",
         root_cause="The seeder's ON CONFLICT clause overwrote `status` unconditionally on every re-seed.",
         fix="status is preserved when the stored value is 'live_ready'.",
         lesson="A seeder must be idempotent with respect to state that work has advanced. Never let a "
                "re-seed walk progress backwards."),

    dict(slug="genomics-updates-nonexistent-slug",
         title="A status UPDATE targeted a slug that does not exist and silently did nothing",
         failure_class="silent_drop", severity="high", status="fixed",
         component="genomics.py", discovered="2026-12-26", agent_facing=0,
         symptom="Completed AlphaGenome work never appeared, with no error anywhere.",
         root_cause="The UPDATE named 'alphagenome-regulatory-variants' while the seeded row was "
                    "'alphagenome-noncoding-gwas'. Zero rows matched; SQL reports that as success.",
         fix="Both slugs are targeted.",
         lesson="An UPDATE matching zero rows is not an error in SQL. Check rowcount, or the change "
                "silently never happened."),

    dict(slug="cocrystal-absolute-paths-404",
         title="All six 3D co-crystal structures failed to load, showing a blank viewer",
         failure_class="path_or_asset_missing", severity="high", status="fixed",
         component="breakthroughs.py, docs/structures", discovered="2026-12-26", agent_facing=0,
         symptom="Every 3D structure button produced an empty canvas with no message.",
         root_cause="Paths were absolute ('/structures/pdb/X.pdb') on a site served from a subdirectory, "
                    "and the PDB files had never been copied into docs/. The loader checked neither the "
                    "HTTP status nor the file contents.",
         fix="Relative paths, files published, loader validates status and PDB content and shows the error.",
         lesson="A fetch that is never status-checked fails invisibly. On GitHub Pages a leading slash "
                "resolves to the domain root, not the project root."),

    dict(slug="csp-style-hash-disables-unsafe-inline",
         title="Adding a style hash to the CSP silently disabled every inline style attribute",
         failure_class="policy_self_disable", severity="high", status="fixed",
         component="workbench.py inject_csp", discovered="2026-12-26", agent_facing=0,
         symptom="Layout broke under the generated Content-Security-Policy.",
         root_cause="CSP hashes cover <style> elements only, and the presence of any hash in style-src "
                    "switches off 'unsafe-inline', which style attributes require.",
         fix="style-src 'self' 'unsafe-inline', documented; script-src stays hash-locked.",
         lesson="In CSP, a stronger directive can switch a weaker one off and reduce net protection. "
                "Test the policy, do not reason about it."),

    dict(slug="csp-worker-src-blob-without-self",
         title="worker-src blob: without 'self' would have killed the service worker",
         failure_class="policy_self_disable", severity="high", status="fixed",
         component="workbench.py inject_csp", discovered="2026-12-26", agent_facing=0,
         symptom="Caught before release: offline support would have silently stopped working.",
         root_cause="Listing only blob: in worker-src excludes same-origin workers, which the service "
                    "worker is.",
         fix="worker-src 'self' blob:",
         lesson="Adding a source to a CSP directive replaces the default rather than extending it."),

    dict(slug="sw-never-precached-shell",
         title="The service worker never cached the page, so the first offline visit failed",
         failure_class="path_or_asset_missing", severity="medium", status="fixed",
         component="workbench.py service worker", discovered="2026-12-26", agent_facing=0,
         symptom="Offline mode failed for anyone who had not already loaded a cached asset.",
         root_cause="Install precached assets but not './' itself, and there was no navigate fallback.",
         fix="Precache './' and the 3D engine on install; navigate requests fall back to the shell.",
         lesson="Verify offline behaviour from a cold cache, not after a warm session."),

    dict(slug="audit-chain-locally-rebuildable",
         title="The governance hash chain can be rebuilt wholesale by anyone with write access",
         failure_class="unverifiable_claim", severity="medium", status="open",
         component="governance.py audit_chain", discovered="2026-12-26", agent_facing=0,
         symptom="Tamper evidence detects edits and deletions, but not a full rebuild and re-export.",
         root_cause="The chain's head is published by the same party that writes it. Nothing outside "
                    "our control commits to it.",
         fix=None,
         lesson="Tamper EVIDENCE is not immutability. Until the head hash is anchored somewhere we do "
                "not control, say 'quiet revision is detectable', never 'the record cannot be changed'."),

    dict(slug="no-clinician-signoff",
         title="No claim in the project has qualified clinician adjudication",
         failure_class="blocking_gap", severity="critical", status="open",
         component="verdict table", discovered="2026-12-26", agent_facing=1,
         symptom="0 of 25 claims have a recorded human verdict.",
         root_cause="Tier 2 sign-off requires a rheumatologist or methodologist and none has been engaged.",
         fix=None,
         lesson="Every rendered claim is an UNVERIFIED AI DRAFT and must be labelled as one. Adding more "
                "extractions makes this ratio worse, not better: acquisition is not the bottleneck. "
                "Do not describe any finding as validated, confirmed or established."),

    dict(slug="nvc-model-internal-validation-only",
         title="The nailfold prediction model has never been externally validated",
         failure_class="blocking_gap", severity="critical", status="open",
         component="prediction model claims", discovered="2026-12-26", agent_facing=1,
         symptom="AUC 0.738 apparent, falling to 0.633 on internal correction. No external cohort.",
         root_cause="No access to an independent cohort.",
         fix=None,
         lesson="TRIPOD+AI requires external validation to be reported. Never call this model validated. "
                "Quote both AUCs together; the corrected figure is the honest one."),

    dict(slug="tm-pattern-reliability-below-threshold",
         title="Traditional pattern diagnosis cannot meet this project's agreement threshold",
         failure_class="known_limit", severity="high", status="enforced",
         component="tradmed.py record_pattern", discovered="2026-12-26", agent_facing=1,
         symptom="Published inter-rater agreement for pattern diagnosis: median kappa 0.26 across 38 "
                 "practitioners, mean 0.34 across a review, 0.370 non-significant for pulse diagnosis, "
                 "best case 0.56 with CI 0.25-0.81. PROTOCOL.md requires >=0.60.",
         root_cause="Not a defect. Pattern diagnosis is genuinely that variable between practitioners.",
         fix="record_pattern refuses to mark a pattern analysis-ready without SSc-specific reliability "
             "clearing 0.60, and records which statistic was used, since kappa's suitability here is "
             "itself disputed in favour of Gwet's AC1/AC2.",
         lesson="Traditional medicine PATTERN data is hypothesis-generating only and must never be used "
                "as a predictor variable. The compound and safety layers are unaffected by this limit."),

    dict(slug="prospero-ineligible-current-review",
         title="The nailfold review can no longer be prospectively registered",
         failure_class="process_order", severity="high", status="open",
         component="review process", discovered="2026-12-26", agent_facing=1,
         symptom="PROSPERO refuses any review whose data extraction has begun; study_metrics is populated.",
         root_cause="Extraction started before registration was considered.",
         fix=None,
         lesson="Register the protocol BEFORE extracting anything. For any new review question, "
                "registration is the first step, not a write-up step. Do not backdate a registration."),
]


def add_issue(c, log=True, **kw):
    if kw["failure_class"] not in CLASSES:
        raise ValueError(f"unknown failure_class {kw['failure_class']!r}; expected one of {sorted(CLASSES)}")
    if kw["severity"] not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}")
    if kw["status"] not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if kw["status"] in ("fixed", "enforced") and not kw.get("fix"):
        raise ValueError(f"{kw['slug']}: status {kw['status']} requires a fix description")
    c.execute(
        """insert into known_issues(slug,title,failure_class,severity,status,component,discovered,
                                    symptom,root_cause,fix,lesson,agent_facing,commit_ref,updated)
           values(:slug,:title,:failure_class,:severity,:status,:component,:discovered,
                  :symptom,:root_cause,:fix,:lesson,:agent_facing,:commit_ref,:updated)
           on conflict(slug) do update set
             title=excluded.title, failure_class=excluded.failure_class,
             severity=excluded.severity, status=excluded.status, component=excluded.component,
             symptom=excluded.symptom, root_cause=excluded.root_cause, fix=excluded.fix,
             lesson=excluded.lesson, agent_facing=excluded.agent_facing,
             commit_ref=excluded.commit_ref, updated=excluded.updated""",
        {**{"fix": None, "commit_ref": None, "agent_facing": 0}, **kw, "updated": _now()},
    )
    c.commit()
    if log:
        try:
            import governance as gov
            g = gov.connect(DB)
            try:
                gov.append_entry(g, "gate_result", "issues.py",
                                 {"slug": kw["slug"], "class": kw["failure_class"],
                                  "severity": kw["severity"], "status": kw["status"]})
            finally:
                g.close()
        except Exception:
            pass


def seed(c):
    for row in SEED:
        add_issue(c, log=False, **row)
    return len(SEED)


def agent_brief(c, limit=None):
    """The warnings a reviewing agent needs, in the order it needs them."""
    rows = c.execute(
        """select slug,title,severity,status,failure_class,lesson from known_issues
            where agent_facing=1 and status in ('open','enforced','fixed')
         order by case severity when 'critical' then 0 when 'high' then 1
                                when 'medium' then 2 when 'low' then 3 else 4 end, slug"""
    ).fetchall()
    return rows[:limit] if limit else rows


def bundle_notes(c):
    """Compact form injected into every evidence bundle."""
    return [
        {"issue": slug, "severity": sev, "status": status, "instruction": lesson}
        for slug, _title, sev, status, _cls, lesson in agent_brief(c)
    ]


def export(c, out):
    rows = c.execute(
        """select slug,title,failure_class,severity,status,component,discovered,symptom,
                  root_cause,fix,lesson,agent_facing,commit_ref,updated
             from known_issues order by discovered desc, slug"""
    ).fetchall()
    cols = ["slug", "title", "failure_class", "severity", "status", "component", "discovered",
            "symptom", "root_cause", "fix", "lesson", "agent_facing", "commit_ref", "updated"]
    data = {
        "generated": _now(),
        "purpose": "Known defects and limits of the SCLERO37 workbench, for the agents that work it.",
        "failure_classes": CLASSES,
        "counts": {},
        "issues": [dict(zip(cols, r)) for r in rows],
    }
    for r in data["issues"]:
        k = f"{r['status']}"
        data["counts"][k] = data["counts"].get(k, 0) + 1
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(rows)


def cmd_seed(c, _):
    n = seed(c)
    print(f"{n} issues in the register.")
    return 0


def cmd_list(c, args):
    sql = """select slug,severity,status,failure_class,title from known_issues"""
    where, params = [], []
    if args.status:
        where.append("status=?"); params.append(args.status)
    if args.severity:
        where.append("severity=?"); params.append(args.severity)
    if args.agent_facing:
        where.append("agent_facing=1")
    if where:
        sql += " where " + " and ".join(where)
    sql += (" order by case severity when 'critical' then 0 when 'high' then 1 "
            "when 'medium' then 2 when 'low' then 3 else 4 end, slug")
    rows = c.execute(sql, params).fetchall()
    if not rows:
        print("No issues match.")
        return 0
    for slug, sev, status, cls, title in rows:
        flag = " [AGENT]" if c.execute(
            "select agent_facing from known_issues where slug=?", (slug,)).fetchone()[0] else ""
        print(f"{sev.upper():9s} {status:9s} {slug}{flag}")
        print(f"          {title}")
        print(f"          class: {cls}")
    print(f"\n{len(rows)} issues")
    return 0


def cmd_show(c, args):
    r = c.execute(
        """select slug,title,failure_class,severity,status,component,discovered,symptom,
                  root_cause,fix,lesson,agent_facing,commit_ref from known_issues where slug=?""",
        (args.slug,)).fetchone()
    if not r:
        print(f"No issue {args.slug!r}")
        return 1
    (slug, title, cls, sev, status, comp, disc, symptom, cause, fix, lesson, af, ref) = r
    print(f"{slug}  [{sev.upper()} / {status}]")
    print(f"  {title}\n")
    print(f"  class      : {cls}")
    print(f"               {CLASSES[cls]}\n")
    print(f"  component  : {comp}")
    print(f"  discovered : {disc}")
    if ref:
        print(f"  commit     : {ref}")
    print(f"  agent-facing: {'yes - injected into every evidence bundle' if af else 'no'}\n")
    print(f"  SYMPTOM\n    {symptom}\n")
    print(f"  ROOT CAUSE\n    {cause}\n")
    if fix:
        print(f"  FIX\n    {fix}\n")
    print(f"  LESSON\n    {lesson}")
    return 0


def cmd_brief(c, args):
    rows = agent_brief(c)
    if args.json:
        print(json.dumps(bundle_notes(c), indent=2))
        return 0
    print("SCLERO37 agent briefing - known issues you must account for\n")
    print("Read these before extracting, reviewing or rendering anything. They are")
    print("not suggestions: each one has already caused a wrong result in this repo.\n")
    for i, (slug, title, sev, status, cls, lesson) in enumerate(rows, 1):
        print(f"{i}. [{sev.upper()}] {title}")
        print(f"   ({slug}, class: {cls}, status: {status})")
        print(f"   -> {lesson}\n")
    print(f"{len(rows)} agent-facing issues. Full register: python3 issues.py list")
    return 0


def cmd_classes(_c, _args):
    print("Generalised failure classes. The class transfers; the instance does not.\n")
    for k, v in CLASSES.items():
        print(f"{k}\n  {v}\n")
    return 0


def cmd_export(c, args):
    n = export(c, args.out)
    print(f"Wrote {args.out} - {n} issues")
    return 0


def cmd_add(c, args):
    add_issue(c, slug=args.slug, title=args.title, failure_class=args.failure_class,
              severity=args.severity, status=args.status, component=args.component,
              discovered=args.discovered or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
              symptom=args.symptom, root_cause=args.root_cause, fix=args.fix,
              lesson=args.lesson, agent_facing=1 if args.agent_facing else 0,
              commit_ref=args.commit_ref)
    print(f"Recorded {args.slug} and appended to the audit chain.")
    return 0


def cmd_resolve(c, args):
    row = c.execute("select status from known_issues where slug=?", (args.slug,)).fetchone()
    if not row:
        print(f"No issue {args.slug!r}")
        return 1
    c.execute("update known_issues set status=?, fix=?, commit_ref=?, updated=? where slug=?",
              (args.status, args.fix, args.commit_ref, _now(), args.slug))
    c.commit()
    try:
        import governance as gov
        g = gov.connect(DB)
        try:
            gov.append_entry(g, "gate_result", "issues.py",
                             {"slug": args.slug, "from": row[0], "to": args.status})
        finally:
            g.close()
    except Exception:
        pass
    print(f"{args.slug}: {row[0]} -> {args.status}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--db", default=DB)
    sub = p.add_subparsers(dest="action", required=True)

    sub.add_parser("seed", help="Load or refresh the seeded register")
    sub.add_parser("classes", help="Print the generalised failure classes")

    pl = sub.add_parser("list", help="List issues")
    pl.add_argument("--status", choices=STATUSES)
    pl.add_argument("--severity", choices=SEVERITIES)
    pl.add_argument("--agent-facing", action="store_true")

    psh = sub.add_parser("show", help="Full detail for one issue")
    psh.add_argument("slug")

    pb = sub.add_parser("brief", help="Agent-facing briefing (also injected into every bundle)")
    pb.add_argument("--json", action="store_true")

    pe = sub.add_parser("export", help="Publish the register as JSON")
    pe.add_argument("--out", default=str(ROOT / "docs" / "known-issues.json"))

    pa = sub.add_parser("add", help="Record a new issue")
    for f in ("slug", "title", "component", "symptom", "root_cause", "lesson"):
        pa.add_argument(f"--{f.replace('_', '-')}", dest=f, required=True)
    pa.add_argument("--failure-class", dest="failure_class", required=True, choices=sorted(CLASSES))
    pa.add_argument("--severity", required=True, choices=SEVERITIES)
    pa.add_argument("--status", required=True, choices=STATUSES)
    pa.add_argument("--fix")
    pa.add_argument("--discovered")
    pa.add_argument("--commit-ref", dest="commit_ref")
    pa.add_argument("--agent-facing", action="store_true", dest="agent_facing")

    pr = sub.add_parser("resolve", help="Change an issue's status")
    pr.add_argument("slug")
    pr.add_argument("--status", required=True, choices=STATUSES)
    pr.add_argument("--fix")
    pr.add_argument("--commit-ref", dest="commit_ref")

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    c = connect(args.db)
    try:
        return {
            "seed": cmd_seed, "list": cmd_list, "show": cmd_show, "brief": cmd_brief,
            "classes": cmd_classes, "export": cmd_export, "add": cmd_add, "resolve": cmd_resolve,
        }[args.action](c, args)
    finally:
        c.close()


if __name__ == "__main__":
    sys.exit(main())
