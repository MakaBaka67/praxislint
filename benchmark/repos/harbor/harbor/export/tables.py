from dataclasses import dataclass

from ..inputs import interval
from ..power.reports import power
from ..reports import utilization


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple
    rows: list


def activity(db, start, end):
    rows = db.execute("""
        SELECT t.id AS receipt, r.issued, t.action, s.site, s.code, r.cents
        FROM receipts r
        JOIN tasks t ON t.id=r.task JOIN stays s ON s.id=t.stay
        WHERE r.issued >= ? AND r.issued < ?
        ORDER BY r.issued, t.id
    """, (start, end))
    return [dict(row) for row in rows]


def snapshot(db, start, end):
    interval(start, end)
    with db:
        db.execute("BEGIN")
        return [
            Table("hours.csv", ("site", "berth", "hours"), utilization(db, start, end)),
            Table("power.csv", ("site", "berth", "samples", "watt_hours", "first_seen", "last_seen"),
                  power(db, start, end)),
            Table("receipts.csv", ("receipt", "issued", "action", "site", "code", "cents"),
                  activity(db, start, end)),
        ]
