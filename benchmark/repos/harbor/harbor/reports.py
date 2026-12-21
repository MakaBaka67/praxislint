from . import inputs
from .pricing import HOUR


def utilization(db, start, end):
    inputs.interval(start, end)
    rows = db.execute("""
        SELECT site, berth, SUM(MIN(departure, ?) - MAX(arrival, ?)) / ? AS hours
        FROM stays
        WHERE cancelled IS NULL AND arrival >= ? AND arrival < ?
        GROUP BY site, berth ORDER BY site, berth
    """, (end, start, HOUR, start, end))
    return [dict(row) for row in rows]


def statement(db, site, code):
    inputs.key(site, code)
    rows = db.execute("""
        SELECT t.id AS task, t.action, r.cents, r.issued
        FROM receipts r
        JOIN tasks t ON t.id=r.task JOIN stays s ON s.id=t.stay
        WHERE s.code=? ORDER BY t.id
    """, (code,))
    return [dict(row) for row in rows]


def balance(db, vessel):
    inputs.identifier(vessel)
    row = db.execute("SELECT points FROM rewards WHERE vessel=?", (vessel,)).fetchone()
    return {"vessel": vessel, "points": row["points"] if row else 0}
