"""A remedy, the effects it addresses and every acceptance check have separate lifetimes."""
from copy import deepcopy
from itertools import permutations, product
import unittest

import audit
import backlog
import brief
from discovery import fingerprint
from test_backlog_p4 import check, run
from test_handoff import confirmed, open_check
from test_projected_conflict import PROJECT, trace
from test_work_identity import pair


def ready(board):
    return [item['key'] for item in board['items'] if item['readyForHandoff']]


def legacy_work(row):
    # Frozen pre-versioning encoding for a single synthetic location.
    fields = ('scope', 'target', 'cause', 'consequence', 'fix', 'acceptance')
    entries = sorted(fingerprint([e['key'], e['component']]) for e in row['profile']['entries'])
    return fingerprint([[row[k] for k in fields], sorted(row['paths']), entries,
                        [('worker.py', 42, 42)]])


class WorkAndEvidence(unittest.TestCase):
    def test_all_conditions_survive_a_single_handoff_and_recheck(self):
        for root, change in product((None, dict(boundary='queue', mechanism='retry')),
                                    ({}, dict(cause='no latch'), dict(consequence='extra charge'))):
            with self.subTest(root=root, change=change):
                a, b = pair()
                b.update(change, acceptance='one event, no double charge')
                if root:
                    a['rootCause'] = b['rootCause'] = root
                first = run('v1', None, a, b)
                self.assertEqual(len(first['items']), 2)
                self.assertFalse(ready(first))
                group, = first['handoffReviews']
                self.assertEqual(group['kind'], 'root' if root else 'work')
                self.assertEqual(first, run('v1', None, b, a))
                merge = confirmed(group)
                combined = run('v1', first, b, a, merges=[merge])
                self.assertEqual(len(ready(combined)), 1)
                card, = combined['items']
                original = {(x['id'], x['cause'], x['consequence'], x['acceptance']) for x in (a, b)}
                self.assertEqual({(r['id'], r['cause'], r['consequence'], r['acceptance'])
                                  for r in card['evidence']}, original)
                for render in (backlog.markdown, backlog.html):
                    rendered = render(combined)
                    for row in (a, b):
                        self.assertIn(row['acceptance'], rendered)
                with self.assertRaisesRegex(ValueError, 'Stale'):
                    run('v1', first, a, dict(b, acceptance='new test'), merges=[merge])
                proof = check(card)
                proof['checks'] = [dict(proof['checks'][0], backlogKey=r['backlogKey'],
                                        acceptance=r['acceptance']) for r in card['evidence']]
                for single in proof['checks']:
                    with self.assertRaisesRegex(ValueError, 'every original acceptance'):
                        run('v3', combined, rechecks=[dict(proof, checks=[single])])
                final = run('v3', combined, rechecks=[proof])
                self.assertEqual(final['comparison']['fixed'], [proof])

    def test_unambiguous_old_merge_still_binds_to_its_original_evidence(self):
        a, b = pair()
        board = run('v1', None, a, b)
        group, = board['handoffReviews']
        old = ('work', a['target'], legacy_work(a))
        participants = [(i['key'], sorted(map(fingerprint, i['evidence']))) for i in board['items']]
        token = fingerprint(['merge-1', ['sandbox', 'v1', 'catalog'], old, participants])
        self.assertEqual(group['mergeToken'], token)
        self.assertEqual(len(ready(run('v1', board, a, b, merges=[confirmed(group)]))), 1)

    def test_distinct_implementations_do_not_share_a_hold(self):
        a, b = pair()
        b.update(acceptance='one event, no double charge')
        other = deepcopy(b)
        other['profile']['entries'][0]['component'] = 'secondary'
        for right in (other, dict(b, source='worker.py:52'), dict(b, fix='guard the preview')):
            with self.subTest(right=right):
                self.assertEqual(len(ready(run('v1', None, a, right))), 2)

    def test_late_objection_cannot_release_the_other_rule(self):
        for change in ({}, {'cause':'another reason'}):
            before, after = trace(dict(change, acceptance='same test plus blank input'), disputed=False)
            original = backlog.build(before, PROJECT)
            self.assertFalse(ready(original))
            self.assertEqual(len(original['items']), 2)
            old = confirmed(original['handoffReviews'][0])
            self.assertEqual(len(ready(backlog.build(before, dict(PROJECT, merges=[old])))), 1)
            self.assertEqual(after['checks'][1]['heldBy'], after['checks'][0]['key'])
            self.assertFalse(ready(backlog.build(after, PROJECT, original)))
            with self.assertRaisesRegex(ValueError, 'Stale'):
                backlog.build(after, dict(PROJECT, merges=[old]), original)

    def test_review_order_does_not_choose_a_different_blocker(self):
        a, b = pair()
        c = dict(a, key='F3.8', id='DEV-002', acceptance='single event, also on retries')
        verdicts = {r['key']:dict(decision='disputed' if r != b else 'confirmed', source='trace:7',
                                  counterexample='missing range', quality=dict(r['quality'], testable=r == b))
                    for r in (a, b, c)}
        results = set()
        for order in permutations((a, b, c)):
            rows = deepcopy(order)
            audit.project(rows, verdicts)
            sibling, = [r for r in rows if r['key'] == b['key']]
            self.assertEqual(sibling.get('heldBy'), min(a['key'], c['key']))
            results.add(fingerprint(sorted(rows, key=lambda r: r['key'])))
        self.assertEqual(len(results), 1)

    def test_reprocessing_a_held_sibling_does_not_invent_a_new_objection(self):
        a, b = pair()
        b['cause'] = 'second effect'
        c = dict(b, id='DEV-002', key='F3.1', fix='notify the operator')
        rows = [a, b, c]
        verdicts = {r['key']:dict(decision='disputed' if r == a else 'confirmed', source='trace:7')
                    for r in rows}
        audit.project(rows, verdicts)
        self.assertEqual(b['heldBy'], a['key'])
        self.assertEqual(c['status'], 'FAIL')
        first = deepcopy(rows)
        audit.project(rows, verdicts)
        self.assertEqual(rows, first)

    def test_reviewed_amendments_keep_each_test_after_a_confirmed_merge(self):
        import revise
        from program import program
        from test_clarification import custom, verify
        from test_contract_path import action, submit
        from test_waves import plan

        mapping = plan(1)
        state = program(mapping, width=8, project=PROJECT, limit=5)
        state = submit(state, [action(), custom(**dict(action(), id='project/other'))])
        job, = state['jobs']
        first = verify(job, 'disputed')
        for row in first['verdicts']:
            row['quality'].update(supported=True, testable=False)
        options = dict(session=program(state, [first]), revision=mapping['audit']['revision'],
                       plan=mapping, project=PROJECT)
        cases = ['reject blank input, accept valid data', 'reject missing field, accept optional value']
        edits = [dict(key=j['claim']['key'], token=j['token'], editor='first', acceptance=case)
                 for j, case in zip(revise.run(**options)['jobs'], cases)]
        reviews = [dict(key=j['claim']['key'], token=j['token'], reviewer='second', independent=True,
                        decision='confirmed', source='reader.md:12', counterexample='legacy case',
                        quality=dict(supported=True, rule=True, minimal=True, priority=True, testable=True))
                   for j in revise.run(**options, edits=edits)['jobs']]
        report = revise.run(**options, edits=edits, reviews=reviews, export=True)
        board = backlog.build(report, PROJECT)
        self.assertFalse(ready(board))
        merge = confirmed(board['handoffReviews'][0])
        manual = {k:v for k,v in merge.items() if k != 'confirmation'}
        self.assertFalse(ready(backlog.build(report, dict(PROJECT, merges=[manual]))))
        card, = backlog.build(report, dict(PROJECT, merges=[merge]))['items']
        self.assertTrue(card['readyForHandoff'])
        self.assertEqual({r['acceptance'] for r in card['evidence']}, set(cases))
        self.assertTrue(all(r['amendment']['originalReview']['decision'] == 'disputed'
                            for r in card['evidence']))


