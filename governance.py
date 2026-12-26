#!/usr/bin/env python3
"""SCLERO37 research governance: provenance, tamper-evidence and reporting standards.

This module exists to answer one question for any claim the project publishes:
*how do you know that, and can I check it myself?*

It does three jobs.

1.  **Reporting standards registry.** Binds each kind of output to the published
    reporting guideline that governs it, with the citation. Where the citation was
    machine-checked in a logged session it says so; where it was not, it says that
    too, so an unverified citation can never pass as a verified one.

2.  **Tamper-evident audit chain.** Every governance event (protocol amendment,
    claim promotion, registration, retraction, daily finding) is appended to a
    hash-chained log. Each entry commits to the one before it, so a later edit to
    an earlier entry breaks every hash after it and `governance.py verify` says
    where. This does not stop anyone rewriting history; it stops them doing it
    *quietly*, which is the honest limit of a local chain.

3.  **Provenance audit.** Walks every rendered claim back to a resolvable source
    identifier, a retrieval date, the model that extracted it, that model's token
    count and cost, and the human who signed it off. Reports exactly which links
    are missing. A claim that cannot be traced is reported as untraceable rather
    than quietly rendered.

What this module deliberately does NOT claim: none of this is accreditation.
See RESEARCH-GOVERNANCE.md for why that word does not apply to us.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DB = str(Path(__file__).resolve().parent / "db" / "research.sqlite")

# --------------------------------------------------------------------------
# Reporting standards
# --------------------------------------------------------------------------
# citation_checked is the UTC date on which the citation string was confirmed
# against a retrieved source in a logged session. None means nobody has checked
# it yet: the standard still applies, but do not present the citation as verified.

REPORTING_STANDARDS = {
    "systematic_review": {
        "standard": "PRISMA 2020",
        "citation": "Page MJ et al. BMJ 2021;372:n71",
        "doi": "10.1136/bmj.n71",
        "items": 27,
        "citation_checked": None,
        "applies_to": "Any synthesis of multiple studies rendered as a finding.",
    },
    "prediction_model": {
        "standard": "TRIPOD+AI",
        "citation": "Collins GS et al. BMJ 2024;385:e078378",
        "doi": "10.1136/bmj-2023-078378",
        "items": 27,
        "citation_checked": "2026-12-26",
        "applies_to": "The nailfold capillaroscopy prediction work. Supersedes TRIPOD 2015, which must not be used.",
    },
    "prediction_model_rob": {
        "standard": "PROBAST",
        "citation": "Wolff RF et al. Ann Intern Med 2019;170(1):51-58",
        "doi": None,
        "items": 20,
        "citation_checked": None,
        "applies_to": "Risk-of-bias scoring of any prediction model we ingest or build.",
    },
    "rct": {
        "standard": "CONSORT 2025",
        "citation": "Hopewell S et al. BMJ 2025 (CONSORT 2025 statement)",
        "doi": None,
        "items": 30,
        "citation_checked": "2026-12-26",
        "applies_to": "Randomised trials we extract from. 30-item checklist plus flow diagram.",
    },
    "rct_rob": {
        "standard": "Cochrane RoB 2",
        "citation": "Sterne JAC et al. BMJ 2019;366:l4898",
        "doi": "10.1136/bmj.l4898",
        "items": 5,
        "citation_checked": None,
        "applies_to": "Risk-of-bias scoring of randomised trials.",
    },
    "observational": {
        "standard": "STROBE",
        "citation": "von Elm E et al. Lancet 2007;370(9596):1453-1457",
        "doi": None,
        "items": 22,
        "citation_checked": None,
        "applies_to": "Cohort, case-control and cross-sectional studies.",
    },
    "observational_rob": {
        "standard": "ROBINS-I",
        "citation": "Sterne JA et al. BMJ 2016;355:i4919",
        "doi": "10.1136/bmj.i4919",
        "items": 7,
        "citation_checked": None,
        "applies_to": "Risk-of-bias scoring of non-randomised studies of interventions.",
    },
    "systematic_review_appraisal": {
        "standard": "AMSTAR 2",
        "citation": "Shea BJ et al. BMJ 2017;358:j4008",
        "doi": "10.1136/bmj.j4008",
        "items": 16,
        "citation_checked": None,
        "applies_to": "Critical appraisal of systematic reviews we cite.",
    },
    "n_of_1_case": {
        "standard": "CARE",
        "citation": "Gagnier JJ et al. 2013 (CARE case report guidelines)",
        "doi": None,
        "items": 13,
        "citation_checked": None,
        "applies_to": "The private n=1 vault, if any of it is ever written up. See personal.py.",
    },
    "llm_study": {
        "standard": "TRIPOD-LLM",
        "citation": "Gichoya JW, Collins GS, Moons KGM, Celi LA, Bitterman DS. Nat Med 2025",
        "doi": None,
        "items": None,
        "citation_checked": "2026-12-26",
        "applies_to": "Any finding where a large language model did the extraction or synthesis. Item count not yet confirmed from full text.",
    },
    "acupuncture_trial": {
        "standard": "STRICTA 2010 (CONSORT extension)",
        "citation": "MacPherson H et al. PLoS Med 2010;7(6):e1000261",
        "doi": None,
        "items": 6,
        "citation_checked": "2026-12-26",
        "applies_to": "Acupuncture trials. 6 items with 17 sub-items. Official CONSORT extension.",
    },
    "chinese_herbal_formula_trial": {
        "standard": "CONSORT Extension for Chinese Herbal Medicine Formulas 2017",
        "citation": "Cheng CW et al. Ann Intern Med 2017;167(2):112-121",
        "doi": "10.7326/M16-2977",
        "items": None,
        "citation_checked": "2026-12-26",
        "applies_to": "Multi-herb decoctions and patent formulas. Neither CONSORT-Herbal nor STRICTA covers these.",
    },
    "herbal_trial": {
        "standard": "CONSORT elaborated statement for herbal interventions",
        "citation": "Gagnier JJ et al. Ann Intern Med 2006;144(5):364-367",
        "doi": None,
        "items": None,
        "citation_checked": None,
        "applies_to": "Single-herb products, including Ayurvedic drugs, for which no system-specific extension exists.",
    },
    "animal_study": {
        "standard": "ARRIVE 2.0",
        "citation": "Percie du Sert N et al. PLoS Biol 2020;18(7):e3000410",
        "doi": None,
        "items": 21,
        "citation_checked": None,
        "applies_to": "Preclinical in-vivo work. Most of our traditional-medicine evidence tier sits here.",
    },
}

# There is no confirmed Ayurveda-specific reporting extension. Recorded as an
# explicit gap rather than left as a silence, because the absence changes what
# standard an Ayurveda trial must be held to.
KNOWN_STANDARD_GAPS = [
    {
        "area": "Ayurveda clinical trials",
        "gap": "No EQUATOR-listed Ayurveda-specific CONSORT extension could be confirmed as published.",
        "fallback": "CONSORT 2025 plus the elaborated CONSORT statement for herbal interventions.",
        "in_development": "AYUR-CASE has been proposed as an Ayurvedic extension to CARE for case reports; proposal only, not an adopted standard.",
        "checked": "2026-12-26",
    },
    {
        "area": "Integrated Chinese and Western medicine trials",
        "gap": "CONSORT extension for ICWM was registered as in development via the EQUATOR process; not confirmed published.",
        "fallback": "CONSORT 2025 plus CONSORT-CHM Formulas 2017 for the herbal arm.",
        "in_development": "CONSORT-ICWM protocol published.",
        "checked": "2026-12-26",
    },
]

VALID_ENTRY_TYPES = (
    "protocol_amendment",
    "claim_promotion",
    "registration",
    "retraction",
    "finding",
    "standard_binding",
    "gate_result",
)

GENESIS = "0" * 64


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(payload):
    """Canonical JSON so a hash over the same facts is always the same hash."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def entry_digest(seq, recorded, entry_type, actor, payload_json, prev_hash):
    blob = "\x1f".join([str(seq), recorded, entry_type, actor, payload_json, prev_hash])
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def connect(file=DB):
    c = sqlite3.connect(file)
    c.executescript(
        """
    create table if not exists audit_chain(
        seq integer primary key,
        recorded text not null,
        entry_type text not null,
        actor text not null,
        payload text not null,
        prev_hash text not null,
        entry_hash text not null unique
    );
    create table if not exists registrations(
        registry text not null,
        identifier text,
        scope text not null,
        status text not null,
        registered_on text,
        note text,
        updated text,
        primary key(registry, scope)
    );
    create table if not exists research_log(
        day text not null,
        seq integer not null,
        kind text not null,
        summary text not null,
        detail text,
        standard_key text,
        created text not null,
        primary key(day, seq)
    );
    """
    )
    c.commit()
    return c


