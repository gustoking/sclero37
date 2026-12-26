import argparse
import fcntl
import html
import json
import os
import re
import sqlite3
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from reviewer import review

ROOT = Path(__file__).resolve().parent
BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
today = lambda: date.today().isoformat()
now = lambda: datetime.now().astimezone().isoformat(timespec="seconds")

VALID_CLAIM_STATUSES = (
    "established",
    "preliminary",
    "hypothesis",
    "contradiction",
    "unsupported",
)
VALID_QUEUE_STATUSES = (
    "pending",
    "human review",
    "approved",
    "rejected",
    "hold",
    "archived",
)


def connect(file):
    c = sqlite3.connect(file)
    c.executescript("""
    pragma foreign_keys=on;
    create table if not exists docs(id integer primary key,pmid text unique,doi text unique,pmcid text unique,title text,abstract text,metadata text,added text,body text);
    create virtual table if not exists ft using fts5(title,abstract,body);
    create table if not exists edges(doc integer references docs,target text,source text,primary key(doc,target));
    create table if not exists resources(id text primary key,kind text,metadata text,source text,added text);
    create table if not exists runs(id integer primary key,started text,goal text,status text);
    create table if not exists state(key text primary key,value text);
    create table if not exists queue(doc integer primary key references docs,status text);
    create table if not exists reviews(doc integer references docs,day text unique,model text,roles text,seconds real,peak_bytes integer,passage text,audit text);
    create table if not exists claims(doc integer references docs,claim text,evidence_type text,limitations text,day text,status text);
    create table if not exists verdict(doc integer references docs,day text,reviewer text,decision text);
    create table if not exists usage_ledger(
        id integer primary key,
        run_id integer,
        doc integer references docs,
        day text,
        role text,
        provider text,
        model text,
        prompt_tokens integer,
        completion_tokens integer,
        total_tokens integer,
        seconds real,
        cost_usd real,
        stop_type text,
        loop_detected integer,
        retries integer,
        created text
    );
    create table if not exists contradictions(
        id integer primary key,
        doc_a integer references docs,
        doc_b integer references docs,
        topic text,
        summary text,
        quote_a text,
        quote_b text,
        reviewer text,
        day text,
        status text
    );
    create table if not exists eval_runs(
        id integer primary key,
        created text,
        suite text,
        model text,
        passed integer,
        total integer,
        score real,
        metrics text,
        report_path text
    );
    """)
    cols = {r[1] for r in c.execute("pragma table_info(reviews)")}
    if "audit" not in cols:
        c.execute("alter table reviews add column audit text")
    return c


def ingest(c, p):
    ids = [
        p.get("pmid") or None,
        (p.get("doi") or "").strip().lower() or None,
        p.get("pmcid") or None,
    ]
    if not any(ids):
        return False
    old = c.execute(
        "select id from docs where pmid=? or doi=? or pmcid=?", ids
    ).fetchall()
    if len(old) > 1:
        raise ValueError("Conflicting document identifiers")
    if old:
        c.execute(
            "update docs set pmid=coalesce(pmid,?),doi=coalesce(doi,?),pmcid=coalesce(pmcid,?) where id=?",
            ids + [old[0][0]],
        )
        return False
    title = p["title"]
    abstract = html.unescape(re.sub("<[^>]+>", " ", p.get("abstractText", "")))
    n = c.execute(
        "insert into docs(pmid,doi,pmcid,title,abstract,metadata,added) values(?,?,?,?,?,?,?)",
        ids + [title, abstract, json.dumps(p), now()],
    ).lastrowid
    c.execute(
        "insert into ft(rowid,title,abstract) values(?,?,?)", (n, title, abstract)
    )
    flag = (
        "hold"
        if "retract"
        in (
            title + str(p.get("pubTypeList")) + str(p.get("commentCorrectionList"))
        ).lower()
        else "pending"
    )
    c.execute("insert into queue values(?,?)", (n, flag))
    return True


def backup(c, folder, day):
    tmp = folder / (day + ".tmp")
    dst = sqlite3.connect(tmp)
    c.backup(dst)
    if dst.execute("pragma integrity_check").fetchone() != ("ok",):
        raise RuntimeError("Failed snapshot")
    dst.close()
    tmp.replace(folder / (day + ".sqlite"))
    for f in sorted(folder.glob("????-??-??.sqlite"))[:-7]:
        f.unlink()


