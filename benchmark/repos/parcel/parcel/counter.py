from .rates import price


def book(db, code, route, grams):
    amount = price(route, grams)
    if not code.strip():
        raise ValueError('missing order code')
    with db:
        db.execute('INSERT OR IGNORE INTO orders(code, route, grams, amount) VALUES(?,?,?,?)',
                   (code, route, grams, amount))
        ticket = db.execute('SELECT * FROM orders WHERE code=?', (code,)).fetchone()
        if ticket['route'] != route or ticket['amount'] != amount:
            raise ValueError('order already booked with different parameters')
        return dict(ticket)
