"""Identity belongs to the whole map and guarantee, even outside the sampled card."""
from copy import deepcopy
import unittest

import backlog
import continuity
import drift
import roadmap
from audit import audit
from discovery import fingerprint
from program import program
from test_backlog import project
from test_backlog_p4 import check as acceptance, reviewed as risk, run
from test_continuity import apply, plan as match_plan
from test_drift import check, export, PROJECT
from test_owner_binding import consent
from test_program import answer
from test_waves import plan


def witness(path='E3', **changes):
    entry = dict(risk()['profile']['entries'][0], key=path, path=path, source='worker.py:11')
    return dict(check(key='F2.1', category='observation', scope='operation', target='worker',
                      paths=[path], id='DEV-001', profile=dict(entries=[entry])), **changes)


def group(*refs):
    return dict(operation='publish', stage='write', condition='retry', promise='only once',
                source='terms.md:7', checks=list(refs))


def operation_map(sibling):
    data = plan(2)
    data['inventory']['entries'][1]['label'] = 'GET /1' if sibling else 'GET /2'
    data['inventoryDigest'] = fingerprint(data['inventory'])
    operation = data['audit']['operations'][0]
    operation.update(entries=['E1', 'E2'], paths=['E1', 'E2'])
    data['audit']['operations'] = [operation]
    return data


def sampled(sibling, use_program):
    data = operation_map(sibling)
    state = program(data, width=8) if use_program else audit(data, limit=3, width=2)
    replies = []
    for job in state['jobs']:
        reply = answer(job)
        if job['role'] == 'trace':
            subject, = reply['subjects']
            subject.update(paths=['E1'])
            subject['checks'][0].update(status='FAIL', category='risk', priority='P2',
                                        cause='retry', consequence='extra event',
                                        fix='guard', acceptance='one event')
        replies.append(reply)
    if use_program:
        return program(program(state, replies), report=True)
    return audit(audit(state, replies), export=True)