def get(url, xml=False):
    for i in range(3):
        time.sleep(1 + i * 3)
        try:
            with urlopen(url, timeout=25) as r:
                data = r.read(12000000)
            return data.decode() if xml else json.loads(data)
        except HTTPError as x:
            if x.code == 429 or x.code < 500 or x.headers.get("Retry-After"):
                raise
            if i == 2:
                raise
        except OSError:
            if i == 2:
                raise


def discover(c, g, run):
    cursor = c.execute("select value from state where key='cursor'").fetchone()
    marks = list(dict.fromkeys(["*", cursor[0] if cursor else "*"]))
    for mark in marks:
        url = (
            BASE
            + "search?"
            + urlencode(
                dict(
                    query=g["query"],
                    format="json",
                    resultType="core",
                    pageSize=15,
                    cursorMark=mark,
                )
            )
        )
        data = get(url)
        with c:
            for p in data["resultList"]["result"]:
                if ingest(c, p):
                    Path("publications", p["pmid"] + ".md").write_text(
                        f"# {p['title']}\n\n[Europe PMC](https://europepmc.org/article/MED/{p['pmid']}) · {now()} · Run {run}\n"
                    )
            if mark == marks[-1]:
                c.execute(
                    "replace into state values('cursor',?)",
                    (data.get("nextCursorMark") or "*",),
                )
            c.execute(
                "replace into state values(?,?)",
                (
                    f"search-{run}-{marks.index(mark)}",
                    json.dumps([url, [p["id"] for p in data["resultList"]["result"]]]),
                ),
            )
    for n, pmid, pmcid, meta in c.execute(
        "select id,pmid,pmcid,metadata from docs where id not in (select cast(substr(key,5) as integer) from state where key like 'ref-%') order by id limit 4"
    ).fetchall():
        url = BASE + f"MED/{pmid}/references?format=json&pageSize=100"
        refs = get(url).get("referenceList", {}).get("reference", [])
        with c:
            for r in refs:
                if r.get("source") == "MED" and r.get("id"):
                    c.execute(
                        "insert or ignore into edges values(?,?,?)",
                        (n, "PMID:" + str(r["id"]), url),
                    )
            c.execute("replace into state values(?,?)", (f"ref-{n}", now()))
    for n, pmcid in c.execute(
        """select id,pmcid from docs where body is null and pmcid is not null and lower(json_extract(metadata,'$.license')) in ('cc by','cc0') and json_extract(metadata,'$.isOpenAccess')='Y' limit 1"""
    ):
        xml = get(BASE + pmcid + "/fullTextXML", True)
        tree = ET.fromstring(xml)
        body = " ".join("".join(p.itertext()) for p in tree.findall(".//body//p"))
        if body:
            with c:
                c.execute("update docs set body=? where id=?", (xml, n))
                c.execute("update ft set body=? where rowid=?", (body, n))


def extra(c, g, kind):
    if kind == "trial":
        url = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
            {"query.term": g[kind], "pageSize": 10}
        )
        pairs = [
            (x["protocolSection"]["identificationModule"]["nctId"], x)
            for x in get(url)["studies"]
        ]
    else:
        url = "https://api.datacite.org/dois?" + urlencode(
            {
                "query": g[kind] + " AND types.resourceTypeGeneral:Dataset",
                "page[size]": 10,
            }
        )
        pairs = [
            (x["id"], x)
            for x in get(url)["data"]
            if x["attributes"]["types"]["resourceTypeGeneral"] == "Dataset"
        ]
    with c:
        for key, x in pairs:
            c.execute(
                "insert or replace into resources values(?,?,?,?,?)",
                (key, kind, json.dumps(x), url, now()),
            )
    print(kind, len(pairs))


