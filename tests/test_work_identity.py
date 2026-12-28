"""Check the work being handed off independently from the catalog key."""
import unittest

from test_backlog_p4 import custom, reviewed, run
from test_handoff import confirmed


def pair():
    a = reviewed(key='F2.1')
    b = custom(key='F2.2', target=a['target'], consequence=a['consequence'])
    for item in (a, b):
        del item['rootCause']
    return a, b


class WorkIdentity(unittest.TestCase):
    def test_two_rules_one_change_need_a_single_review(self):
        a, b = pair()
        data = run('v1', None, a, b)
        self.assertEqual(len(data['items']), 2)
        self.assertFalse(any(i['readyForHandoff'] for i in data['items']))
        group, = data['handoffReviews']
        self.assertEqual(group['kind'], 'work')
        self.assertEqual({m['key'] for m in group['members']}, {i['key'] for i in data['items']})
        for item in data['items']:
            self.assertIn(group['ref'], item['reviewRefs'])
            self.assertTrue(item['handoffBlockers'])
        merge = confirmed(group)
        joined = run('v1', data, b, a, merges=[merge])
        card, = joined['items']
        self.assertTrue(card['readyForHandoff'])
        self.assertEqual({i['id'] for i in card['evidence']}, {a['id'], b['id']})
        with self.assertRaises(ValueError):
            run('v1', data, a, dict(b, fix='separate change'), merges=[merge])

    def test_root_labels_are_not_permission_to_repeat_identical_work(self):
        a, b = pair()
        label = dict(boundary='store', mechanism='retry')
        a['rootCause'] = label
        for root in (None, label, dict(label, boundary='another label')):
            right = dict(b, rootCause=root) if root else b
            data = run('v1', None, a, right)
            self.assertFalse(any(i['readyForHandoff'] for i in data['items']))
            self.assertEqual(len(data['handoffReviews']), 1)

    def test_distinct_changes_and_benign_repetition(self):
        a, b = pair()
        for field in ('fix', 'source', 'target', 'cause', 'consequence', 'acceptance'):
            with self.subTest(field=field):
                data = run('v1', None, a, dict(b, **{field:'other.py:5'}))
                self.assertEqual(len(data['items']), 2)
                distinct = field in ('fix', 'source', 'target')
                self.assertEqual([i['readyForHandoff'] for i in data['items']], [distinct, distinct])
        card, = run('v1', None, a, dict(a, key='F7.1'))['items']
        self.assertTrue(card['readyForHandoff'])
        self.assertEqual(len(card['evidence']), 2)

    def test_same_locations_in_another_order_are_still_one_change(self):
        import backlog
        a, b = pair()
        a['source'] = 'lib + reader.py:2-4, guide.md:8'
        b['source'] = 'guide.md:8; lib + reader.py:2–4'
        data = run('v1', None, a, b)
        group, = data['handoffReviews']
        for render in (backlog.markdown, backlog.html, backlog.brief):
            output = render(data)
            self.assertIn(group['ref'], output)
            self.assertIn('Повтор правки', output)
        b['profile']['entries'][0]['component'] = 'separate adapter'
        other = run('v1', None, a, b)
        self.assertTrue(all(i['readyForHandoff'] for i in other['items']))