# --------------------------------------------------------------------------
# Audit chain
# --------------------------------------------------------------------------

def head(c):
    row = c.execute("select seq, entry_hash from audit_chain order by seq desc limit 1").fetchone()
    return row if row else (0, GENESIS)


def append_entry(c, entry_type, actor, payload):
    if entry_type not in VALID_ENTRY_TYPES:
        raise ValueError(f"unknown entry_type {entry_type!r}; expected one of {VALID_ENTRY_TYPES}")
    prev_seq, prev_hash = head(c)
    seq = prev_seq + 1
    recorded = _now()
    payload_json = canonical(payload)
    digest = entry_digest(seq, recorded, entry_type, actor, payload_json, prev_hash)
    c.execute(
        "insert into audit_chain(seq,recorded,entry_type,actor,payload,prev_hash,entry_hash)"
        " values(?,?,?,?,?,?,?)",
        (seq, recorded, entry_type, actor, payload_json, prev_hash, digest),
    )
    c.commit()
    return {"seq": seq, "recorded": recorded, "entry_hash": digest, "prev_hash": prev_hash}


def verify_chain(c):
    """Recompute every hash from the genesis value. Reports the first break."""
    rows = c.execute(
        "select seq,recorded,entry_type,actor,payload,prev_hash,entry_hash from audit_chain order by seq"
    ).fetchall()
    expected_prev = GENESIS
    problems = []
    for i, (seq, recorded, etype, actor, payload, prev_hash, entry_hash) in enumerate(rows, start=1):
        if seq != i:
            problems.append(f"seq {seq}: out of sequence, expected {i} (an entry was deleted or inserted)")
        if prev_hash != expected_prev:
            problems.append(
                f"seq {seq}: prev_hash does not match the previous entry's hash "
                f"(stored {prev_hash[:12]}…, expected {expected_prev[:12]}…)"
            )
        recomputed = entry_digest(seq, recorded, etype, actor, payload, prev_hash)
        if recomputed != entry_hash:
            problems.append(
                f"seq {seq}: contents do not match its hash — this entry was edited after it was written"
            )
        expected_prev = entry_hash
    return {"entries": len(rows), "intact": not problems, "problems": problems}