def usage_summary(c, days=None):
    where = ""
    params = ()
    if days is not None:
        where = " where day >= date('now', ?)"
        params = (f"-{int(days)} days",)
    row = c.execute(
        f"""select
            coalesce(sum(prompt_tokens), 0),
            coalesce(sum(completion_tokens), 0),
            coalesce(sum(total_tokens), 0),
            round(coalesce(sum(cost_usd), 0.0), 6),
            coalesce(sum(loop_detected), 0),
            coalesce(sum(retries), 0),
            round(coalesce(sum(seconds), 0.0), 2),
            count(*)
        from usage_ledger{where}""",
        params,
    ).fetchone()
    by_role = [
        {
            "role": r[0],
            "calls": r[1],
            "prompt_tokens": r[2],
            "completion_tokens": r[3],
            "cost_usd": r[4],
            "loops": r[5],
            "avg_seconds": r[6],
        }
        for r in c.execute(
            f"""select role, count(*), coalesce(sum(prompt_tokens),0),
                coalesce(sum(completion_tokens),0), round(coalesce(sum(cost_usd),0.0),6),
                coalesce(sum(loop_detected),0), round(avg(seconds),2)
            from usage_ledger{where} group by role order by role""",
            params,
        )
    ]
    by_day = [
        {
            "day": r[0],
            "model": r[1],
            "calls": r[2],
            "total_tokens": r[3],
            "cost_usd": r[4],
            "loops": r[5],
        }
        for r in c.execute(
            f"""select day, model, count(*), coalesce(sum(total_tokens),0),
                round(coalesce(sum(cost_usd),0.0),6), coalesce(sum(loop_detected),0)
            from usage_ledger{where} group by day, model order by day desc""",
            params,
        )
    ]
    return {
        "prompt_tokens": row[0],
        "completion_tokens": row[1],
        "total_tokens": row[2],
        "cost_usd": row[3],
        "loops": row[4],
        "retries": row[5],
        "seconds": row[6],
        "calls": row[7],
        "by_role": by_role,
        "by_day": by_day,
    }


def status(c):
    d = {
        t: c.execute("select count(*) from " + t).fetchone()[0]
        for t in ("docs", "edges", "reviews", "resources", "claims", "runs", "contradictions")
    }
    d["verdicts"] = c.execute("select count(*) from verdict").fetchone()[0]
    for qstate, key in (
        ("pending", "pending"),
        ("human review", "human_review"),
        ("approved", "approved"),
        ("archived", "archived"),
    ):
        d[key] = c.execute(
            "select count(*) from queue where status=?", (qstate,)
        ).fetchone()[0]
    d["xml"] = c.execute("select count(body) from docs").fetchone()[0]
    u = usage_summary(c)
    d["tokens"] = u["total_tokens"]
    d["cost_usd"] = u["cost_usd"]
    d["loops"] = u["loops"]
    return d


def record_verdict(
    c, pmid, reviewer, decision, claim_status, queue_status=None, claim_text=None, limitations=None
):
    if claim_status not in VALID_CLAIM_STATUSES:
        raise ValueError(f"Invalid claim status: {claim_status}")
    if not (reviewer or "").strip() or not (decision or "").strip():
        raise ValueError("Reviewer and decision are required")
    doc_row = c.execute("select id, title from docs where pmid=?", (str(pmid),)).fetchone()
    if not doc_row:
        raise ValueError(f"PMID {pmid} not found")
    doc_id, title = doc_row
    default_queue = {
        "established": "approved",
        "preliminary": "approved",
        "hypothesis": "approved",
        "contradiction": "human review",
        "unsupported": "rejected",
    }[claim_status]
    q_next = queue_status or default_queue
    if q_next not in VALID_QUEUE_STATUSES:
        raise ValueError(f"Invalid queue status: {q_next}")

    d = today()
    with c:
        c.execute(
            "insert into verdict(doc,day,reviewer,decision) values(?,?,?,?)",
            (doc_id, d, reviewer.strip(), decision.strip()),
        )
        existing = c.execute(
            "select rowid from claims where doc=? order by rowid desc limit 1", (doc_id,)
        ).fetchone()
        if existing and not claim_text:
            c.execute(
                "update claims set status=?, day=? where rowid=?",
                (claim_status, d, existing[0]),
            )
            if limitations is not None:
                c.execute(
                    "update claims set limitations=? where rowid=?",
                    (limitations.strip(), existing[0]),
                )
        else:
            c.execute(
                "insert into claims(doc,claim,evidence_type,limitations,day,status) values(?,?,?,?,?,?)",
                (
                    doc_id,
                    (claim_text or decision).strip(),
                    "human adjudicated",
                    (limitations or "").strip(),
                    d,
                    claim_status,
                ),
            )
        c.execute("update queue set status=? where doc=?", (q_next, doc_id))
    return {
        "pmid": str(pmid),
        "title": title,
        "day": d,
        "reviewer": reviewer.strip(),
        "claim_status": claim_status,
        "queue_status": q_next,
    }


