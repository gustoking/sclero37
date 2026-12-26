#!/usr/bin/env python3
"""Fetch WHO ICD-11 traditional medicine codes into a local vocabulary.

`tradmed.py` validates the FORMAT of an ICD-11 code but cannot confirm the code
exists, and this project refuses to invent a classification code. This module
closes that gap by pulling the real code list from the WHO ICD-11 API, so
`record_pattern` can check a code against the published vocabulary instead of a
regular expression.

Chapter 26 of the ICD-11 MMS linearization is the "Supplementary Chapter
Traditional Medicine Conditions" (entity 718687701). It carries Module 1 (TM1,
patterns originating in Traditional Chinese Medicine, with parallel use in
Japanese Kampo, Korean and Vietnamese practice) and, from the 2025 release,
Module 2 (TM2, Ayurveda, Siddha and Unani).

Credentials come from ICD_CLIENT_ID and ICD_CLIENT_SECRET in .env, obtained free
from icd.who.int/icdapi. They are never printed or logged.

WHO's design rule, which tradmed.py enforces: a traditional medicine code is
recorded ALONGSIDE a conventional ICD-11 code, never instead of it. This module
only supplies the vocabulary; it does not record any patient or study.
"""

import argparse
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = str(ROOT / "db" / "research.sqlite")
ENV = ROOT / ".env"

TOKEN_URL = "https://icdaccessmanagement.who.int/connect/token"
API_ROOT = "https://id.who.int/icd/release/11"
TM_CHAPTER_ENTITY = "718687701"  # Supplementary Chapter Traditional Medicine Conditions
DEFAULT_RELEASE = "2026-01"

# A generic client name. The project owner's identity is never sent to WHO.
USER_AGENT = "SCLERO37-research-workbench/1.0"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_credentials():
    """Read credentials from the environment, falling back to .env. Never printed."""
    cid = os.environ.get("ICD_CLIENT_ID")
    csec = os.environ.get("ICD_CLIENT_SECRET")
    if cid and csec:
        return cid, csec
    if not ENV.is_file():
        raise SystemExit(
            "No ICD-11 credentials. Request them with:\n"
            "  room-cli secret request ICD_CLIENT_ID ICD_CLIENT_SECRET --write-env .env"
        )
    found = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            found[k.strip()] = v.strip().strip('"').strip("'")
    cid = cid or found.get("ICD_CLIENT_ID")
    csec = csec or found.get("ICD_CLIENT_SECRET")
    if not (cid and csec):
        raise SystemExit("ICD_CLIENT_ID / ICD_CLIENT_SECRET missing from .env")
    return cid, csec


class IcdClient:
    def __init__(self, release=DEFAULT_RELEASE):
        cid, csec = load_credentials()
        body = urllib.parse.urlencode({
            "client_id": cid,
            "client_secret": csec,
            "scope": "icdapi_access",
            "grant_type": "client_credentials",
        }).encode()
        req = urllib.request.Request(TOKEN_URL, data=body,
                                     headers={"User-Agent": USER_AGENT})
        try:
            tok = json.loads(urllib.request.urlopen(req, timeout=30).read())
        except urllib.error.HTTPError as e:
            raise SystemExit(f"ICD-11 token request refused (HTTP {e.code}). Check the credentials.")
        self.token = tok["access_token"]
        self.release = release
        self.calls = 0

    def get(self, url):
        if url.startswith("http://"):
            # WHO returns http:// identifiers; fetch over TLS regardless.
            url = "https://" + url[len("http://"):]
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "API-Version": "v2",
            "Accept-Language": "en",
            "User-Agent": USER_AGENT,
        })
        self.calls += 1
        return json.loads(urllib.request.urlopen(req, timeout=40).read())

    def entity(self, entity_id):
        return self.get(f"{API_ROOT}/{self.release}/mms/{entity_id}")

    def releases(self):
        return [r.rstrip("/").split("/")[-2] for r in
                self.get(f"{API_ROOT}/mms").get("release", [])]


def connect(file=DB):
    c = sqlite3.connect(file)
    c.executescript("""
    create table if not exists icd11_tm_codes(
        code text primary key,
        title text not null,
        module text,
        parent_code text,
        entity_id text,
        depth integer,
        kind text,
        release text not null,
        is_residual integer not null default 0,
        fetched text not null
    );
    """)
    c.commit()
    return c


def _title(entity):
    return (entity.get("title") or {}).get("@value") or ""


