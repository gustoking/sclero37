#!/usr/bin/env python3
"""Loop 5: sclero-data-layer-refresh — weekly FAERS ROR & trial-gaps delta monitor."""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
DB = ROOT / "db" / "research.sqlite"
if not DB.is_file():
    sys.exit(0)

snap_file = ROOT / "state" / "data_layer_snapshot.json"
snap_file.parent.mkdir(parents=True, exist_ok=True)
prev = json.loads(snap_file.read_text()) if snap_file.is_file() else None

for cmd in ([sys.executable, "engine.py", "faers-ror"], [sys.executable, "engine.py", "trial-gaps", "--limit", "60"]):
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        print(f"Data-layer refresh error ({' '.join(cmd)}): {r.stderr.strip()}")
        sys.exit(1)

c = sqlite3.connect(str(DB))
try:
    cur_ror = {
        f"{r[0]}|{r[1]}": r[2]
        for r in c.execute("select drug, endpoint, signal_flag from faers_ror").fetchall()
    }
    cur_trials = {
        r[0]: {"status": r[1], "has_results": r[2]}
        for r in c.execute("select nct_id, status, has_results from trial_audit").fetchall()
    }
finally:
    c.close()

cur = {"ror": cur_ror, "trials": cur_trials}
snap_file.write_text(json.dumps(cur, indent=2))

if not prev:
    sys.exit(0)

changes = []
for k, v in cur_ror.items():
    old_v = (prev.get("ror") or {}).get(k)
    if old_v and old_v != v:
        changes.append(f"FAERS ROR signal flipped: {k} ({old_v} -> {v})")
for nct, info in cur_trials.items():
    old_t = (prev.get("trials") or {}).get(nct)
    if old_t and old_t != info:
        changes.append(f"ClinicalTrial {nct} updated: {old_t} -> {info}")

if not changes:
    sys.exit(0)

print(f"SCLERO37 Data Layer Changes ({len(changes)}):")
for ch in changes[:20]:
    print(f"- {ch}")
