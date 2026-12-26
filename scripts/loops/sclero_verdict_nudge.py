#!/usr/bin/env python3
"""Loop 6: sclero-verdict-nudge — Friday digest of 5 oldest high-citation unverified papers & open conflicts (self-pauses after 3 idle weeks)."""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
DB = ROOT / "db" / "research.sqlite"
if not DB.is_file():
    sys.exit(0)

state_file = ROOT / "state" / "verdict_nudge.json"
state_file.parent.mkdir(parents=True, exist_ok=True)
st = json.loads(state_file.read_text()) if state_file.is_file() else {"last_verdicts": -1, "idle_weeks": 0}

c = sqlite3.connect(str(DB))
try:
    verdicts = c.execute("select count(*) from verdict").fetchone()[0]
    pending_hr = c.execute(
        """select d.pmid, d.title,
                  cast(coalesce(json_extract(d.metadata,'$.citedByCount'),0) as integer) as cites,
                  (select count(*) from model_reviews mr where mr.doc=d.id) as n_rev
           from docs d join queue q on d.id=q.doc
           where q.status='human review'
             and d.id not in (select doc from verdict)
           order by cites desc, d.id asc
           limit 5"""
    ).fetchall()
    open_conflicts = c.execute(
        """select g.id, d.pmid, g.field_name, g.provider_a, g.value_a, g.provider_b, g.value_b
           from disagreements g join docs d on d.id=g.doc
           where g.status='open' order by g.id asc limit 5"""
    ).fetchall()
finally:
    c.close()

if not pending_hr and not open_conflicts:
    sys.exit(0)

if verdicts == st.get("last_verdicts"):
    idle_weeks = int(st.get("idle_weeks") or 0) + 1
else:
    idle_weeks = 0

state_file.write_text(json.dumps({"last_verdicts": verdicts, "idle_weeks": idle_weeks}, indent=2))

# Self-silence after 3 consecutive idle weeks so it never nags
if idle_weeks > 3:
    sys.exit(0)

print(f"SCLERO37 Friday Human Adjudication Digest (verdicts recorded: {verdicts})")
if open_conflicts:
    print("\nOpen Inter-Model Conflicts (resolve via `python3 engine.py resolve-conflict <ID> --resolution ... --reviewer Gustoking`):")
    for cid, pmid, field, pa, va, pb, vb in open_conflicts:
        print(f"- Conflict #{cid} · PMID {pmid} · {field}: {pa}='{va}' vs {pb}='{vb}'")

if pending_hr:
    print("\nTop 5 Unadjudicated Studies (record via `python3 engine.py verdict <PMID> --reviewer Gustoking --decision ... --status ...`):")
    for pmid, title, cites, n_rev in pending_hr:
        print(f"- PMID {pmid} ({cites} cites, {n_rev} AI pass): {title[:95]}")
