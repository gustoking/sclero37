"""Pure-stdlib DerSimonian-Laird Random-Effects Meta-Analysis engine for SCLERO37."""
import math


def der_simonian_laird(studies, scale="log_ratio"):
    """
    Compute exact DerSimonian-Laird random-effects pooled estimate, 95% CI,
    Cochran's Q, I^2 heterogeneity, tau^2, and leave-one-out sensitivity.

    Each item in `studies` must provide:
      - label (str)
      - pmid (str)
      - estimate (float): raw ratio (RR/HR/OR > 0) if scale=='log_ratio', else mean diff
      - ci_low (float) & ci_high (float) OR se (float) on the working scale
      - n_total (int, optional)
      - rob (str, optional): RoB-2 / PROBAST overall grade
    """
    if len(studies) < 2:
        raise ValueError("Meta-analysis requires at least 2 studies")

    parsed = []
    for s in studies:
        est = float(s["estimate"])
        if scale == "log_ratio":
            if est <= 0:
                raise ValueError(f"Non-positive ratio {est} for {s.get('label')}")
            y = math.log(est)
            if "se" in s and s["se"] is not None:
                se = float(s["se"])
            else:
                lo = float(s["ci_low"])
                hi = float(s["ci_high"])
                if lo <= 0 or hi <= lo:
                    raise ValueError(f"Invalid ratio CI [{lo}, {hi}] for {s.get('label')}")
                se = (math.log(hi) - math.log(lo)) / (2.0 * 1.96)
        else:
            y = est
            if "se" in s and s["se"] is not None:
                se = float(s["se"])
            else:
                lo = float(s["ci_low"])
                hi = float(s["ci_high"])
                if hi <= lo:
                    raise ValueError(f"Invalid CI [{lo}, {hi}] for {s.get('label')}")
                se = (hi - lo) / (2.0 * 1.96)
        if se <= 0:
            raise ValueError(f"Non-positive SE for {s.get('label')}")
        parsed.append(
            {
                "label": str(s["label"]),
                "pmid": str(s.get("pmid") or ""),
                "n_total": s.get("n_total"),
                "rob": str(s.get("rob") or "unclear"),
                "y": y,
                "v": se * se,
                "se": se,
                "raw_est": est,
                "raw_lo": math.exp(y - 1.96 * se) if scale == "log_ratio" else (y - 1.96 * se),
                "raw_hi": math.exp(y + 1.96 * se) if scale == "log_ratio" else (y + 1.96 * se),
            }
        )

    def _pool(items):
        k = len(items)
        w_fe = [1.0 / x["v"] for x in items]
        sum_w = sum(w_fe)
        theta_fe = sum(w * x["y"] for w, x in zip(w_fe, items)) / sum_w
        se_fe = math.sqrt(1.0 / sum_w)
        q = sum(w * ((x["y"] - theta_fe) ** 2) for w, x in zip(w_fe, items))
        df = k - 1
        c_denom = sum_w - (sum(w * w for w in w_fe) / sum_w)
        tau2 = max(0.0, (q - df) / c_denom) if (df > 0 and c_denom > 0) else 0.0
        i2 = max(0.0, ((q - df) / q) * 100.0) if (df > 0 and q > 0) else 0.0

        w_re = [1.0 / (x["v"] + tau2) for x in items]
        sum_wre = sum(w_re)
        theta_re = sum(w * x["y"] for w, x in zip(w_re, items)) / sum_wre
        se_re = math.sqrt(1.0 / sum_wre)
        z = theta_re / se_re if se_re > 0 else 0.0
        p_val = math.erfc(abs(z) / math.sqrt(2.0))

        def _tx(val):
            return math.exp(val) if scale == "log_ratio" else val

        return {
            "k": k,
            "scale": scale,
            "pooled_re": round(_tx(theta_re), 3),
            "ci_low_re": round(_tx(theta_re - 1.96 * se_re), 3),
            "ci_high_re": round(_tx(theta_re + 1.96 * se_re), 3),
            "pooled_fe": round(_tx(theta_fe), 3),
            "ci_low_fe": round(_tx(theta_fe - 1.96 * se_fe), 3),
            "ci_high_fe": round(_tx(theta_fe + 1.96 * se_fe), 3),
            "z_score": round(z, 3),
            "p_value": round(p_val, 5),
            "q_stat": round(q, 3),
            "df": df,
            "tau2": round(tau2, 4),
            "i2_pct": round(i2, 1),
            "weights_pct": [round((w / sum_wre) * 100.0, 1) for w in w_re],
        }

    main = _pool(parsed)
    study_rows = []
    for x, wt in zip(parsed, main["weights_pct"]):
        study_rows.append(
            {
                "label": x["label"],
                "pmid": x["pmid"],
                "n_total": x["n_total"],
                "rob": x["rob"],
                "estimate": round(x["raw_est"], 3),
                "ci_low": round(x["raw_lo"], 3),
                "ci_high": round(x["raw_hi"], 3),
                "weight_pct": wt,
            }
        )

    loo = []
    if len(parsed) >= 3:
        for i in range(len(parsed)):
            sub = [x for j, x in enumerate(parsed) if j != i]
            sub_res = _pool(sub)
            loo.append(
                {
                    "omitted": parsed[i]["label"],
                    "omitted_pmid": parsed[i]["pmid"],
                    "pooled_re": sub_res["pooled_re"],
                    "ci_low_re": sub_res["ci_low_re"],
                    "ci_high_re": sub_res["ci_high_re"],
                    "i2_pct": sub_res["i2_pct"],
                    "p_value": sub_res["p_value"],
                }
            )

    main["studies"] = study_rows
    main["leave_one_out"] = loo
    return main


