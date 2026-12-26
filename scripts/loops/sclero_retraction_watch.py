#!/usr/bin/env python3
"""Loop 2: sclero-retraction-watch — weekly Europe PMC retraction/erratum delta watcher."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
if not ROOT.is_dir() or not (ROOT / "db" / "research.sqlite").is_file():
    sys.exit(0)

state_file = ROOT / "state" / "retraction_watch.json"
state_file.parent.mkdir(parents=True, exist_ok=True)
prev = json.loads(state_file.read_text()) if state_file.is_file() else {"flagged": {}}

res = subprocess.run(
    [sys.executable, "engine.py", "retractions"],
    cwd=str(ROOT),
    capture_output=True,
    text=True,
    timeout=180,
)
if res.returncode != 0:
    print(f"SCLERO37 retraction-watch error: {res.stderr.strip()}")
    sys.exit(1)

out = json.loads(res.stdout)
cur_flagged = {}
for item in out.get("flagged_items") or out.get("flagged") or []:
    if isinstance(item, dict) and item.get("pmid"):
        cur_flagged[str(item["pmid"])] = item

new_hits = {k: v for k, v in cur_flagged.items() if k not in (prev.get("flagged") or {})}
state_file.write_text(json.dumps({"flagged": cur_flagged}, indent=2))

if not new_hits:
    sys.exit(0)

print(f"SCLERO37 RETRACTION/ERRATUM ALERT: {len(new_hits)} new flagged PMID(s)")
for pmid, info in new_hits.items():
    print(f"- PMID {pmid}: {json.dumps(info)}")
