"""Private n=1 vault: gather personal bloods, history and genotypes, and present findings.

DESIGN RULE: the vault lives OUTSIDE this repository by default (~/.sclero37-private),
so no .gitignore mistake, `git add -f`, fork or GitHub Pages build can ever publish it.
Nothing here is uploaded, and no network call is made by this module.

WHAT THIS DOES: gathers what you already have and presents it with its limits attached.
WHAT THIS IS NOT: a diagnosis, a risk score, or clinical advice. It flags values against
the reference range YOUR lab printed, shows direction of travel, and turns findings into
questions to put to your rheumatologist. It never says what a result means for you.
"""
import csv
import json
import os
import statistics
from datetime import datetime
from pathlib import Path

VAULT = Path(os.environ.get("SCLERO37_VAULT", str(Path.home() / ".sclero37-private")))

BLOODS_CSV = "bloods.csv"
HISTORY_CSV = "history.csv"
GENOTYPES_CSV = "genotypes.csv"
REPORT_HTML = "personal-findings.html"

BLOODS_FIELDS = ["date", "test", "value", "unit", "ref_low", "ref_high", "lab", "note"]
HISTORY_FIELDS = ["date", "category", "event", "detail", "source"]
GENOTYPE_FIELDS = ["rsid", "genotype", "assay", "source", "note"]

# Reference ranges are deliberately NOT hardcoded. They vary by laboratory, assay,
# age and sex, so the only correct range is the one printed on your own report.
# A row with no ref_low/ref_high is shown as "no range supplied", never guessed.

# Pharmacogenomic markers with a plausible link to drugs used in systemic sclerosis.
# evidence is graded honestly. Nothing here is clinically actionable on its own:
# no drug used in SSc currently carries a CPIC Level A pharmacogenomic guideline.
PGX_MARKERS = [
    {
        "rsid": "rs1799853",
        "star": "CYP2C9*2",
        "drugs": "Bosentan (also minor route for sildenafil)",
        "evidence": "WEAK / candidate",
        "finding": "CYP2C9*2 was associated with bosentan-induced liver injury in a 56-patient "
                   "cohort (the only marker of several to reach significance) and weakly replicated "
                   "elsewhere (OR 3.5, 95% CI 1.01-11.8 - the interval almost touches 1).",
        "limits": "Small, single-group, mostly European cohorts. The authors call it a candidate "
                  "marker warranting investigation, not a test. Bosentan already requires monthly "
                  "liver monitoring for everyone regardless of genotype.",
        "refs": ["https://pubmed.ncbi.nlm.nih.gov/25332267/",
                 "https://pmc.ncbi.nlm.nih.gov/articles/PMC3834031"],
    },
    {
        "rsid": "rs1057910",
        "star": "CYP2C9*3",
        "drugs": "Bosentan (also minor route for sildenafil)",
        "evidence": "WEAK / candidate",
        "finding": "Reduces CYP2C9 enzyme activity more than *2 does. Grouped with *2 in the "
                   "transaminase-elevation analyses rather than tested separately at scale.",
        "limits": "Same small-cohort limitation as *2. Effect on bosentan outcomes not established.",
        "refs": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC3834031"],
    },
    {
        "rsid": "rs4149056",
        "star": "SLCO1B1*5 (OATP1B1)",
        "drugs": "Statins; investigated for bosentan uptake",
        "evidence": "NOT ESTABLISHED for bosentan",
        "finding": "A nearby SLCO1B1 SNP showed only a non-significant trend for bosentan liver "
                   "injury. The variant IS well established for statin-associated muscle symptoms, "
                   "which matters only if a statin is in play (atorvastatin appears in this project's "
                   "repurposing list).",
        "limits": "Do not read this as a bosentan marker. The bosentan association was not significant.",
        "refs": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC3834031"],
    },
]

