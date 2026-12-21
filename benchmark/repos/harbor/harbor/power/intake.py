from dataclasses import astuple

from ..storage import write
from .model import Reading


def read(db, site, berth, sequence=None):
    query = """
        SELECT site, berth, sequence, observed, meter, watt_hours
        FROM readings WHERE site=? AND berth=?
    """
    params = [site, berth]
    if sequence is not None:
        query += " AND sequence=?"
        params.append(sequence)
    row = db.execute(query + " ORDER BY sequence DESC LIMIT 1", params).fetchone()
    return Reading(*row) if row else None


def append(db, reading):
    last = read(db, reading.site, reading.berth)
    expected = last.sequence + 1 if last else 1
    if reading.sequence < expected:
        saved = read(db, reading.site, reading.berth, reading.sequence)
        if saved == reading:
            return False
        raise ValueError("Conflicting meter record")
    if reading.sequence > expected:
        raise ValueError(f"Missing sequence {expected}")
    consumed = reading.usage(last) if last else 0
    db.execute("""
        INSERT INTO readings(site, berth, sequence, observed, meter, watt_hours, consumed)
        VALUES(?,?,?,?,?,?,?)
    """, (*astuple(reading), consumed))
    return True


def load(db, now, events):
    if not isinstance(events, list) or not 1 <= len(events) <= 500:
        raise ValueError("Expected 1 to 500 readings")
    inserted = 0
    with write(db):
        for n, event in enumerate(events, 1):
            try:
                reading = Reading.parse(event)
                if reading.observed > now:
                    raise ValueError("Reading from the future")
                if append(db, reading):
                    inserted += 1
            except ValueError as exc:
                raise ValueError(f"Reading {n}: {exc}") from exc
    return {"accepted": inserted, "replayed": len(events) - inserted}
