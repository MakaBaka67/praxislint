class Courier:
    def __init__(self, db):
        self.db = db

    def send(self, reference):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO labels(reference) VALUES(?)', (reference,))
            row = self.db.execute('SELECT number FROM labels WHERE reference=?', (reference,)).fetchone()
            return 'L%06d' % row['number']
