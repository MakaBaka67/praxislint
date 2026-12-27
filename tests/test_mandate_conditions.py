"""A second reconciliation must still account for the original conditions."""
import unittest

from program import program
from test_mandates import DONE, BASE, reconcile
from test_waves import plan


class MandateConditions(unittest.TestCase):
    def test_cannot_drop_a_registered_goal_on_a_new_review(self):
        state = program(plan(1))
        saved = program(state, mandates=reconcile(state, DONE))
        for item in (dict(DONE, goals=DONE['goals'][:1]),
                     dict(BASE, status='N/A', result='different role'),
                     dict(BASE, status='SKIPPED', result='defer')):
            with self.subTest(item=item), self.assertRaises(ValueError):
                program(saved, mandates=reconcile(saved, item))
        for status in ('SKIPPED','N/A'):
            item = dict(BASE, status=status, result='deployment role differs', goals=DONE['goals'])
            held = program(saved, mandates=reconcile(saved, item))
            with self.assertRaises(ValueError):
                program(held, mandates=reconcile(held, dict(DONE, goals=['new goal'])))
        new = dict(DONE, goals=[*reversed(DONE['goals']), 'confirm stop'])
        updated = program(saved, mandates=reconcile(saved, new))
        self.assertEqual(updated['mandates']['items'][0]['goals'], new['goals'])

    def test_unstarted_conditions_carry_into_the_first_reconciliation(self):
        mapping = plan(1)
        goals = ['parse', 'stop on error']
        initial = dict(revision=mapping['audit']['revision'], items=[dict(BASE, goals=goals)])
        state = program(mapping, mandates=initial)
        with self.assertRaisesRegex(ValueError, 'registered goals'):
            program(state, mandates=reconcile(state, dict(DONE, goals=['parse'])))
        with self.assertRaises(ValueError):
            program(mapping, mandates=dict(initial, items=[dict(BASE, goals=[])]))
        final = program(state, mandates=reconcile(state, dict(DONE, goals=goals)))
        item, = program(final, report=True)['mandates']['items']
        self.assertEqual((item['goals'], item['origin']), (goals, 'initial'))
