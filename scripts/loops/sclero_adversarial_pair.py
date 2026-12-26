#!/usr/bin/env python3
"""Loop 3: sclero-adversarial-pair — script-gated cross-provider Pass 2 adversarial critic."""
import json
import os
import shutil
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
    hr_count = c.execute("select count(*) from queue where status='human review'").fetchone()[0]
    if hr_count > 40:
        sys.exit(0)
    # Find a paper that has a Pass 1 ('full' or 'reassessment') review but NO adversarial_critic pass
    row = c.execute(
        """select d.pmid, d.title, mr.provider, mr.model
           from model_reviews mr
           join docs d on d.id=mr.doc
           where mr.pass_kind in ('full','reassessment')
             and d.id not in (
                 select doc from model_reviews where pass_kind='adversarial_critic'
             )
           order by (d.body is not null) desc,
                    cast(coalesce(json_extract(d.metadata,'$.citedByCount'),0) as integer) desc,
                    mr.id asc
           limit 1"""
    ).fetchone()
finally:
    c.close()

if not row:
    sys.exit(0)

pmid, title, pass1_provider, pass1_model = str(row[0]), row[1], row[2], row[3]
# Enforce cross-provider independence: never use the same provider as Pass 1
target_provider = "acp-antigravity" if "claude" in (pass1_provider or "").lower() else "claude-code"

room_cli = os.environ.get("ROOM_CLI") or shutil.which("room-cli")
if not room_cli:
    print(f"Adversarial pair ready for PMID {pmid} (Pass 1: {pass1_provider}/{pass1_model}), but room-cli not found.")
    sys.exit(0)

prompt = (
    f"Adversarial Pass 2 review for SCLERO37 PMID {pmid} ({title}). "
    f"Pass 1 was authored by {pass1_provider}/{pass1_model}; you MUST act as an independent adversarial critic. "
    f"1) Read PROTOCOL.md and run `python3 engine.py bundle {pmid} --max-chars 8000`. "
    f"2) Audit Pass 1's claims, effect sizes, CIs, subgroup handling, hand disability reporting, and Risk of Bias (PROBAST/RoB-2/ROBINS-I). "
    f"3) Save your independent critique with numeric study_metrics + rob_tool + rob_overall + rob_domains + tripod + verbatim quotes via "
    f"`python3 engine.py record-review {pmid} --provider {target_provider} --model {target_provider} --pass-kind adversarial_critic --max-chars 8000 --json-file <tmp>`. "
    f"4) Run `python3 engine.py agreement` to surface any inter-model conflicts for human review. Never auto-promote to verdict."
)

cmd = [
    room_cli,
    "thread",
    "spawn",
    "--project",
    os.environ.get("ROOM_PROJECT_ID", "proj_vvhbgczp6z"),
    "--environment",
    "env_cb3dg5fb8z",
    "--provider",
    target_provider,
    "--title",
    f"Adversarial Pass 2: PMID {pmid}",
    "--prompt",
    prompt,
    "--json",
]
res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
if res.returncode != 0:
    print(f"Failed to spawn adversarial critic for PMID {pmid}: {res.stderr.strip() or res.stdout.strip()}")
    sys.exit(1)

print(f"Spawned cross-provider adversarial Pass 2 ({target_provider}) for PMID {pmid} (Pass 1: {pass1_provider}/{pass1_model}).")
