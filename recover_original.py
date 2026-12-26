"""One-time, checksum-bound migration of the original SCLERO37 collection."""

import fcntl, hashlib, json, os, re, sqlite3, sys, tempfile, unicodedata, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import engine

DIGEST = "5066602d555a37d403ce80ae91497597887ec464bee6da9ebb4c2ba4e62058e8"
SOURCE = Path("private/original")
RES = {
    "R24": ("NCT06655896", "trial"),
    "R25": ("NCT05925803", "trial"),
    "R26": ("NIHR:32687", "trial"),
    "R27": ("NIHR:59172", "trial"),
    "R28": ("https://sites.manchester.ac.uk/scleroderma/", "institution"),
    "R29": ("GSE195452", "dataset"),
    "R30": ("GSE249279", "dataset"),
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def norm(title):
    return re.sub(r"\W", "", unicodedata.normalize("NFKC", title).casefold())


def migrate(c, old, z):
    c.execute(
        "create table if not exists original_map(original_id text primary key,doc integer unique references docs,resource text unique references resources,archive_sha256 text not null,check((doc is null)!=(resource is null)))"
    )
    c.execute(
        "create table if not exists original_links(src text references original_map,relation text,target text,locator text,primary key(src,relation,target,locator))"
    )
    titles = {norm(t): pm for pm, t in c.execute("select pmid,title from docs")}
    queued = {x[0] for x in old.execute("select doc from queue")}
    counts = dict(added=0, matched=0, resources=0, xml=0, citations=0)
    for row in old.execute("select * from docs order by id"):
        r = dict(row)
        pm = r["id"]
        if pm in RES:
            key, kind = RES[pm]
            existing = c.execute(
                "select kind from resources where id=?", (key,)
            ).fetchone()
            if existing:
                check(existing[0] == kind, "resource mismatch")
            else:
                c.execute(
                    "insert into resources values(?,?,?,?,?)",
                    (key, kind, json.dumps(r), r["url"], r["added"]),
                )
                counts["resources"] += 1
            c.execute(
                "insert or ignore into original_map values(?,null,?,?)",
                (pm, key, DIGEST),
            )
            continue
        check(
            pm.isdigit() and titles.get(norm(r["title"]), pm) == pm,
            "ambiguous title " + pm,
        )
        titles[norm(r["title"])] = pm
        doi = (r["doi"] or "").strip().lower() or None
        pmc = (r["pmc"] or "").strip().upper() or None
        hits = c.execute(
            "select id,pmid,doi,pmcid,title from docs where pmid=? or lower(trim(doi))=? or upper(trim(pmcid))=?",
            (pm, doi, pmc),
        ).fetchall()
        check(len(hits) <= 1, "identifier conflict " + pm)
        if hits:
            n, other, d, p, title = hits[0]
            check(
                other == pm
                and norm(title) == norm(r["title"])
                and (not d or not doi or d.lower() == doi)
                and (not p or not pmc or p.upper() == pmc),
                "metadata conflict " + pm,
            )
            counts["matched"] += 1
        else:
            meta = dict(
                pmid=pm,
                id=pm,
                source="MED",
                pmcid=pmc,
                doi=doi,
                title=r["title"],
                abstractText=r["abstract"],
                pubYear=str(r["year"]),
                license=r["license"],
                url=r["url"],
                archive=DIGEST,
            )
            check(engine.ingest(c, meta), "unexpected duplicate")
            n = c.execute("select id from docs where pmid=?", (pm,)).fetchone()[0]
            c.execute("update docs set added=? where id=?", (r["added"], n))
            if pm not in queued:
                c.execute(
                    "update queue set status='archived' where doc=? and status='pending'",
                    (n,),
                )
            counts["added"] += 1
        c.execute(
            "insert or ignore into original_map values(?,?,null,?)", (pm, n, DIGEST)
        )
        if r["body"]:
            xml = z.read("SCLERO37/cache/" + pmc + ".xml").decode()
            check(
                pm
                in [
                    el.text
                    for el in ET.fromstring(xml).findall(".//article-meta/article-id")
                ],
                "wrong XML",
            )
            if c.execute(
                "update docs set body=? where id=? and body is null", (xml, n)
            ).rowcount:
                c.execute("update ft set body=? where rowid=?", (r["body"], n))
                counts["xml"] += 1
    for src, rel, dst, via in old.execute("select src,rel,dst,via from edges"):
        c.execute(
            "insert or ignore into original_links values(?,?,?,?)", (src, rel, dst, via)
        )
        if rel == "cites":
            check(dst.isdigit(), "non-PMID citation")
            counts["citations"] += c.execute(
                "insert or ignore into edges select doc,?,? from original_map where original_id=?",
                ("PMID:" + dst, "archive:" + via, src),
            ).rowcount
    check(
        c.execute(
            "select count(*),count(doc),count(resource) from original_map"
        ).fetchone()
        == (67, 60, 7),
        "mapping incomplete",
    )
    check(
        c.execute("select count(*) from original_links").fetchone() == (1995,),
        "missing provenance",
    )
    check(
        c.execute(
            "select count(*) from original_links l join original_map m on m.original_id=l.src left join edges e on e.doc=m.doc and e.target='PMID:'||l.target where l.relation='cites' and e.doc is null"
        ).fetchone()
        == (0,),
        "missing citations",
    )
    return counts


def verify(c):
    check(c.execute("pragma integrity_check").fetchall() == [("ok",)], "integrity")
    check(not c.execute("pragma foreign_key_check").fetchall(), "foreign keys")
    for col in ("pmid", "doi", "pmcid"):
        check(
            not c.execute(
                f"select lower(trim({col})) from docs where {col} is not null group by 1 having count(*)>1"
            ).fetchall(),
            col,
        )
    check(
        not c.execute("select id from docs except select rowid from ft").fetchall(),
        "FTS rows",
    )
    check(
        c.execute("select count(*) from ft").fetchone()
        == c.execute("select count(*) from docs").fetchone(),
        "FTS duplicates",
    )
    check(
        c.execute("select count(*) from ft where ft match 'nailfold'").fetchone()[0]
        > 0,
        "FTS query",
    )
    check(
        not c.execute("select id from docs except select doc from queue").fetchall(),
        "missing queue rows",
    )


def run(c, old, z):
    c.execute("pragma foreign_keys=on")
    with c:
        c.execute("begin immediate")
        before = engine.status(c)
        snapshot = {
            t: c.execute("select * from " + t).fetchall()
            for t in ["reviews", "claims", "runs", "state", "verdict"]
        }
        result = migrate(c, old, z)
        verify(c)
        for t, rows in snapshot.items():
            check(rows == c.execute("select * from " + t).fetchall(), "changed " + t)
        return before, result, engine.status(c)


def main(apply):
    os.chdir(engine.ROOT)
    os.umask(0o077)
    check(os.path.ismount(engine.ROOT.parent), "SSD unavailable")
    lock = open("logs/job.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    path = SOURCE / "SCLERO37.zip"
    check(hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST, "archive checksum")
    z = zipfile.ZipFile(path)
    check(
        z.read("SCLERO37/db/research.sqlite")
        == (SOURCE / "research.sqlite").read_bytes(),
        "source mismatch",
    )
    old = sqlite3.connect("file:private/original/research.sqlite?mode=ro", uri=True)
    check(
        old.execute("pragma integrity_check").fetchone() == ("ok",), "source integrity"
    )
    old.row_factory = sqlite3.Row
    live = sqlite3.connect(
        "file:db/research.sqlite?mode=" + ("rw" if apply else "ro"), uri=True
    )
    stage = sqlite3.connect(":memory:")
    live.backup(stage)
    first = run(stage, old, z)
    print("Stage", first)
    replay = run(stage, old, z)
    check(
        replay[0] == replay[2]
        and replay[1]["matched"] == 60
        and not any(v for k, v in replay[1].items() if k != "matched"),
        "non-idempotent",
    )
    print("Replay", replay[1])
    if not apply or first[1] == replay[1]:
        return
    folder = Path(tempfile.mkdtemp(dir="private", prefix="merge-"))
    backup = sqlite3.connect(folder / "before.sqlite")
    live.backup(backup)
    verify(backup)
    backup.close()
    print("Rollback snapshot", folder)
    result = run(live, old, z)
    check(first == result, "stage mismatch")
    engine.backup(live, Path("backups"), engine.today())
    engine.render(live, json.loads(Path("goals/sclero.json").read_text()))
    (folder / "receipt.json").write_text(json.dumps([result, replay, DIGEST], indent=2))
    print("Committed", result)


if __name__ == "__main__":
    main(sys.argv[1:] == ["--apply"])
