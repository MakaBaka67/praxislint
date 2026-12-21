import time


def tick(db, courier, clock=time.time):
    with db:
        row = db.execute("SELECT code FROM orders WHERE state='pending' ORDER BY rowid LIMIT 1").fetchone()
        if row is None:
            return False
        code = row['code']
        db.execute("UPDATE orders SET state='sending' WHERE code=?", (code,))
    try:
        label = courier.send(code)
    except TimeoutError:
        with db:
            db.execute("UPDATE orders SET state='pending' WHERE code=?", (code,))
        return False
    with db:
        db.execute("UPDATE orders SET state='sent', confirmed=?, label=? WHERE code=?",
                   (int(clock()), label, code))
    return True
