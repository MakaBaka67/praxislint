"""Exercise only our own trusted synthetic checkout, never audit targets."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

from benchmark.trial import prepare
from discovery import discover


SETUP = """
import sys
sys.path.insert(0, sys.argv[1])
from harbor.api import api
from harbor.queue import claim, finish, LEASE
from harbor.storage import connect
from harbor.worker import tick, run
from unittest import TestCase
from unittest.mock import patch

H = 3600
ref = dict(site="EAST", code="A")
stay = dict(**ref, berth="B", vessel="IRIS", arrival=10*H, departure=14*H)
db = connect(":memory:")
check = TestCase()

def post(path, data, now=0):
    return api.call(db, now, "POST", path, data)

def get(path, **params):
    return api.call(db, 0, "GET", path, params)

def count(table):
    return db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
"""

RESTART = """
db.close()
db = connect("ledger.db")
post("/stays", stay)
"""

INTERRUPT = """
with patch("harbor.worker.finish", side_effect=InterruptedError):
    with check.assertRaises(InterruptedError):
        tick(db, lambda: now)
db.close()
db = connect("ledger.db")
"""


class Harbor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name) / "trial"
        cls.revision = prepare("harbor", root)["revision"]
        cls.judge = json.loads((root / "judge.json").read_text(encoding="utf8"))
        cls.repo = root / "project"

    def exercise(self, *parts):
        program = SETUP + "\n".join(textwrap.dedent(section) for section in parts)
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [sys.executable, "-I", "-B", "-c", program + "\ndb.close()", str(self.repo)],
                cwd=work, capture_output=True, text=True, timeout=20,
            )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_snapshot(self):
        for group in ("reference", "controls"):
            prefix = "test_" + group + "_"
            checks = {name[len(prefix):] for name in dir(self) if name.startswith(prefix)}
            self.assertEqual(set(self.judge[group]), checks)
        self.assertFalse((self.repo / "harbor.json").exists())
        self.assertFalse((self.repo / "judge.json").exists())
        entries = discover(str(self.repo), self.revision)["inventory"]["entries"]
        for surface, total in (("http", 10), ("worker", 2)):
            self.assertEqual(sum(entry["surface"] == surface for entry in entries), total)
        commands = {entry["label"] for entry in entries if entry["surface"] == "command"}
        self.assertEqual({"work", "routes", "request", "ingest", "export"}, commands)
        run = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                             cwd=self.repo, capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Ran 11 tests", run.stderr)

    def test_reference_enclosed(self):
        self.exercise("""
            post("/stays", stay)
            post("/stays", dict(stay, code="C", vessel="MOON", arrival=11*H, departure=13*H))
            check.assertEqual(count("stays"), 2)  # second stay should be rejected
        """)

    def test_reference_group(self):
        self.exercise("""
            conflict = dict(stay, code="C", vessel="MOON")
            with check.assertRaisesRegex(ValueError, "Berth in use"):
                post("/groups", {"entries": [stay, conflict]})
            check.assertEqual((count("stays"), count("tasks")), (1, 2))  # expected (0, 0)
        """)

    def test_reference_weekend(self):
        self.exercise("""
            # Unix epoch was a Thursday. Hour 47 is Friday at 23:00 UTC.
            sale = post("/stays", dict(stay, arrival=47*H, departure=49*H))
            check.assertEqual(sale["amount"], 1200)  # expected 600 + 900
        """)

    def test_reference_notice(self):
        self.exercise("""
            post("/stays", dict(stay, arrival=24*H, departure=25*H))
            check.assertEqual(post("/cancel", ref, 23*H)["refund"], 600)  # expected 300
        """)

    def test_reference_statement(self):
        self.exercise("""
            post("/stays", stay)
            post("/stays", dict(stay, site="WEST", departure=11*H))
            run(db, lambda: 1)
            posted = get("/statement", **ref)
            check.assertEqual([r["cents"] for r in posted], [2400, 600])  # expected [2400]
        """)

    def test_reference_utilization(self):
        self.exercise("""
            post("/stays", stay)
            check.assertEqual(get("/utilization", start=10*H, end=12*H)[0]["hours"], 2)
            check.assertEqual(get("/utilization", start=12*H, end=16*H), [])  # expected 2 hours
        """)

    def test_reference_loyalty(self):
        self.exercise(RESTART, """
            tick(db, lambda: 1)
            now = stay["departure"]
        """, INTERRUPT, """
            check.assertEqual(get("/balance", vessel="IRIS")["points"], 4)
            check.assertTrue(tick(db, lambda: now + LEASE))
            check.assertEqual(get("/balance", vessel="IRIS")["points"], 8)  # expected 4
        """)

    def test_controls_turnover(self):
        self.exercise("""
            post("/stays", stay)
            post("/stays", dict(stay, arrival=14*H, departure=15*H, code="C", vessel="MOON"))
            check.assertEqual(count("stays"), 2)
        """)

    def test_controls_duplicate(self):
        self.exercise("""
            first = post("/stays", stay)
            check.assertEqual(post("/stays", stay), first)
            for field, value in dict(berth="D", vessel="MOON", arrival=9*H, departure=13*H).items():
                with check.assertRaisesRegex(ValueError, "Reference in use"):
                    post("/stays", dict(stay, **{field: value}))
            cancelled = post("/cancel", ref, 1)
            check.assertEqual(post("/stays", stay), cancelled)
            check.assertEqual((count("stays"), count("tasks")), (1, 3))
        """)

    def test_controls_rollback(self):
        self.exercise("""
            import sqlite3
            db.execute('''CREATE TRIGGER reject BEFORE INSERT ON tasks
                WHEN NEW.action='loyalty' BEGIN SELECT RAISE(ABORT,'stopped'); END''')
            with check.assertRaisesRegex(sqlite3.IntegrityError, "stopped"):
                post("/stays", stay)
            check.assertEqual((count("stays"), count("tasks")), (0, 0))
        """)

    def test_controls_credit(self):
        self.exercise("""
            post("/stays", stay)
            first = post("/cancel", ref, 1)
            check.assertEqual(first["refund"], 1200)
            check.assertEqual(post("/cancel", ref, 15*H), first)
            run(db, lambda: 15*H)
            check.assertEqual([r["cents"] for r in get("/statement", **ref)], [2400, -1200])
            check.assertEqual(get("/balance", vessel="IRIS")["points"], 0)
        """)

    def test_controls_lease(self):
        self.exercise(RESTART, """
            first = claim(db, 0)
            db.close()
            db = connect("ledger.db")
            check.assertIsNone(claim(db, LEASE-1))
            check.assertEqual(first.id, claim(db, LEASE).id)
        """)

    def test_controls_generation(self):
        self.exercise("""
            post("/stays", stay)
            first = claim(db, 0)
            second = claim(db, LEASE)
            check.assertEqual(first.id, second.id)
            check.assertFalse(finish(db, first, LEASE+1))
            check.assertTrue(finish(db, second, LEASE+2))
        """)

    def test_controls_receipt(self):
        self.exercise(RESTART, "now = 1", INTERRUPT, """
            original = get("/statement", **ref)
            check.assertEqual(len(original), 1)
            check.assertTrue(tick(db, lambda: now + LEASE))
            check.assertEqual(get("/statement", **ref), original)
        """)

    def test_controls_meter(self):
        self.exercise("""
            first = dict(site="EAST", berth="B", sequence=1, observed=10, meter="MX", watt_hours=9)
            last = dict(first, sequence=3, observed=30, watt_hours=35)
            with check.assertRaisesRegex(ValueError, "Missing sequence 2"):
                post("/readings", {"events": [first, last]}, 30)
            check.assertEqual(count("readings"), 0)
            batch = {"events": [first, dict(first, sequence=2, observed=20, watt_hours=24), last]}
            check.assertEqual(post("/readings", batch, 30)["accepted"], 3)
            check.assertEqual(post("/readings", batch, 30)["replayed"], 3)
            check.assertEqual(get("/power", start=0, end=H)[0]["watt_hours"], 26)
        """)

    def test_controls_archive(self):
        self.exercise("""
            from harbor.export.archive import publish
            from pathlib import Path
            folder = Path("reports")
            target = Path(publish(db, folder, 0, 20*H)["archive"])
            original = target.read_bytes()
            post("/stays", stay)
            with patch("harbor.export.archive.encode", side_effect=[b"partial", OSError("disk")]):
                with check.assertRaisesRegex(OSError, "disk"):
                    publish(db, folder, 0, 20*H)
            check.assertEqual(target.read_bytes(), original)
            check.assertEqual(list(folder.iterdir()), [target])
        """)
