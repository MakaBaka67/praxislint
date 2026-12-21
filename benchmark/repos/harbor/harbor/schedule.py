from . import inputs, pricing
from .queue import enqueue
from .storage import lookup, write


def available(db, site, berth, start, end):
    occupied = db.execute("""
        SELECT 1 FROM stays
        WHERE site=? AND berth=? AND cancelled IS NULL
          AND ((arrival >= ? AND arrival < ?) OR (departure > ? AND departure <= ?))
        LIMIT 1
    """, (site, berth, start, end, start, end))
    return occupied.fetchone() is None


def book(db, now, data):
    site, code, berth, vessel, start, end = inputs.reservation(data)
    with write(db):
        old = lookup(db, site, code)
        if old:
            fields = ("berth", "vessel", "arrival", "departure")
            if tuple(old[f] for f in fields) != (berth, vessel, start, end):
                raise ValueError("Reference in use")
            return dict(old)
        if start <= now:
            raise ValueError("Arrival must be in the future")
        if not available(db, site, berth, start, end):
            raise ValueError("Berth in use")
        cursor = db.execute("""
            INSERT INTO stays(site, code, berth, vessel, arrival, departure, amount)
            VALUES(?,?,?,?,?,?,?)
        """, (site, code, berth, vessel, start, end, pricing.quote(start, end)))
        enqueue(db, cursor.lastrowid, "sale", now)
        enqueue(db, cursor.lastrowid, "loyalty", end)
        return dict(lookup(db, site, code))


def cancel(db, now, site, code):
    inputs.key(site, code)
    with write(db):
        stay = lookup(db, site, code)
        if stay is None:
            raise ValueError("Unknown stay")
        if stay["cancelled"] is None:
            if stay["arrival"] <= now:
                raise ValueError("Already started")
            db.execute("UPDATE stays SET cancelled=?, refund=? WHERE id=?",
                       (now, pricing.refund_due(stay, now), stay["id"]))
            enqueue(db, stay["id"], "credit", now)
        return dict(lookup(db, site, code))
