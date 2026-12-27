#!/usr/bin/env python3
"""Build the public snapshot in docs/ and gate it. Never commits, never pushes.

Publishing used to be a hand copy, which is how docs/sw.js sat a day behind
docs/index.html. This builds every public file in one pass from one database
state, then runs the gates against the files a reader will actually download.

    python3 scripts/publish_snapshot.py
    python3 scripts/publish_snapshot.py --no-dossier    # skip the PDF rebuild

Afterwards read `git diff --stat docs/`, commit, pull and push. The push is the
publish, and it stays a human decision.
"""
import argparse
import json
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PY = sys.executable
results = []


def step(name, cmd, timeout=600):
    print(f"\n== {name}")
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    tail = (r.stdout.strip().splitlines() or [""])[-1][:200]
    ok = r.returncode == 0
    print(("  ok    " if ok else "  FAIL  ") + tail)
    if not ok:
        print((r.stderr or r.stdout)[-1500:])
    results.append((name, ok))
    return ok


def layout_gate():
    """Serve docs/ on a free loopback port and run the browser gate against it."""
    name = "layout and accessibility, served docs/"
    if not shutil.which("node"):
        print(f"\n== {name}\n  FAIL  node is not installed, so the page was not checked in a browser")
        results.append((name, False))
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen(
        [PY, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
        cwd=str(DOCS), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(1)
        step(name, ["node", "tests/workbench_a11y.cjs", f"http://127.0.0.1:{port}/index.html"])
    finally:
        server.terminate()
        server.wait(timeout=10)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-dossier", action="store_true", help="leave the clinician dossier as it is")
    args = ap.parse_args()

    # Checks that write a run record go first, so the page reports this run.
    step("offline checks", [PY, "tests/check.py"])
    step("eval suite", [PY, "engine.py", "eval"])
    if not all(ok for _, ok in results):
        print("\nA check failed before the build. docs/ was left untouched.")
        return 1

    step("render workbench and classic view", [PY, "engine.py", "render"])
    if not args.no_dossier:
        step("build clinician dossier", [PY, "engine.py", "dossier"])
    if not all(ok for _, ok in results):
        print("\nThe build failed. docs/ was left untouched.")
        return 1

    copies = [("Workbench.html", "index.html"), ("sw.js", "sw.js"), ("Explore.html", "Explore.html")]
    if not args.no_dossier:
        copies += [(f"reports/SCLERO37-Clinician-Dossier.{ext}",) * 2 for ext in ("html", "pdf")]
    for src, dst in copies:
        shutil.copyfile(ROOT / src, DOCS / dst)
    print("\n== copied into docs/: " + ", ".join(dst for _, dst in copies))

    # The brief is hand-written, so its counter block is refreshed here, in both copies.
    sys.path.insert(0, str(ROOT))
    import counting
    for brief in (ROOT / "reports" / "nifedipine-vs-bosentan.html", DOCS / "reports" / "nifedipine-vs-bosentan.html"):
        if brief.exists():
            counting.apply_to_static(brief, "../index.html")

    step("static JSON", [PY, "publish_api.py"])
    step("audit record", [PY, "governance.py", "export"])
    step("known issues", [PY, "issues.py", "export"])

    step("governance gate", [PY, "tests/governance_gate.py"])
    step("private vault gate", [PY, "tests/personal_safety.py"])
    layout_gate()
    if shutil.which("node"):
        # Served under /sclero37/, so a link that only works at the site root fails here.
        step("links on every page, and Markdown links into the repo", ["node", "tests/link_check.cjs"])
        # Served as the live host, with every outside request caught: proves what the counter sends, or that it is off.
        step("visit counter behaviour", ["node", "tests/count_check.cjs"])

    page = (DOCS / "index.html").read_text()
    stamp = re.search(r'"generated": "([^"]+)"', page)
    api = json.loads((DOCS / "api" / "index.json").read_text())
    failed = [n for n, ok in results if not ok]
    print("\n" + "=" * 60)
    print(f"page snapshot:  {stamp.group(1) if stamp else 'unknown'}")
    print(f"JSON snapshot:  {api.get('generated')}")
    if failed:
        print("NOT READY TO PUBLISH. Failed: " + "; ".join(failed))
        return 1
    print("All gates passed. Nothing has been committed or pushed.")
    print("Next: git diff --stat docs/  then commit, pull --rebase, push.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
