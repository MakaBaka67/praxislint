import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from harbor.export.archive import publish
from harbor.power.intake import load
from harbor.schedule import book, cancel
from harbor.storage import connect
from harbor.worker import run


class Archive(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def test_empty(self):
        result = publish(self.db, self.path, 0, 3600)
        with ZipFile(result["archive"]) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(manifest["rows"], {
                "power.csv": 0, "receipts.csv": 0, "hours.csv": 0
            })
            for name in manifest["rows"]:
                self.assertEqual(len(archive.read(name).splitlines()), 1)

    def test_receipts(self):
        stay = dict(site="EAST", code="B", berth="A1", vessel="V1",
                    arrival=172800, departure=176400)
        book(self.db, 0, stay)
        run(self.db, lambda: 3600)
        cancel(self.db, 4000, "EAST", "B")
        run(self.db, lambda: 7200)
        result = publish(self.db, self.path, 3600, 7200)
        with ZipFile(result["archive"]) as archive:
            rows = list(csv.DictReader(archive.read("receipts.csv").decode().splitlines()))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["action"], "sale")
        self.assertEqual(rows[0]["issued"], "3600")

    def test_reissue(self):
        first = publish(self.db, self.path, 0, 3600)
        load(self.db, 100, [dict(site="WEST", berth="A", sequence=1, observed=100,
                                 meter="Z", watt_hours=50)])
        second = publish(self.db, self.path, 0, 3600)
        self.assertEqual(first["archive"], second["archive"])
        self.assertEqual(second["rows"]["power.csv"], 1)
        self.assertEqual(len(list(self.path.iterdir())), 1)
