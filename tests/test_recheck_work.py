"""Re-evaluating the original remedy must account for a different rule's finding."""
from itertools import product
import unittest

from test_backlog_p4 import check, run
from test_work_identity import pair
from test_handoff import confirmed, open_check
from discovery import fingerprint
import handoff


class RecheckWork(unittest.TestCase):
    def test_match_survives_absence_and_merge(self):
        for gap, merge, disputed in product((False, True), repeat=3):
            with self.subTest(gap=gap, merge=merge, disputed=disputed):
                a, b = pair()
                first = run('v1', None, a)
                proof = check(first['items'][0])
                if merge:
                    group, = run('v1', None, a, b)['handoffReviews']
                    first = run('v1', None, a, b, merges=[confirmed(group)])
                    if disputed:
                        proof = check(first['items'][0])
                        proof['checks'] = [dict(proof['checks'][0], backlogKey=e['backlogKey'])
                                           for e in first['items'][0]['evidence']]
                prior = run('v2', first) if gap else first
                if disputed:
                    b = open_check(id=b['id'], basis=b['basis'], profile=b['profile'], withheldWorkVersion=handoff.WORK_VERSION, reportedStatus='FAIL',
                                   withheldWork=handoff.same_work(b)[2],
                                   withheldEffect=fingerprint(handoff.effect_identity(b)))
                with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                    run('v3', prior, b, rechecks=[proof])

    def test_distinct_work_can_coexist_with_a_fix(self):
        a, b = pair()
        prior = run('v1', None, a)
        proof = check(prior['items'][0])
        b.update(fix='rebuild the local index', source='index.py:9', cause='stale index',
                 consequence='late refresh')
        current = run('v3', prior, b, rechecks=[proof])
        self.assertEqual(current['comparison']['fixed'], [proof])

    def test_gap_from_older_reader_retains_uncertainty(self):
        a, b = pair()
        first = run('v1', None, a)
        proof = check(first['items'][0])
        gap = run('v2', first)
        missing, = gap['history']['absent']
        missing['subjects'] = [s for s in missing['subjects'] if s[0]!='remedy']
        with self.assertRaisesRegex(ValueError, 'Missing prior work identity'):
            run('v3', gap, b, rechecks=[proof])
        result = run('v3', gap, rechecks=[proof])
        self.assertEqual(result['comparison']['fixed'], [proof])

    def test_input_numbers_are_local_components_are_not(self):
        for gap, disputed, renamed, moved in product((False, True), repeat=4):
            with self.subTest(gap=gap, disputed=disputed, renamed=renamed, moved=moved):
                a, b = pair()
                first = run('v1', None, a)
                proof = check(first['items'][0])
                prior = run('v2', first) if gap else first
                entry, = b['profile']['entries']
                if renamed:
                    b.update(paths=['E7'])
                    entry.update(key='E7', path='E7', source='worker.py:22')
                if moved:
                    entry['component'] = 'other worker'
                if disputed:
                    b = open_check(id=b['id'], basis=b['basis'], profile=b['profile'], paths=b['paths'],
                                   source=b['source'], withheldWorkVersion=handoff.WORK_VERSION, reportedStatus='FAIL',
                                   withheldWork=handoff.same_work(b)[2],
                                   withheldEffect=fingerprint(handoff.effect_identity(b)))
                if moved:
                    result = run('v3', prior, b, rechecks=[proof])
                    self.assertEqual(result['comparison']['fixed'], [proof])
                else:
                    with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                        run('v3', prior, b, rechecks=[proof])

    def test_alias_on_the_same_path_is_not_a_second_action(self):
        a, b = pair()
        for name in ('Worker', 'publish one event'):
            other = dict(b, target=name, acceptance='one event on a second retry')
            for rows in ((a, other), (other, a)):
                board = run('v1', None, *rows)
                self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
                group, = board['handoffReviews']
                reviewed = run('v1', board, *rows, merges=[confirmed(group)])
                item, = reviewed['items']
                self.assertTrue(item['readyForHandoff'])
                self.assertEqual({r['acceptance'] for r in item['evidence']},
                                 {a['acceptance'], other['acceptance']})

    def test_older_suspended_alias_needs_reexport(self):
        a, b = pair()
        suspended = open_check(key=a['key'], withheldWorkVersion=2, reportedStatus='FAIL',
                               withheldWork='a' * 64, withheldEffect='b' * 64)
        board = run('v1', None, suspended, dict(b, target='another label'))
        item, = board['items']
        self.assertFalse(item['readyForHandoff'])
        self.assertEqual(board['handoffReviews'][0]['kind'], 'legacy')
        self.assertTrue(run('v2', board, b)['items'][0]['readyForHandoff'])

    def test_portable_positions_follow_the_drift_address(self):
        for src, dest in (('commands.json#/0', 'commands.json#/1'),
                          ('src/α:4', 'src/α:8'), ('commands.json#/0', 'commands.json#/0')):
            for gap in (True, False):
                a, b = pair()
                a['profile']['entries'][0]['source'] = src
                first = run('v1', None, a)
                prior = run('v2', first) if gap else first
                b.update(paths=['E7'])
                b['profile']['entries'][0].update(key='E7', path='E7', source=dest)
                proof = check(first['items'][0])
                with self.subTest(src=src, dest=dest, gap=gap):
                    with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                        run('v3', prior, b, rechecks=[proof])
                    b['profile']['entries'][0]['component'] = 'other worker'
                    self.assertEqual(run('v3', prior, b, rechecks=[proof])['comparison']['fixed'], [proof])

    def test_ordinary_question_on_the_same_input_blocks_handoff_and_acceptance(self):
        for status in ('PARTIAL', 'UNKNOWN'):
            a, _ = pair()
            before = run('v1', None, a)
            proof = check(before['items'][0])
            question = open_check(target='publish elsewhere', status=status, profile=a['profile'])
            self.assertFalse(run('v1', None, question, a)['items'][0]['readyForHandoff'])
            with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                run('v3', before, question, rechecks=[proof])
            gap = run('v2', before)
            missing, = gap['history']['absent']
            missing['subjects'] = [s for s in missing['subjects'] if s[0]!='mapped']
            with self.assertRaisesRegex(ValueError, 'conflicts with acceptance'):
                run('v3', gap, question, rechecks=[proof])
            entry, = a['profile']['entries']
            unrelated = dict(question, paths=['E6'], profile=dict(entries=[
                dict(entry, component='other', key='E6', path='E6')]))
            self.assertTrue(run('v1', None, unrelated, a)['items'][0]['readyForHandoff'])
            self.assertEqual(run('v3', before, unrelated, rechecks=[proof])['comparison']['fixed'], [proof])
