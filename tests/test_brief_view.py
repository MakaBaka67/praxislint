"""The portable reading views preserve evidence and never decide a verdict."""
from copy import deepcopy
import json
import unittest

import brief
import praxislint as pl
from program import program
from test_contract_path import action
from test_late_causes import pick, reviewed, waiting, PROJECT


class ReadingViews(unittest.TestCase):
    def test_sample_controls_and_no_script(self):
        notes = json.loads((pl.ROOT / 'examples/orders/notes.en.json').read_text(encoding='utf8'))
        notes['areas'] = {'ARC': 'FAIL complete unknown'}
        report = brief.build(notes)
        original = deepcopy(report)
        html = brief.html(report)
        self.assertIn('Sample without verified program coverage', html)
        self.assertEqual(html.count('class="skip"'), 16)
        self.assertIn('>FAIL complete unknown</p>', html)
        self.assertNotIn('<script', html)
        self.assertIn('@media print', html)
        for rank in ('P0', 'P1', 'P2', 'P3'):
            self.assertEqual(f'id="priority-{rank}"' in html,
                             any(t['priority'] == rank for t in notes['tasks']))
        self.assertIn('- ' + notes['tldr'], brief.markdown(report))
        self.assertEqual(original, report)
        empty = brief.html(brief.build(dict(notes, tasks=[])))
        self.assertIn('No proposals', empty)
        self.assertNotIn('name="priority"', empty)

    def test_reviewed_card_with_original_export(self):
        report = program(reviewed(waiting(action())), report=True)
        data = brief.build(pick(report), report, PROJECT)
        html = brief.html(data)
        self.assertIn('Cleared for handoff', html)
        self.assertIn('id="program-body"', html)
        self.assertIn('id="backlog-body"', html)
        self.assertIn('id="source-DEV"', html)
        self.assertIn('&lt;initial&gt;', html)
        self.assertNotIn('<initial>', html)
        self.assertEqual(html.count('<article class="task '), 1)