# HLA alleles tied to SSc autoantibody subsets. Association is with WHICH antibody
# subset, not with whether someone develops the disease.
HLA_NOTES = [
    {
        "allele": "HLA-DPB1*13:01",
        "subset": "Anti-topoisomerase I (Scl-70) positive",
        "note": "More strongly associated with the ATA-positive subset than with SSc overall.",
        "refs": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC8292594"],
    },
    {
        "allele": "HLA-DRB1*07:01",
        "subset": "Anticentromere (ACA) positive",
        "note": "Confirmed association with the ACA-positive subset in European cohorts.",
        "refs": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC8292594"],
    },
    {
        "allele": "HLA-DQB1*03:01",
        "subset": "Anti-topoisomerase I (Scl-70) positive",
        "note": "Reported alongside DPB1*13:01 in large European MHC analyses.",
        "refs": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC8292594"],
    },
]

HLA_CAVEAT = (
    "HLA associations are strongly ancestry-dependent: alleles reported in European cohorts "
    "differ from those in Japanese and African-American cohorts. More importantly, the "
    "autoantibody itself is measured directly by a standard, inexpensive blood test. Knowing "
    "your HLA type adds little on top of simply knowing your antibody status."
)

TEMPLATES = {
    BLOODS_CSV: (
        BLOODS_FIELDS,
        [
            ["2026-01-14", "CRP", "8", "mg/L", "0", "5", "Example Hospital", "copy ref range from your own report"],
            ["2026-06-12", "CRP", "4", "mg/L", "0", "5", "Example Hospital", ""],
            ["2026-01-14", "FVC predicted", "88", "%", "80", "", "Example Hospital", "lung function"],
            ["2026-06-12", "FVC predicted", "84", "%", "80", "", "Example Hospital", ""],
        ],
    ),
    HISTORY_CSV: (
        HISTORY_FIELDS,
        [
            ["2025-11-03", "symptom", "First Raynaud's episode", "Both hands, cold-triggered", "self"],
            ["2026-01-14", "diagnosis", "Limited cutaneous systemic sclerosis", "ACA positive", "clinic letter"],
            ["2026-03-02", "event", "Digital ulcer", "Right index finger, healed 6 weeks", "clinic letter"],
            ["2026-01-20", "medication", "Nifedipine started", "20mg modified release", "clinic letter"],
        ],
    ),
    GENOTYPES_CSV: (
        GENOTYPE_FIELDS,
        [
            ["rs1799853", "CT", "WGS 30x", "Example Lab", "CYP2C9*2 heterozygous"],
            ["rs35677470", "GG", "WGS 30x", "Example Lab", "DNASE1L3"],
        ],
    ),
}


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def assert_outside_repo(v):
    """Refuse to use a vault inside a git working tree.

    A .gitignore entry is one `git add -f`, one rewritten ignore file or one
    careless `git clean` away from failing. Keeping health data physically
    outside any repository is the only guarantee that holds.
    """
    v = Path(v).expanduser().resolve()
    for parent in [v, *v.parents]:
        if (parent / ".git").exists():
            raise ValueError(
                f"Refusing to use {v}: it sits inside the git repository at {parent}. "
                "Personal health data must live outside any repository so it cannot be "
                "committed or published. Set SCLERO37_VAULT to a path elsewhere "
                f"(the default, {Path.home() / '.sclero37-private'}, is safe)."
            )
    return v


def init_vault(vault=None):
    """Create the private vault and its CSV templates. Never overwrites existing data."""
    v = assert_outside_repo(vault if vault else VAULT)
    v.mkdir(parents=True, exist_ok=True)
    os.chmod(v, 0o700)  # owner only
    created, kept = [], []
    for name, (fields, rows) in TEMPLATES.items():
        f = v / name
        if f.exists():
            kept.append(name)
            continue
        with f.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(fields)
            w.writerows(rows)
        os.chmod(f, 0o600)
        created.append(name)
    readme = v / "README.txt"
    if not readme.exists():
        readme.write_text(
            "SCLERO37 PRIVATE VAULT\n"
            "======================\n\n"
            "This folder holds personal health data. It sits OUTSIDE the SCLERO37 git\n"
            "repository on purpose, so it cannot be committed or published by accident.\n\n"
            "Do not move it into the repo. Do not paste its contents into a chat, an issue,\n"
            "or any website. Genetic data also concerns your blood relatives, who have not\n"
            "consented to it being shared.\n\n"
            "The example rows in each CSV are FICTIONAL. Delete them before adding real data.\n\n"
            "Fill in the reference range (ref_low / ref_high) exactly as printed on your own\n"
            "lab report. Ranges differ between laboratories, so nothing is assumed here.\n\n"
            "Generate the findings report with:  python3 personal.py report\n"
        )
        os.chmod(readme, 0o600)
    return {"vault": str(v), "created": created, "already_present": kept}