def log_contradiction(c, pmid_a, pmid_b, topic, summary, quote_a, quote_b, reviewer):
    if str(pmid_a) == str(pmid_b):
        raise ValueError("Contradiction requires two distinct PMIDs")
    a = c.execute("select id, title from docs where pmid=?", (str(pmid_a),)).fetchone()
    b = c.execute("select id, title from docs where pmid=?", (str(pmid_b),)).fetchone()
    if not a or not b:
        raise ValueError("Both PMIDs must exist in docs")
    d = today()
    with c:
        cid = c.execute(
            """insert into contradictions(
                doc_a,doc_b,topic,summary,quote_a,quote_b,reviewer,day,status
            ) values(?,?,?,?,?,?,?,?,?)""",
            (
                a[0],
                b[0],
                topic.strip(),
                summary.strip(),
                quote_a.strip(),
                quote_b.strip(),
                reviewer.strip(),
                d,
                "open",
            ),
        ).lastrowid
    return {
        "id": cid,
        "pmid_a": str(pmid_a),
        "pmid_b": str(pmid_b),
        "topic": topic.strip(),
        "day": d,
        "reviewer": reviewer.strip(),
    }


def set_queue_status(c, pmid, new_status):
    if new_status not in VALID_QUEUE_STATUSES:
        raise ValueError(f"Invalid queue status: {new_status}")
    row = c.execute("select id, title from docs where pmid=?", (str(pmid),)).fetchone()
    if not row:
        raise ValueError(f"PMID {pmid} not found")
    with c:
        c.execute("update queue set status=? where doc=?", (new_status, row[0]))
    return {"pmid": str(pmid), "title": row[1], "status": new_status}


def list_queue(c, filter_status=None, limit=50):
    if filter_status:
        if filter_status not in VALID_QUEUE_STATUSES:
            raise ValueError(f"Invalid queue status: {filter_status}")
        rows = c.execute(
            """select docs.pmid, queue.status, docs.body is not null, docs.title
            from docs join queue on docs.id=queue.doc
            where queue.status=? order by docs.id desc limit ?""",
            (filter_status, limit),
        ).fetchall()
    else:
        rows = c.execute(
            """select docs.pmid, queue.status, docs.body is not null, docs.title
            from docs join queue on docs.id=queue.doc
            order by queue.status, docs.id desc limit ?""",
            (limit,),
        ).fetchall()
    return [
        {"pmid": r[0], "status": r[1], "has_xml": bool(r[2]), "title": r[3]}
        for r in rows
    ]


def inspect_paper(c, pmid):
    row = c.execute(
        """select d.id, d.pmid, d.doi, d.pmcid, d.title, d.abstract, d.body is not null,
                  q.status, d.metadata
        from docs d left join queue q on d.id=q.doc where d.pmid=?""",
        (str(pmid),),
    ).fetchone()
    if not row:
        raise ValueError(f"PMID {pmid} not found")
    doc_id = row[0]
    rev = c.execute(
        "select day, model, roles, seconds, peak_bytes, audit from reviews where doc=? order by day desc limit 1",
        (doc_id,),
    ).fetchone()
    claims = c.execute(
        "select day, evidence_type, status, claim, limitations from claims where doc=? order by rowid desc",
        (doc_id,),
    ).fetchall()
    verdicts = c.execute(
        "select day, reviewer, decision from verdict where doc=? order by rowid desc",
        (doc_id,),
    ).fetchall()
    contras = c.execute(
        """select c.id, da.pmid, db.pmid, c.topic, c.summary, c.day, c.status
        from contradictions c
        join docs da on da.id=c.doc_a
        join docs db on db.id=c.doc_b
        where c.doc_a=? or c.doc_b=?""",
        (doc_id, doc_id),
    ).fetchall()
    edges_n = c.execute("select count(*) from edges where doc=?", (doc_id,)).fetchone()[0]
    meta = json.loads(row[8] or "{}")
    return {
        "pmid": row[1],
        "doi": row[2],
        "pmcid": row[3],
        "year": meta.get("pubYear", ""),
        "title": row[4],
        "abstract": row[5],
        "has_xml": bool(row[6]),
        "queue_status": row[7],
        "citations_out": edges_n,
        "evidence_flag": review_flag(row[1]),
        "review": (
            {
                "day": rev[0],
                "model": rev[1],
                "roles": json.loads(rev[2] or "{}"),
                "seconds": rev[3],
                "peak_bytes": rev[4],
                "audit": json.loads(rev[5]) if rev[5] else None,
            }
            if rev
            else None
        ),
        "claims": [
            {"day": x[0], "evidence_type": x[1], "status": x[2], "claim": x[3], "limitations": x[4]}
            for x in claims
        ],
        "verdicts": [{"day": x[0], "reviewer": x[1], "decision": x[2]} for x in verdicts],
        "contradictions": [
            {"id": x[0], "pmid_a": x[1], "pmid_b": x[2], "topic": x[3], "summary": x[4], "day": x[5], "status": x[6]}
            for x in contras
        ],
    }


