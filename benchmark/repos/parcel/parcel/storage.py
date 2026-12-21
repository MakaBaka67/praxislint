import sqlite3


def connect(filename):
    db = sqlite3.connect(filename)
    db.row_factory = sqlite3.Row
    db.executescript("""
      CREATE TABLE IF NOT EXISTS orders (
        code TEXT PRIMARY KEY,
        route TEXT NOT NULL,
        grams INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending',
        confirmed INTEGER,
        label TEXT
      );
      CREATE INDEX IF NOT EXISTS queue ON orders(state, confirmed);
      CREATE TABLE IF NOT EXISTS labels (
        number INTEGER PRIMARY KEY,
        reference TEXT UNIQUE NOT NULL
      );
    """)
    return db
