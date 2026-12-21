import unittest

from parcel.counter import book
from parcel.courier import Courier
from parcel.dispatcher import tick
from parcel.export import rows
from parcel.storage import connect


class Desk(unittest.TestCase):
    def test_day(self):
        db = connect(':memory:')
        self.addCleanup(db.close)
        ticket = book(db, 'D001', 'west', 1500)
        self.assertEqual(ticket['amount'], 435)
        self.assertEqual(ticket, book(db, 'D001', 'west', 1500))
        self.assertTrue(tick(db, Courier(db)))
        self.assertEqual([r['code'] for r in rows(db)], ['D001'])
        self.assertFalse(tick(db, Courier(db)))
