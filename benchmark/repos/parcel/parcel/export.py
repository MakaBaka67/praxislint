import csv

PAGE = 50


def rows(db):
    after = -1
    while True:
        batch = db.execute("""
          SELECT code, route, amount, label, confirmed FROM orders
          WHERE state='sent' AND confirmed>? ORDER BY confirmed, rowid LIMIT ?
        """, (after, PAGE)).fetchall()
        if not batch:
            return
        yield from batch
        after = batch[-1]['confirmed']


def manifest(db, path):
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('code', 'route', 'amount', 'label', 'confirmed'))
        writer.writerows(rows(db))