# --------------------------------------------------------------------------
# Provenance audit
# --------------------------------------------------------------------------

PROVENANCE_LINKS = (
    "resolvable_id",      # the source has a PMID or DOI a reader can look up
    "retrieval_date",     # when we fetched it
    "extracting_model",   # which model read it
    "token_accounting",   # how many tokens that cost
    "cost_accounting",    # what it cost in money, or an explicit unknown
    "human_signoff",      # who adjudicated it
)


def audit_provenance(c):
    """For every claim, report which provenance links resolve and which do not."""
    claims = c.execute(
        """select c.rowid, c.doc, c.claim, c.status, c.day,
                  d.pmid, d.doi, d.added
             from claims c left join docs d on d.id = c.doc"""
    ).fetchall()

    results = []
    for rowid, doc, claim, status, day, pmid, doi, added in claims:
        links = {k: False for k in PROVENANCE_LINKS}
        detail = {}

        links["resolvable_id"] = bool(pmid or doi)
        detail["identifier"] = (f"PMID:{pmid}" if pmid else (f"DOI:{doi}" if doi else None))

        links["retrieval_date"] = bool(added)
        detail["retrieved"] = added

        mr = c.execute(
            """select provider, model, prompt_tokens, completion_tokens, cost_usd, usage_source
                 from model_reviews where doc = ? order by created desc limit 1""",
            (doc,),
        ).fetchone()
        if mr:
            provider, model, pt, ct, cost, usage_source = mr
            links["extracting_model"] = bool(provider and model)
            detail["model"] = f"{provider}/{model}" if provider and model else None
            # Zero tokens is not an accounting: it is a missing record.
            links["token_accounting"] = bool((pt or 0) + (ct or 0) > 0)
            detail["tokens"] = (pt or 0) + (ct or 0)
            detail["usage_source"] = usage_source
            # An estimate is a weaker claim than a provider-reported count, and
            # saying so is the whole point. "reported" came from the API;
            # "estimated" came from our own ~4-chars-per-token heuristic.
            detail["token_quality"] = usage_source or "unrecorded"
            # An explicit NULL cost paired with a recorded usage_source is honest
            # accounting: we know how the tokens were counted and we know no price
            # exists for the model. A silent 0.0 with no source is not. Any
            # recorded source qualifies, including "reported" -- a provider-metered
            # count with no price table entry is no less honest than an estimated one.
            links["cost_accounting"] = cost is not None or bool(usage_source)
            detail["cost_usd"] = cost
        else:
            detail["model"] = None

        vd = c.execute(
            "select reviewer, decision from verdict where doc = ? order by day desc limit 1", (doc,)
        ).fetchone()
        links["human_signoff"] = bool(vd and vd[0])
        detail["signoff"] = f"{vd[0]}: {vd[1]}" if vd else None

        results.append(
            {
                "rowid": rowid,
                "doc": doc,
                "claim": (claim or "")[:120],
                "status": status,
                "day": day,
                "links": links,
                "detail": detail,
                "traceable": all(links.values()),
            }
        )
    return results