def _read(v, name, fields):
    f = v / name
    if not f.is_file():
        return []
    with f.open(newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if any((r.get(k) or "").strip() for k in fields)]
    return rows


def _num(x):
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return None


def analyse_bloods(rows):
    """Group results by test, order by date, flag against the lab's OWN range, show trend.

    Deliberately does not interpret. "Outside the range your lab printed" is a fact;
    "abnormal" is a clinical judgement and is not made here.
    """
    by_test = {}
    for r in rows:
        t = (r.get("test") or "").strip()
        d = (r.get("date") or "").strip()
        val = _num(r.get("value"))
        if not t or not d or val is None:
            continue
        by_test.setdefault(t, []).append({
            "date": d, "value": val, "unit": (r.get("unit") or "").strip(),
            "ref_low": _num(r.get("ref_low")), "ref_high": _num(r.get("ref_high")),
            "lab": (r.get("lab") or "").strip(), "note": (r.get("note") or "").strip(),
        })

    out = []
    for test, pts in sorted(by_test.items()):
        pts.sort(key=lambda p: p["date"])
        labs = {p["lab"] for p in pts if p["lab"]}
        flags = []
        for p in pts:
            lo, hi = p["ref_low"], p["ref_high"]
            if lo is None and hi is None:
                p["range_status"] = "no range supplied"
            elif lo is not None and p["value"] < lo:
                p["range_status"] = "below your lab's range"
                flags.append(p["date"])
            elif hi is not None and p["value"] > hi:
                p["range_status"] = "above your lab's range"
                flags.append(p["date"])
            else:
                p["range_status"] = "within your lab's range"

        trend = None
        if len(pts) >= 3:
            # Simple least-squares slope per day; a direction of travel, not a prediction.
            xs = [(datetime.fromisoformat(p["date"]) - datetime.fromisoformat(pts[0]["date"])).days for p in pts]
            ys = [p["value"] for p in pts]
            if len(set(xs)) > 1:
                mx, my = statistics.mean(xs), statistics.mean(ys)
                denom = sum((x - mx) ** 2 for x in xs)
                if denom:
                    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
                    trend = {
                        "per_year": round(slope * 365.25, 3),
                        "direction": "rising" if slope > 0 else ("falling" if slope < 0 else "flat"),
                        "points": len(pts),
                        "span_days": xs[-1],
                    }

        out.append({
            "test": test, "points": pts, "n": len(pts), "trend": trend,
            "out_of_range_dates": flags,
            "mixed_labs": len(labs) > 1,
            "labs": sorted(labs),
        })
    return out


def match_genotypes(geno_rows, ssc_panel):
    """Match supplied genotypes against the SSc GWAS panel and the pharmacogenomic markers."""
    have = {}
    for r in geno_rows:
        rs = (r.get("rsid") or "").strip().lower()
        if rs:
            have[rs] = r

    gwas_hits = []
    for v in ssc_panel:
        rs = str(v.get("rsid", "")).lower()
        if rs in have:
            g = have[rs]
            gwas_hits.append({
                "rsid": v["rsid"], "gene": v.get("gene"), "your_genotype": (g.get("genotype") or "").strip(),
                "assay": (g.get("assay") or "").strip(), "locus_role": v.get("locus_role"),
                "avi_phred": v.get("avi_phred"), "top_percentile": v.get("top_percentile"),
            })

    pgx_hits, pgx_missing = [], []
    for m in PGX_MARKERS:
        rs = m["rsid"].lower()
        if rs in have:
            hit = dict(m)
            hit["your_genotype"] = (have[rs].get("genotype") or "").strip()
            hit["assay"] = (have[rs].get("assay") or "").strip()
            pgx_hits.append(hit)
        else:
            pgx_missing.append(m["rsid"] + " (" + m["star"] + ")")
    return {"gwas": gwas_hits, "pgx": pgx_hits, "pgx_not_supplied": pgx_missing,
            "genotypes_supplied": len(have)}


