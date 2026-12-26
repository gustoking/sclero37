import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine as e

c = e.connect(":memory:")
p = dict(pmid="1", doi="10.1/TEST", title="Nailfold", abstractText="capillary changes")
assert e.ingest(c, p)
assert not e.ingest(c, dict(p, pmid="", doi="10.1/test"))
assert not e.ingest(c, dict(p, doi=""))
assert (
    c.execute("select count(*) from ft where ft match 'capillary'").fetchone()[0] == 1
)
assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
c.commit()
with tempfile.TemporaryDirectory() as tmp:
    for i in range(1, 10):
        e.backup(c, Path(tmp), f"2026-12-{i:02}")
    files = sorted(Path(tmp).glob("*.sqlite"))
    assert (
        len(files) == 7
        and sqlite3.connect(files[-1])
        .execute("select count(*) from docs")
        .fetchone()[0]
        == 1
    )
print("Deduplication, FTS5, integrity, retention and restore passed")
