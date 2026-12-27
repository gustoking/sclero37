"""Print-ready A4 Clinician & Rheumatologist Research Dossier generator (HTML + Chrome PDF)."""
import tempfile
import html
import json
import subprocess
from datetime import datetime
from pathlib import Path

import counting
from meta import compute_sclero_meta_analyses


def _safe_json(raw, default):
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


def build_clinician_dossier(c, g, html_out="reports/SCLERO37-Clinician-Dossier.html", pdf_out="reports/SCLERO37-Clinician-Dossier.pdf"):
    """Generate an independently composed, print-ready A4 Clinician Dossier (HTML + PDF)."""
    import engine as eng

    esc = lambda v: html.escape("" if v is None else str(v))
    prisma = eng.compute_prisma_counts(c)
    agreement = eng.compute_dual_agreement(c, sync_db=False)
    metas = compute_sclero_meta_analyses(c)
    triage_count = c.execute("select count(*) from owner_triage").fetchone()[0] if _table_exists(c, "owner_triage") else 0
    clinician_verdicts = c.execute("select count(*) from verdict").fetchone()[0]

    studies = c.execute(
        """select d.pmid, m.cohort_name, m.study_design, m.n_at_risk, m.n_total, m.events_n,
                  m.auc_apparent, m.auc_corrected, m.effect_value, m.ci_low, m.ci_high,
                  m.p_numeric, m.outcome_domain, m.hand_disability_scale, m.rob_tool,
                  m.rob_overall, m.verdict_signal, m.model
           from study_metrics m join docs d on d.id=m.doc
           order by d.pmid, m.id"""
    ).fetchall()

    ror_strat = c.execute(
        """select endpoint, drug, stratum, a_count, ror, ci_low, ci_high, signal_flag
           from faers_ror_stratified order by endpoint, drug, stratum"""
    ).fetchall()

    ag_rows = (
        c.execute(
            """select rsid, gene, variant_grch38, locus_role, avi_phred, top_percentile,
                      top_modality, status, atlas_url, gwas_pmid
               from alphagenome_variants order by coalesce(avi_phred, -1) desc, gene"""
        ).fetchall()
        if _table_exists(c, "alphagenome_variants")
        else []
    )

    strat_map = {}
    for ep, dr, st, a_n, ror, lo, hi, flg in ror_strat:
        strat_map.setdefault((ep, dr), {})[st] = (a_n, ror, lo, hi, flg)

    def fmt_ror(t):
        if not t:
            return "—"
        a_n, ror, lo, hi, flg = t
        tag = "ELEV" if flg == "elevated" else ("MILD" if flg == "mild" else "OK")
        return f"<strong>{ror:.2f}</strong> [{lo:.2f}–{hi:.2f}] <span class='tag {flg}'>{tag}</span> (n={a_n:,})"

    meta_html = ""
    for mp in metas:
        loo_rows = "".join(
            f"<tr><td>Omit {esc(x['omitted'])} (PMID {esc(x['omitted_pmid'])})</td>"
            f"<td><strong>{x['pooled_re']}</strong> [{x['ci_low_re']}–{x['ci_high_re']}]</td>"
            f"<td>{x['i2_pct']}%</td><td>p={x['p_value']}</td></tr>"
            for x in mp.get("leave_one_out") or []
        )
        st_rows = "".join(
            f"<tr><td>{esc(s['label'])}</td><td>PMID {esc(s['pmid'])}</td><td>{esc(s['n_total'] or '—')}</td>"
            f"<td><strong>{s['estimate']}</strong> [{s['ci_low']}–{s['ci_high']}]</td>"
            f"<td>{s['weight_pct']}%</td><td>{esc(s['rob'].upper())}</td></tr>"
            for s in mp["studies"]
        )
        meta_html += f"""
        <div class="box">
          <h3>{esc(mp['title'])}</h3>
          <p class="kpi-line">Pooled Random-Effects (DerSimonian–Laird): <strong>{esc(mp['metric_label'])} = {mp['pooled_re']} [95% CI {mp['ci_low_re']}–{mp['ci_high_re']}]</strong> · p = {mp['p_value']} · Cochran's Q = {mp['q_stat']} (df={mp['df']}) · I&sup2; = {mp['i2_pct']}% · &tau;&sup2; = {mp['tau2']}</p>
          <table>
            <thead><tr><th>Trial</th><th>PMID</th><th>n</th><th>Estimate [95% CI]</th><th>RE Weight</th><th>RoB-2</th></tr></thead>
            <tbody>{st_rows}</tbody>
          </table>
          {"<h4>Leave-One-Out Sensitivity</h4><table><thead><tr><th>Sensitivity Scenario</th><th>Pooled RE [95% CI]</th><th>I&sup2;</th><th>p-value</th></tr></thead><tbody>" + loo_rows + "</tbody></table>" if loo_rows else ""}
          <p class="note">{esc(mp.get('caveat', ''))}</p>
        </div>"""

    study_trs = ""
    for r in studies:
        pmid, cohort, design, n_risk, n_tot, ev_n, a_app, a_cor, ev_val, lo, hi, p_num, dom, h_scale, r_tool, r_ov, sig, mdl = r
        num_s = []
        if a_app is not None:
            num_s.append(f"AUC {a_app}→{a_cor}")
        elif ev_val is not None:
            num_s.append(f"Est {ev_val}")
        if lo is not None and hi is not None:
            num_s.append(f"[{lo}–{hi}]")
        if p_num is not None:
            num_s.append(f"p={p_num}")
        study_trs += (
            f"<tr><td><strong>{esc(pmid)}</strong><br><small>{esc(mdl)}</small></td>"
            f"<td>{esc(cohort)}<br><small>{esc(design)}</small></td>"
            f"<td>n={esc(n_risk or n_tot or '—')}{f' / ev={ev_n}' if ev_n is not None else ''}</td>"
            f"<td>{esc(' '.join(num_s) or '—')}</td>"
            f"<td>{esc(h_scale or 'Not measured')}</td>"
            f"<td><strong>{esc(r_tool or 'n/a')}</strong>: {esc((r_ov or 'unclear').upper())}</td>"
            f"<td>{esc(sig)}</td></tr>"
        )

    ror_trs = "".join(
        f"<tr><td>{esc(ep)}</td><td><strong>{esc(dr)}</strong></td>"
        f"<td>{fmt_ror(st_d.get('all_faers'))}</td>"
        f"<td>{fmt_ror(st_d.get('pah_indicated'))}</td>"
        f"<td>{fmt_ror(st_d.get('non_pah'))}</td></tr>"
        for (ep, dr), st_d in sorted(strat_map.items())
    )

    ag_trs = "".join(
        f"<tr><td><strong>{esc(r[1])}</strong><br><small>{esc(r[0])}</small></td>"
        f"<td><code>{esc(r[2])}</code></td>"
        f"<td>{esc(r[3])}</td>"
        f"<td>{f'<strong>{r[4]:.2f}</strong> (Top {r[5]:.2f}%)' if r[4] is not None else esc(r[7])}</td>"
        f"<td>{esc(r[6] or '—')}</td>"
        f"<td>PMID {esc(r[9])}</td></tr>"
        for r in ag_rows
    )

    ts_label = datetime.now().astimezone().strftime("%d %b %Y, %H:%M %Z")
    # Screen-only note: the PDF printed from this page is not counted, so it must not say it is.
    count_block = ""
    if counting.enabled():
        count_block = ("<style>@media print{.count-note{display:none}}</style>"
                       + counting.footer_note("../index.html") + counting.snippet() + "\n")
    doc_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SCLERO37 Clinician &amp; Methodology Research Dossier</title>
