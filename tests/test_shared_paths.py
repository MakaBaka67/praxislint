"""An additional path is evidence, not a second permission to submit a fix."""
from copy import deepcopy
from itertools import permutations
import unittest

import audit
import handoff
from discovery import fingerprint
from test_backlog_p4 import run
from test_handoff import confirmed, open_check
from test_work_identity import pair


def mapped(row, *paths, component='sender', **changes):
    entry = row['profile']['entries'][0]
    entries = [dict(entry, path=p, key=p, component=component, label='send '+p) for p in paths]
    return dict(row, paths=list(paths), profile=dict(entries=entries), **changes)


class SharedPaths(unittest.TestCase):
    def setUp(self):
        one, two = pair()
        self.first = mapped(one, 'E2')
        self.other = mapped(two, 'E4', 'E2', source='worker.py:41-42, test.py:14',
                            cause='another premise', acceptance='also retry after a restart')

    def test_hold_in_both_orders_and_bind_all_conditions(self):
        for paths in [('E2',), ('E2','E3'), ('E3','E2')]:
            a = mapped(self.first, *paths)
            for rows in permutations([a, self.other]):
                board = run('v1', None, *rows)
                self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
                review, = board['handoffReviews']
                merged = run('v1', board, *rows, merges=[confirmed(review)])
                card, = merged['items']
                self.assertTrue(card['readyForHandoff'])
                self.assertEqual({e['acceptance'] for e in card['evidence']},
                                 {a['acceptance'], self.other['acceptance']})

    def test_isolate_implementation_component_and_path(self):
        for extra in [mapped(self.other, 'E3', 'E4'),
                      mapped(self.other, 'E2', 'E4', component='other'),
                      dict(self.other, source='worker.py:43'),
                      dict(self.other, fix='change the preview instead')]:
            self.assertTrue(all(i['readyForHandoff'] for i in run('v1', None, self.first, extra)['items']))

    def test_rejection_is_not_lost_on_the_wider_or_narrower_path(self):
        for rejected, other in permutations([self.first, self.other]):
            rows = deepcopy([rejected, other])
            audit.project(rows, {r['key']:dict(decision=d, source='review.py:4')
                                 for r,d in zip(rows, ['disputed','confirmed'])})
            self.assertEqual(rows[1].get('heldBy'), rejected['key'])
            self.assertEqual([r['category'] for r in rows], ['question']*2)

    def test_older_exports_need_review_on_the_intersection(self):
        for rejected, other in permutations([self.first, self.other]):
            q = open_check(**{k:v for k,v in rejected.items() if k in
                             ('paths','profile','id','key','source','basis')}, reportedStatus='FAIL')
            for withheld in [{},dict(withheldWorkVersion=handoff.WORK_VERSION,
                                    withheldWork=handoff.same_work(rejected)[2],
                                    withheldEffect=fingerprint(handoff.effect_identity(rejected)))]:
                card, = run('v1', None, dict(q, **withheld), other)['items']
                self.assertFalse(card['readyForHandoff'])
                self.assertTrue(card['reviewRefs'])

    def test_review_chain_does_not_authorize_a_subset_or_a_changed_member(self):
        a, b = self.first, self.other
        c = mapped(a, 'E4', key='F2.3', source='test.py:14')
        for rows in permutations([a, b, c]):
            board = run('v1', None, *rows)
            self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
            group, = board['handoffReviews']
            self.assertEqual(len(group['members']), 3)
            for change in [(a, b), (a, b, dict(c, acceptance='another check'))]:
                with self.assertRaisesRegex(ValueError, 'merge confirmation'):
                    run('v1', board, *change, merges=[confirmed(group)])

    def test_shared_inputs_do_not_allow_premature_closure(self):
        from test_backlog_p4 import check
        before = run('v1', None, self.first)
        proof = check(before['items'][0])
        for prior in (before, run('v2', before)):
            with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                run('v3', prior, self.other, rechecks=[proof])

    def test_same_disputed_effect_different_remedy(self):
        a = self.first
        b = dict(self.other, cause=a['cause'], fix='use another implementation')
        for rejected, live in permutations([a, b]):
            rows = deepcopy([rejected, live])
            audit.project(rows, {rejected['key']:dict(decision='disputed',source='review.py:12'),
                                 live['key']:dict(decision='confirmed',source='review.py:13')})
            self.assertEqual(rows[1].get('heldBy'), rejected['key'])
