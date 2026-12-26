"""Safety gate for the private n=1 vault (personal.py).

These tests exist for one reason: personal health data must never reach the public
repository, and must never leave the machine. Run before trusting the vault with
anything real:  python3 tests/personal_safety.py
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.chdir(REPO)

import personal  # noqa: E402

failures = []


def check(name, condition, detail=""):
    if condition:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        failures.append(f"{name}: {detail}")


print("Private vault safety gate\n")

# 1. The default vault must be outside this repository.
default = Path(personal.VAULT).expanduser().resolve()
inside = str(default).startswith(str(REPO) + os.sep) or default == REPO
check("default vault is outside the repo", not inside, f"default={default}")

# 2. A vault inside any git work tree must be refused outright.
for candidate in (REPO / "private" / "vault", REPO / "docs" / "v", REPO):
    try:
        personal.assert_outside_repo(candidate)
        check(f"refuses vault at {candidate.relative_to(REPO) or '.'}", False, "it was ACCEPTED")
    except ValueError:
        check(f"refuses vault inside repo ({candidate.name})", True)

# 3. The CLI must exit non-zero when pointed inside the repo, not fail silently.
env = {**os.environ, "SCLERO37_VAULT": str(REPO / "private" / "vault")}
res = subprocess.run([sys.executable, "personal.py", "init"], env=env,
                     capture_output=True, text=True, cwd=REPO)
check("CLI exits non-zero for an in-repo vault", res.returncode != 0,
      f"returncode={res.returncode}")
check("in-repo vault creates no files", not (REPO / "private" / "vault").exists())

# 4. personal.py must make no network calls at all.
src = (REPO / "personal.py").read_text()
tree = ast.parse(src)
imported = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        imported.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        imported.add(node.module.split(".")[0])
NETWORK = {"urllib", "requests", "http", "socket", "ftplib", "smtplib", "httpx", "aiohttp"}
check("no network libraries imported", not (imported & NETWORK), f"found {imported & NETWORK}")
check("no http(s) URL is fetched", not re.search(r"urlopen|requests\.(get|post)|fetch\(", src))

# 5. Files must be created owner-only (0600) in an owner-only directory (0700).
with tempfile.TemporaryDirectory() as td:
    vault = Path(td) / "vault"
    personal.init_vault(vault)
    check("vault directory is 0700", (vault.stat().st_mode & 0o777) == 0o700,
          oct(vault.stat().st_mode & 0o777))
    bad = [f.name for f in vault.iterdir() if (f.stat().st_mode & 0o777) != 0o600]
    check("all vault files are 0600", not bad, f"wrong mode: {bad}")

    findings = personal.build_findings(vault)
    out = personal.render_report(findings)
    rep = Path(out["report"])
    check("report is 0600", (rep.stat().st_mode & 0o777) == 0o600,
          oct(rep.stat().st_mode & 0o777))
    check("report is marked noindex", 'name="robots" content="noindex' in rep.read_text())
    check("report states it is not medical advice", "Not medical advice" in rep.read_text())
    check("report warns against publishing", "never be committed" in rep.read_text())

    # 6. No clinical interpretation: the report must not call a value "abnormal" or
    #    assert a diagnosis. It reports position against the lab's own printed range.
    text = rep.read_text().lower()
    for banned in ("abnormal", "you have ", "diagnos is", "your risk is", "you should take"):
        check(f"report avoids clinical language: {banned.strip()!r}", banned not in text)
    check("report cites the lab's own range", "your lab's range" in text)

# 7. Nothing vault-shaped may be tracked by git, ever.
tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=REPO).stdout
leaks = [ln for ln in tracked.splitlines()
         if re.search(r"(bloods|genotypes|personal-findings|\bvault\b|history\.csv)", ln)]
check("no vault files tracked by git", not leaks, f"tracked: {leaks}")

# 8. The default vault, if it exists, must not be inside the repo and must be private.
if default.exists():
    check("existing default vault is 0700", (default.stat().st_mode & 0o777) == 0o700,
          oct(default.stat().st_mode & 0o777))

print()
if failures:
    print(f"SAFETY GATE FAILED ({len(failures)}):")
    for f in failures:
        print("  - " + f)
    sys.exit(1)
print("Private vault safety gate passed: vault is outside the repo and refuses to be inside it, "
      "no network access, owner-only permissions, no clinical interpretation, nothing tracked by git.")