def walk(client, entity_id, max_depth, module=None, parent_code=None, depth=0,
         seen=None, out=None, progress=None, kind=None):
    """Depth-first walk of the chapter, collecting any node that carries a code."""
    seen = seen if seen is not None else set()
    out = out if out is not None else []
    if entity_id in seen or depth > max_depth:
        return out
    seen.add(entity_id)

    try:
        ent = client.entity(entity_id)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return out
        raise

    title = _title(ent)
    code = ent.get("code")

    # Module and kind are named blocks inside chapter 26, so read them from the
    # headings rather than guessing from a code prefix. WHO writes the modules in
    # Roman numerals ("Module I") and tags the blocks "(TM1)" / "(TM2)".
    low = title.lower()
    if "(tm1)" in low or low.strip() == "module i":
        module = "TM1"
    elif "(tm2)" in low or low.strip() == "module ii":
        module = "TM2"
    # A traditional "disorder" is a named condition; a "pattern" is the syndrome
    # differentiation. For cross-referencing against a biomedical diagnosis the
    # pattern blocks are the ones that matter, so keep them distinguishable.
    if "disorders (" in low:
        kind = "disorder"
    elif "patterns (" in low:
        kind = "pattern"

    if code:
        out.append({
            "code": code,
            "title": title,
            "module": module,
            "parent_code": parent_code,
            "entity_id": entity_id,
            "depth": depth,
            "kind": kind,
            # "Other specified"/"Unspecified" buckets are real codes but are not
            # clinical patterns, so they are flagged rather than silently mixed in.
            "is_residual": 1 if code.endswith((".Y", ".Z")) else 0,
        })
        parent_code = code
        if progress and len(out) % 50 == 0:
            print(f"    ...{len(out)} codes", flush=True)

    for child in ent.get("child", []) or []:
        child_id = child.rstrip("/").split("/")[-1]
        walk(client, child_id, max_depth, module, parent_code, depth + 1, seen, out,
             progress, kind)
    return out


def fetch(release, max_depth, db=DB, progress=True):
    client = IcdClient(release)
    if progress:
        print(f"Release {release}; walking chapter 26 (entity {TM_CHAPTER_ENTITY}) to depth {max_depth}")
    rows = walk(client, TM_CHAPTER_ENTITY, max_depth, progress=progress)

    c = connect(db)
    try:
        with c:
            for r in rows:
                c.execute(
                    """insert into icd11_tm_codes(code,title,module,parent_code,entity_id,depth,
                                                  kind,release,is_residual,fetched)
                       values(?,?,?,?,?,?,?,?,?,?)
                       on conflict(code) do update set
                         title=excluded.title, module=excluded.module,
                         parent_code=excluded.parent_code, entity_id=excluded.entity_id,
                         depth=excluded.depth, kind=excluded.kind, release=excluded.release,
                         is_residual=excluded.is_residual, fetched=excluded.fetched""",
                    (r["code"], r["title"], r["module"], r["parent_code"], r["entity_id"],
                     r["depth"], r["kind"], release, r["is_residual"], _now()),
                )
        by_mod = {}
        for r in rows:
            by_mod[r["module"] or "unassigned"] = by_mod.get(r["module"] or "unassigned", 0) + 1
    finally:
        c.close()
    return {"api_calls": client.calls, "codes": len(rows), "by_module": by_mod, "release": release}


def code_exists(code, db=DB):
    """Used by tradmed.py to check a code against the real published vocabulary."""
    c = connect(db)
    try:
        row = c.execute(
            "select code,title,module,is_residual,release,kind from icd11_tm_codes where code=?",
            (code,)).fetchone()
    finally:
        c.close()
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=DB)
    sub = ap.add_subparsers(dest="action", required=True)

    pf = sub.add_parser("fetch", help="Fetch the traditional medicine code vocabulary")
    pf.add_argument("--release", default=DEFAULT_RELEASE)
    pf.add_argument("--max-depth", type=int, default=4,
                    help="How deep to walk chapter 26. Each level multiplies API calls.")

    sub.add_parser("releases", help="List available ICD-11 MMS releases")

    ps = sub.add_parser("status", help="Summarise the stored vocabulary")
    ps.add_argument("--module")

    pl = sub.add_parser("lookup", help="Look up one code")
    pl.add_argument("code")

    args = ap.parse_args()

    if args.action == "releases":
        print("\n".join(IcdClient().releases()))
        return 0

    if args.action == "fetch":
        r = fetch(args.release, args.max_depth, args.db)
        print(f"\n{r['codes']} codes stored from release {r['release']} "
              f"in {r['api_calls']} API calls")
        for mod, n in sorted(r["by_module"].items()):
            print(f"  {mod}: {n}")
        return 0

    if args.action == "status":
        c = connect(args.db)
        try:
            rows = c.execute(
                "select coalesce(module,'unassigned')||' / '||coalesce(kind,'unclassified'), "
                "count(*), sum(is_residual), release "
                "from icd11_tm_codes group by module, kind, release order by 1").fetchall()
            total = c.execute("select count(*) from icd11_tm_codes").fetchone()[0]
            if not total:
                print("No ICD-11 traditional medicine codes stored. Run: python3 icd11.py fetch")
                return 0
            print(f"{total} ICD-11 traditional medicine codes stored")
            for mod, n, resid, rel in rows:
                print(f"  {mod:26s} {n:4d} codes ({resid or 0} residual)  release {rel}")
            if args.module:
                for code, title, d in c.execute(
                        "select code,title,depth from icd11_tm_codes where module=? "
                        "order by code limit 40", (args.module,)):
                    print(f"    {code:10s} {'  ' * (d or 0)}{title[:70]}")
        finally:
            c.close()
        return 0

    if args.action == "lookup":
        row = code_exists(args.code, args.db)
        if not row:
            print(f"{args.code}: NOT in the stored vocabulary")
            return 1
        code, title, module, residual, release, kind = row
        print(f"{code}  [{module or 'unassigned'} / {kind or 'unclassified'}]  release {release}")
        print(f"  {title}")
        if residual:
            print("  NOTE: residual 'other specified' / 'unspecified' bucket, not a clinical pattern")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
