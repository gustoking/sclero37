"""Exploratory GSE181549 skin RNA panel. Pass the gzipped GEO matrix as argument."""
from collections import Counter
from math import erfc, sqrt
from statistics import mean, median
import sys

from salb_skin import baseline

# All GPL13497 probes annotated with each selected gene symbol.
PANEL = {
    "TGFB1": ("A_24_P79054",),
    "TGFBR1": ("A_33_P3331451",),
    "TGFBR2": ("A_23_P211957", "A_33_P3313825"),
    "SMAD2": ("A_32_P12580",),
    "SMAD3": ("A_23_P48936",),
    "SMAD7": ("A_23_P55518",),
    "CTGF": ("A_23_P19663",),
    "SERPINE1": ("A_24_P158089",),
    "THBS1": ("A_24_P142118", "A_33_P3415820"),
    "COL1A2": ("A_24_P277934",),
    "COL3A1": ("A_24_P935491",),
    "FN1": ("A_24_P334130",),
    "POSTN": ("A_33_P3511265",),
    "COMP": ("A_24_P264943",),
    "LOX": ("A_23_P122216",),
    "ACTA2": ("A_23_P150053",),
    "DCN": ("A_23_P64873", "A_33_P3382856"),
    "FAP": ("A_23_P56746",),
    "PDGFRB": ("A_23_P421401",),
    "CXCL10": ("A_24_P303091", "A_33_P3343175"),
    "STAT1": ("A_24_P274270",),
    "IFIT1": ("A_23_P52266",),
    "MX1": ("A_23_P17663",),
    "ISG15": ("A_23_P819",),
    "EDN1": ("A_23_P214821", "A_33_P3258392"),
    "NOS3": ("A_33_P3305790",),
    "VWF": ("A_23_P105562", "A_33_P3307267"),
    "PECAM1": ("A_23_P252471", "A_33_P3229402", "A_33_P3405213"),
    "VEGFA": ("A_23_P70398", "A_24_P12401"),
    "ANGPT2": ("A_23_P60079",),
    "KDR": ("A_24_P71973",),
    "CDH5": ("A_33_P3728167",),
}


def rank_p(x, y):
    """Two-sided Mann-Whitney normal approximation with tie and continuity corrections."""
    m, n = len(x), len(y)
    u = sum((a > b) + 0.5 * (a == b) for a in x for b in y)
    ties = sum(t**3 - t for t in Counter(x+y).values())
    variance = m*n/12 * (m+n+1 - ties/((m+n)*(m+n-1)))
    if not variance:
        return 1.0
    return erfc(max(0, abs(u-m*n/2)-0.5) / sqrt(2*variance))


def screen(path):
    ids = {i: i for probes in PANEL.values() for i in probes}
    people = baseline(path, ids, allow_missing=True)
    controls = [p for p in people if p["group"] == "Control"]
    limited = [p for p in people if p["group"] == "Limited"]
    positive = [p for p in limited if p["anti-centromere"] == "Positive"]
    assert len(positive) == 13
    results = []
    for gene, probes in PANEL.items():
        def signals(group):
            return [mean(person[i] for i in probes) for person in group
                    if all(person[i] is not None for i in probes)]
        ref = signals(controls)
        for label, group in (("limited", limited), ("limited_ACA_positive", positive)):
            obs = signals(group)
            results.append((rank_p(obs, ref), label, gene, len(obs), len(ref),
                            2**(mean(obs)-mean(ref)), 2**(median(obs)-median(ref))))
    # Holm step-down correction across both overlapping comparisons and all genes.
    adjusted = 0.0
    print("group,gene,n,controls,ratio,median_ratio,p_rank,p_holm")
    for i, (p, label, gene, n, nc, ratio, med) in enumerate(sorted(results)):
        adjusted = min(1.0, max(adjusted, p*(len(results)-i)))
        print(f"{label},{gene},{n},{nc},{ratio:.3f},{med:.3f},{p:.6g},{adjusted:.6g}")


if __name__ == "__main__":
    screen(sys.argv[1])
