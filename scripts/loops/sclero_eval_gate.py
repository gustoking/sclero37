#!/usr/bin/env python3
"""Loop 1: sclero-eval-gate — daily deterministic scientific eval gate (silent on 100% pass)."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Volumes/G-DRIVE SSD/SCLERO37-rebuild")
if not ROOT.is_dir() or not (ROOT / "db" / "research.sqlite").is_file():
    sys.exit(0)

res = subprocess.run(
    [sys.executable, "engine.py", "eval"],
    cwd=str(ROOT),
    capture_output=True,
    text=True,
    timeout=90,
)
if res.returncode != 0:
    print(f"SCLERO37 eval-gate CRASHED (exit {res.returncode}):\n{res.stderr.strip() or res.stdout.strip()}")
    sys.exit(1)

data = json.loads(res.stdout)
off = data.get("offline") or {}
failed = [c for c in off.get("cases") or [] if not c.get("passed")]
if not failed:
    sys.exit(0)

print(f"SCLERO37 EVAL GATE FAILED: {off.get('passed')}/{off.get('total')} passed")
for f in failed:
    print(f"- FAIL {f['name']}: {f.get('detail', '')}")
sys.exit(1)
