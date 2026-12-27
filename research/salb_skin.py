"""Descriptive, baseline-only analysis of public GSE181549 series matrix (Python 3)."""
import csv
import gzip
import random
import sys
from collections import Counter
from math import isfinite
from statistics import mean, median, quantiles

# Agilent GPL13497 GENE_SYMBOL, one probe per gene. COL1A1 provides context.
PROBES = {"A_24_P407717": "GRB2", "A_33_P3338928": "DAB2",
          "A_24_P74981": "KDM1A", "A_33_P3304668": "COL1A1"}


def baseline(path, probes=PROBES, *, allow_missing=False):
    fields, signals = [], {}
    with gzip.open(path, "rt") as stream:
        for row in csv.reader(stream, delimiter="\t"):
            if not row:
                continue
            key, values = row[0], row[1:]
            if key == "!Sample_characteristics_ch1":
                fields.append(values)
            elif key == "!Sample_geo_accession":
                accessions = values
            elif key == "ID_REF":
                assert values == accessions and len(set(values)) == 339
            elif key in probes:
                assert probes[key] not in signals
                signals[probes[key]] = [None if allow_missing and not v else float(v)
                                        for v in values]
    assert set(signals) == set(probes.values())
    assert all(len(row) == 339 for row in fields + list(signals.values()))
    people = []
    for i, column in enumerate(zip(*fields)):
        # GEO shifts the rows where a characteristic is missing. Match by key.
        data = dict(v.split(": ", 1) for v in column if v)
        if data["sample number within subject"] != "1":
            continue
        if data["condition"] == "Control":
            data["group"] = "Control"
        else:
            assert data["condition"] == "systemic sclerosis patient"
            data["group"] = data["diffuse at baseline sample"]
        for gene, values in signals.items():
            assert (allow_missing and values[i] is None) or isfinite(values[i])
            data[gene] = values[i]
        people.append(data)
    assert Counter(p["group"] for p in people) == {"Limited": 43, "Diffuse": 70, "Control": 44}
    assert len({p["subject"] for p in people if p["group"] != "Control"}) == 113
    return people


def report(people):
    groups = {g: [p for p in people if p["group"] == g]
              for g in ("Control", "Limited", "Diffuse")}
    groups["Limited ACA+"] = [p for p in groups["Limited"] if p["anti-centromere"] == "Positive"]
    assert len(groups["Limited ACA+"]) == 13
    rng = random.Random(181549)
    print("group,people,gene,ratio,lower95,upper95,median_ratio")
    for gene in PROBES.values():
        for group, members in groups.items():
            values = [p[gene] for p in members]
            n = len(values)
            boot = [sum(rng.choices(values, k=n)) / n for _ in range(10000)]
            if group == "Control":
                reference, control_median, controls = mean(values), median(values), boot
                continue
            delta = mean(values) - reference
            bounds = quantiles((a-b for a, b in zip(boot, controls)), n=40, method="inclusive")
            estimates = (delta, bounds[0], bounds[-1], median(values) - control_median)
            print(group, n, gene, *(f"{2**v:.3f}" for v in estimates), sep=",")


if __name__ == "__main__":
    report(baseline(sys.argv[1]))