def questions_for_clinician(bloods, geno, history):
    """Turn findings into questions to ASK, never answers to act on."""
    qs = []
    for b in bloods:
        if b["out_of_range_dates"]:
            qs.append(
                f"{b['test']} fell outside the range my lab printed on "
                f"{', '.join(b['out_of_range_dates'][:3])}"
                f"{' and other dates' if len(b['out_of_range_dates']) > 3 else ''}. "
                "Is that expected for me, and does it change anything?"
            )
        if b["trend"] and b["trend"]["points"] >= 3:
            qs.append(
                f"{b['test']} has been {b['trend']['direction']} across {b['trend']['points']} "
                f"results over {b['trend']['span_days']} days "
                f"({b['trend']['per_year']:+} {b['points'][0]['unit']}/year as a straight line). "
                "Is that drift meaningful or just measurement noise?"
            )
        if b["mixed_labs"]:
            qs.append(
                f"{b['test']} results come from more than one laboratory ({', '.join(b['labs'])}). "
                "Are these assays directly comparable, or should I not read a trend across them?"
            )
    for p in geno.get("pgx", []):
        qs.append(
            f"I carry a genotype at {p['rsid']} ({p['star']}), relevant to {p['drugs']}. "
            f"I understand the evidence is graded '{p['evidence']}' and that this is not a "
            "validated clinical test - does it warrant any thought in my case, or should it "
            "be ignored?"
        )
    meds = [h for h in history if (h.get("category") or "").strip().lower() == "medication"]
    if meds and not geno.get("pgx"):
        qs.append(
            "I have genotype data but none covering the drug-metabolism markers relevant to my "
            "medication. Is there any value in testing those, or is the evidence too thin?"
        )
    if not qs:
        qs.append("No flags were produced from the data supplied. Is there anything I should be "
                  "tracking that I am not?")
    return qs


def build_findings(vault=None, ssc_panel=None):
    v = assert_outside_repo(vault if vault else VAULT)
    if not v.is_dir():
        raise FileNotFoundError(f"No vault at {v}. Run: python3 personal.py init")

    bloods_rows = _read(v, BLOODS_CSV, BLOODS_FIELDS)
    history = _read(v, HISTORY_CSV, HISTORY_FIELDS)
    geno_rows = _read(v, GENOTYPES_CSV, GENOTYPE_FIELDS)

    if ssc_panel is None:
        ssc_panel = _load_ssc_panel()

    bloods = analyse_bloods(bloods_rows)
    geno = match_genotypes(geno_rows, ssc_panel)
    history.sort(key=lambda h: (h.get("date") or ""))

    return {
        "generated": _now(),
        "vault": str(v),
        "bloods": bloods,
        "history": history,
        "genomics": geno,
        "hla_notes": HLA_NOTES,
        "hla_caveat": HLA_CAVEAT,
        "questions": questions_for_clinician(bloods, geno, history),
        "counts": {
            "blood_results": len(bloods_rows),
            "distinct_tests": len(bloods),
            "history_events": len(history),
            "genotypes": geno["genotypes_supplied"],
        },
    }


def _load_ssc_panel():
    """SSc GWAS panel with AlphaGenome scores, if the project database is available."""
    try:
        import sqlite3

        from genomics import SSC_GWAS_VARIANTS
    except ImportError:
        return []
    panel = {v["rsid"]: dict(v) for v in SSC_GWAS_VARIANTS}
    db = Path("db/research.sqlite")
    if db.is_file():
        try:
            c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            for rsid, phred, pct in c.execute(
                "select rsid, avi_phred, top_percentile from alphagenome_variants"
            ):
                if rsid in panel:
                    panel[rsid]["avi_phred"] = phred
                    panel[rsid]["top_percentile"] = pct
            c.close()
        except sqlite3.Error:
            pass
    return list(panel.values())


