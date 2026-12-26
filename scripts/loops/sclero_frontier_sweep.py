#!/usr/bin/env python3
"""Loop 4: sclero-frontier-sweep — backlog-gated capped Europe PMC delta sweep."""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
DB = ROOT / "db" / "research.sqlite"
if not DB.is_file():
    sys.exit(0)

c = sqlite3.connect(str(DB))
try:
    triage_n = c.execute("select count(*) from owner_triage").fetchone()[0]
    verdicts = c.execute("select count(*) from verdict").fetchone()[0]
    dual_n = c.execute(
        "select count(*) from (select doc from model_reviews group by doc having count(distinct provider) >= 2)"
    ).fetchone()[0]
    hr_queue = c.execute("select count(*) from queue where status='human review'").fetchone()[0]
    total_docs = c.execute("select count(*) from docs").fetchone()[0]
finally:
    c.close()

# Anti-backlog guardrail: pause sweeps while human-review queue is saturated or dual-model coverage lags
if hr_queue >= 25 or (dual_n < 5 and (verdicts + triage_n) == 0 and total_docs >= 200):
    sys.exit(0)

res = subprocess.run(
    [sys.executable, "engine.py", "sweep", "--per-track", "10", "--xml-limit", "3"],
    cwd=str(ROOT),
    capture_output=True,
    text=True,
    timeout=240,
)
if res.returncode != 0:
    print(f"SCLERO37 frontier-sweep failed: {res.stderr.strip()}")
    sys.exit(1)

lines = [ln for ln in res.stdout.splitlines() if ln.strip().startswith("{") or ln.strip().startswith("Track")]
# Check if any new_docs > 0
if '"new_docs": 0' in res.stdout:
    sys.exit(0)

print("SCLERO37 Frontier Sweep ingested new records:")
print("\n".join(lines[-12:]))
