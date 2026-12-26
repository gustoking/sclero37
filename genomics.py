"""Google DeepMind AlphaGenome Variant Impact (AVI) scoring for SSc GWAS loci (Research Use Only)."""
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

AVI_SKILL_DIR = Path(
    os.environ.get(
        "ALPHAGENOME_AVI_SKILL_DIR",
        str(Path.home() / ".gemini/config/plugins/genomics/skills/alphagenome_variant_impact_score"),
    )
)
LINKS_SKILL_DIR = Path(
    os.environ.get(
        "ALPHAGENOME_LINKS_SKILL_DIR",
        str(Path.home() / ".gemini/config/plugins/genomics/skills/alphagenome_atlas_website_links"),
    )
)
AVI_SCRIPT = AVI_SKILL_DIR / "scripts" / "alphagenome_atlas_avi.py"
LINKS_SCRIPT = LINKS_SKILL_DIR / "scripts" / "alphagenome_atlas_links.py"

# 10 landmark published Systemic Sclerosis GWAS risk variants (GRCh38 verified via Ensembl)
SSC_GWAS_VARIANTS = [
    {
        "rsid": "rs35677470",
        "gene": "DNASE1L3",
        "variant": "chr3:58197909:G>A",
        "locus_role": "Coding missense R206C — flagship ACA+ limited SSc susceptibility locus",
        "gwas_pmid": "24285610",
    },
    {
        "rsid": "rs2004640",
        "gene": "IRF5",
        "variant": "chr7:128938247:T>G",
        "locus_role": "Type I interferon regulatory factor — exon 1B alternative splice site",
        "gwas_pmid": "20383147",
    },
    {
        "rsid": "rs10488631",
        "gene": "TNPO3/IRF5",
        "variant": "chr7:128954129:T>C",
        "locus_role": "Strongest non-HLA SSc GWAS risk signal (IFN pathway)",
        "gwas_pmid": "20383147",
    },
    {
        "rsid": "rs7574865",
        "gene": "STAT4",
        "variant": "chr2:191099907:T>G",
        "locus_role": "T-cell Th1/Th17 & IFN signaling (lcSSc & dcSSc)",
        "gwas_pmid": "20383147",
    },
    {
        "rsid": "rs10516487",
        "gene": "BANK1",
        "variant": "chr4:101829919:G>A",
        "locus_role": "Coding missense R61H — B-cell scaffold protein (dcSSc & autoantibodies)",
        "gwas_pmid": "19578364",
    },
    {
        "rsid": "rs13277113",
        "gene": "BLK",
        "variant": "chr8:11491677:G>A",
        "locus_role": "Regulatory B-lymphoid tyrosine kinase (ACA+ limited SSc)",
        "gwas_pmid": "20209622",
    },
    {
        "rsid": "rs2056626",
        "gene": "CD247",
        "variant": "chr1:167451188:T>G",
        "locus_role": "T-cell receptor zeta chain (SSc immune activation)",
        "gwas_pmid": "20383147",
    },
    {
        "rsid": "rs763361",
        "gene": "CD226",
        "variant": "chr18:69864406:T>C",
        "locus_role": "Coding missense Gly307Ser — T/NK-cell adhesion (SSc + ILD)",
        "gwas_pmid": "21743469",
    },
    {
        "rsid": "rs3790567",
        "gene": "IL12RB2",
        "variant": "chr1:67356694:A>G",
        "locus_role": "Interleukin-12 receptor beta-2 (T-cell cytokine axis)",
        "gwas_pmid": "21383967",
    },
    {
        "rsid": "rs1378942",
        "gene": "CSK",
        "variant": "chr15:74785026:C>A",
        "locus_role": "C-Src tyrosine kinase (fibroblast & B-cell activation)",
        "gwas_pmid": "22421310",
    },
]


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _build_atlas_url(variant_str):
    """Build canonical clickable AlphaGenome Atlas deep-link for a variant."""
    # Variant format: chr3:58197909:G>A -> https://deepmind.google.com/science/alphagenome/atlas?v=...
    if LINKS_SCRIPT.is_file():
        try:
            r = subprocess.run(
                ["uv", "run", "--project", str(LINKS_SKILL_DIR), str(LINKS_SCRIPT), "--variant", variant_str],
                capture_output=True,
                text=True,
                timeout=30,
            )
            for line in r.stdout.splitlines():
                if "https://deepmind.google.com/science/alphagenome/atlas" in line:
                    idx = line.index("https://")
                    return line[idx:].strip().split()[0]
        except Exception:
            pass
    return "https://deepmind.google.com/science/alphagenome/atlas?" + urlencode({"v": variant_str})


