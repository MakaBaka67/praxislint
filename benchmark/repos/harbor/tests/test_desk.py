import unittest

from harbor.api import api
from harbor.storage import connect
from harbor.worker import run


class Desk(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.now = 1
        self.stay = dict(site="EAST", berth="B", vessel="IRIS", code="28",
                         arrival=90000, departure=97200)

    def post(self, path, params):
        return api.call(self.db, self.now, "POST", path, params)

    def get(self, path, **params):
        return api.call(self.db, self.now, "GET", path, params)

    def test_turnaround(self):
        first = self.post("/stays", self.stay)
        self.assertEqual(first["amount"], 1200)
        self.assertEqual(self.post("/stays", self.stay), first)
        self.now = 97200
        self.assertEqual(run(self.db, lambda: self.now), 2)
        self.assertEqual(self.get("/balance", vessel="IRIS")["points"], 2)
        self.assertEqual(self.get("/queue"), [])

    def test_release(self):
        self.post("/stays", self.stay)
        other = dict(self.stay, code="29")
        with self.assertRaises(ValueError):
            self.post("/stays", other)
        ref = dict(site="EAST", code="28")
        self.assertEqual(self.post("/cancel", ref)["refund"], 1200)
        self.post("/stays", other)
        run(self.db, lambda: self.now)
        self.assertEqual([r["cents"] for r in self.get("/statement", **ref)], [1200, -1200])

    def test_group(self):
        second = dict(self.stay, code="29", berth="C", vessel="MOON")
        result = self.post("/groups", {"entries": [self.stay, second]})
        self.assertEqual([row["code"] for row in result], ["28", "29"])
        rows = self.get("/utilization", start=86400, end=93600)
        self.assertEqual([row["hours"] for row in rows], [1, 1])

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            self.post("/stays", dict(self.stay, departure=90001))
        self.assertFalse(self.get("/queue"))