<style>
@page {{ size: A4; margin: 15mm 14mm; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif; color: #162422; font-size: 9.2pt; line-height: 1.44; margin: 0; }}
h1 {{ font-size: 16pt; margin: 0 0 4pt; color: #005952; letter-spacing: -0.015em; }}
h2 {{ font-size: 11.5pt; color: #005952; border-bottom: 1.4pt solid #005952; padding-bottom: 2.5pt; margin: 14pt 0 6pt; page-break-after: avoid; }}
h3 {{ font-size: 10pt; margin: 8pt 0 4pt; color: #007a74; page-break-after: avoid; }}
h4 {{ font-size: 9pt; margin: 6pt 0 3pt; color: #485e5a; }}
.banner {{ border: 1pt solid #f3cba7; border-left: 3pt solid #c2590a; background: #fef2e8; color: #9a3412; padding: 7pt 9pt; border-radius: 4pt; margin: 8pt 0; font-size: 8.6pt; }}
.grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8pt; margin-bottom: 8pt; }}
.box {{ border: 0.75pt solid #d8e3e0; border-radius: 4pt; padding: 7pt 9pt; margin-bottom: 8pt; page-break-inside: avoid; }}
table {{ width: 100%; border-collapse: collapse; font-size: 8pt; margin: 4pt 0 6pt; font-variant-numeric: tabular-nums; }}
th, td {{ border: 0.5pt solid #d8e3e0; padding: 3.5pt 5pt; text-align: left; vertical-align: top; }}
th {{ background: #f2f7f5; font-weight: 700; color: #162422; }}
.kpi-line {{ font-size: 8.6pt; margin: 3pt 0 5pt; }}
.note {{ font-size: 8pt; color: #485e5a; margin: 4pt 0 0; }}
.tag {{ display: inline-block; padding: 0.5pt 3.5pt; border-radius: 3pt; font-size: 7pt; font-weight: 700; }}
.tag.elevated {{ background: #fdecec; color: #9f1d1d; }}
.tag.mild {{ background: #fef2e8; color: #9a3412; }}
.tag.not_elevated {{ background: #e6f4f1; color: #005952; }}
.page-break {{ page-break-before: always; }}
/* On a screen: readable sizes, side padding, and wide tables that scroll inside themselves.
   Print (and the PDF made from this page) is untouched. */
@media screen {{
  body {{ padding: 16px; max-width: 60rem; margin: 0 auto; font-size: 11pt; }}
  table, .note, .kpi-line {{ font-size: 10pt; }}
}}
@media screen and (max-width: 1000px) {{
  table {{ display: block; overflow-x: auto; -webkit-overflow-scrolling: touch; }}
  .grid2 {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body>
  <h1>SCLERO37 · Systemic Sclerosis Evidence &amp; Methodology Dossier</h1>
  <div style="font-size:8.6pt;color:#455c65;margin-bottom:6pt">
    Generated {esc(ts_label)} · Protocol v1.0 (<code>PROTOCOL.md</code>) · Local Reproducible SQLite Corpus ({prisma['screening']['unique_records_in_db']} papers, {prisma['eligibility_and_synthesis']['full_text_xml_available']} full-text XMLs)
  </div>
  <div class="banner">
    <strong>2-Tier Governance Status:</strong>
    Tier 1 Owner Provenance/Relevance Triage: <strong>{triage_count}</strong> &nbsp;|&nbsp;
    Tier 2 Clinician / Methodologist Peer Review: <strong>{clinician_verdicts} (PENDING)</strong>.<br>
    <strong>Strict Research Notice:</strong> Compiled for clinician &amp; researcher methodology review. Zero personal clinical advice, zero diagnostic claims, and zero auto-promotion of AI extractions.
  </div>

  <h2>1. Primary Question &amp; PRISMA 2020 Provenance</h2>
  <p><strong>Headline Question:</strong> {esc(g['question'])}</p>
  <div class="grid2">
    <div class="box">
      <h3>PRISMA 2020 Flow Counts (Live SQLite)</h3>
      <p>Database hits logged: <strong>{prisma['identification']['database_hits_logged']}</strong> · ClinicalTrials registers: <strong>{prisma['identification']['registers_clinicaltrials']}</strong> · Preprints: <strong>{prisma['identification']['preprints_biorxiv_medrxiv']}</strong><br>
      Unique records screened: <strong>{prisma['screening']['unique_records_in_db']}</strong> · Excluded: <strong>{prisma['screening']['excluded_archived_or_rejected']}</strong><br>
      Full-text XML assessed: <strong>{prisma['eligibility_and_synthesis']['full_text_xml_available']}</strong> · AI extracted: <strong>{prisma['eligibility_and_synthesis']['studies_extracted_ai']}</strong> · Dual-model reviewed: <strong>{prisma['eligibility_and_synthesis']['studies_dual_model_reviewed']}</strong></p>
    </div>
    <div class="box">
      <h3>Dual-Model Per-Field Agreement</h3>
      <p>Dual-reviewed papers: <strong>{agreement['dual_reviewed_papers']}</strong> · Verdict &kappa;: <strong>{agreement.get('verdict_kappa') if agreement.get('verdict_kappa') is not None else 'n/a'}</strong> · RoB Weighted &kappa;<sub>w</sub>: <strong>{agreement.get('rob_weighted_kappa') if agreement.get('rob_weighted_kappa') is not None else 'n/a'}</strong> (never cross-field pooled)<br>
      <strong>Directional check only:</strong> first reading more favourable in <strong>{agreement.get('optimism_gradient',{}).get('pass1_more_favorable',0)}</strong> papers, critical second reading in <strong>{agreement.get('optimism_gradient',{}).get('pass2_more_favorable',0)}</strong> (two-sided sign test p={agreement.get('optimism_gradient',{}).get('sign_test_p','n/a')}). The critic sees the first reading, so this is not evidence of model optimism.<br>
      Open substantive conflicts for Tier-2 clinician adjudication: <strong>{sum(1 for q in agreement['queue'] if q['status']=='open')}</strong></p>
    </div>
  </div>

  <h2>2. Random-Effects Meta-Analysis (DerSimonian–Laird + Leave-One-Out)</h2>
  {meta_html}

  <h2>3. Base-Rate Ceiling &amp; Decision-Curve Summary (CAP PMID 27111549)</h2>
  <div class="box">
    <table>
      <thead><tr><th>Stratum</th><th>6-Month DU Risk</th><th>Model AUC</th><th>Action Threshold (p<sub>t</sub>)</th><th>PPV</th><th>Net Benefit vs Treat-None</th></tr></thead>
      <tbody>
        <tr><td>Ulcer-Naive SSc (CAP bootstrap)</td><td>4.1%</td><td>0.633</td><td>10%</td><td>~7.1%</td><td>&le; 0.000 (Does NOT beat Treat-None)</td></tr>
        <tr><td>Prior-DU SSc (CAP bootstrap)</td><td>22.0%</td><td>0.633</td><td>15%</td><td>~33.4%</td><td>Positive net benefit (+0.07 to +0.09)</td></tr>
        <tr><td>Prior-DU SSc (Improved Serial NVC)</td><td>22.0%</td><td>0.780</td><td>15%</td><td>~43.8%</td><td>Strong positive net benefit (+0.11+)</td></tr>
      </tbody>
    </table>
    <p class="note">Implication: At a 4.1% 6-month event rate, sharpening capillaroscopy cannot overcome base-rate dilution. Clinical utility requires enriching the prior-DU stratum (22%) or pairing NVC with validated hand-disability endpoints.</p>
  </div>

  <h2>4. Computable Numeric Study Metrics &amp; Risk-of-Bias Matrix</h2>
  <table>
    <thead><tr><th>PMID / Model</th><th>Cohort / Design</th><th>Sample</th><th>Numeric Estimate</th><th>Hand Disability</th><th>RoB Tool &amp; Overall</th><th>Signal</th></tr></thead>
    <tbody>{study_trs}</tbody>
  </table>

  <h2>5. PAH-Stratified openFDA FAERS 2&times;2 ROR &amp; Negative Control</h2>
  <p class="note">Denominator-adjusted disproportionality across ~21M FDA reports. Raw unnormalized report counts are excluded to prevent volume and PAH channelling inversions. Tooth Fracture serves as a biologically unrelated negative control.</p>
  <table>
    <thead><tr><th>Endpoint</th><th>Drug</th><th>All FAERS ROR [95% CI]</th><th>PAH-Indicated ROR</th><th>Non-PAH ROR</th></tr></thead>
    <tbody>{ror_trs}</tbody>
  </table>

  <h2>6. AlphaGenome SSc GWAS Regulatory &amp; Coding Variant Impact (Research Only)</h2>
  <p class="note">Molecular/functional annotation only via Google DeepMind AlphaGenome Atlas (GRCh38). Not for clinical diagnosis or personal genetic risk prediction.</p>
  <table>
    <thead><tr><th>Gene / rsID</th><th>GRCh38 Variant</th><th>Published SSc Locus Role</th><th>AVI Phred (Top %)</th><th>Top Modality</th><th>GWAS Ref</th></tr></thead>
    <tbody>{ag_trs or '<tr><td colspan="6">Pending live AlphaGenome Atlas scoring (`python3 engine.py genomics`).</td></tr>'}</tbody>
  </table>
{count_block}</body>
</html>"""

    Path(html_out).parent.mkdir(parents=True, exist_ok=True)
    Path(html_out).write_text(doc_html)

    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    pdf_ok = False
    if Path(chrome).is_file():
        abs_html = Path(html_out).resolve()
        abs_pdf = Path(pdf_out).resolve()
        # Its own throwaway profile, so the print job never touches a Chrome the
        # owner has open.
        with tempfile.TemporaryDirectory(prefix="sclero37-pdf-") as profile:
            res = subprocess.run(
                [
                    chrome,
                    "--headless=new",
                    "--disable-gpu",
                    f"--user-data-dir={profile}",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={abs_pdf}",
                    f"file://{abs_html}",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
        pdf_ok = res.returncode == 0 and abs_pdf.is_file() and abs_pdf.stat().st_size > 1000
    return {
        "html_path": str(html_out),
        "pdf_path": str(pdf_out) if pdf_ok else None,
        "pdf_bytes": Path(pdf_out).stat().st_size if pdf_ok else 0,
    }


def _table_exists(c, name):
    return bool(c.execute("select 1 from sqlite_master where type='table' and name=?", (name,)).fetchone())
