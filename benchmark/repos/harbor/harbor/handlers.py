from .pricing import HOUR
from .storage import write


def receipt_job(db, task, now):
    with write(db):
        stay = db.execute("SELECT amount, refund FROM stays WHERE id=?", (task.stay,)).fetchone()
        cents = stay["amount"] if task.action == "sale" else -stay["refund"]
        db.execute("""
            INSERT INTO receipts(task, cents, issued) VALUES(?,?,?)
            ON CONFLICT(task) DO NOTHING
        """, (task.id, cents, now))


def rewards_job(db, task, now):
    with write(db):
        stay = db.execute("SELECT * FROM stays WHERE id=?", (task.stay,)).fetchone()
        if stay["cancelled"] is None:
            hours = (stay["departure"] - stay["arrival"]) // HOUR
            db.execute("""
                INSERT INTO rewards(vessel, points) VALUES(?,?)
                ON CONFLICT(vessel) DO UPDATE SET points=points+excluded.points
            """, (stay["vessel"], hours))
