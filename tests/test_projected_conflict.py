"""A second trace cannot clear an independent objection to a work item."""
import unittest

import backlog
import drift
from program import program
from test_clarification import custom, verify
from test_contract_path import action
from test_drift import check, export
from test_program import answer
from test_waves import plan


PROJECT = {'id': 'conflict'}


def trace(changes, disputed=True):
    state = program(plan(1), width=8, project=PROJECT, critical=['E1'])
    other = custom(**dict(action(), id='project/boundary', **changes))
    while state['jobs']:
        replies = []
        for job in state['jobs']:
            reply = answer(job)
            if job['intent'] == 'independent' and not state['history']:
                reply = dict(token=job['token'], unavailable='busy')
            elif job['intent'] == 'trace':
                reply['subjects'][0]['checks'] = [action(), other]
            elif job['role'] == 'trace':
                reply['subjects'] = []
            elif job['role'] == 'verify':
                reply = verify(job)
                for item, claim in zip(reply['verdicts'], job['claims']):
                    item.pop('rootCause', None)
                    if disputed and claim['id'] == 'DEV-001':
                        item.update(decision='disputed', counterexample='adapter already validates')
                        item['quality']['supported'] = False
            replies.append(reply)
        state = program(state, replies)
    before = program(state, report=True)
    retried = program(state, retry=True)
    job, = retried['jobs']
    reply = answer(job)
    reply['subjects'][0]['checks'] = [dict(id='DEV-001', status='PASS', source='client:5')]
    return before, program(program(retried, [reply]), report=True)


class ProjectedConflict(unittest.TestCase):
    def test_objection_survives_when_a_check_becomes_a_conflict(self):
        for change in [dict(fix='change the adapter'), dict(acceptance='also test empty data'),
                       dict(source='client:4, client:5')]:
            with self.subTest(change=change):
                before, after = trace(change)
                for report in (before, after):
                    board = backlog.build(report, PROJECT)
                    self.assertEqual(len(report['causeIndex']), 2)
                    self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
                    left, right = report['checks'][:2]
                    self.assertEqual(right['heldBy'], left['key'])

    def test_unrelated_cause_is_not_held_for_a_distinct_implementation(self):
        for report in trace(dict(cause='other cause', source='other.py:14')):
            board = backlog.build(report, PROJECT)
            self.assertTrue(any(i['readyForHandoff'] for i in board['items']))

    def test_a_change_of_grounds_does_not_release_a_disputed_remedy(self):
        for report in trace(dict(cause='other cause')):
            self.assertFalse(any(i['readyForHandoff'] for i in backlog.build(report, PROJECT)['items']))
            self.assertEqual(report['checks'][1]['heldBy'], report['checks'][0]['key'])

    def test_replay_before_effect_binding_requires_reexport(self):
        # A new projection withholds the second remedy. Recreate the older
        # input where that sibling was still an action because its test differed.
        before, report = trace(dict(acceptance='also test empty data'), disputed=False)
        report['checks'][1] = before['checks'][1]
        left = report['checks'][0]
        left.pop('withheldEffect', None)
        left['independentReview']['decision'] = 'disputed'
        board = backlog.build(report, PROJECT)
        self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
        self.assertIn('legacy', [g['kind'] for g in board['handoffReviews']])

    def test_drift_handles_projected_conflicts_in_both_directions(self):
        _, report = trace(dict(cause='separate'))
        conflict = drift.build(report, PROJECT)
        self.assertEqual(conflict['counts'].get('conflict'), 1)
        for start, end in [('PASS', 'FAIL'), ('FAIL', 'PASS')]:
            with self.subTest(start=start):
                ambiguous = [check('UNKNOWN', key=key, decision='disputed',
                                   reportedStatus=status, relatedChecks=[other])
                             for key, status, other in [('F1.1', start, 'F2.1'), ('F2.1', end, 'F1.1')]]
                first = export('same', check(start))
                middle = drift.build(export('same', *ambiguous), PROJECT, first)
                self.assertEqual(middle['counts'], {'conflict': 1})
                final = drift.build(export('new', check(end)), PROJECT, middle)
                self.assertEqual(final['counts'], {'first_decision': 1})
                uncertain = drift.build(export('same', check('UNKNOWN', decision='disputed')), PROJECT, first)
                normal = drift.build(export('new', check(end)), PROJECT, uncertain)
                self.assertEqual(normal['counts'], {'regression' if start == 'PASS' else 'now_passing': 1})

    def test_gap_in_a_parallel_trace_is_not_a_contradiction(self):
        first = export('same', check())
        for status in ('UNKNOWN', 'PARTIAL'):
            for order in (1, -1):
                rows = [check(), check(status, key='F2.1')][::order]
                middle = drift.build(export('same', *rows), PROJECT, first)
                self.assertEqual(middle['counts'], {status.lower(): 1})
                final = drift.build(export('new', check('FAIL')), PROJECT, middle)
                self.assertEqual(final['counts'], {'regression': 1})
                rows.insert(1, check('FAIL', key='F3.1'))
                actual = drift.build(export('same', *rows), PROJECT, first)
                self.assertEqual(actual['counts'], {'conflict': 1})

    def test_excluded_sibling_still_makes_normalized_source_ambiguous(self):
        from discovery import fingerprint
        for label, source, ambiguous in [('GET /1', 'route.py:6', True),
                                         ('GET /2', 'route.py:6', False),
                                         ('GET /1', 'other.py:6', False)]:
            data = plan(2)
            data['inventory']['entries'][1].update(label=label, source=source)
            data['inventoryDigest'] = fingerprint(data['inventory'])
            data['audit']['operations'].pop()
            data['excluded'] = [dict(entries=['E2'], reason='inactive registrar', source='app.py:3')]
            report = program(program(data), report=True)
            self.assertEqual(bool(report.get('ambiguousEntries')), ambiguous)

    def test_observed_window_refines_the_unspecified_map(self):
        from test_late_ledger import traces
        mapped = plan(1)
        term = dict(id='DOC-003', promise='Document user-visible changes', source='terms.md:2')
        mapped['audit']['operations'][0].update(obligations=[term])
        state = traces(mapped)
        job, = state['jobs']
        for events, window, result in [(['user.changed'], 'matched', 'PASS'), ([], 'excluded', 'N/A')]:
            reply = answer(job)
            reply['subjects'][0].update(events=events, complete=True, eventSource='changes.md:1',
                                        checks=[dict(id='DOC-003', status=result, source='help.md:2')])
            report = program(program(state, [reply], pause=True), report=True)
            cell, = [o['checks']['DOC-003'] for o in report['expected']['objects'] if o['paths'] == ['E1']]
            self.assertEqual((cell['window'], cell['matched']), (window, events))
