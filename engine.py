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
    create table if not exists reviews(doc integer references docs,day text unique,model text,roles text,seconds real,peak_bytes integer,passage text);
    create table if not exists claims(doc integer references docs,claim text,evidence_type text,limitations text,day text,status text);
    create table if not exists verdict(doc integer references docs,day text,reviewer text,decision text);
    """)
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


def status(c):
    d = {
        t: c.execute("select count(*) from " + t).fetchone()[0]
        for t in ("docs", "edges", "reviews", "resources", "claims", "runs")
    }
    d["pending"] = c.execute(
        "select count(*) from queue where status='pending'"
    ).fetchone()[0]
    d["xml"] = c.execute("select count(body) from docs").fetchone()[0]
    return d


def review_flag(pmid):
    path = Path("evidence", str(pmid) + ".md")
    return path.read_text().strip() if str(pmid).isdigit() and path.is_file() else ""


def render(c, g):
    esc = html.escape
    rows = []
    for pmid, title, abstract, state, roles, meta in c.execute(
        "select pmid,title,abstract,status,roles,metadata from docs join queue on docs.id=queue.doc left join reviews on reviews.doc=docs.id order by roles is null,docs.id desc"
    ):
        p = json.loads(meta)
        note = "".join(
            f"<h3>{esc(k)}</h3><p>{esc(v)}</p>"
            for k, v in json.loads(roles or "{}").items()
        )
        if roles and review_flag(pmid):
            note = "<p><b>" + esc(review_flag(pmid)) + "</b></p>" + note
        rows.append(
            f"""<details><summary><small>{esc(p.get("pubYear", ""))} · PMID {esc(pmid)} · {esc(state)}</small>{esc(title)}</summary><p>{esc(abstract)}</p><a href="https://europepmc.org/article/MED/{esc(pmid)}">Read source ↗</a>{note}</details>"""
        )
    stats = status(c)
    last = c.execute(
        "select started,status from runs order by id desc limit 1"
    ).fetchone()
    page = (
        Path("dashboard.tpl")
        .read_text()
        .replace("@question", esc(g["question"]))
        .replace("@date", esc(" · ".join(last or ["Awaiting first search"])))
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


def main(action):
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
    with c:
        c.execute("update runs set status='interrupted' where status='running'")
    if action in ("status", "render"):
        if action == "render":
            render(c, g)
        print(status(c))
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
        jobs.append(("Qwen", lambda: review(c, g)))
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
        c.execute("update runs set status=? where id=?", (action + " · " + result, rid))
    backup(c, Path("backups"), today())
    render(c, g)
    info = status(c)
    latest = c.execute(
        "select pmid,roles from reviews join docs on doc=id where day=?", (today(),)
    ).fetchone()
    report = (
        f"# Run {rid} · {now()}\n\n{g['question']}\n\n{action} · {result}\n\n{info}\n\n"
    )
    if latest:
        report += f"Unverified same-model prompts · [PMID {latest[0]}](https://europepmc.org/article/MED/{latest[0]})\n"
        report += "\n" + review_flag(latest[0]) + "\n"
        for role, value in json.loads(latest[1]).items():
            report += "\n## " + role + "\n\n" + value + "\n"
    report += "\nNext check · Verify subgroup, serial timing, baseline ulcer adjustment, cohort overlap and retraction status against original sources before interpretation.\n"
    Path("reports", f"{today()}-{rid}.md").write_text(report)
    print(info)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["run", "daily", "debate", "status", "render"]
    )
    parser.add_argument("goal", nargs="?", choices=["sclero"])
    main(parser.parse_args().action)
