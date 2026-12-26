#!/usr/bin/env python3
"""Run an independent GPT-6.3-Astra extraction pass via the codex CLI.

PROTOCOL.md requires dual independent extraction by distinct model providers.
Two things have to be true for that to mean anything:

1.  **Same task.** Agreement is only interpretable between two raters doing the
    same job. This script always records `--pass-kind full`, so Astra's pass is
    compared against another provider's `full` pass, never against the
    adversarial critic.

2.  **Actually independent.** `engine.py bundle --for-pass full` now withholds
    `existing_reviews` at source (see the known issue `bundle-leaks-prior-reviews`),
    so the contamination is fixed upstream rather than worked around here. This
    script still ASSERTS the packet is clean before sending it: an independence
    claim should not rest on another module staying correct.

    `prior_comparator` is deliberately KEPT. It is a source excerpt from a
    different paper, supplied for the Synthesis role, not another model's
    conclusion. An earlier version of this script stripped it too, which removed
    legitimate context for no safety gain (`astra-script-overstripped-comparator`).

Usage:
    python3 scripts/astra_review.py 36278776 [more PMIDs...]
    python3 scripts/astra_review.py --dry-run 36278776
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROVIDER = "codex"
# Must match the identifier already in model_reviews exactly, or the same model
# appears as two distinct reviewers and the pairing logic treats it as such.
MODEL = "GPT-6.3-Astra"

# Only this key carries another model's conclusions. `prior_comparator` is a
# source excerpt from a different paper and is legitimate context.
CONTAMINATING_KEYS = ("existing_reviews",)

PROMPT = """You are performing an INDEPENDENT structured data extraction for a
systematic review of systemic sclerosis. You are reviewer 2 of 2. You have NOT
been shown any other reviewer's work and must not speculate about it.

Read the evidence bundle at {bundle}. It contains the review question, the paper
and the exact output schema you must follow.

Rules, in order of importance:
1. Extract ONLY what the paper's own passage supports. If the passage does not
   state something, the value is "unknown", null, or 0 as the schema allows.
   Never infer a number that is not printed.
2. `verbatim_quote` must be an EXACT substring of the paper passage in the
   bundle. Copy it character for character. Do not paraphrase or trim mid-word.
3. Answer the review question honestly. `verdict_signal` must be "insufficient"
   or "null" if the paper does not actually test whether serial nailfold
   capillary changes add predictive value beyond prior ulcer history. Most
   treatment trials do not test this. Saying so is the correct answer, not a
   failure.
4. Give no clinical advice.
5. Fill every role in the schema's `roles` object, and every field of
   `study_metrics`, `plain_english` and `tripod`.

Write ONLY the JSON object, conforming exactly to the bundle's `output_schema`,
to this path: {out}

Write nothing else to that file. Do not wrap it in markdown fences. Do not print
the JSON to the terminal.
"""


def clean_bundle(pmid):
    """Export the bundle and remove anything that reveals another reviewer's view."""
    raw = subprocess.run(
        [sys.executable, str(ROOT / "engine.py"), "bundle", str(pmid), "--for-pass", "full"],
        capture_output=True, text=True, cwd=str(ROOT))
    if raw.returncode != 0:
        raise RuntimeError(f"bundle failed for {pmid}: {raw.stderr[-400:]}")
    data = json.loads(raw.stdout)

    # bundle --for-pass full should already have withheld these. Verify rather
    # than assume, then strip anything that slipped through.
    leaked = [k for k in CONTAMINATING_KEYS if data.get(k)]
    for k in CONTAMINATING_KEYS:
        data.pop(k, None)
    indep = data.get("independence") or {}
    if not indep.get("existing_reviews_withheld"):
        raise AssertionError(
            f"bundle for {pmid} did not withhold existing_reviews "
            f"(independence={indep}); refusing to send a contaminated packet"
        )
    removed = leaked or []
    # Scan only the fields that could carry a review. `known_issues` legitimately
    # names providers in its warning text (for instance the gemini extraction-bias
    # entry), and `output_schema` is a template, so scanning the whole packet for
    # provider names produces false positives and blocks legitimate work.
    scanned = {k: data.get(k) for k in ("paper", "prior_comparator", "existing_reviews")}
    blob = json.dumps(scanned)
    for marker in ("adversarial_critic", "Claude Opus", "antigravity", "gemini/"):
        if marker in blob:
            raise AssertionError(
                f"bundle for {pmid} carries another reviewer's output in the source fields "
                f"({marker!r}); independence cannot be claimed"
            )
    return data, removed