class ObjectContinuity(unittest.TestCase):
    def test_drift_contradiction_on_same_revision_invalidates_anchor(self):
        for a, b in [('PASS', 'FAIL'), ('FAIL', 'PASS')]:
            initial = export('a', check(a))
            for rev, expected in [('a', 'first_decision'),
                                  ('b', 'regression' if a == 'PASS' else 'now_passing')]:
                with self.subTest(initial=a, conflict=rev):
                    middle = drift.build(export(rev, check(a), check(b, key='F2.1')), PROJECT, initial)
                    self.assertEqual(middle['counts'], {'conflict': 1})
                    for previous in (middle, drift.build(export('gap'), PROJECT, middle)):
                        final = drift.build(export('c', check(b)), PROJECT, previous)
                        self.assertEqual(final['counts'], {expected: 1})

    def test_local_check_number_is_not_part_of_the_contract(self):
        first = risk(guarantee=group('F1.2'))
        original, = run('x', None, first)['items']
        owner = consent(original)
        prior = run('x', None, first, decisions=[owner])
        changed = dict(first, key='F7.1', guarantee=group('F7.1'))
        self.assertEqual(match_plan(prior, changed)['jobs'], [])
        for previous in (None, prior):
            result, = run('x', previous, changed, decisions=[owner])['items']
            self.assertEqual(result['lane'], 'accepted-risk')
            self.assertEqual(result['ownerScope'], original['ownerScope'])
            self.assertEqual(result['evidence'][0]['guarantee']['checks'], ['F7.1'])
            if previous:
                self.assertEqual(result['change'], 'unchanged')
        changed['guarantee']['promise'] = 'retry twice'
        result, = run('x', prior, changed, decisions=[owner])['items']
        self.assertNotEqual(result['lane'], 'accepted-risk')

    def test_old_single_link_scope_needs_verified_evidence(self):
        first = risk(guarantee=group('F1.2'))
        board = run('v1', None, first)
        item, = board['items']
        # A synthetic earlier format included the job number in the scope.
        scope = continuity.owner_scope(board['project'], board['digest'], item['evidence'], numbered=True)
        owner = consent(dict(item, ownerScope=scope))
        item.update(ownerScope=scope, decision=owner, lane=owner['status'],
                    decisionContent=item['content'], lastDecision=dict(
                        key=fingerprint(owner), content=item['content']))
        moved = dict(first, key='F5.1', guarantee=group('F5.1'))
        self.assertEqual(run('v2', None, moved, decisions=[owner])['items'][0]['lane'], 'review')
        updated, = run('v2', board, moved, decisions=[owner])['items']
        self.assertEqual((updated['lane'], updated['change']), ('accepted-risk', 'unchanged'))
        stale = deepcopy(board)
        stale['items'][0]['ownerScope'] = '0' * 64
        self.assertEqual(run('v2', stale, moved, decisions=[owner])['items'][0]['lane'], 'review')

    def test_guarantee_members_are_bound_before_pass_is_filtered(self):
        guarantee = group('F1.2', 'F2.1')
        first = risk(guarantee=guarantee)
        peer = witness(id='API-002', guarantee=guarantee)
        peer['profile']['entries'][0]['label'] = 'read'
        original, = run('x', None, first, peer)['items']
        owner = consent(original)
        prior = run('x', None, first, peer, decisions=[owner])
        moved = group('F7.1', 'F6.2')
        before = dict(first, key='F6.2', guarantee=moved)
        other = dict(peer, key='F7.1', guarantee=moved)
        self.assertEqual(match_plan(prior, other, before)['jobs'], [])
        result = apply(prior, other, before, decisions=[owner])
        self.assertEqual(result['items'][0]['lane'], 'accepted-risk')
        self.assertEqual(result['items'][0]['evidence'][0]['guarantee'], moved)
        relocated = deepcopy(other)
        relocated['guarantee']['checks'].reverse()
        relocated['source'] = 'guide.md:99'
        relocated['paths'] = ['E66']
        relocated['profile']['entries'][0].update(key='E66', path='E66', source='worker.py:90')
        self.assertFalse(match_plan(result, before, relocated)['jobs'])
        self.assertEqual(apply(result, before, relocated, decisions=[owner])['items'][0]['lane'],
                         'accepted-risk')
        for peers in ([], [dict(other, id='API-003')], [dict(other, target='replica')]):
            with self.subTest(peers=peers):
                self.assertTrue(match_plan(result, before, *peers)['jobs'])
                updated = apply(result, before, *peers, choices=['P1'], decisions=[owner])
                self.assertEqual(updated['items'][0]['lane'], 'review')

    def test_sibling_outside_card_is_still_an_ambiguous_input(self):
        row = risk()
        old = run('v1', None, row)
        for state in ('accepted-risk', 'deferred'):
            approval = consent(old['items'][0], state)
            prior = run('v1', None, row, decisions=[approval])
            for different in (True, False):
                neighbor = witness()
                if different:
                    neighbor['profile']['entries'][0]['component'] = 'consumer'
                for previous in (None, prior):
                    candidate = deepcopy(row)
                    item, = run('v2', previous, neighbor, candidate, decisions=[approval])['items']
                    self.assertEqual(item['lane'], state if different else 'review')
                    self.assertEqual(item['ownerScope'] is None, not different)
                    self.assertEqual(candidate, row)
                view = match_plan(prior, row, neighbor)
                self.assertEqual(bool(view['jobs']), not different)
                if not different:
                    self.assertTrue(view['jobs'][0]['evidence'][0]['identityIncomplete'])
                    item, = apply(prior, row, neighbor, choices=['P1'], decisions=[approval])['items']
                    self.assertEqual(item['lane'], 'review')

    def test_known_collision_survives_filtering_even_without_the_original_decision(self):
        row = risk()
        prior = run('v1', None, row)
        approval = consent(prior['items'][0])
        collision = run('v2', prior, row, witness())
        for earlier in (collision, run('gap', collision)):
            for path in ('E2', 'E3'):
                moved = deepcopy(row)
                moved['paths'] = [path]
                moved['profile']['entries'][0].update(key=path, path=path, source='worker.py:111')
                board = run('v3', earlier, moved, decisions=[approval])
                item, = board['items']
                self.assertEqual(item['key'], approval['key'])
                self.assertIsNone(item['ownerScope'])
                self.assertEqual(item['lane'], 'review')
                self.assertFalse(roadmap.assignment(board)['retained'])
                self.assertFalse(item['readyForHandoff'])
        distinct = deepcopy(row)
        distinct['profile']['entries'][0]['label'] = 'public publish'
        current, = run('v4', collision, distinct)['items']
        self.assertIsNotNone(current['ownerScope'])
        self.assertTrue(current['readyForHandoff'])

    def test_unchecked_sibling_in_map(self):
        for use_program in (False, True):
            with self.subTest(program=use_program):
                single = sampled(False, use_program)
                ambiguous = sampled(True, use_program)
                self.assertEqual(ambiguous['checks'], single['checks'])
                self.assertEqual(ambiguous['untouched'], ['E2'])
                original, = backlog.build(single, project())['items']
                self.assertIsNotNone(original['ownerScope'])
                config = project(decisions=[consent(original)])
                item, = backlog.build(ambiguous, config)['items']
                self.assertIsNone(item['ownerScope'])
                self.assertEqual(item['lane'], 'review')
                self.assertEqual(drift.build(ambiguous, PROJECT)['counts'], {'identity_unknown': 1})
                self.assertEqual(drift.build(single, PROJECT)['counts'], {'new': 1})

    def test_map_with_no_checks_cannot_clear_a_known_collision(self):
        empty = audit(audit(operation_map(True), limit=0), export=True)
        self.assertFalse(empty['checks'])
        only = sampled(False, False)
        first = backlog.build(only, project())
        gap = backlog.build(empty, project(), first)
        last = run('gap', gap)
        self.assertIsNone(backlog.build(only, project(), last)['items'][0]['ownerScope'])
        with self.assertRaises(ValueError):
            run('v3', last, rechecks=[acceptance(first['items'][0])])
        initial = drift.build(empty, PROJECT)
        self.assertEqual(initial['items'], [])
        again = drift.build(export('gap'), PROJECT, initial)
        self.assertEqual(drift.build(only, PROJECT, again)['counts'], {'identity_unknown': 1})

    def test_ambiguous_input_cannot_establish_acceptance_or_recurrence(self):
        first = run('v1', None, risk())
        proof = acceptance(first['items'][0])
        with self.assertRaises(ValueError):
            run('v3', first, witness('E2', key='F1.2'), witness(), rechecks=[proof])
        disputed = run('v2', first, risk(), witness())
        gap = run('gap', disputed)
        with self.assertRaises(ValueError):
            run('v3', gap, rechecks=[proof])
        fixed = run('v3', first, rechecks=[proof])
        self.assertFalse(run('v4', fixed, risk(), witness())['comparison']['returned'])
        separate = deepcopy(risk())
        separate['profile']['entries'][0]['component'] = 'other'
        unrelated = run('v1', None, separate)
        valid = acceptance(unrelated['items'][0])
        verified = run('v3', unrelated, witness('E2', key='F1.2'), witness(), rechecks=[valid])
        self.assertEqual(verified['comparison']['fixed'], [valid])

    def test_same_address_is_ambiguous_across_rules_but_repeated_checks_are_not(self):
        first = witness('E2', key='F1.2')
        pass_only = witness(id='API-001')
        primary = export('one', first)
        self.assertEqual(drift.build(export('two', first, pass_only), PROJECT, primary)['counts'],
                         {'identity_unknown': 2})
        self.assertIsNone(run('two', None, risk(), pass_only)['items'][0]['ownerScope'])
        repeated = dict(first, key='F2.1')
        self.assertEqual(drift.build(export('two', first, repeated), PROJECT, primary)['counts'],
                         {'preserved': 1})
        self.assertIsNotNone(run('two', None, risk(), dict(repeated, id='API-001'))['items'][0]['ownerScope'])

    def test_drift_ambiguity_persists_across_partial_samples_and_gaps(self):
        a = witness('E2', key='F1.2')
        b = witness(status='FAIL')
        for different in (True, False):
            other = deepcopy(b)
            if different:
                other['profile']['entries'][0]['label'] = 'read'
            for gap in (False, True):
                previous = export('a', a)
                second = drift.build(export('b', a, other), PROJECT, previous)
                if gap:
                    second = drift.build(export('gap'), PROJECT, second)
                third = drift.build(export('c', other), PROJECT, second)
                fourth = drift.build(export('d', a), PROJECT, third)
                if different:
                    self.assertEqual(third['counts'], {'still_failing': 1, 'not_checked': 1})
                    self.assertEqual(fourth['counts'], {'preserved': 1, 'not_checked': 1})
                else:
                    for result in (third, fourth):
                        self.assertEqual(result['counts'], {'identity_unknown': 1})
                        self.assertEqual(result['items'][0]['current']['status'], 'UNKNOWN')
