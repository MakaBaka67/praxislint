"""Compare independent event declarations even when an observation has no checks."""
from copy import deepcopy
from itertools import product
import json
import subprocess
import sys
import unittest

import audit_view
import backlog
import drift
from program import program
from test_audit import practice
from test_clarification import verify
from test_contract_path import action
from test_mandates import complete_program
from test_program import answer
from test_waves import plan


TERM = dict(id='DOC-003', promise='Document changes to the list output', source='terms.md:2')
CHANGE = ['user.changed']
PASS = dict(id=TERM['id'], source='help.md:3', status='PASS')


def observed(job, events, checks=(), *, complete=True, source='diff:1', **extra):
    reply = answer(job)
    subject, = reply['subjects']
    subject.update(events=events, complete=complete, eventSource=source, checks=list(checks), **extra)
    return reply


def pair(mapped=None, **options):
    state = program(mapped or plan(1), mode='standard', critical=['E1'], width=3, **options)
    overview, first, second = state['jobs']
    return program(state, [answer(overview)]), first, second


class EventWindows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reuse only the synthetic overview and trace answers. Every run issues
        # its own assignments and independently verifies the offered claims.
        template = complete_program()
        cls.mapped = template['plan']
        cls.answers = {item['job']['number']:item['reply'] for item in template['history']
                       if item['job']['role'] != 'verify'}

    def finished(self, first, second, late=False, *, promise=True):
        mapped = deepcopy(self.mapped)
        if promise and not late:
            mapped['audit']['operations'][0].update(obligations=[TERM])
        state = program(mapped, mode='exhaustive', width=8, critical=[] if promise else ['E1'])
        while state['jobs']:
            replies = []
            for job in state['jobs']:
                intent = job['intent']
                if job['role'] == 'verify':
                    reply = verify(job)
                elif intent == 'follow-up':
                    self.assertTrue(any(g.get('obligation') == TERM for g in job['focus']))
                    reply = observed(job, second, [dict(PASS, status='PASS' if second else 'N/A')],
                                     source='history:2', target=job['paths'][0]['operation'], facts={})
                else:
                    reply = dict(deepcopy(self.answers[job['number']]), token=job['token'])
                    if job['role'] == 'trace':
                        subject, = reply['subjects']
                        subject.update(events=first if intent == 'trace' else second, eventSource='history:1')
                        if late:
                            subject['obligations'] = [TERM]
                replies.append(reply)
            state = program(state, replies)
        return state

    def test_full_program_in_both_directions_and_positive_controls(self):
        for late, first, second in product((True, False), (CHANGE, []), (CHANGE, [])):
            with self.subTest(late=late, first=first, second=second):
                state = self.finished(first, second, late)
                report = program(state, report=True)
                self.assertEqual(program(state, report=True), report)
                cell, = [o['checks'][TERM['id']] for o in report['expected']['objects'] if o['paths']]
                row, = [r for r in report['checks'] if r['key'] in cell['refs']]
                status = 'PASS' if second else 'N/A'
                if first == second:
                    self.assertEqual((report['completion'], report['conflicts']), ('COMPLETE', 0))
                    self.assertEqual((cell['status'], cell['matched']), (status, second))
                    self.assertFalse(report.get('windowConflicts'))
                    continue
                self.assertEqual((report['completion'], report['conflicts']), ('COMPLETE_WITH_GAPS', 1))
                conflict, = report['windowConflicts']
                self.assertEqual(conflict['events'], CHANGE)
                self.assertEqual([s['events'] for s in conflict['sources']], [first, second])
                self.assertEqual([s['eventSource'] for s in conflict['sources']], ['history:1', 'history:2'])
                self.assertEqual((cell['window'], cell['level'], cell['matched']), ('unknown', 'unknown', []))
                self.assertEqual((cell['status'], row['decision'], row['reportedStatus']),
                                 ('UNKNOWN', 'disputed', status))
                self.assertIn(conflict['nextCheck'], row['nextCheck'])
                self.assertEqual(program(state, conflicts=True)['windowConflicts'], [conflict])
                if second:
                    self.assertEqual(row['independentReview']['decision'], 'confirmed')

    def test_event_disagreement_alone_blocks_completion_and_surfaces_in_cli(self):
        state = self.finished([], ['ci.gate'], promise=False)
        report = program(state, report=True)
        self.assertTrue(all(r['status'] in ('PASS', 'N/A') for r in report['checks']))
        self.assertFalse(report['gaps'] or report['expected']['open'])
        self.assertEqual(report['completion'], 'COMPLETE_WITH_GAPS')
        conflict, = report['windowConflicts']
        self.assertEqual((conflict['paths'], conflict['window']), (['E1'], 'snapshot'))
        self.assertEqual(conflict['events'], ['ci.changed', 'ci.gate'])
        for option in ['--export', '--html', '--conflicts']:
            output = subprocess.check_output([sys.executable, 'praxislint.py', 'program', option],
                                             input=json.dumps(state), text=True)
            if option == '--html':
                self.assertIn(conflict['nextCheck'], output)
                self.assertIn('ci.gate', output)
                self.assertIn('history:1', output)
            else:
                self.assertEqual(json.loads(output)['windowConflicts'], [conflict])

    def test_partial_windows_and_implications_are_order_independent(self):
        start, left, right = pair()
        for a, b, disputed in [
            (([], False), (CHANGE, True), []),
            ((CHANGE, False), ([], False), []),
            ((['api.changed'], False), (['api.breaking'], True), []),
            ((['ci.changed', 'ci.gate'], True), (['ci.gate'], True), []),
            ((['api.breaking'], True), (['api.changed'], True), ['api.breaking']),
            ((CHANGE, False), ([], True), CHANGE),
            ((CHANGE, True), ([], True), CHANGE),
        ]:
            for first, second in [(a, b), (b, a)]:
                with self.subTest(first=first, second=second):
                    replies = [observed(left, first[0], complete=first[1]),
                               observed(right, second[0], complete=second[1])]
                    state = program(start, replies)
                    self.assertEqual(state, program(start, replies[::-1]))
                    result = program(state, report=True)
                    self.assertEqual(result['conflicts'], int(bool(disputed)))
                    if disputed:
                        conflict, = result['windowConflicts']
                        self.assertEqual(conflict['events'], disputed)
                        self.assertEqual(len(conflict['sources']), 2)

    def test_unchecked_obligation_does_not_take_credit_from_a_product_check(self):
        state = program(plan(1), mode='exhaustive', width=8, critical=['E1'])
        state = program(state, list(map(answer, state['jobs'])))
        first, second = state['jobs']
        product_check = dict(id='DEV-001', status='PASS', source='output.py:3')
        one = observed(first, CHANGE, [product_check])
        two = observed(second, [], obligations=[TERM])
        report = program(program(state, [one, two], pause=True), report=True)
        row, = report['checks']
        self.assertEqual((row['id'], row['status']), ('DEV-001', 'PASS'))
        cell, = [o['checks'][TERM['id']] for o in report['expected']['objects'] if o['paths']]
        self.assertEqual((cell['status'], cell['window'], cell['refs']), ('SKIPPED', 'unknown', []))
        self.assertEqual(report['windowConflicts'][0]['rules'], [TERM['id']])

    def test_grouped_observation_is_split_only_on_the_affected_path(self):
        start, first, second = pair(plan(2))
        for order in (['E1', 'E2'], ['E2', 'E1']):
            one = observed(first, CHANGE, [PASS], paths=order)
            two = observed(second, [], target='same path, different description', source='history:4')
            report = program(program(start, [one, two]), report=True)
            self.assertEqual({tuple(r['paths']):r['status'] for r in report['checks']},
                             {('E1',):'UNKNOWN', ('E2',):'PASS'})
            self.assertEqual([w['paths'] for w in report['windowConflicts']], [['E1']])
        other = observed(first, CHANGE, [PASS], paths=['E2'])
        self.assertFalse(program(program(start, [other, two]), report=True)['conflicts'])

    def test_named_targets_and_scopes_are_separate(self):
        start = program(plan(0), width=3)
        first, second, third = start['jobs']
        item = dict(scope='change', target='reader', source='profile:4', facts={}, checks=[],
                    events=CHANGE, complete=True, eventSource='diff:4')
        for extra, count in [(dict(target='writer'), 0), (dict(scope='system'), 0), ({}, 1)]:
            a = practice(first, item)
            b = practice(second, dict(item, events=[], eventSource='<history>:3', **extra))
            c = practice(third, dict(item, events=['api.changed'], complete=False)) if count else practice(third)
            report = program(program(start, [b, c, a], pause=True), report=True)
            self.assertEqual(report['conflicts'], count)
            if count:
                conflict, = report['windowConflicts']
                self.assertEqual(conflict['events'], ['api.changed', 'user.changed'])
                self.assertEqual(len(conflict['sources']), 3)
                self.assertIn('&lt;history&gt;:3', audit_view.render(report))

    def test_disputed_action_keeps_its_cause_and_cannot_be_handed_off(self):
        project = {'id':'reader'}
        start, first, second = pair(project=project)
        one = observed(first, CHANGE, [dict(action(), id=TERM['id'], priority='P1')])
        two = observed(second, [])
        state = program(start, [one, two])
        state = program(state, list(map(verify, state['jobs'])))
        report = program(state, report=True)
        row, = report['checks']
        self.assertEqual(report['causeIndex'][row['key']]['cause'], action()['cause'])
        self.assertEqual(row['independentReview']['decision'], 'confirmed')
        self.assertEqual(drift.build(report, project)['counts'], {'conflict':1})
        self.assertFalse(backlog.build(report, project)['items'])

    def test_closed_operation_seed_still_rejects_an_incompatible_reply(self):
        mapped = plan(1)
        mapped['audit']['operations'][0].update(complete=True, eventSource='diff:4', events=[])
        start, first, _ = pair(mapped)
        with self.assertRaisesRegex(ValueError, 'Incompatible event windows'):
            program(start, [observed(first, CHANGE, [PASS])])