def review_flag(pmid):
    path = Path("evidence", str(pmid) + ".md")
    return path.read_text().strip() if str(pmid).isdigit() and path.is_file() else ""


def render(c, g):
    esc = html.escape
    verdicts_map = {}
    for doc_id, day_v, reviewer_v, decision_v in c.execute(
        "select doc, day, reviewer, decision from verdict order by rowid desc"
    ):
        verdicts_map.setdefault(doc_id, []).append((day_v, reviewer_v, decision_v))

    claims_map = {}
    for doc_id, status_c in c.execute(
        "select doc, status from claims order by rowid desc"
    ):
        claims_map.setdefault(doc_id, status_c)

    rows = []
    for doc_id, pmid, title, abstract, has_xml, state, roles, audit_raw, meta in c.execute(
        """select docs.id, pmid, title, abstract, body is not null, status, roles, audit, metadata
        from docs join queue on docs.id=queue.doc
        left join reviews on reviews.doc=docs.id
        order by roles is null, docs.id desc"""
    ):
        p = json.loads(meta)
        tags = [p.get("pubYear", ""), "PMID " + str(pmid), state]
        if has_xml:
            tags.append("XML")
        if doc_id in claims_map:
            tags.append("claim: " + claims_map[doc_id])
        note = ""
        if doc_id in verdicts_map:
            v_day, v_rev, v_dec = verdicts_map[doc_id][0]
            note += f"<p><b>Human verdict ({esc(v_day)} · {esc(v_rev)}):</b> {esc(v_dec)}</p>"
        if audit_raw:
            aud = json.loads(audit_raw)
            a_flags = ", ".join(aud.get("flags") or ["clean"])
            note += (
                f"<p><b>Automated audit ({esc(aud.get('status', 'unknown'))} · {esc(aud.get('source_kind', 'abstract'))}):</b> "
                f"quotes {aud.get('quotes_verified', 0)}/{aud.get('quotes_checked', 0)} · flags: {esc(a_flags)}</p>"
            )
        if roles and review_flag(pmid):
            note += "<p><b>" + esc(review_flag(pmid)) + "</b></p>"
        note += "".join(
            f"<h3>{esc(k)}</h3><p>{esc(v)}</p>"
            for k, v in json.loads(roles or "{}").items()
        )
        rows.append(
            f"""<details><summary><small>{esc(" · ".join(t for t in tags if t))}</small>{esc(title)}</summary><p>{esc(abstract)}</p><a href="https://europepmc.org/article/MED/{esc(pmid)}">Read source ↗</a>{note}</details>"""
        )
    stats = status(c)
    last = c.execute(
        "select started,status from runs order by id desc limit 1"
    ).fetchone()
    telemetry = (
        f"Verdicts: {stats['verdicts']} · Contradictions: {stats['contradictions']} · "
        f"XML full text: {stats['xml']} · Tokens logged: {stats['tokens']:,} · "
        f"Tracked spend: ${stats['cost_usd']:.4f} · Loops flagged: {stats['loops']}"
    )
    page = (
        Path("dashboard.tpl")
        .read_text()
        .replace("@question", esc(g["question"]))
        .replace("@date", esc(" · ".join(last or ["Awaiting first search"])))
        .replace("@telemetry", esc(telemetry))
        .replace(
            "@metrics",
            "".join(
                f"<div><strong>{stats[k]}</strong>{label}</div>"
                for k, label in [
                    ("docs", "Publications"),
                    ("edges", "Citations"),
                    ("pending", "Queued"),
                    ("reviews", "AI drafts"),
                ]
            ),
        )
        .replace("@rows", "".join(rows))
    )
    Path("Explore.tmp").write_text(page)
    Path("Explore.tmp").replace("Explore.html")


