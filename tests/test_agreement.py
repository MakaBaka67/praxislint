"""Independent observations, including negative and ambiguous judgments."""
import unittest

from benchmark.agreement import compare


def mark(key, verdict='supported', minimal=True, testable=True):
    return dict(id=key, verdict=verdict, quality=dict(minimal=minimal, testable=testable))


class Agreement(unittest.TestCase):
    criteria = ['minimal', 'testable']

    def test_match_by_identity_and_not_by_position(self):
        ids = list('abcde')
        first = [mark('a'), mark('b'), mark('c', minimal=False),
                 mark('d', 'uncertain'), mark('e', testable=False)]
        second = [mark('e', minimal=False), mark('d', 'rejected'),
                  mark('c'), mark('b', testable=False), mark('a')]
        result = compare(ids, self.criteria, first, second)
        self.assertEqual(result['paired'], 5)
        self.assertEqual(result['exact'], 1)
        self.assertEqual(result['complete'], dict(both=1, either=3, primaryOnly=1,
                                                 secondaryOnly=1, neither=2, overlap=1/3))
        verdict = result['criteria']['verdict']
        self.assertEqual(verdict['overlap'], 1)
        self.assertEqual(verdict['different'], ['d'])
        self.assertEqual(result['criteria']['minimal']['different'], ['c','e'])
        self.assertEqual(result['criteria']['testable']['different'], ['b','e'])

    def test_empty_or_no_support(self):
        for ids in ([], ['a']):
            rows = [mark(k, 'uncertain', False, False) for k in ids]
            result = compare(ids, self.criteria, rows, rows)
            self.assertEqual(result['exact'], len(ids))
            self.assertIsNone(result['complete']['overlap'])
            self.assertIsNone(result['criteria']['minimal']['overlap'])

    def test_no_shrinking_denominator(self):
        rows = [mark('a')]
        for bad in ([], rows * 2, [mark('b')], [mark('a ')], [mark('a', 'ok')],
                    [mark('a', minimal=1)], [dict(mark('a'), quality={})],
                    [dict(mark('a'), extra=True)], [dict(mark('a'), id=1)]):
            for pair in ((bad, rows), (rows, bad), (bad, bad)):
                with self.subTest(pair=pair), self.assertRaises(ValueError):
                    compare(['a'], self.criteria, *pair)

    def test_invalid_scope_even_without_grades(self):
        for ids, names in [([], []), ([], ['verdict']), ([], ['foo','foo']),
                           ([], [' foo']), (['a','a'], self.criteria)]:
            with self.assertRaises(ValueError):
                compare(ids, names, [], [])