def run_astra(pmid, bundle, outdir, timeout):
    bundle_path = outdir / f"bundle_{pmid}.json"
    out_path = outdir / f"astra_{pmid}.json"
    bundle_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    out_path.unlink(missing_ok=True)

    prompt = PROMPT.format(bundle=bundle_path, out=out_path)
    proc = subprocess.run(
        ["codex", "exec", "--skip-git-repo-check", prompt],
        capture_output=True, text=True, cwd=str(ROOT),
        stdin=subprocess.DEVNULL, timeout=timeout)

    # The CLI prints its metered total to STDERR, not stdout, and only the
    # model's final answer reaches stdout when it is not a TTY. Search both.
    tokens = None
    for stream in (proc.stderr, proc.stdout):
        m = re.search(r"tokens used\s*\n\s*([\d,]+)", stream or "")
        if m:
            tokens = int(m.group(1).replace(",", ""))
            break

    if not out_path.exists():
        raise RuntimeError(
            f"Astra wrote no file for {pmid}. stderr tail:\n{proc.stderr[-600:]}\n"
            f"stdout tail:\n{proc.stdout[-600:]}"
        )
    text = out_path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\s*|\s*```$", "", text, flags=re.M).strip()
    return json.loads(text), tokens, proc.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pmids", nargs="+")
    ap.add_argument("--dry-run", action="store_true",
                    help="Show what would be sent, change nothing")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--keep", help="Directory to keep bundles and outputs in")
    args = ap.parse_args()

    outdir = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="astra"))
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"Working directory: {outdir}\n")

    ok, failed = [], []
    for pmid in args.pmids:
        print(f"--- PMID {pmid} ---")
        try:
            bundle, removed = clean_bundle(pmid)
        except Exception as e:
            print(f"  BUNDLE FAILED: {e}")
            failed.append(pmid)
            continue
        withheld = (bundle.get("independence") or {}).get("reviews_withheld_count", 0)
        print(f"  bundle withheld {withheld} prior review(s) at source; "
              f"leaked keys stripped here: {removed or 'none'}")

        if args.dry_run:
            print(f"  would send {len(json.dumps(bundle))} chars to {MODEL}")
            continue

        try:
            payload, tokens, _ = run_astra(pmid, bundle, outdir, args.timeout)
        except Exception as e:
            print(f"  ASTRA FAILED: {e}")
            failed.append(pmid)
            continue

        # Record the CLI's metered total. It covers the whole turn including tool
        # and skill overhead, so it is attributed to prompt_tokens rather than
        # split with a guess: an honest total beats an invented breakdown.
        if tokens:
            payload.setdefault("usage", {})
            payload["usage"]["prompt_tokens"] = tokens
            payload["usage"]["completion_tokens"] = 0
            payload["usage"]["cost_usd"] = None
            print(f"  metered by the codex CLI: {tokens:,} tokens for the turn")
        else:
            print("  WARNING: no metered token count found in CLI output")

        rec_path = outdir / f"record_{pmid}.json"
        rec_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "engine.py"), "record-review", str(pmid),
             "--provider", PROVIDER, "--model", MODEL, "--pass-kind", "full",
             "--json-file", str(rec_path)],
            capture_output=True, text=True, cwd=str(ROOT))
        if proc.returncode != 0:
            print(f"  RECORD REJECTED: {proc.stdout[-500:]}{proc.stderr[-500:]}")
            failed.append(pmid)
            continue
        vs = (payload.get("study_metrics") or {}).get("verdict_signal")
        rob = (payload.get("study_metrics") or {}).get("rob_overall")
        print(f"  recorded: verdict_signal={vs} rob_overall={rob}")
        ok.append(pmid)

    print(f"\nrecorded {len(ok)}, failed {len(failed)}")
    if failed:
        print(f"failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