def _open_workspace():
    if not os.path.ismount(ROOT.parent) or ROOT.parent.name != "G-DRIVE SSD":
        raise SystemExit("SSD unavailable")
    os.chdir(ROOT)
    os.umask(0o077)
    lock = open("logs/job.lock", "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("SCLERO37 already running") from None
    g = json.loads(Path("goals/sclero.json").read_text())
    c = connect("db/research.sqlite")
    if c.execute("pragma integrity_check").fetchone() != ("ok",):
        raise RuntimeError("Database integrity")
    return lock, g, c


def main(args):
    action = args.action
    lock, g, c = _open_workspace()
    try:
        with c:
            c.execute("update runs set status='interrupted' where status='running'")

        if action == "status":
            print(json.dumps(status(c), indent=2))
            return
        if action == "render":
            render(c, g)
            print(json.dumps(status(c), indent=2))
            return
        if action == "inspect":
            print(json.dumps(inspect_paper(c, args.pmid), indent=2))
            return
        if action == "verdict":
            res = record_verdict(
                c,
                args.pmid,
                args.reviewer,
                args.decision,
                args.status,
                queue_status=args.queue,
                claim_text=args.claim,
                limitations=args.limitations,
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "contradict":
            res = log_contradiction(
                c,
                args.pmid_a,
                args.pmid_b,
                args.topic,
                args.summary,
                args.quote_a,
                args.quote_b,
                args.reviewer,
            )
            md_path = Path("contradictions", f"{res['day']}-{res['id']}.md")
            md_path.write_text(
                f"# Contradiction #{res['id']} · {res['day']}\n\n"
                f"**Topic:** {args.topic}\n"
                f"**Reviewer:** {args.reviewer}\n"
                f"**Papers:** PMID {args.pmid_a} vs PMID {args.pmid_b}\n\n"
                f"## Summary\n\n{args.summary}\n\n"
                f"## PMID {args.pmid_a} quote\n\n> {args.quote_a}\n\n"
                f"## PMID {args.pmid_b} quote\n\n> {args.quote_b}\n"
            )
            render(c, g)
            print(json.dumps(res, indent=2))
            return
        if action == "queue":
            if args.set_pmid:
                res = set_queue_status(c, args.set_pmid[0], args.set_pmid[1])
                render(c, g)
                print(json.dumps(res, indent=2))
            else:
                print(json.dumps(list_queue(c, filter_status=args.status), indent=2))
            return
        if action == "costs":
            print(json.dumps(usage_summary(c, days=args.days), indent=2))
            return
        if action == "eval":
            import evals as eval_mod

            res = eval_mod.run_suite(c, g, live=args.live, pmid=args.pmid)
            print(json.dumps(res, indent=2))
            return

        with c:
            rid = c.execute(
                "insert into runs(started,goal,status) values(?,?,?)",
                (now(), json.dumps(g), "running"),
            ).lastrowid
        failures = []
        jobs = []
        if action in ("run", "daily"):
            jobs = [
                ("Europe PMC", lambda: discover(c, g, rid)),
                ("trials", lambda: extra(c, g, "trial")),
                ("datasets", lambda: extra(c, g, "dataset")),
            ]
        if action in ("daily", "debate"):
            jobs.append(("Qwen", lambda: review(c, g, run_id=rid)))
        for name, job in jobs:
            try:
                job()
            except Exception as x:
                c.rollback()
                failures.append(
                    name + " " + type(x).__name__ + " " + str(getattr(x, "code", ""))
                )
                print(now(), name, type(x).__name__, getattr(x, "code", ""), flush=True)
        result = ", ".join(failures) or "OK"
        with c:
            c.execute(
                "update runs set status=? where id=?", (action + " · " + result, rid)
            )
        backup(c, Path("backups"), today())
        render(c, g)
        info = status(c)
        latest = c.execute(
            "select pmid,roles,audit from reviews join docs on doc=id where day=?",
            (today(),),
        ).fetchone()
        day_usage = c.execute(
            """select coalesce(sum(prompt_tokens),0), coalesce(sum(completion_tokens),0),
                      round(coalesce(sum(cost_usd),0.0),6), coalesce(sum(loop_detected),0),
                      coalesce(sum(retries),0)
            from usage_ledger where day=?""",
            (today(),),
        ).fetchone()
        report = (
            f"# Run {rid} · {now()}\n\n{g['question']}\n\n{action} · {result}\n\n{info}\n\n"
        )
        if day_usage and (day_usage[0] or day_usage[1]):
            report += (
                f"Usage · prompt={day_usage[0]} completion={day_usage[1]} "
                f"cost=${day_usage[2]:.6f} loops={day_usage[3]} retries={day_usage[4]}\n\n"
            )
        if latest:
            report += f"Unverified same-model prompts · [PMID {latest[0]}](https://europepmc.org/article/MED/{latest[0]})\n"
            if latest[2]:
                aud = json.loads(latest[2])
                report += (
                    f"\nAutomated audit · status={aud.get('status')} source={aud.get('source_kind')} "
                    f"quotes={aud.get('quotes_verified')}/{aud.get('quotes_checked')} flags={aud.get('flags')}\n"
                )
            flag_text = review_flag(latest[0])
            if flag_text:
                report += "\n" + flag_text + "\n"
            for role, value in json.loads(latest[1]).items():
                report += "\n## " + role + "\n\n" + value + "\n"
        report += "\nNext check · Verify subgroup, serial timing, baseline ulcer adjustment, cohort overlap and retraction status against original sources before interpretation.\n"
        Path("reports", f"{today()}-{rid}.md").write_text(report)
        print(info)
        if failures:
            raise SystemExit(1)
    finally:
        c.close()
        lock.close()


def build_parser():
    parser = argparse.ArgumentParser(description="SCLERO37 local research engine")
    sub = parser.add_subparsers(dest="action", required=True)

    for cmd in ("run", "daily", "debate", "status", "render"):
        p = sub.add_parser(cmd)
        p.add_argument("goal", nargs="?", choices=["sclero"])

    p_ins = sub.add_parser("inspect", help="Inspect a paper, review, audit, claims and verdicts")
    p_ins.add_argument("pmid")

    p_ver = sub.add_parser("verdict", help="Record a dated human verdict and classify claim")
    p_ver.add_argument("pmid")
    p_ver.add_argument("--reviewer", required=True)
    p_ver.add_argument("--decision", required=True)
    p_ver.add_argument("--status", required=True, choices=VALID_CLAIM_STATUSES)
    p_ver.add_argument("--queue", choices=VALID_QUEUE_STATUSES)
    p_ver.add_argument("--claim")
    p_ver.add_argument("--limitations")

    p_con = sub.add_parser("contradict", help="Log a paired-citation contradiction")
    p_con.add_argument("pmid_a")
    p_con.add_argument("pmid_b")
    p_con.add_argument("--topic", required=True)
    p_con.add_argument("--summary", required=True)
    p_con.add_argument("--quote-a", required=True)
    p_con.add_argument("--quote-b", required=True)
    p_con.add_argument("--reviewer", required=True)

    p_q = sub.add_parser("queue", help="List or update paper queue states")
    p_q.add_argument("--status", choices=VALID_QUEUE_STATUSES)
    p_q.add_argument("--set", dest="set_pmid", nargs=2, metavar=("PMID", "STATUS"))

    p_cost = sub.add_parser("costs", help="Show token usage, loops and USD cost ledger")
    p_cost.add_argument("--days", type=int)

    p_eval = sub.add_parser("eval", help="Run offline or live scientific/LLM evals")
    p_eval.add_argument("--live", action="store_true")
    p_eval.add_argument("--pmid")

    return parser


if __name__ == "__main__":
    main(build_parser().parse_args())
