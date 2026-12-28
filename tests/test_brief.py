"""The same evidence and review boundaries in the standalone brief and its two views."""
from argparse import ArgumentParser
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import brief
import praxislint as pl
from program import program
from test_contract_path import action, submit, verify
from test_waves import plan


class Brief(unittest.TestCase):
    def setUp(self):
        self.notes = json.loads((pl.ROOT / 'examples/brief.json').read_text(encoding='utf8'))

    def test_example_and_views(self):
        data = brief.build(self.notes)
        self.assertEqual(data['format'], 'praxislint-brief-1')
        self.assertFalse(data['tasks'][0]['readyForHandoff'])
        self.assertNotIn('readyForHandoff', self.notes['tasks'][0])
        self.assertEqual(data['completion'], 'SAMPLE')
        for view in (brief.markdown(data), brief.html(data)):
            for value in ['P1', 'T1', 'field-2', 'routes.ini:2', 'UNKNOWN', 'OBS',
                          self.notes['gaps'][0], self.notes['tasks'][0]['counterexample'],
                          self.notes['roadmap']['later'][0]['trigger'], 'SKIPPED']:
                self.assertIn(value, view)

    def test_documented_example_from_cli(self):
        guide = (pl.ROOT / 'docs/brief.md').read_text(encoding='utf8')
        examples = [block.split('```')[0] for block in guide.split('```json\n')[1:]]
        self.assertEqual(json.loads(examples[0]), self.notes)
        self.assertEqual([json.loads(x)['lang'] for x in examples], ['ru', 'en'])
        for example in examples:
            data = brief.build(json.loads(example))
            for option, expected in (([], data), (['--markdown'], brief.markdown(data)),
                                     (['--html'], brief.html(data))):
                output = subprocess.check_output([sys.executable, '-I', pl.ROOT / 'runner.py',
                                                  'brief', *option], text=True, input=example)
                self.assertEqual(output.rstrip() if option else json.loads(output),
                                 expected.rstrip() if option else expected)

    def test_reject_incomplete_tasks_and_unearned_claims(self):
        for field in ('source', 'basis', 'cause', 'target', 'reason', 'acceptance', 'counterexample'):
            notes = deepcopy(self.notes)
            del notes['tasks'][0][field]
            with self.assertRaises(ValueError):
                brief.build(notes)
        for override in (dict(source='../private:1'), dict(source='worker:0'), dict(priority='P9'),
                         dict(readyForHandoff=True), dict(status='UNKNOWN'), dict(key='B-1')):
            notes = deepcopy(self.notes)
            notes['tasks'][0].update(override)
            with self.assertRaises(ValueError):
                brief.build(notes)
        for override in (dict(tasks=self.notes['tasks']*2), dict(areas={'XYZ':'test'}),
                         dict(completion='COMPLETE'), dict(format='v0'), dict(lang='other'),
                         dict(roadmap={'next': [], 'later': [{'action': 'retry'}]})):
            with self.assertRaises(ValueError):
                brief.build(dict(self.notes, **override))

    def test_untrusted_text_and_empty_english_review(self):
        danger = '```\n![x](https://invalid)\n<script>open()</script>\n```'
        data = brief.build(dict(self.notes, tasks=[], lang='en', tldr=danger,
                                keep=[], risks=[], gaps=[], roadmap={'next': [], 'later': []}))
        page = brief.html(data)
        self.assertIn('Limitations', page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn('<script>', page)
        self.assertNotIn('<img', page)
        self.assertIn('&lt;script&gt;', page)
        md = brief.markdown(data)
        self.assertIn('Independent review', md)
        self.assertNotIn('\n![x]', md)
        self.assertIn('```` ```', md)

    def test_paused_program_and_compatibility(self):
        project = {'id': 'dispatch'}
        export = program(program(plan(), mode='exhaustive', project=project, pause=True), report=True)
        self.notes.update(revision=export['revision'])
        data = brief.build(self.notes, export, project)
        self.assertEqual(data['program'], export)
        self.assertEqual(data['completion'], 'PAUSED')
        self.assertEqual(data['backlog']['project'], project['id'])
        for view in (brief.markdown(data), brief.html(data)):
            for value in ('PAUSED', 'E1', 'ARC-001', 'blockers', 'missingAreas', 'dispatch'):
                self.assertIn(value, view)
        for invalid in (dict(revision='another'), dict(digest='changed'), dict(format='unknown'),
                        dict(completion='ok'), dict(checks=None), dict(rules=[])):
            with self.assertRaises(ValueError):
                brief.build(self.notes, dict(export, **invalid), project)
        for config in (None, {'id': 'other'}):
            with self.assertRaises(ValueError):
                brief.build(self.notes, export, config)
        with self.assertRaises(ValueError):
            brief.build(self.notes, project=project)
        with self.assertRaises(ValueError):
            brief.build(self.notes, dict(export, completion='COMPLETE'), project)
        del export['expected']
        with self.assertRaisesRegex(ValueError, 'Older Exhaustive'):
            brief.build(self.notes, export, project)

    def test_command(self):
        root = ArgumentParser()
        brief.configure(root.add_subparsers())
        export = program(program(plan(), mode='deep', limit=0), report=True)
        self.notes.update(revision=export['revision'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'export.json'
            path.write_text(json.dumps(export), encoding='utf8')
            for option in ([], ['--markdown'], ['--html']):
                with patch('sys.stdin', StringIO(json.dumps(self.notes))):
                    result = brief.command(root.parse_args(['brief', '--program', str(path), *option]))
                if option:
                    self.assertIn('INCOMPLETE', result)
                else:
                    self.assertEqual(result['program'], export)
                    self.assertNotIn('backlog', result)

    def test_only_reviewed_exported_actions_can_be_ready(self):
        project = {'id': 'demo'}
        state = submit(program(plan(1), width=8, project=project, limit=5), [action()])
        for verdict in ('confirmed', 'disputed'):
            result = program(state, [verify(state['jobs'][0], verdict)])
            export = program(result, report=True)
            notes = dict(self.notes, revision=export['revision'])
            data = brief.build(notes, export, project)
            self.assertFalse(data['tasks'][0]['readyForHandoff'])
            board = data['backlog']
            if verdict == 'confirmed':
                item, = board['items']
                self.assertTrue(item['readyForHandoff'])
                self.assertIsNone(item['decision'])
                expected = [item['key'], item['evidence'][0]['acceptance']]
            else:
                self.assertFalse(board['items'])
                expected = [board['questions'][0]['nextCheck']]
            for view in (brief.markdown(data), brief.html(data)):
                for value in expected:
                    self.assertIn(value, view)

    def test_untrusted_program_export_cannot_escape_the_appendix(self):
        export = program(program(plan(1), mode='exhaustive', pause=True), report=True)
        export['unavailable'] = ['````</pre><img src=x>']
        data = brief.build(dict(self.notes, revision=export['revision']), export)
        self.assertIn('`````json', brief.markdown(data))
        self.assertNotIn('<img', brief.html(data))
        self.assertIn('expected.open', brief.html(data))

class EventWarnings(unittest.TestCase):
    def test_conflicting_windows_even_without_disputed_checks(self):
        from test_mandates import complete_program

        report = program(complete_program(), report=True)
        self.assertEqual(report['completion'], 'COMPLETE')
        notes = json.loads((pl.ROOT / 'examples/brief.json').read_text(encoding='utf8'))
        notes.update(revision=report['revision'], tasks=[])
        report['windowConflicts'] = [dict(
            target='reader', paths=['E1'], events=['ci.gate'],
            sources=[dict(eventSource='history:3'), dict(eventSource='record:7')],
            nextCheck='Check both windows')]
        with self.assertRaisesRegex(ValueError, 'COMPLETE'):
            brief.build(notes, report)
        report['completion'] = 'COMPLETE_WITH_GAPS'
        for lang in ('en', 'ru'):
            data = brief.build(dict(notes, lang=lang), report)
            visible = str(list(brief.sections(data)))
            for clue in ('history:3', 'record:7', 'ci.gate', 'Check both windows'):
                self.assertIn(clue, visible)
