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
                    b = open_check(id=b['id'], basis=b['basis'], profile=b['profile'], withheldWorkVersion=2, reportedStatus='FAIL',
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
