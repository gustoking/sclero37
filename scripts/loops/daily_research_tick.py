#!/usr/bin/env python3
"""Daily SCLERO37 research tick.

DESIGN DECISION, stated because it is contestable:
This loop MONITORS and VERIFIES. It does not ingest new papers.

The temptation is to have it sweep Europe PMC nightly so there is "a new finding
every day". That would be motion, not progress. The project's measured
bottleneck is adjudication (0 of 20 claims carry clinician sign-off), not
acquisition. Ingesting five more unreviewed papers a night makes that ratio
worse while looking like productivity, and an agent loop told to produce a
finding daily will produce one daily whether or not there is anything there.

So this runs as a script, not an agent: it cannot invent significance. It reports
counts, status changes and integrity failures. It prints NOTHING on a quiet day,
which the runner records as a silent tick.

The one research-advancing action it does take is refreshing retraction status
on stored PMIDs. That is pure verification: it can only remove false confidence,
never add an unverified claim, so it is safe to run unattended.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
DB = ROOT / "db" / "research.sqlite"
STATE = ROOT / "state" / "daily_tick.json"

if not DB.is_file():
    sys.exit(0)

sys.path.insert(0, str(ROOT))
try:
    import governance as gov
except Exception as e:  # pragma: no cover - import guard
    print(f"SCLERO37 daily tick could not import governance.py: {e}")
    sys.exit(1)

import sqlite3

lines = []
loud = False


def snapshot():
    c = sqlite3.connect(str(DB))
    try:
        q = lambda s: c.execute(s).fetchone()[0]  # noqa: E731
        snap = {
            "docs": q("select count(*) from docs"),
            "claims": q("select count(*) from claims"),
            "verdicts": q("select count(*) from verdict"),
            "open_conflicts": q("select count(*) from disagreements where status='open'"),
            "model_reviews": q("select count(*) from model_reviews"),
            "retracted": q(
                "select count(*) from docs where coalesce(json_extract(metadata,'$.retracted'),0) in (1,'true')"
            ),
            "tm_interactions": q("select count(*) from tm_interactions")
            if c.execute(
                "select count(*) from sqlite_master where type='table' and name='tm_interactions'"
            ).fetchone()[0] else 0,
        }
    finally:
        c.close()
    return snap


def main():
    global loud
    prev = {}
    if STATE.is_file():
        try:
            prev = json.loads(STATE.read_text())
        except Exception:
            prev = {}

    # 1. Integrity first. A broken chain outranks everything else here.
    c = gov.connect(str(DB))
    try:
        chain = gov.verify_chain(c)
        summary, _rows = gov.provenance_summary(c)
        regs = gov.registration_report(c)
    finally:
        c.close()

    if not chain["intact"]:
        loud = True
        lines.append("GOVERNANCE CHAIN BROKEN - an entry was edited or deleted after it was written:")
        for p in chain["problems"][:5]:
            lines.append(f"  - {p}")
        lines.append("  Investigate before trusting anything dated after the first break.")

    # 2. Verification work that can only reduce false confidence, never add claims.
    retraction_note = None
    try:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "engine.py"), "retractions"],
            capture_output=True, text=True, cwd=str(ROOT), timeout=420)
        if proc.returncode != 0:
            retraction_note = f"retraction refresh exited {proc.returncode}"
    except subprocess.TimeoutExpired:
        retraction_note = "retraction refresh timed out"
    except Exception as e:
        retraction_note = f"retraction refresh failed: {type(e).__name__}"

    snap = snapshot()

    # 3. A newly flagged retraction is always worth saying out loud.
    if prev and snap["retracted"] > prev.get("retracted", 0):
        loud = True
        delta = snap["retracted"] - prev["retracted"]
        lines.append(f"RETRACTION FLAGGED: {delta} stored paper(s) newly marked retracted or errata'd.")
        lines.append("  Any claim resting on them must be withdrawn, not quietly corrected.")

    # 4. Deltas worth reporting at all.
    watch = ("verdicts", "open_conflicts", "claims", "docs", "model_reviews")
    deltas = {k: snap[k] - prev.get(k, snap[k]) for k in watch} if prev else {}
    moved = {k: v for k, v in deltas.items() if v}

    if moved:
        lines.append("Changed since the last tick: " + ", ".join(
            f"{k} {v:+d}" for k, v in sorted(moved.items())))

    # 5. The number that actually governs this project's credibility.
    if snap["claims"] and snap["verdicts"] == 0:
        if not prev or prev.get("verdicts", 0) != 0:
            loud = True
        lines.append(
            f"Adjudication: 0 of {snap['claims']} claims have a recorded human verdict. "
            "Every rendered claim remains an UNVERIFIED AI DRAFT."
        )

    if snap["open_conflicts"]:
        lines.append(
            f"Open inter-model conflicts: {snap['open_conflicts']} "
            "(resolve with: python3 engine.py resolve-conflict <ID> --resolution ... --reviewer ...)"
        )

    # 6. Provenance gaps, reported as gaps.
    gaps = [k for k, v in summary["by_link"].items() if v < summary["claims"]]
    if gaps:
        lines.append(f"Provenance gaps across {summary['claims']} claims: {', '.join(gaps)}")
    if summary["claims"] and summary["cost_known"] == 0:
        lines.append("Cost in money is still unknown for every claim (no model_prices.json entries).")

    # 7. Registration: silence here would be the dishonest option.
    if not any(r[3] == "registered" for r in regs):
        lines.append("Prospective registrations held: 0. Nothing is registered anywhere.")

    # 8. Keep the published, externally checkable copy current.
    try:
        subprocess.run(
            [sys.executable, str(ROOT / "governance.py"), "export"],
            capture_output=True, text=True, cwd=str(ROOT), timeout=120, check=True)
    except Exception as e:
        lines.append(f"Could not refresh docs/governance.json: {type(e).__name__}")
        loud = True

    if retraction_note:
        lines.append(f"Note: {retraction_note}")

    STATE.parent.mkdir(parents=True, exist_ok=True)
    snap["last_run"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    STATE.write_text(json.dumps(snap, indent=2) + "\n")

    # A quiet day is a legitimate result. Say nothing and let it be a silent tick.
    # The standing facts (0 verdicts, 0 registrations) are only worth repeating
    # when something moved, or weekly, so the loop does not become wallpaper.
    weekday = datetime.now(timezone.utc).strftime("%a")
    routine_only = not loud and not moved
    if routine_only and weekday != "Mon":
        return 0

    if not lines:
        return 0

    print(f"SCLERO37 daily research tick - {snap['last_run']}")
    print(f"docs={snap['docs']} claims={snap['claims']} verdicts={snap['verdicts']} "
          f"reviews={snap['model_reviews']} open_conflicts={snap['open_conflicts']}")
    print()
    for ln in lines:
        print(ln)

    if not loud:
        print()
        print("Counts moved but nothing needs action today."
              if moved else
              "Nothing moved; this is the Monday standing summary.")
        print(json.dumps({"wakeAgent": False}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
