from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from harbor.api import api
from harbor.power.file import import_file
from harbor.storage import connect


class Readings(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.base = dict(site="EAST", berth="A", sequence=1, observed=3000,
                         meter="MX", watt_hours=27)

    def submit(self, *events):
        return api.call(self.db, 7200, "POST", "/readings", {"events": list(events)})

    def query(self, path, **params):
        return api.call(self.db, 7200, "GET", path, params)

    def test_replacement(self):
        series = [
            self.base,
            dict(self.base, sequence=2, observed=3600, watt_hours=35),
            dict(self.base, sequence=3, observed=3900, meter="MY", watt_hours=1),
            dict(self.base, sequence=4, observed=4200, meter="MY", watt_hours=10),
        ]
        self.assertEqual(self.submit(*series), {"accepted": 4, "replayed": 0})
        self.assertEqual(self.submit(*series[:2]), {"accepted": 0, "replayed": 2})
        early = self.query("/power", start=0, end=3600)
        self.assertEqual(early[0]["samples"], 1)
        self.assertEqual(early[0]["watt_hours"], 0)
        late = self.query("/power", start=3600, end=7200)
        self.assertEqual(late[0]["watt_hours"], 17)

    def test_streams(self):
        self.submit(self.base, dict(self.base, site="WEST", observed=3600))
        rows = self.query("/meters/stale", max_age=3600)
        self.assertEqual([r["site"] for r in rows], ["EAST"])

    def test_invalid_counter(self):
        self.submit(self.base)
        with self.assertRaisesRegex(ValueError, "Decreasing"):
            self.submit(dict(self.base, sequence=2, observed=3900, watt_hours=1))

    def test_file(self):
        with TemporaryDirectory() as folder:
            log = Path(folder) / "dock.jsonl"
            log.write_text('{"site":"WEST","berth":"A1","sequence":1,'
                           '"observed":100,"meter":"M8","watt_hours":1000}\n',
                           encoding="utf8")
            self.assertEqual(import_file(self.db, log, 100)["accepted"], 1)
            log.write_text("missing\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "line 1"):
                import_file(self.db, log, 100)
