from pathlib import Path
import tempfile
import unittest

from folio.desk import Desk
from folio.render import render
from folio.transfer import save, load


class DeskTest(unittest.TestCase):
    def test_transfer(self):
        desk = Desk()
        desk.finish(render(desk.accept('one', 1, 'Chapter one')))
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'index.json'
            save(desk, p)
            restored = load(p)
        self.assertEqual(restored.feed(), desk.feed())
        self.assertEqual(len(restored.search.query('chapter')), 1)

    def test_in_flight(self):
        desk = Desk()
        old = desk.accept('one', 1, 'Draft')
        desk.withdraw('one', 1)
        self.assertFalse(desk.finish(render(old)))
        self.assertIsNone(desk.accept('one', 1, 'Draft'))