def compute_sclero_meta_analyses(c):
    """Build grounded random-effects meta-analyses from verified SCLERO37 RCTs & numeric study_metrics."""
    pools = []

    # 1. Bosentan for Prevention of NEW Digital Ulcers (3 grounded RCTs in SQLite)
    # RAPIDS-1 (PMID 15593188, n=122): mean new DUs 1.4 vs 2.7 -> RR 0.52 (48% reduction, p=0.0083)
    # RAPIDS-2 (PMID 20805294, n=188): mean new DUs 1.9 vs 2.7 -> RR 0.70 (30% reduction, p=0.04)
    # Phat Vietnam RCT (PMID 36278776, n=70): mean new DUs 0.22 vs 0.52 -> RR 0.42 (58% reduction, p<0.05; high RoB)
    bos_studies = [
        {
            "label": "RAPIDS-1 (Bosentan vs Placebo, 16wk)",
            "pmid": "15593188",
            "n_total": 122,
            "rob": "low",
            "estimate": 0.52,
            "se": abs(math.log(0.52)) / 2.64,  # exact from two-sided p=0.0083 (z=2.64)
        },
        {
            "label": "RAPIDS-2 (Bosentan vs Placebo, 24wk)",
            "pmid": "20805294",
            "n_total": 188,
            "rob": "low",
            "estimate": 0.70,
            "se": abs(math.log(0.70)) / 2.05,  # exact from two-sided p=0.04 (z=2.05)
        },
        {
            "label": "Phat 2025 Vietnam (Bosentan vs Nifedipine, 16wk)",
            "pmid": "36278776",
            "n_total": 70,
            "rob": "high",
            "estimate": 0.42,
            "se": abs(math.log(0.42)) / 1.96,  # conservative SE from p<0.05 (z=1.96)
        },
    ]
    bos_res = der_simonian_laird(bos_studies, scale="log_ratio")
    bos_res["id"] = "bosentan_new_du"
    bos_res["title"] = "Bosentan for Preventing NEW Digital Ulcers (Rate Ratio < 1.0 favors Bosentan)"
    bos_res["metric_label"] = "Rate Ratio (RR)"
    bos_res["null_line"] = 1.0
    bos_res["caveat"] = (
        "Leave-one-out sensitivity shows omitting high-RoB Phat 2025 shifts pooled RR from "
        f"{bos_res['pooled_re']} to "
        f"{next((x['pooled_re'] for x in bos_res['leave_one_out'] if x['omitted_pmid']=='36278776'), 'n/a')} "
        "(two double-blind placebo RCTs alone). All 3 trials enrolled prior-DU / high-risk SSc; zero proven benefit in ulcer-naive Raynaud's or ulcer healing."
    )
    pools.append(bos_res)

    # 2. Dynamic SQLite study_metrics pooling for any outcome_domain with >=2 distinct PMIDs having numeric estimate + 95% CI
    rows = c.execute(
        """select d.pmid, m.cohort_name, m.n_total, m.outcome_domain, m.effect_value,
                  m.ci_low, m.ci_high, m.rob_overall, m.metric_type
           from study_metrics m join docs d on d.id=m.doc
           where m.effect_value is not null and m.ci_low is not null and m.ci_high is not null
             and m.ci_high > m.ci_low
           group by d.pmid, m.outcome_domain"""
    ).fetchall()
    by_dom = {}
    for r in rows:
        by_dom.setdefault(r[3] or "other", []).append(r)
    for dom, items in by_dom.items():
        if len(items) < 2:
            continue
        is_ratio = all(x[4] > 0 and x[5] > 0 and (x[8] or "").upper() in ("HR", "OR", "RR") for x in items)
        res = der_simonian_laird(
            [
                {
                    "label": f"{x[1]} (PMID {x[0]})",
                    "pmid": str(x[0]),
                    "n_total": x[2],
                    "rob": x[7] or "unclear",
                    "estimate": x[4],
                    "ci_low": x[5],
                    "ci_high": x[6],
                }
                for x in items
            ],
            scale="log_ratio" if is_ratio else "difference",
        )
        res["id"] = f"db_pool_{dom}"
        res["title"] = f"Live SQLite Pool: {dom.replace('_', ' ').title()}"
        res["metric_label"] = "Pooled Ratio" if is_ratio else "Pooled Estimate"
        res["null_line"] = 1.0 if is_ratio else 0.0
        res["caveat"] = "Auto-pooled directly from computable numeric study_metrics rows in SQLite."
        pools.append(res)

    return pools
