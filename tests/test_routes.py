"""Check that the published routes still work with a standalone review kit."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import bundle


class Routes(unittest.TestCase):
    def test_packaged_checklists_cover_catalog_and_factors_in_both_languages(self):
        files = dict(bundle.files())
        root = bundle.REVIEW + '/references/'
        areas = files[root + 'standard.md'].decode()
        factors = files[root + 'factors.md'].decode()
        codes = {r['id'].split('-')[0] for r in bundle.load()[2]}
        romans = 'I II III IV V VI VII VIII IX X XI XII'.split()
        for guide, expected in ((areas, codes), (factors, romans)):
            rows = re.findall(r'^\| ([A-Z]+) \| ([^|]+) \| ([^|]+) \|$', guide, re.M)
            self.assertCountEqual([key for key, _, _ in rows if key != 'ID'], expected)
            for key, ru, en in rows:
                with self.subTest(key=key):
                    self.assertRegex(ru, '[А-Яа-я]')
                    self.assertRegex(en, '[a-z]')

    def test_english_example_from_outside_the_skill(self):
        guide = (bundle.ROOT / 'docs/start.md').read_text(encoding='utf8')
        example = guide.split('## English\n')[1].split('```json\n')[1].split('```')[0]
        notes = json.loads(example)
        self.assertEqual(notes['lang'], 'en')
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / 'kit.zip'
            bundle.build(package)
            with ZipFile(package) as archive:
                archive.extractall(root)
            runner = root / bundle.REVIEW / 'scripts/runner.py'
            for option in ([], ['--markdown'], ['--html']):
                with self.subTest(option=option):
                    output = subprocess.check_output(
                        [sys.executable, '-I', '-B', runner, 'brief', *option],
                        text=True, input=example, cwd=root)
                    if not option:
                        report = json.loads(output)
                        self.assertEqual(report['completion'], 'SAMPLE')
                        self.assertEqual(report['tasks'], [])
                    else:
                        self.assertIn('Limitations', output)
                    self.assertIn(notes['tldr'], output)
                    self.assertIn(notes['limits'], output)
                    self.assertIn(notes['gaps'][0], output)
