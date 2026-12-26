#!/usr/bin/env python3
"""SCLERO37 traditional-medicine layer: record, analyse and cross-reference.

The existing cross-tradition work (translational.py -> `traditions`) treats a herb
as a bag of molecules: compound, PubChem CID, ChEMBL targets. That is useful, and
it is also only one third of the picture. It answers "is there a drug in there?"
It does not record what the tradition actually does, which is to classify a
*person* into a pattern and treat the pattern with a *formula*.

This module adds the two missing thirds and keeps all three strictly apart,
because they carry very different evidential weight:

  Layer 1  PATTERN      How the tradition classifies the patient.
                        Recorded with WHO ICD-11 traditional medicine codes.
                        HYPOTHESIS-GENERATING ONLY. See the reliability gate below.

  Layer 2  INTERVENTION What is actually given: a multi-herb formula or a
                        modality, not a purified compound. Bound to the reporting
                        standard that governs trials of that intervention type.

  Layer 3  SAFETY       Interactions with the drugs SSc patients actually take.
                        This is the layer with immediate clinical value, and the
                        only one where the evidence is strong enough to act on.

HOW CROSS-REFERENCING WORKS, AND WHY IT IS POSSIBLE AT ALL
----------------------------------------------------------
WHO solved the recording problem. ICD-11 Chapter 26 ("Traditional Medicine
Conditions - Module 1", in force since January 2022) provides codes for patterns
originating in Traditional Chinese Medicine, with parallel use in Japanese Kampo,
Korean and Vietnamese traditions. Module 2 (TM2), covering Ayurveda, Siddha and
Unani, was released in 2025 with 529 categories.

The crucial design rule is WHO's, not ours: **a traditional medicine code is
recorded alongside a conventional ICD-11 code, never instead of it.** That dual
coding IS the cross-reference. Record systemic sclerosis as 4A42 and the pattern
as its TM code on the same record, and every pattern becomes queryable against
every biomedical variable we already hold.

THE RELIABILITY GATE - READ THIS BEFORE USING LAYER 1 FOR ANYTHING
-------------------------------------------------------------------
PROTOCOL.md sets an inter-rater agreement threshold of Cohen's kappa >= 0.60 for
our own dual-model extraction. Traditional pattern diagnosis does not meet that
threshold in its own published literature:

  * median kappa 0.26 across 38 practitioners diagnosing dysmenorrhoea patterns
    (Schnyer et al., randomised trial; training and questionnaire type did not
    significantly improve it)
  * mean kappa 0.34 reported across studies in a review
  * weighted kappa 0.370, not statistically significant, for pulse diagnosis
    between two practitioners
  * kappa 0.56 (95% CI 0.25-0.81) for Chinese medicine diagnosis in prediabetes,
    the best of these, and its confidence interval still crosses 0.30

So: two practitioners shown the same SSc patient will often disagree about the
pattern. A variable that unreliable cannot be a predictor. This module therefore
*refuses* to mark a pattern as analysis-ready unless SSc-specific reliability has
been measured and recorded. Pattern data is for describing and for generating
hypotheses, not for prediction, and the code enforces that rather than trusting
anyone to remember it.

There is a live methodological argument that kappa is the wrong statistic here -
it penalises correlated items and is prevalence-sensitive - with Gwet's AC1/AC2
proposed instead. That argument may well be right, which is why this module
records *which* statistic was used rather than assuming kappa.
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DB = str(Path(__file__).resolve().parent / "db" / "research.sqlite")

# ICD-11 stem code format. Position 1 is the chapter, position 2 a letter,
# positions 3-4 alphanumeric, with an optional dotted extension. The letters
# I and O are excluded throughout ICD-11 so they cannot be confused with 1 and 0.
ICD11_RE = re.compile(r"^[0-9A-HJ-NP-Z][A-HJ-NP-Z][0-9A-HJ-NP-Z]{2}(\.[0-9A-HJ-NP-Z]{1,2})?$")

# The biomedical anchors this project cares about. Verified against the ICD-11
# MMS browser listing for 4A42 on 2026-12-26.
BIOMEDICAL_ANCHORS = {
    "4A42": "Systemic sclerosis",
    "4A42.0": "Paediatric onset systemic sclerosis",
    "4A42.1": "Diffuse systemic sclerosis",
    "4A42.2": "Limited systemic sclerosis",
    "4A42.Z": "Systemic sclerosis, unspecified",
}

TM_MODULES = {
    "TM1": {
        "name": "Traditional Medicine Conditions - Module 1",
        "icd11_chapter": 26,
        "in_force": "2022-01",
        "origin": "Traditional Chinese Medicine, with parallel use in Japanese Kampo, Korean and Vietnamese traditions",
        "code_block_note": "VERIFIED against the WHO ICD-11 API, release 2026-01: 302 nodes (106 disorders, 196 patterns). Codes sit in the ICD-11 S block, shared with TM2.",
    },
    "TM2": {
        "name": "Traditional Medicine Conditions - Module 2",
        "icd11_chapter": 26,
        "in_force": "2025",
        "origin": "Ayurveda, Siddha and Unani",
        "code_block_note": "VERIFIED against the WHO ICD-11 API, release 2026-01: 530 nodes under Module II including the module node, i.e. 529 categories, which matches the published figure. Codes share the ICD-11 S block with TM1, so the module must be read from the vocabulary rather than the prefix.",
    },
}

# Reporting standard that governs a trial of each intervention type. Keys match
# governance.REPORTING_STANDARDS.
INTERVENTION_STANDARDS = {
    "herbal_formula_chinese": "chinese_herbal_formula_trial",
    "herbal_single_chinese": "herbal_trial",
    "herbal_formula_ayurvedic": "herbal_trial",
    "herbal_single_ayurvedic": "herbal_trial",
    "acupuncture": "acupuncture_trial",
    "moxibustion": "acupuncture_trial",
    "panchakarma": "herbal_trial",
    "purified_compound": "rct",
}

# ---------------------------------------------------------------------------
# Layer 3 seed: interactions with drugs SSc patients actually take.
# Every entry must name the mechanism and the affected drug class. "Unknown" is
# a permitted and useful value; a blank is not.
# ---------------------------------------------------------------------------
SSC_DRUG_INTERACTIONS = [
    {
        "agent": "Salvia miltiorrhiza (Danshen)",
        "tradition": "tcm",
        "mechanism": "Inhibits platelet aggregation; antithrombotic activity",
        "affected": "warfarin, aspirin, clopidogrel, prostacyclin analogues (iloprost)",
        "direction": "additive bleeding risk",
        "severity": "major",
        "ssc_relevance": "Iloprost and antiplatelet therapy are standard in digital ulcer disease, so the overlap is routine rather than hypothetical.",
        "confidence": "established mechanism, case-level clinical evidence",
    },
    {
        "agent": "Hypericum perforatum (St John's wort)",
        "tradition": "western_herbal",
        "mechanism": "Potent CYP3A4 and P-glycoprotein inducer",
        "affected": "bosentan, macitentan, sildenafil, tadalafil, ciclosporin, tacrolimus",
        "direction": "reduced exposure to the SSc drug; possible loss of efficacy",
        "severity": "major",
        "ssc_relevance": "Bosentan is itself a CYP3A4 inducer, so the two compound each other. One healthy-volunteer study reported adding St John's wort to therapeutic bosentan increased CYP3A4 induction by roughly 47%. Effects on bosentan's own levels were inconsistent between studies, with wide individual variation.",
        "confidence": "established inducer; magnitude for bosentan specifically is inconsistent across studies",
    },
    {
        "agent": "Curcuma longa (Curcumin, high-dose bioavailable forms)",
        "tradition": "tcm+ayurveda",
        "mechanism": "CYP450 and P-gp inhibition; antiplatelet activity; piperine-enhanced formulations raise systemic exposure sharply",
        "affected": "immunosuppressants, anticoagulants, antiplatelets",
        "direction": "raised exposure to co-administered substrates; added bleeding risk",
        "severity": "moderate",
        "ssc_relevance": "Widely self-prescribed by patients with inflammatory disease and rarely disclosed. Idiosyncratic liver injury has been linked to high-dose bioavailable formulations.",
        "confidence": "established in vitro; clinical reports for hepatotoxicity",
    },
    {
        "agent": "Astragalus membranaceus (Huangqi)",
        "tradition": "tcm",
        "mechanism": "Immunostimulatory in preclinical models",
        "affected": "mycophenolate, cyclophosphamide, tacrolimus",
        "direction": "theoretical opposition to immunosuppression",
        "severity": "theoretical",
        "ssc_relevance": "Directly relevant in an autoimmune disease treated by suppressing immunity, but the concern is mechanistic extrapolation, not an observed clinical event. Recorded as theoretical and must not be presented as a demonstrated harm.",
        "confidence": "preclinical only",
    },
    {
        "agent": "Tripterygium wilfordii (Thunder god vine)",
        "tradition": "tcm",
        "mechanism": "Immunosuppressive; direct organ toxicity",
        "affected": "immunosuppressants; independent toxicity risk",
        "direction": "additive immunosuppression plus intrinsic nephrotoxicity, hepatotoxicity and gonadal toxicity",
        "severity": "major",
        "ssc_relevance": "The one agent in our set with controlled-trial evidence, and also the most toxic. Narrow therapeutic index. Preparations vary widely in potency between manufacturers.",
        "confidence": "established toxicity in clinical use",
    },
    {
        "agent": "Centella asiatica (Gotu kola)",
        "tradition": "tcm+ayurveda",
        "mechanism": "Hepatotoxicity reported with prolonged oral extracts",
        "affected": "hepatically cleared drugs; additive hepatic risk",
        "direction": "additive hepatotoxicity",
        "severity": "moderate",
        "ssc_relevance": "Bosentan carries a mandatory monthly liver function monitoring requirement. Any added hepatotoxic exposure interferes with interpreting those results.",
        "confidence": "rare case reports",
    },
]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_icd11(code):
    if not code:
        return False, "no code supplied"
    if not ICD11_RE.match(code):
        return False, (
            f"{code!r} is not a valid ICD-11 stem code. Expected 4 characters "
            "(chapter, letter, two alphanumerics) with an optional dotted extension, "
            "and no letters I or O."
        )
    return True, "format valid (format only: this does not confirm the code exists in the WHO browser)"


def connect(file=DB):
    c = sqlite3.connect(file)
    c.executescript(
        """
    create table if not exists tm_patterns(
        id integer primary key,
        module text not null,
        tm_code text not null,
        tm_label text not null,
        biomedical_code text not null,
        biomedical_label text not null,
        tradition text not null,
        description text,
        reliability_statistic text,
        reliability_value real,
        reliability_source text,
        ssc_specific_reliability integer not null default 0,
        analysis_ready integer not null default 0,
        blocked_reason text,
        updated text,
        unique(module, tm_code, biomedical_code)
    );
    create table if not exists tm_interventions(
        id integer primary key,
        name text not null unique,
        tradition text not null,
        intervention_type text not null,
        components text,
        reporting_standard text not null,
        pattern_indication text,
        evidence_tier text not null,
        ssc_trial_evidence text,
        updated text
    );
    create table if not exists tm_interactions(
        id integer primary key,
        agent text not null unique,
        tradition text not null,
        mechanism text not null,
        affected_drugs text not null,
        direction text not null,
        severity text not null,
        ssc_relevance text not null,
        confidence text not null,
        updated text
    );
    """
    )
    c.commit()
    return c


# ---------------------------------------------------------------------------
# Layer 1: patterns
# ---------------------------------------------------------------------------

def record_pattern(c, module, tm_code, tm_label, biomedical_code, tradition,
                   description=None, reliability_statistic=None, reliability_value=None,
                   reliability_source=None, ssc_specific_reliability=False):
    """Record a traditional pattern, dual-coded against a biomedical diagnosis.

    Refuses a pattern that is not dual-coded, because a traditional code without
    a conventional one cannot be cross-referenced against anything and is not how
    WHO intends the module to be used.
    """
    if module not in TM_MODULES:
        raise ValueError(f"unknown module {module!r}; expected TM1 or TM2")

    ok, why = validate_icd11(tm_code)
    if not ok:
        raise ValueError(f"traditional medicine code rejected: {why}")

    # Format alone proves nothing: 'SZ99' is well-formed and does not exist.
    # Check the code against the vocabulary fetched from the WHO ICD-11 API, and
    # refuse to accept anything we cannot check rather than letting it through.
    vocab_size = c.execute(
        "select count(*) from sqlite_master where type='table' and name='icd11_tm_codes'"
    ).fetchone()[0]
    if vocab_size:
        vocab_size = c.execute("select count(*) from icd11_tm_codes").fetchone()[0]
    if not vocab_size:
        raise ValueError(
            "No ICD-11 traditional medicine vocabulary is stored, so this code cannot be "
            "verified to exist. Run: python3 icd11.py fetch --release 2026-01 --max-depth 5"
        )
    row = c.execute(
        "select title, module, kind from icd11_tm_codes where code=?", (tm_code,)
    ).fetchone()
    if not row:
        raise ValueError(
            f"{tm_code} is well-formed but is not in the WHO ICD-11 traditional medicine "
            f"vocabulary ({vocab_size} codes stored). It is not a real code."
        )
    real_title, real_module, real_kind = row
    if real_module and real_module != module:
        raise ValueError(
            f"{tm_code} belongs to {real_module}, not {module} ({real_title})."
        )

    ok, why = validate_icd11(biomedical_code)
    if not ok:
        raise ValueError(f"biomedical code rejected: {why}")

    if biomedical_code not in BIOMEDICAL_ANCHORS:
        raise ValueError(
            f"{biomedical_code} is not one of this project's verified biomedical anchors "
            f"({', '.join(sorted(BIOMEDICAL_ANCHORS))}). Dual coding against an unverified "
            "code would make the cross-reference meaningless."
        )

    # The reliability gate. A pattern becomes analysis-ready only when agreement
    # has been measured in SSc specifically and clears the protocol threshold.
    analysis_ready = 0
    blocked = None
    if not ssc_specific_reliability:
        blocked = (
            "No SSc-specific inter-rater reliability measured. Published pattern-diagnosis "
            "agreement runs about kappa 0.26-0.56, below PROTOCOL.md's 0.60 threshold, so this "
            "pattern may be described and used to generate hypotheses but must not be used as "
            "a predictor variable."
        )
    elif reliability_value is None:
        blocked = "SSc-specific reliability claimed but no value recorded."
    elif reliability_value < 0.60:
        blocked = (
            f"Measured agreement {reliability_value} ({reliability_statistic or 'statistic not stated'}) "
            "is below the 0.60 threshold in PROTOCOL.md."
        )
    else:
        analysis_ready = 1

    c.execute(
        """insert into tm_patterns(module,tm_code,tm_label,biomedical_code,biomedical_label,
                                   tradition,description,reliability_statistic,reliability_value,
                                   reliability_source,ssc_specific_reliability,analysis_ready,
                                   blocked_reason,updated)
           values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           on conflict(module,tm_code,biomedical_code) do update set
             tm_label=excluded.tm_label, description=excluded.description,
             reliability_statistic=excluded.reliability_statistic,
             reliability_value=excluded.reliability_value,
             reliability_source=excluded.reliability_source,
             ssc_specific_reliability=excluded.ssc_specific_reliability,
             analysis_ready=excluded.analysis_ready,
             blocked_reason=excluded.blocked_reason, updated=excluded.updated""",
        (module, tm_code, tm_label, biomedical_code, BIOMEDICAL_ANCHORS[biomedical_code],
         tradition, description, reliability_statistic, reliability_value, reliability_source,
         1 if ssc_specific_reliability else 0, analysis_ready, blocked, _now()),
    )
    c.commit()
    return {"analysis_ready": bool(analysis_ready), "blocked_reason": blocked}


# ---------------------------------------------------------------------------
# Layer 2: interventions
# ---------------------------------------------------------------------------

def record_intervention(c, name, tradition, intervention_type, evidence_tier,
                        components=None, pattern_indication=None, ssc_trial_evidence=None):
    if intervention_type not in INTERVENTION_STANDARDS:
        raise ValueError(
            f"unknown intervention_type {intervention_type!r}; expected one of "
            f"{', '.join(sorted(INTERVENTION_STANDARDS))}"
        )
    standard = INTERVENTION_STANDARDS[intervention_type]
    c.execute(
        """insert into tm_interventions(name,tradition,intervention_type,components,
                                        reporting_standard,pattern_indication,evidence_tier,
                                        ssc_trial_evidence,updated)
           values(?,?,?,?,?,?,?,?,?)
           on conflict(name) do update set
             components=excluded.components, reporting_standard=excluded.reporting_standard,
             pattern_indication=excluded.pattern_indication, evidence_tier=excluded.evidence_tier,
             ssc_trial_evidence=excluded.ssc_trial_evidence, updated=excluded.updated""",
        (name, tradition, intervention_type,
         json.dumps(components) if components else None,
         standard, pattern_indication, evidence_tier, ssc_trial_evidence, _now()),
    )
    c.commit()
    return standard


# ---------------------------------------------------------------------------
# Layer 3: interactions
# ---------------------------------------------------------------------------

def seed_interactions(c):
    for row in SSC_DRUG_INTERACTIONS:
        c.execute(
            """insert into tm_interactions(agent,tradition,mechanism,affected_drugs,direction,
                                           severity,ssc_relevance,confidence,updated)
               values(?,?,?,?,?,?,?,?,?)
               on conflict(agent) do update set
                 mechanism=excluded.mechanism, affected_drugs=excluded.affected_drugs,
                 direction=excluded.direction, severity=excluded.severity,
                 ssc_relevance=excluded.ssc_relevance, confidence=excluded.confidence,
                 updated=excluded.updated""",
            (row["agent"], row["tradition"], row["mechanism"], row["affected"],
             row["direction"], row["severity"], row["ssc_relevance"], row["confidence"], _now()),
        )
    c.commit()
    return len(SSC_DRUG_INTERACTIONS)


def check_interactions(c, drug):
    """Which traditional agents interact with a drug an SSc patient is taking?"""
    needle = f"%{drug.lower()}%"
    return c.execute(
        """select agent, tradition, mechanism, direction, severity, confidence, ssc_relevance
             from tm_interactions
            where lower(affected_drugs) like ?
         order by case severity when 'major' then 0 when 'moderate' then 1 else 2 end, agent""",
        (needle,),
    ).fetchall()


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def status(c):
    pats = c.execute("select count(*), coalesce(sum(analysis_ready),0) from tm_patterns").fetchone()
    ivs = c.execute("select count(*) from tm_interventions").fetchone()[0]
    ixs = c.execute(
        "select count(*), sum(severity='major') from tm_interactions").fetchone()
    return {
        "patterns": pats[0],
        "patterns_analysis_ready": pats[1],
        "interventions": ivs,
        "interactions": ixs[0],
        "interactions_major": ixs[1] or 0,
    }


def cmd_seed(c, _):
    n = seed_interactions(c)
    print(f"Layer 3: {n} interaction records seeded.")
    print("\nLayer 1 and 2 are deliberately NOT seeded with invented data.")
    print("Pattern codes must come from the WHO ICD-11 browser or API")
    print("(https://icd.who.int) - this project will not fabricate a classification code.")
    print("Register for a free ICD-11 API client credential, then patterns can be")
    print("imported and validated automatically.")
    return 0


def cmd_status(c, _):
    s = status(c)
    print("Traditional medicine layer")
    print(f"  Layer 1 patterns      : {s['patterns']} recorded, "
          f"{s['patterns_analysis_ready']} cleared for use as analysis variables")
    print(f"  Layer 2 interventions : {s['interventions']}")
    print(f"  Layer 3 interactions  : {s['interactions']} ({s['interactions_major']} major)")
    if s["patterns"] and not s["patterns_analysis_ready"]:
        print("\n  Every recorded pattern is blocked from predictive use. That is the")
        print("  expected state: no SSc-specific reliability study has been done.")
    print("\nICD-11 modules in scope:")
    for key, m in TM_MODULES.items():
        print(f"  {key}: {m['name']} (chapter {m['icd11_chapter']}, in force {m['in_force']})")
        print(f"       {m['origin']}")
        print(f"       {m['code_block_note']}")
    return 0


def cmd_interactions(c, args):
    if args.drug:
        rows = check_interactions(c, args.drug)
        if not rows:
            print(f"No recorded traditional-medicine interaction for {args.drug!r}.")
            print("Absence of a record is not evidence of absence of an interaction.")
            return 0
        print(f"Traditional agents recorded as interacting with {args.drug}:\n")
        for agent, trad, mech, direction, sev, conf, rel in rows:
            print(f"  [{sev.upper()}] {agent}  ({trad})")
            print(f"    mechanism  : {mech}")
            print(f"    effect     : {direction}")
            print(f"    confidence : {conf}")
            print(f"    in SSc     : {rel}\n")
        return 0
    rows = c.execute(
        "select agent,severity,affected_drugs,confidence from tm_interactions "
        "order by case severity when 'major' then 0 when 'moderate' then 1 else 2 end, agent"
    ).fetchall()
    for agent, sev, affected, conf in rows:
        print(f"[{sev.upper():11s}] {agent}")
        print(f"              affects: {affected}")
        print(f"              evidence: {conf}")
    return 0


def cmd_pattern(c, args):
    try:
        r = record_pattern(
            c, args.module, args.code, args.label, args.biomedical, args.tradition,
            description=args.description,
            reliability_statistic=args.statistic,
            reliability_value=args.value,
            reliability_source=args.source,
            ssc_specific_reliability=args.ssc_reliability,
        )
    except ValueError as e:
        print(f"REJECTED: {e}", file=sys.stderr)
        return 1
    if r["analysis_ready"]:
        print("Recorded and cleared for use as an analysis variable.")
    else:
        print("Recorded, BLOCKED from predictive use:")
        print(f"  {r['blocked_reason']}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--db", default=DB)
    sub = p.add_subparsers(dest="action", required=True)

    sub.add_parser("seed", help="Seed the layer 3 interaction table")
    sub.add_parser("status", help="Show the state of all three layers")

    pi = sub.add_parser("interactions", help="List interactions, or check one SSc drug")
    pi.add_argument("--drug", help="e.g. bosentan, iloprost, sildenafil, mycophenolate")

    pp = sub.add_parser("pattern", help="Record a dual-coded traditional pattern")
    pp.add_argument("--module", required=True, choices=sorted(TM_MODULES))
    pp.add_argument("--code", required=True, help="ICD-11 traditional medicine code from the WHO browser")
    pp.add_argument("--label", required=True)
    pp.add_argument("--biomedical", required=True, help="Paired conventional ICD-11 code, e.g. 4A42.2")
    pp.add_argument("--tradition", required=True)
    pp.add_argument("--description")
    pp.add_argument("--statistic", help="Agreement statistic used, e.g. cohen_kappa, gwet_ac2")
    pp.add_argument("--value", type=float)
    pp.add_argument("--source")
    pp.add_argument("--ssc-reliability", action="store_true",
                    dest="ssc_reliability",
                    help="Set only when agreement was measured in SSc patients specifically")

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    c = connect(args.db)
    try:
        return {
            "seed": cmd_seed,
            "status": cmd_status,
            "interactions": cmd_interactions,
            "pattern": cmd_pattern,
        }[args.action](c, args)
    finally:
        c.close()


if __name__ == "__main__":
    sys.exit(main())