class SuspendedAction(unittest.TestCase):
    def test_unversioned_work_and_missing_effect_cannot_clear_an_objection(self):
        a, b = pair()
        b['acceptance'] += ' and no second write'
        for status, decision, present in product(('PASS', 'FAIL'), ('disputed', 'confirmed'), (False, True)):
            with self.subTest(status=status, decision=decision, effect=present):
                question = open_check(key=a['key'], source=a['source'], reportedStatus=status,
                                      decision='disputed', relatedChecks=['F7.1'],
                                      independentReview=dict(decision=decision, source='test:7'),
                                      withheldWork=legacy_work(a))
                if present:
                    question['withheldEffect'] = fingerprint(audit.action_identity(a))
                saved = deepcopy(question)
                for order in permutations((question, b)):
                    board = run('v1', None, *order)
                    self.assertFalse(ready(board))
                    hold, = board['handoffReviews']
                    self.assertEqual((hold['kind'], hold['questions']), ('legacy', [0]))
                    self.assertNotIn('mergeToken', hold)
                    self.assertEqual(board, run('v1', None, *order))
                    self.assertEqual(question, saved)
                    self.assertEqual(board['questions'][0]['independentReview'], saved['independentReview'])
                    self.assertTrue(ready(run('v1', board, b)))
                    self.assertFalse(ready(run('v1', None, question, dict(b, target='separate'))))
                    other = deepcopy(b)
                    other.update(target='separate', paths=['E8'])
                    other['profile']['entries'][0].update(key='E8', path='E8', label='other')
                    self.assertTrue(ready(run('v1', None, question, other)))

    def test_open_improvement_survives_applicability_conflict_through_brief(self):
        before, after = trace(dict(fix='handle blanks separately'), disputed=False)
        first, _, exclusion = after['checks']
        first.pop('challenge')
        first.pop('withheldEffect')
        first.pop('withheldWorkVersion', None)
        first.update(reportedStatus='PASS', independentReview=dict(decision='disputed', source='test:4'))
        exclusion.update(reportedStatus='N/A', applicabilitySources=[dict(level='must', source='rule:9')])
        notes = dict(format=brief.NOTES, lang='en', revision=before['revision'], scope='reader',
                     limits='static', tldr='Review input', keep=[], risks=[], first='Read terms',
                     areas={'DEV':'inspect'}, gaps=[], tasks=[], roadmap=dict(next=[], later=[]))
        saved = deepcopy(after)
        for rows in permutations(after['checks']):
            doc = brief.build(notes, dict(after, checks=list(rows)), PROJECT)
            self.assertFalse(ready(doc['backlog']))
            self.assertEqual({r['state'] for r in doc['causes']}, {'held', 'clarify'})
            self.assertEqual(len(doc['causes']), 2)
        self.assertEqual(saved, after)
        self.assertTrue(ready(brief.build(notes, before, PROJECT)['backlog']))

    def test_broken_links_do_not_offer_merge_tokens(self):
        _, after = trace(dict(fix='other implementation'), disputed=False)
        self.assertTrue(ready(backlog.build(after, PROJECT)))
        for marker in ('withheldEffect', 'withheldWork'):
            mixed = deepcopy(after)
            del mixed['checks'][0][marker]
            self.assertFalse(ready(backlog.build(mixed, PROJECT)))
        mixed = deepcopy(after)
        mixed['checks'][0]['withheldEffect'] = 'a'*64
        self.assertFalse(ready(backlog.build(mixed, PROJECT)))
        mixed = deepcopy(after)
        mixed['checks'][0]['independentReview']['decision'] = 'disputed'
        self.assertFalse(ready(backlog.build(mixed, PROJECT)))
        # A question with a lost work binding cannot be cleared by an older
        # merge token, even when the original participants are still present.
        a, b = pair()
        group, = run('v1', None, a, b)['handoffReviews']
        q = open_check(id='DEV-003', reportedStatus='PASS', withheldWork=legacy_work(a))
        board = run('v1', None, a, b, q)
        self.assertFalse(any('mergeToken' in g for g in board['handoffReviews']))
        with self.assertRaisesRegex(ValueError, 'Stale'):
            run('v1', None, a, b, q, merges=[confirmed(group)])

    def test_known_and_unknown_work_versions(self):
        before, report = trace(dict(fix='other implementation'), disputed=False)
        prior = backlog.build(before, PROJECT)
        self.assertTrue(ready(backlog.build(report, PROJECT)))
        suspended = report['checks'][0]
        self.assertEqual(suspended['withheldWorkVersion'], 3)
        for bad in (None, True, 2.0, '2', 99):
            suspended['withheldWorkVersion'] = bad
            for plan in (False, True):
                with self.subTest(version=bad, plan=plan), self.assertRaisesRegex(ValueError, 'Unsupported'):
                    backlog.build(report, PROJECT, prior, match_plan=plan)
