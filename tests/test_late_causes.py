"""A late obligation can suspend a claim without changing its identity or its history."""
from copy import deepcopy
import unittest

import audit_view
import backlog
import brief
from discovery import fingerprint
from program import CAUSE_REF_VERSION, legacy_cause_ref, program
from test_clarification import custom, verify
from test_contract_path import action, submit
from test_program import answer
from test_waves import plan


PROJECT = dict(id='reader')
PROMISE = dict(id='DEV-001', promise='Reject invalid records', source='terms.md:8')


def pick(report, at='client:4'):
    claim, = report['causeIndex'].values()
    task = dict(key='T1', ref=claim['ref'], at=at, reason='bad input accepted',
                counterexample='valid records still accepted')
    return dict(format=brief.NOTES, lang='en', revision=report['revision'], scope='reader',
                limits='static', tldr='Review error handling', keep=[], risks=[], first='Read terms',
                areas={'DEV': 'check error branch'}, gaps=[], tasks=[task], roadmap=dict(next=[], later=[]))


def waiting(check, paths=('E1',)):
    state = program(plan(2), width=8, project=PROJECT, critical=['E1'])
    replies = []
    for job in state['jobs']:
        if job['intent'] == 'independent':
            continue
        reply = answer(job)
        if job['intent'] == 'trace':
            reply['subjects'][0].update(paths=list(paths), checks=[check])
        replies.append(reply)
    return program(state, replies)


def reviewed(state, decision='confirmed'):
    missed, = state['jobs']
    state = program(state, [dict(token=missed['token'], unavailable='busy')])
    while state['jobs']:
        replies = []
        for job in state['jobs']:
            reply = answer(job)
            if job['role'] == 'trace':
                reply['subjects'] = []
            elif job['role'] == 'verify':
                if decision == 'unknown':
                    reply['verdicts'][0]['decision'] = decision
                else:
                    reply = verify(job, decision)
                reply['verdicts'][0].update(source='review.md:1 · <initial>')
            replies.append(reply)
        state = program(state, replies)
    return state


def late(state):
    if not state['jobs']:
        state = program(state, retry=True)
    job, = state['jobs']
    reply = answer(job)
    reply['subjects'][0].update(obligations=[PROMISE], checks=[])
    return program(program(state, [reply]), report=True)


class LateCauses(unittest.TestCase):
    def test_no_draft_or_handoff_but_same_task(self):
        waiting_state = waiting(action())
        for verdict in ('pending', 'confirmed', 'disputed', 'unknown'):
            with self.subTest(verdict=verdict):
                state = waiting_state if verdict == 'pending' else reviewed(waiting_state, verdict)
                before = program(state, report=True)
                notes = pick(before)
                prior = backlog.build(before, PROJECT)
                after = late(state)
                row, = after['checks']
                key = row['key']
                self.assertIn(key, after['causeIndex'])
                self.assertEqual(after['causeIndex'][key], dict(ref=notes['tasks'][0]['ref'],
                                 cause=action()['cause'], consequence=action()['consequence']))
                self.assertEqual((row['status'], row['reportedStatus']), ('UNKNOWN', 'FAIL'))
                self.assertEqual(row['category'], 'question')
                self.assertEqual(row['source'], action()['source'])
                self.assertFalse(row['decision'])
                self.assertFalse(set(row) & {'cause', 'consequence', 'priority', 'fix', 'acceptance', 'quality'})
                self.assertEqual(row['pendingObligations'], [dict(PROMISE, path='E1')])
                self.assertEqual(row['reportedAction'], {k: action()[k] for k in ('category', 'cause', 'consequence')})
                self.assertIn(PROMISE['source'], row['nextCheck'])
                view = audit_view.render(after)
                self.assertIn(action()['cause'], view)
                self.assertNotIn(action()['fix'], view)
                if verdict == 'pending':
                    self.assertNotIn('independentReview', row)
                else:
                    self.assertEqual(row['independentReview'], state['history'][-1]['reply']['verdicts'][0])
                    self.assertIn('review.md:1 · &lt;initial&gt;', view)
                linked = brief.build(notes, after, PROJECT, prior)
                cause, = linked['causes']
                self.assertEqual(cause['proposal'], 'T1')
                self.assertEqual(cause['action'], row['nextCheck'])
                self.assertFalse(linked['tasks'])
                board = linked['backlog']
                self.assertFalse(board['items'])
                self.assertFalse(board['comparison']['fixed'])
                if verdict == 'confirmed':
                    self.assertTrue(prior['items'][0]['readyForHandoff'])
                    self.assertEqual(board['comparison']['notObserved'][0]['key'], prior['items'][0]['key'])

    def test_only_affected_observations_are_suspended(self):
        for paths in [('E2',), ('E1', 'E2')]:
            with self.subTest(paths=paths):
                state = reviewed(waiting(action(), paths))
                before = program(state, report=True)
                after = late(state)
                self.assertEqual(before['causeIndex'], after['causeIndex'])
                row, = after['checks']
                self.assertEqual(row['paths'], list(paths))
                if 'E1' in paths:
                    self.assertEqual(row['status'], 'UNKNOWN')
                    self.assertFalse(backlog.build(after, PROJECT)['items'])
                else:
                    self.assertEqual(row, before['checks'][0])
                    self.assertTrue(backlog.build(after, PROJECT)['items'][0]['readyForHandoff'])

    def test_late_contract_on_sampled_pass_does_not_leave_current_approval(self):
        check = dict(id='DEV-001', status='PASS', source='client:4')
        state = reviewed(waiting(check, ('E1', 'E2')))
        report = late(state)
        self.assertFalse(report['causeIndex'])
        rows = {row['paths'][0]: row for row in report['checks']}
        self.assertEqual((rows['E2']['status'], rows['E2']['decision']), ('PASS', 'confirmed'))
        self.assertEqual((rows['E1']['status'], rows['E1']['decision']), ('UNKNOWN', ''))
        self.assertEqual(rows['E1']['independentReview']['decision'], 'confirmed')
        self.assertIn(PROMISE['source'], rows['E1']['nextCheck'])