def run_alphagenome_ssc_panel(c, out_json="state/alphagenome_ssc.json"):
    """Score all 10 published SSc GWAS variants via Google DeepMind AlphaGenome Atlas AVI API."""
    if not AVI_SCRIPT.is_file():
        raise FileNotFoundError(f"AlphaGenome AVI script not found at {AVI_SCRIPT}")

    out_path = Path(out_json).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    variant_args = [v["variant"] for v in SSC_GWAS_VARIANTS]

    cmd = [
        "uv",
        "run",
        "--project",
        str(AVI_SKILL_DIR),
        str(AVI_SCRIPT),
        "query",
        *variant_args,
        "--include_features",
        "--include_track_info",
        "--format",
        "json",
        "-o",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"AlphaGenome AVI query failed (exit {res.returncode}): {res.stderr.strip() or res.stdout.strip()}")

    raw = json.loads(out_path.read_text())
    records = raw if isinstance(raw, list) else (raw.get("results") or raw.get("variants") or [])
    by_var = {}
    for rec in records:
        vkey = str(rec.get("variant") or "")
        if vkey:
            by_var[vkey] = rec

    ts = _now()
    saved = []
    for meta in SSC_GWAS_VARIANTS:
        vstr = meta["variant"]
        rec = by_var.get(vstr)
        atlas_url = _build_atlas_url(vstr)
        if rec:
            feat_map = {k: v for k, v in rec.items() if k.startswith("fi_") and v is not None}
            track_map = {k: v for k, v in rec.items() if k.startswith("track_") and v is not None}
            phred = float(rec["avi_phred"]) if rec.get("avi_phred") is not None else None
            raw_s = float(rec["avi_raw"]) if rec.get("avi_raw") is not None else None
            quant = float(rec["avi_quantile"]) if rec.get("avi_quantile") is not None else None
            pct = float(rec["top_percentile"]) if rec.get("top_percentile") is not None else None
            top_mod = str(rec.get("top_modality") or "")
            top_fi = float(rec["top_feature_importance"]) if rec.get("top_feature_importance") is not None else None
            status = "scored"
        else:
            feat_map, track_map = {}, {}
            phred = raw_s = quant = pct = top_fi = None
            top_mod = ""
            status = "not_returned"

        with c:
            c.execute(
                """insert or replace into alphagenome_variants(
                    rsid, gene, locus_role, variant_grch38, gwas_pmid,
                    avi_phred, avi_raw, avi_quantile, top_percentile,
                    top_modality, top_feature_importance, feature_json,
                    track_json, atlas_url, status, updated
                ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    meta["rsid"],
                    meta["gene"],
                    meta["locus_role"],
                    vstr,
                    meta["gwas_pmid"],
                    round(phred, 2) if phred is not None else None,
                    round(raw_s, 4) if raw_s is not None else None,
                    round(quant, 6) if quant is not None else None,
                    round(pct, 4) if pct is not None else None,
                    top_mod,
                    round(top_fi, 4) if top_fi is not None else None,
                    json.dumps(feat_map),
                    json.dumps(track_map),
                    atlas_url,
                    status,
                    ts,
                ),
            )
        saved.append(
            {
                "rsid": meta["rsid"],
                "gene": meta["gene"],
                "variant": vstr,
                "avi_phred": round(phred, 2) if phred is not None else None,
                "top_percentile": round(pct, 4) if pct is not None else None,
                "top_modality": top_mod,
                "atlas_url": atlas_url,
                "status": status,
            }
        )

    # Mark AlphaGenome research suggestion as live_ready / scored in research_suggestions
    with c:
        c.execute(
            "update research_suggestions set status='live_ready' "
            "where slug in ('alphagenome-noncoding-gwas','alphagenome-regulatory-variants')"
        )
    return {"scored": sum(1 for x in saved if x["status"] == "scored"), "total": len(saved), "variants": saved}
