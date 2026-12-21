from contextlib import contextmanager
from pathlib import Path
import sqlite3


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
    return db


@contextmanager
def write(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


def lookup(db, site, code):
    return db.execute("SELECT * FROM stays WHERE site=? AND code=?", (site, code)).fetchone()