class OriginalReference(unittest.TestCase):
    def report(self, check, component='reader', obligation=None):
        mapping = plan(1)
        operation = mapping['audit']['operations'][0]
        operation['component'] = component
        if obligation:
            operation['obligations'] = [obligation]
        state = submit(program(mapping, width=8, project=PROJECT, limit=5), [check])
        pending = program(state, report=True)
        result = program(program(state, [verify(state['jobs'][0])]), report=True)
        self.assertEqual(pick(pending), pick(result))
        return result

    def test_component_or_original_contract_change_needs_new_reference(self):
        original = self.report(custom())
        notes = pick(original, 'routes.py:4')
        self.assertTrue(brief.build(notes, original, PROJECT)['causes'])
        changes = dict(component=self.report(custom(), 'writer'),
                       location=self.report(custom(basis=dict(custom()['basis'], at='else.py:7'))),
                       promise=self.report(custom(basis=dict(custom()['basis'], promise='Keep headers'))))
        for field, report in changes.items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                brief.build(notes, report, PROJECT)

    def test_obligation_and_entry_evidence_are_part_of_the_reference(self):
        original = self.report(action(), obligation=PROMISE)
        notes = pick(original)
        for new in [None, dict(PROMISE, promise='Reject missing headers'), dict(PROMISE, source='terms.md:9')]:
            with self.subTest(obligation=new), self.assertRaises(ValueError):
                brief.build(notes, self.report(action(), obligation=new), PROJECT)
        for field in ('label', 'source', 'operation', 'component', 'path'):
            altered = deepcopy(original)
            altered['checks'][0]['profile']['entries'][0][field] = 'elsewhere'
            with self.subTest(field=field), self.assertRaises(ValueError):
                brief.build(notes, altered, PROJECT)

    def test_legacy_reference_does_not_split_same_number_between_components(self):
        a, b = [self.report(custom(), owner) for owner in ('reader', 'writer')]
        refs = []
        for report in (a, b):
            self.assertEqual(report['causeRefVersion'], CAUSE_REF_VERSION)
            claim, = report['causeIndex'].values()
            self.assertEqual(report['causeDigest'], fingerprint(report['causeIndex']))
            old = legacy_cause_ref(report, report['checks'][0], claim)
            self.assertNotEqual(old, claim['ref'])
            refs.append(old)
        self.assertEqual(*refs)
