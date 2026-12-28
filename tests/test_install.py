"""Only synthetic skills and temporary paths. No agent configuration is read."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import manage


class Installation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / 'Проверка skills'
        self.items = {name + '/SKILL.md': name.encode() for name in manage.NAMES}
        self.first = self.dest / manage.NAMES[0] / 'SKILL.md'

    def call(self, verb, preview=False):
        manage.manage(self.dest, verb, self.items, preview)

    def test_refuse_unowned_or_modified(self):
        self.call('install', True)
        self.assertFalse(self.dest.exists())
        self.call('install')
        self.first.write_bytes(b'my changes')
        for verb in ('update', 'install', 'doctor', 'uninstall'):
            with self.assertRaises(ValueError):
                self.call(verb)
            self.assertEqual(self.first.read_bytes(), b'my changes')

    def test_no_manual_uninstall(self):
        self.call('install')
        (self.dest / manage.RECEIPT).unlink()
        with self.assertRaises(ValueError):
            self.call('uninstall')
        self.assertTrue(self.first.exists())

    def test_no_deletion_through_a_link(self):
        self.call('install')
        other = self.dest / 'personal.md'
        self.first.rename(other)
        try:
            self.first.symlink_to(other)
        except OSError:
            self.skipTest('Host does not permit symbolic links')
        with self.assertRaises(ValueError):
            self.call('uninstall')
        self.assertTrue(other.exists())

    def test_failed_second_swap_restores_original_pair(self):
        self.call('install')
        (self.dest / manage.RECEIPT).unlink()
        old = manage.inventory(self.dest)
        self.items = {k: b'updated' for k in self.items}
        rename = Path.rename

        def fail(path, target):
            if path.parent.name == 'new' and path.name == manage.NAMES[1]:
                raise OSError('simulated update error')
            return rename(path, target)

        with patch.object(manage, 'LEGACY', old), patch.object(Path, 'rename', fail):
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.call('update')
        self.assertEqual(manage.inventory(self.dest), old)
        self.assertEqual(set(p.name for p in self.dest.iterdir()), set(manage.NAMES))

    def test_extra_files_and_empty_directories_are_not_owned(self):
        self.call('install')
        extra = self.first.parent / 'notes'
        extra.mkdir()
        for item in (None, b'notes'):
            if item:
                (extra / 'private').write_bytes(item)
            with self.assertRaises(ValueError):
                self.call('uninstall')
            self.assertTrue(extra.exists())
