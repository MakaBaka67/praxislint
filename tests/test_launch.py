"""The same review command must stay inside its own trusted distribution."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import bundle


class ReviewLaunch(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # A source checkout can itself be in a directory named scripts.
        self.source = self.root / 'one' / 'scripts'
        self.skill = self.root / 'two' / 'renamed'
        self.source.mkdir(parents=True)
        for module in bundle.ROOT.glob('*.py'):
            shutil.copy2(module, self.source)
        shutil.copytree(bundle.CAT, self.source / 'catalog')
        package = self.root / 'kit.zip'
        bundle.build(package)
        with ZipFile(package) as archive:
            archive.extractall(self.root)
        self.skill.parent.mkdir()
        (self.root / bundle.REVIEW).rename(self.skill)
        self.source_runner = self.source / 'runner.py'
        self.skill_runner = self.skill / 'scripts' / 'runner.py'

    def run_review(self, entry, *args):
        return subprocess.run([sys.executable, '-I', '-B', entry, *args],
                              capture_output=True, cwd=self.root)

    def test_both_launchers_read_only_their_catalog(self):
        args = ('explain', 'ARC-001')
        expected = subprocess.check_output(
            [sys.executable, '-B', bundle.ROOT / 'praxislint.py', *args], cwd=self.root)
        for foreign in (self.source.parent / 'references', self.skill / 'scripts' / 'catalog'):
            foreign.mkdir()
            (foreign / 'facts.tsv').write_text('wrong kit')
        (self.source / 'bundle.py').unlink()
        for entry in (self.source_runner, self.skill_runner):
            with self.subTest(entry=entry):
                result = self.run_review(entry, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)

    def test_missing_catalog_cannot_fall_back_to_another_kit(self):
        for entry, local, foreign in (
            (self.source_runner, self.source / 'catalog', self.source.parent / 'references'),
            (self.skill_runner, self.skill / 'references', self.skill / 'scripts' / 'catalog'),
        ):
            shutil.copytree(local, foreign)
            (local / 'facts.tsv').unlink()
            with self.subTest(entry=entry):
                result = self.run_review(entry, 'explain', 'ARC-001')
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)
                self.assertIn(b'facts.tsv', result.stderr)

    def test_only_review_commands(self):
        for entry in (self.source_runner, self.skill_runner):
            for command in ('build', 'check', 'plan', 'report', 'select'):
                with self.subTest(entry=entry, command=command):
                    result = self.run_review(entry, command)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(b'quick', result.stderr)
                    self.assertNotIn(b'Traceback', result.stderr)
        self.assertFalse(list(self.root.rglob('catalog.html')))

    def test_missing_runtime_gives_a_setup_error(self):
        template = bundle.ROOT / 'skill-templates' / bundle.REVIEW / 'scripts' / 'runner.py'
        for entry in (self.source_runner, self.skill_runner, template):
            if entry != template:
                (entry.parent / 'praxislint.py').unlink()
            with self.subTest(entry=entry):
                result = self.run_review(entry, 'explain', 'ARC-001')
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)
                self.assertIn(b'Missing praxislint.py', result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)

    def test_review_help_lists_only_review_commands(self):
        import praxislint
        for entry in (self.source_runner, self.skill_runner):
            for flag in ('-h', '--help'):
                with self.subTest(entry=entry, flag=flag):
                    shown = self.run_review(entry, flag)
                    self.assertEqual(shown.returncode, 0, shown.stderr)
                    self.assertFalse(shown.stderr)
                    self.assertIn(b'--help', shown.stdout)
                    commands = shown.stdout.decode().splitlines()[-1].split()
                    self.assertEqual(tuple(commands), praxislint.REVIEW_COMMANDS)
                    self.assertNotEqual(self.run_review(entry, flag, 'build').returncode, 0)

    def test_review_error_does_not_suggest_unavailable_commands(self):
        for entry in (self.source_runner, self.skill_runner):
            with self.subTest(entry=entry):
                result = self.run_review(entry, 'explain', 'ARC-001', '--bad')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b'--bad', result.stderr)
                self.assertIn(b'quick', result.stderr)
                self.assertNotIn(b'build', result.stderr)
                self.assertNotIn(b'select', result.stderr)
