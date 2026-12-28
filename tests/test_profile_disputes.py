"""Facts stated by distinct reviewers belong to the same object."""
from itertools import product
import unittest

from program import program
from test_event_windows import pair, observed
from test_waves import plan


class ProfileDisputes(unittest.TestCase):
    def test_same_operation_both_orders_with_unknown_and_partial_evidence(self):
        for reverse, value, complete in product((False, True), (True, False, None), (False, True)):
            with self.subTest(reverse=reverse, value=value, complete=complete):
                state, first, second = pair(plan(2))
                a, b = (second, first) if reverse else (first, second)
                yes = observed(a, [], [dict(id='DEV-001', status='PASS', source='app.py:17')],
                               complete=complete, paths=['E1'], facts={'fallible': True})
                other = observed(b, [], complete=complete, paths=['E1'], facts={'fallible': value})
                other['subjects'][0]['source'] = 'manual.md:2'
                report = program(program(state, [yes, other], pause=True), report=True)
                row, = report['checks']
                self.assertEqual(row['status'], 'UNKNOWN' if value is False else 'PASS')
                self.assertEqual(report['conflicts'], int(value is False))
                if value is False:
                    conflict, = report['profileConflicts']
                    self.assertEqual({s['value'] for s in conflict['sources']}, {True, False})
                    self.assertIn('manual.md:2', row['nextCheck'])
                    self.assertIn('fallible', row['nextCheck'])

    def test_grouped_observation_preserves_the_unrelated_path(self):
        state, first, second = pair(plan(2))
        one = observed(first, [], [dict(id='DEV-001', status='PASS', source='app.py:17')])
        two = observed(second, [], facts={'fallible':False})
        report = program(program(state, [one, two], pause=True), report=True)
        self.assertEqual({tuple(r['paths']):r['status'] for r in report['checks']},
                         {('E1',):'UNKNOWN', ('E2',):'PASS'})

    def test_compatible_audit_must_also_report_conflicts(self):
        from audit import audit
        from test_audit import practice
        from audit_view import render
        for fact in (False, True):
            state = audit(plan(1), width=5, limit=6)
            first, second = [job for job in state['jobs'] if job['role']=='practice'][:2]
            a = dict(scope='change', target='terms', source='manual:1', facts={'fallible':True},
                     complete=True, events=['user.changed'], eventSource='update:1', checks=[])
            b = dict(a, source='manual:3', facts={'fallible':fact}, events=[], eventSource='update:3')
            after = audit(state, [practice(first, a), practice(second, b)])
            report = audit(after, export=True)
            self.assertEqual(report['conflicts'], 1 + int(not fact))
            self.assertIn('update:3', render(report))
            if not fact:
                self.assertIn('manual:3', render(report))