REPORT_SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive">
<title>Personal Findings (Private) &middot; SCLERO37</title>
<style>
  :root{--bg:#f1f4f6;--surface:#fff;--ink:#0e1f27;--muted:#415c66;--teal:#0a5d52;
        --teal-soft:#e1efec;--border:#c9d6da;--amber:#8a4d05;--amber-soft:#fcf3e3;
        --red:#97221f;--red-soft:#fdecec;--ok:#0b5d3f;--ok-soft:#d8f3e8;--radius:12px}
  @media(prefers-color-scheme:dark){:root{--bg:#0b1418;--surface:#132128;--ink:#e9f1f3;
        --muted:#a3bac1;--teal:#5fd3bd;--teal-soft:#17333a;--border:#2a3f48;
        --amber:#f0b765;--amber-soft:#33260f;--red:#ff9a94;--red-soft:#3a1a1a;
        --ok:#6ee0ad;--ok-soft:#10301f}}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font:1rem/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:1rem}
  @media(min-width:48rem){body{font-size:1.1875rem;padding:2rem}}
  .wrap{max-width:60rem;margin:auto}
  h1{font:600 clamp(1.3rem,2.6vw,2rem)/1.25 Georgia,serif;margin:0 0 .3rem}
  h2{font:600 1.15rem/1.3 Georgia,serif;margin:2rem 0 .6rem;color:var(--teal)}
  .private{background:var(--red-soft);border:2px solid var(--red);color:var(--red);
     border-radius:var(--radius);padding:.9rem 1.1rem;font-weight:700;margin:1rem 0}
  .notice{background:var(--amber-soft);border-left:4px solid var(--amber);color:var(--amber);
     border-radius:8px;padding:.8rem 1rem;margin:1rem 0}
  .card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
     padding:1rem 1.1rem;margin:.8rem 0}
  table{width:100%;border-collapse:collapse;font-size:.92rem}
  th,td{padding:.5rem .6rem;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}
  th{background:var(--teal-soft);color:var(--teal);font-size:.85rem}
  .pill{display:inline-block;padding:.15rem .5rem;border-radius:999px;font-size:.8rem;font-weight:700}
  .p-in{background:var(--ok-soft);color:var(--ok)}
  .p-out{background:var(--amber-soft);color:var(--amber)}
  .p-none{background:var(--bg);color:var(--muted);border:1px solid var(--border)}
  .muted{color:var(--muted);font-size:.9rem}
  ol.q li{margin:.6rem 0}
  .spark{display:block;margin:.4rem 0}
  a{color:var(--teal)}
  footer{margin-top:2.5rem;padding-top:1rem;border-top:1px solid var(--border);
     color:var(--muted);font-size:.85rem}
  @media print{@page{margin:14mm} body{background:#fff;color:#000;font-size:11pt}
     .card{break-inside:avoid}}
</style>
</head>
<body><div class="wrap">
__BODY__
</div></body></html>
"""


def _esc(x):
    return (str(x if x is not None else "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def _sparkline(points, width=320, height=44):
    """Plain line of the values over time. A picture of the numbers, not a prediction."""
    vals = [p["value"] for p in points]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    step = width / (len(vals) - 1)
    pts = " ".join(
        f"{i * step:.1f},{height - 4 - ((v - lo) / span) * (height - 8):.1f}"
        for i, v in enumerate(vals)
    )
    return (f'<svg class="spark" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{len(vals)} results from {_esc(points[0]["date"])} to '
            f'{_esc(points[-1]["date"])}, lowest {lo}, highest {hi}">'
            f'<polyline fill="none" stroke="currentColor" stroke-width="2" points="{pts}"/></svg>')


def render_report(findings, out_path=None):
    v = Path(findings["vault"])
    out = assert_outside_repo(out_path) if out_path else v / REPORT_HTML
    c = findings["counts"]
    h = []

    h.append("<h1>Personal Findings</h1>")
    h.append(f'<p class="muted">Generated {_esc(findings["generated"])} from '
             f'{c["blood_results"]} blood results across {c["distinct_tests"]} tests, '
             f'{c["history_events"]} history events and {c["genotypes"]} genotypes.</p>')
    h.append('<div class="private">PRIVATE &mdash; this page contains personal health data. '
             'It is stored outside the SCLERO37 repository and must never be committed, '
             'uploaded, or shared. Genetic data also concerns your blood relatives.</div>')
    h.append('<div class="notice"><strong>Not medical advice.</strong> This gathers what you '
             'already have and shows it with its limits attached. It does not diagnose, predict, '
             'or tell you what any result means for you. Values are compared only against the '
             'reference range your own laboratory printed. Take it to your rheumatologist.</div>')

    # --- Bloods
    h.append("<h2>Blood results over time</h2>")
    if not findings["bloods"]:
        h.append('<p class="muted">No blood results supplied yet. Add rows to bloods.csv.</p>')
    for b in findings["bloods"]:
        h.append('<div class="card">')
        unit = b["points"][0]["unit"]
        h.append(f'<h3 style="margin:.1rem 0">{_esc(b["test"])}'
                 f'{" (" + _esc(unit) + ")" if unit else ""}</h3>')
        if b["trend"]:
            t = b["trend"]
            h.append(f'<p class="muted">{t["points"]} results over {t["span_days"]} days, '
                     f'{_esc(t["direction"])} at roughly {t["per_year"]:+} {_esc(unit)} per year '
                     f'as a straight line. A direction of travel, not a prediction &mdash; '
                     f'too few points to separate real change from measurement noise.</p>')
        elif b["n"] < 3:
            h.append(f'<p class="muted">{b["n"]} result(s). At least 3 are needed before any '
                     f'direction of travel is worth showing.</p>')
        if b["mixed_labs"]:
            h.append(f'<div class="notice">Results come from more than one laboratory '
                     f'({_esc(", ".join(b["labs"]))}). Assays and ranges differ between labs, so a '
                     f'trend across them may be an artefact. Worth asking whether they are comparable.'
                     f'</div>')
        h.append(_sparkline(b["points"]))
        h.append("<table><thead><tr><th>Date</th><th>Value</th><th>Your lab's range</th>"
                 "<th>Against that range</th></tr></thead><tbody>")
        for p in b["points"]:
            cls = {"within your lab's range": "p-in", "no range supplied": "p-none"}.get(
                p["range_status"], "p-out")
            rng = ("&mdash;" if p["ref_low"] is None and p["ref_high"] is None
                   else f'{"" if p["ref_low"] is None else p["ref_low"]}'
                        f'&ndash;{"" if p["ref_high"] is None else p["ref_high"]}')
            h.append(f'<tr><td>{_esc(p["date"])}</td><td>{_esc(p["value"])}</td><td>{rng}</td>'
                     f'<td><span class="pill {cls}">{_esc(p["range_status"])}</span></td></tr>')
        h.append("</tbody></table></div>")

    # --- History
    h.append("<h2>Medical history timeline</h2>")
    if not findings["history"]:
        h.append('<p class="muted">No history supplied yet. Add rows to history.csv.</p>')
    else:
        h.append('<div class="card"><table><thead><tr><th>Date</th><th>Category</th>'
                 "<th>Event</th><th>Detail</th><th>Source</th></tr></thead><tbody>")
        for e in findings["history"]:
            h.append(f'<tr><td>{_esc(e.get("date"))}</td><td>{_esc(e.get("category"))}</td>'
                     f'<td>{_esc(e.get("event"))}</td><td>{_esc(e.get("detail"))}</td>'
                     f'<td class="muted">{_esc(e.get("source"))}</td></tr>')
        h.append("</tbody></table></div>")

    # --- Genomics
    g = findings["genomics"]
    h.append("<h2>Genetics</h2>")
    h.append('<div class="notice"><strong>Read this before the tables below.</strong> Systemic '
             'sclerosis affects roughly 1 in 10,000 people. Common risk variants shift that by so '
             'little that knowing them changes nothing about your own odds. None of this is a risk '
             'score, and none of it is diagnostic. Consumer genotyping arrays are also not clinical '
             'grade: anything that matters needs confirming in an accredited laboratory.</div>')

    h.append("<h3>Drug-metabolism markers</h3>")
    h.append('<p class="muted">No drug used in systemic sclerosis currently has a CPIC Level A '
             'pharmacogenomic guideline. The markers below are candidates with weak evidence, '
             'listed so you can ask about them, not act on them.</p>')
    if g["pgx"]:
        h.append('<div class="card"><table><thead><tr><th>Marker</th><th>Your genotype</th>'
                 "<th>Drugs</th><th>Evidence</th></tr></thead><tbody>")
        for m in g["pgx"]:
            h.append(f'<tr><td>{_esc(m["star"])}<br><span class="muted">{_esc(m["rsid"])}</span></td>'
                     f'<td><strong>{_esc(m["your_genotype"])}</strong><br>'
                     f'<span class="muted">{_esc(m["assay"])}</span></td>'
                     f'<td>{_esc(m["drugs"])}</td>'
                     f'<td><span class="pill p-out">{_esc(m["evidence"])}</span><br>'
                     f'<span class="muted">{_esc(m["finding"])}<br><em>Limits: '
                     f'{_esc(m["limits"])}</em></span></td></tr>')
        h.append("</tbody></table></div>")
    else:
        h.append('<p class="muted">None of the drug-metabolism markers were found in your '
                 'genotypes.csv.</p>')
    if g["pgx_not_supplied"]:
        h.append(f'<p class="muted">Not supplied: {_esc(", ".join(g["pgx_not_supplied"]))}.</p>')

    h.append("<h3>SSc risk variants you supplied</h3>")
    if g["gwas"]:
        h.append('<div class="card"><table><thead><tr><th>Variant</th><th>Gene</th>'
                 "<th>Your genotype</th><th>AlphaGenome impact</th></tr></thead><tbody>")
        for v_ in g["gwas"]:
            phred = v_.get("avi_phred")
            pct = v_.get("top_percentile")
            score = ("&mdash;" if phred is None
                     else f'Phred {phred:.1f}<br><span class="muted">'
                          f'{"top " + format(pct, ".1f") + "%" if pct is not None else ""}</span>')
            h.append(f'<tr><td>{_esc(v_["rsid"])}</td><td>{_esc(v_["gene"])}</td>'
                     f'<td><strong>{_esc(v_["your_genotype"])}</strong></td><td>{score}</td></tr>')
        h.append("</tbody></table>"
                 '<p class="muted">The AlphaGenome column is a prediction of <em>molecular</em> '
                 'impact for the variant in general. It is not your personal risk and does not '
                 'depend on your genotype.</p></div>')
    else:
        h.append('<p class="muted">None of the 10 panel variants were found in your '
                 'genotypes.csv.</p>')

    h.append("<h3>HLA and antibody subsets</h3>")
    h.append('<div class="card"><table><thead><tr><th>Allele</th><th>Associated subset</th>'
             "<th>Note</th></tr></thead><tbody>")
    for a in findings["hla_notes"]:
        h.append(f'<tr><td>{_esc(a["allele"])}</td><td>{_esc(a["subset"])}</td>'
                 f'<td class="muted">{_esc(a["note"])}</td></tr>')
    h.append(f'</tbody></table><div class="notice">{_esc(findings["hla_caveat"])}</div></div>')

    # --- Questions
    h.append("<h2>Questions to put to your rheumatologist</h2>")
    h.append('<p class="muted">Generated from your own data. These are questions, not conclusions '
             '&mdash; the point is to use your appointment well, not to arrive with answers.</p>')
    h.append('<div class="card"><ol class="q">')
    for q in findings["questions"]:
        h.append(f"<li>{_esc(q)}</li>")
    h.append("</ol></div>")

    h.append(f'<footer>SCLERO37 private n=1 report &middot; generated '
             f'{_esc(findings["generated"])} &middot; source: {_esc(findings["vault"])}<br>'
             f'Research and self-tracking only. Not medical advice, not a diagnosis, '
             f'not a risk score. Never publish this file.</footer>')

    page = REPORT_SHELL.replace("__BODY__", "\n".join(h))
    out.write_text(page)
    os.chmod(out, 0o600)
    return {"report": str(out), "bytes": len(page), **findings["counts"]}


if __name__ == "__main__":
    import sys

    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "init":
        print(json.dumps(init_vault(), indent=2))
    elif cmd == "report":
        f = build_findings()
        print(json.dumps(render_report(f), indent=2))
    elif cmd == "show":
        print(json.dumps(build_findings(), indent=2, default=str))
    else:
        print("usage: python3 personal.py [init|report|show]")
        sys.exit(2)