def provenance_summary(c):
    rows = audit_provenance(c)
    total = len(rows)
    summary = {
        "claims": total,
        "fully_traceable": sum(1 for r in rows if r["traceable"]),
        "by_link": {k: sum(1 for r in rows if r["links"][k]) for k in PROVENANCE_LINKS},
    }
    summary["untraceable"] = total - summary["fully_traceable"]
    # Grade the token accounting rather than just ticking it. A measured count
    # and a character-count estimate are not the same evidence.
    quality = {}
    for r in rows:
        q = r["detail"].get("token_quality", "unrecorded")
        quality[q] = quality.get(q, 0) + 1
    summary["token_quality"] = quality
    # Cost is only genuinely known when a price existed for that model.
    summary["cost_known"] = sum(1 for r in rows if r["detail"].get("cost_usd") is not None)
    return summary, rows


# --------------------------------------------------------------------------
# Registrations
# --------------------------------------------------------------------------

def set_registration(c, registry, scope, status, identifier=None, registered_on=None, note=None):
    c.execute(
        """insert into registrations(registry,identifier,scope,status,registered_on,note,updated)
           values(?,?,?,?,?,?,?)
           on conflict(registry,scope) do update set
             identifier=excluded.identifier, status=excluded.status,
             registered_on=excluded.registered_on, note=excluded.note, updated=excluded.updated""",
        (registry, identifier, scope, status, registered_on, note, _now()),
    )
    c.commit()
    append_entry(
        c,
        "registration",
        "governance.py",
        {"registry": registry, "scope": scope, "status": status, "identifier": identifier},
    )


def registration_report(c):
    return c.execute(
        "select registry,identifier,scope,status,registered_on,note from registrations order by registry,scope"
    ).fetchall()


# --------------------------------------------------------------------------
# Standards reporting
# --------------------------------------------------------------------------

def standards_report():
    checked = [k for k, v in REPORTING_STANDARDS.items() if v["citation_checked"]]
    unchecked = [k for k, v in REPORTING_STANDARDS.items() if not v["citation_checked"]]
    return {
        "total": len(REPORTING_STANDARDS),
        "citation_checked": sorted(checked),
        "citation_unchecked": sorted(unchecked),
        "known_gaps": KNOWN_STANDARD_GAPS,
    }


# --------------------------------------------------------------------------
# Daily research log
# --------------------------------------------------------------------------

