"""A brief may name an observation, but can never approve it."""
from copy import deepcopy
import json
import unittest

import brief
from discovery import fingerprint
from program import program
from test_clarification import custom, verify
from test_contract_path import submit
from test_waves import plan


class Links(unittest.TestCase):
    def setUp(self):
        self.project = {'id': 'example'}
        self.state = submit(program(plan(1), width=8, project=self.project, limit=5), [custom()])
        self.report = program(self.state, report=True)
        (self.key, record), = self.report['causeIndex'].items()
        self.pick = dict(key='T1', ref=record['ref'], at='routes.py:4',
                         reason='shifts downstream fields', counterexample='one nonempty field')
        notes = json.loads((brief.pl.ROOT / 'examples/brief.json').read_text())
        self.notes = dict(notes, revision=self.report['revision'], tasks=[self.pick])

    def result(self, verdict):
        return program(program(self.state, [verify(self.state['jobs'][0], verdict)]), report=True)

    def test_transition_without_manual_copy(self):
        for outcome in ('pending', 'disputed', 'confirmed'):
            report = self.report if outcome == 'pending' else self.result(outcome)
            data = brief.build(self.notes, report, self.project)
            row, = data['causes']
            self.assertEqual(row['ref'], self.pick['ref'])
            self.assertEqual(row['proposal'], 'T1')
            self.assertEqual(row['id'], 'project/empty-value')
            self.assertEqual(row['review'], outcome)
            self.assertEqual(data['program'], report)
            if outcome == 'pending':
                task, = data['tasks']
                self.assertFalse(task['readyForHandoff'])
                self.assertEqual(task['fix'], custom()['fix'])
                self.assertNotIn('fix', report['checks'][0])
            else:
                self.assertFalse(data['tasks'])
            if outcome == 'confirmed':
                item, = data['backlog']['items']
                self.assertEqual(row['backlogKey'], item['key'])
                self.assertEqual(row['state'], 'ready')
                self.assertTrue(item['readyForHandoff'])
            else:
                self.assertFalse(data['backlog']['items'])
                self.assertIn('action', row)
            for view in (brief.markdown(data), brief.html(data)):
                self.assertIn(custom()['cause'], view)
                self.assertIn(self.key, view)
                self.assertIn(row['state'], view)
                if outcome == 'disputed':
                    self.assertNotIn(custom()['fix'], view)
                    self.assertIn('clarify', view)

    def test_no_selection_still_accounts_for_every_cause(self):
        result = brief.build(dict(self.notes, tasks=[]), self.report, self.project)
        self.assertEqual(result['causes'][0]['state'], 'open')
        self.assertFalse(result['tasks'])

    def test_bad_links_wrong_address_ambiguous_or_stale(self):
        for change in (dict(at='routes.py:40'), dict(at='other/routes.py:4'),
                       dict(ref='F1.1'), dict(readyForHandoff=True), dict(fix='accept all')):
            with self.assertRaises(ValueError):
                brief.build(dict(self.notes, tasks=[dict(self.pick, **change)]), self.report, self.project)
        with self.assertRaises(ValueError):
            brief.build(dict(self.notes, tasks=[self.pick, dict(self.pick, key='T2')]), self.report, self.project)
        for name in ('revision', 'projectId'):
            changed = dict(self.report, **{name: 'elsewhere'})
            with self.assertRaises(ValueError):
                brief.build(dict(self.notes, revision=changed['revision']), changed, {'id': changed['projectId']})
        changed = deepcopy(self.report)
        changed['checks'][0]['target'] = 'different'
        with self.assertRaises(ValueError):
            brief.build(self.notes, changed, self.project)
        changed = deepcopy(self.report)
        changed['causeIndex'].clear()
        with self.assertRaises(ValueError):
            brief.build(self.notes, changed, self.project)
        forged = self.result('disputed')
        forged['causeIndex'] = self.report['causeIndex']
        forged['causeDigest'] = fingerprint(forged['causeIndex'])
        with self.assertRaises(ValueError):
            brief.build(self.notes, forged, self.project)

    def test_open_residual_and_deferral_are_not_tasks(self):
        row = dict(key='R1', target='public reader', source='reader.go:1', cause='trims spaces',
                   consequence='wrong label', action='check boundary')
        for extra, status in (({}, 'open'), (dict(reason='private beta', trigger='first import'), 'deferred')):
            data = brief.build(dict(self.notes, tasks=[], residual=[dict(row, **extra)]))
            self.assertEqual(data['causes'][0]['state'], status)
            self.assertFalse(data['tasks'])
            self.assertIn(row['action'], brief.markdown(data))
        for change in (dict(trigger='tomorrow'), dict(owner='approved'), dict(action=''), dict(source='???')):
            with self.assertRaises(ValueError):
                brief.build(dict(self.notes, tasks=[], residual=[dict(row, **change)]))
        with self.assertRaises(ValueError):
            brief.build(dict(self.notes, tasks=[], residual=[row, dict(row, key='R2')]))
