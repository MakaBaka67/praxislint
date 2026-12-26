"""Distinguish operation evidence from automatic inventory coordinates."""
from copy import deepcopy
import unittest

from program import program
from test_waves import plan


class MapPreview(unittest.TestCase):
    def compare(self, m, expected, *, empty=False, excluded=0):
        before = deepcopy(m)
        for mode in ('deep', 'full', 'exhaustive'):
            with self.subTest(mode=mode):
                estimate = program(m, mode=mode, estimate=True)
                self.assertEqual(estimate['unconfirmed'], expected)
                self.assertEqual(estimate['mapReview']['empty'], empty)
                self.assertEqual(estimate['mapReview']['excludedEntries'], excluded)
                for lang in ('guidance', 'guidanceRu'):
                    self.assertIn('unconfirmed', estimate['mapReview'][lang])
                state = program(m, mode=mode)
                self.assertNotIn('unconfirmed', state)
                self.assertNotIn('mapReview', state)
                report = program(state, report=True)
                self.assertEqual(report['unconfirmed'], expected)
                self.assertNotIn('mapReview', report)
        self.assertEqual(m, before)

    def test_inventory_addresses_and_grouped_candidates(self):
        m = plan(3)
        ops = m['audit']['operations']
        ops.pop()
        ops[1].update(entries=['E2', 'E3'], paths=['E3', 'E2', 'other'])
        ops[0].update(source='route.py:1', effect='read', risk='unknown', reason='unknown volume')
        self.compare(m, ['E3', 'E2', 'U2P3'])

    def test_empty_and_fully_excluded(self):
        self.compare(plan(0), [], empty=True)
        m = plan(2)
        m['audit']['operations'] = []
        m['excluded'] = [dict(entries=['E1','E2'], source='route.py:1', reason='examples only')]
        self.compare(m, [], empty=True, excluded=2)

    def test_manual_addition(self):
        m = plan(0)
        m['audit']['operations'].append(dict(component='tool', operation='list',
            entries=[], paths=['list'], source='cmd.py:6', effect='print', risk='low', reason='local read'))
        self.compare(m, [])

    def test_short_modes_unchanged(self):
        for mode in ('quick', 'standard'):
            result = program(plan(1), mode=mode, estimate=True)
            self.assertNotIn('mapReview', result)
            self.assertNotIn('unconfirmed', result)