def log_finding(c, kind, summary, detail=None, standard_key=None, day=None):
    day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if standard_key and standard_key not in REPORTING_STANDARDS:
        raise ValueError(f"unknown standard_key {standard_key!r}")
    nxt = (c.execute("select coalesce(max(seq),0) from research_log where day=?", (day,)).fetchone()[0]) + 1
    c.execute(
        "insert into research_log(day,seq,kind,summary,detail,standard_key,created) values(?,?,?,?,?,?,?)",
        (day, nxt, kind, summary, detail, standard_key, _now()),
    )
    c.commit()
    append_entry(
        c,
        "finding",
        "governance.py",
        {"day": day, "seq": nxt, "kind": kind, "summary": summary, "standard_key": standard_key},
    )
    return {"day": day, "seq": nxt}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def cmd_verify(c, _):
    chain = verify_chain(c)
    print(f"Audit chain: {chain['entries']} entries")
    if chain["intact"]:
        print("  INTACT — every entry's hash matches its contents and its predecessor.")
    else:
        print("  BROKEN:")
        for p in chain["problems"]:
            print(f"    - {p}")

    summary, rows = provenance_summary(c)
    print(f"\nProvenance: {summary['claims']} claims, {summary['fully_traceable']} fully traceable, "
          f"{summary['untraceable']} not")
    for link in PROVENANCE_LINKS:
        got = summary["by_link"][link]
        total = summary["claims"]
        flag = "" if got == total else "   <-- gap"
        print(f"  {link:20s} {got:3d}/{total}{flag}")

    print("  token counts by quality: " + ", ".join(
        f"{k}={v}" for k, v in sorted(summary["token_quality"].items())))
    print(f"  cost in money actually known: {summary['cost_known']}/{summary['claims']}"
          + ("" if summary["cost_known"] == summary["claims"]
             else "   <-- no price table entry for these models"))

    if summary["untraceable"]:
        print("\nClaims that cannot be fully traced:")
        for r in rows:
            if not r["traceable"]:
                missing = [k for k, v in r["links"].items() if not v]
                print(f"  doc {r['doc']} [{r['status']}] missing: {', '.join(missing)}")
                print(f"    {r['claim']}")

    std = standards_report()
    print(f"\nReporting standards: {std['total']} bound, "
          f"{len(std['citation_checked'])} with a checked citation, "
          f"{len(std['citation_unchecked'])} unchecked")
    if std["citation_unchecked"]:
        print("  Unchecked citations (the standard applies; the citation string is not yet verified):")
        for k in std["citation_unchecked"]:
            print(f"    - {k}: {REPORTING_STANDARDS[k]['standard']}")
    print("  Known standard gaps:")
    for g in std["known_gaps"]:
        print(f"    - {g['area']}: {g['gap']}")
        print(f"      fallback: {g['fallback']}")

    print("\nRegistrations:")
    regs = registration_report(c)
    if not regs:
        print("  NONE RECORDED. Nothing here is prospectively registered.")
    for registry, identifier, scope, status, on, note in regs:
        ident = identifier or "(no identifier)"
        print(f"  {registry:12s} {scope:28s} {status:22s} {ident}")
        if note:
            print(f"    {note}")

    return 0 if chain["intact"] else 1


def cmd_log(c, args):
    r = log_finding(c, args.kind, args.summary, args.detail, args.standard)
    print(f"Logged {r['day']} #{r['seq']} and appended to the audit chain.")
    return 0


def cmd_show(c, args):
    rows = c.execute(
        "select seq,recorded,entry_type,actor,payload,entry_hash from audit_chain order by seq desc limit ?",
        (args.limit,),
    ).fetchall()
    for seq, recorded, etype, actor, payload, digest in reversed(rows):
        print(f"#{seq} {recorded} {etype} by {actor}  [{digest[:12]}…]")
        print(f"    {payload}")
    return 0


def cmd_register(c, args):
    set_registration(c, args.registry, args.scope, args.status, args.identifier, args.on, args.note)
    print(f"Recorded {args.registry} / {args.scope} = {args.status}")
    return 0


