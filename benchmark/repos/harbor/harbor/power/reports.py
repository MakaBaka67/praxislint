from ..inputs import interval


def power(db, start, end):
    interval(start, end)
    rows = db.execute("""
        SELECT site, berth, COUNT(*) AS samples, SUM(consumed) AS watt_hours,
               MIN(observed) AS first_seen, MAX(observed) AS last_seen
        FROM readings
        WHERE observed >= ? AND observed < ?
        GROUP BY site, berth ORDER BY site, berth
    """, (start, end))
    return [dict(row) for row in rows]


def meters(db, now, max_age):
    if type(max_age) is not int or max_age < 0:
        raise ValueError("Expected non-negative age")
    rows = db.execute("""
        SELECT r.site, r.berth, r.sequence, r.observed, r.meter, r.watt_hours
        FROM readings r
        JOIN (
            SELECT site, berth, MAX(sequence) AS latest
            FROM readings GROUP BY site, berth
        ) s ON r.site=s.site AND r.berth=s.berth AND r.sequence=s.latest
        WHERE r.observed < ?
        ORDER BY r.observed, r.site, r.berth
    """, (now - max_age,))
    return [dict(row) for row in rows]