def cmd_export(c, args):
    """Publish the chain so a reader who cannot see our database can still check it.

    The SQLite database is not tracked by git, so an unexported chain is only
    verifiable by whoever holds the machine. That is not provable to anybody else.
    This writes the whole chain plus the provenance and registration state to a
    JSON file that ships with the public site, where the hashes can be recomputed
    independently.
    """
    chain = c.execute(
        "select seq,recorded,entry_type,actor,payload,prev_hash,entry_hash from audit_chain order by seq"
    ).fetchall()
    summary, _rows = provenance_summary(c)
    verification = verify_chain(c)
    out = {
        "generated": _now(),
        "note": (
            "Recompute each entry_hash as sha256 of "
            "seq, recorded, entry_type, actor, payload, prev_hash joined by the 0x1f byte. "
            "The first entry's prev_hash is 64 zeros. Any mismatch means the chain was edited."
        ),
        "digest_algorithm": "sha256",
        "field_separator": "0x1f",
        "genesis_prev_hash": GENESIS,
        "verification_at_export": verification,
        "provenance_summary": summary,
        "registrations": [
            {"registry": r[0], "identifier": r[1], "scope": r[2],
             "status": r[3], "registered_on": r[4], "note": r[5]}
            for r in registration_report(c)
        ],
        "reporting_standards": REPORTING_STANDARDS,
        "known_standard_gaps": KNOWN_STANDARD_GAPS,
        "chain": [
            {"seq": s, "recorded": rec, "entry_type": et, "actor": a,
             "payload": json.loads(p), "prev_hash": ph, "entry_hash": eh}
            for s, rec, et, a, p, ph, eh in chain
        ],
    }
    dest = Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {dest} - {len(chain)} chain entries, "
          f"{summary['claims']} claims, intact={verification['intact']}")
    return 0


def cmd_standards(_c, args):
    if args.json:
        print(json.dumps({"standards": REPORTING_STANDARDS, "gaps": KNOWN_STANDARD_GAPS}, indent=2))
        return 0
    for key, v in sorted(REPORTING_STANDARDS.items()):
        mark = "checked" if v["citation_checked"] else "UNCHECKED"
        print(f"{key}\n  standard : {v['standard']}")
        print(f"  citation : {v['citation']}  [{mark}]")
        if v["doi"]:
            print(f"  doi      : {v['doi']}")
        print(f"  applies  : {v['applies_to']}\n")
    return 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--db", default=DB)
    sub = p.add_subparsers(dest="action", required=True)

    sub.add_parser("verify", help="Verify the audit chain, provenance of every claim, standards and registrations")

    pl = sub.add_parser("log", help="Record a dated research-log entry in the audit chain")
    pl.add_argument("--kind", required=True,
                    choices=["hypothesis", "result", "null_result", "method_change", "retraction", "note"])
    pl.add_argument("--summary", required=True)
    pl.add_argument("--detail")
    pl.add_argument("--standard", help="Key from the reporting standards registry")

    ps = sub.add_parser("show", help="Print the tail of the audit chain")
    ps.add_argument("--limit", type=int, default=20)

    pr = sub.add_parser("register", help="Record a prospective-registration status, including 'not registered'")
    pr.add_argument("--registry", required=True)
    pr.add_argument("--scope", required=True)
    pr.add_argument("--status", required=True,
                    choices=["registered", "not_registered", "ineligible", "planned", "submitted"])
    pr.add_argument("--identifier")
    pr.add_argument("--on")
    pr.add_argument("--note")

    pst = sub.add_parser("standards", help="Print the reporting standards registry")
    pst.add_argument("--json", action="store_true")

    pe = sub.add_parser("export", help="Export the chain to JSON so outsiders can verify the hashes")
    pe.add_argument("--out", default=str(Path(__file__).resolve().parent / "docs" / "governance.json"))

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    c = connect(args.db)
    try:
        return {
            "verify": cmd_verify,
            "log": cmd_log,
            "show": cmd_show,
            "register": cmd_register,
            "standards": cmd_standards,
            "export": cmd_export,
        }[args.action](c, args)
    finally:
        c.close()


if __name__ == "__main__":
    sys.exit(main())
