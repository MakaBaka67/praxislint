"""Owner decisions bind a particular object and evidence, including across old snapshots."""
from copy import deepcopy
import unittest

import backlog
import continuity
from discovery import fingerprint
from test_backlog import decision, project, report
from test_backlog_p4 import custom, reviewed, run
from test_continuity import apply, plan


def finding(component='sender', **changes):
    entry = dict(key='E2', path='E2', label='publish', operation='send', source='route.py:8')
    if component:
        entry['component'] = component
    return dict(custom(profile=dict(entries=[entry]), level='project', profileSource='guide.md:9'), **changes)


def consent(item, status='accepted-risk', **extra):
    return decision(item['key'], status=status, scope=item['ownerScope'], compensation='retry monitor', **extra)


class OwnerBinding(unittest.TestCase):
    def setUp(self):
        self.row = finding()
        self.base = run('v1', None, self.row)
        self.item = self.base['items'][0]

    def approve(self, row, status='accepted-risk'):
        item, = run('v1', None, row)['items']
        d = consent(item, status)
        first = run('v1', None, row, decisions=[d])
        self.assertEqual(first['items'][0]['lane'], status)
        return d, first

    def assertReview(self, result):
        item, = result['items']
        self.assertEqual(item['lane'], 'review')
        self.assertEqual(item['decisionContent'], 'unmatched')
        self.assertTrue(item['reviewReasons'])

    def test_original_file_and_previous_can_never_approve_other_component(self):
        for state in ('accepted-risk', 'deferred', 'accepted', 'rejected'):
            with self.subTest(state=state):
                d, first = self.approve(self.row, state)
                other = finding('archiver')
                for prior in (None, first):
                    changed = run('v1', prior, other, decisions=[d])
                    self.assertReview(changed)
                    self.assertReview(run('v2', changed, other, decisions=[d]))
                view = plan(first, other, decisions=[d])
                self.assertEqual(view['prior']['P1']['evidence'][0]['entries'][0]['component'], 'sender')
                self.assertEqual(view['jobs'][0]['evidence'][0]['entries'][0]['component'], 'archiver')
                self.assertNotIn('ownerScope', str(view))
                self.assertReview(apply(first, other, decisions=[d], choices=['P1']))

    def test_two_components_with_identical_effect_do_not_share_one_card(self):
        other = finding('archiver')
        other['paths'] = ['E5']
        other['profile']['entries'][0].update(key='E5', path='E5')
        pair = run('v1', None, self.row, other)
        self.assertEqual(pair, run('v1', None, other, self.row))
        self.assertEqual(len(pair['items']), 2)
        d = consent(pair['items'][0])
        approved = run('v1', None, self.row, other, decisions=[d])
        self.assertEqual({i['lane'] for i in approved['items']}, {'proposed', 'accepted-risk'})
        self.assertEqual(len(run('v1', None, self.row, deepcopy(self.row))['items']), 1)
        d, first = self.approve(self.row)
        split = run('v2', first, self.row, other, decisions=[d])
        self.assertTrue(all(i['lane']=='proposed' for i in split['items']))
        self.assertEqual(split['unmatched'], [d['key']])
        self.assertIn(d['key'], [x['key'] for x in split['history']['absent']])
        self.assertReview(run('v3', split, self.row, decisions=[d]))

    def test_changed_basis_or_source_requires_new_approval(self):
        d, first = self.approve(self.row)
        for changes in (dict(source='other.py:42'), dict(profileSource='other.md:9'),
                        dict(basis=dict(self.row['basis'], promise='one write per team')),
                        dict(basis=dict(self.row['basis'], at='guide-v2.md:9'))):
            with self.subTest(changes=changes):
                row = finding(**changes)
                self.assertReview(run('v2', first, row, decisions=[d]))
                self.assertReview(apply(first, row, choices=['P1'], decisions=[d]))
        different_catalog = dict(report(self.row), digest='updated')
        self.assertReview(backlog.build(different_catalog, project(decisions=[d]), first))

    def test_line_and_inventory_moves_preserve_real_connection(self):
        d, first = self.approve(self.row, 'deferred')
        moved = finding(source='worker.py:99', profileSource='guide.md:88', paths=['E44'],
                        basis=dict(self.row['basis'], at='contract.md:25'))
        moved['profile']['entries'][0].update(key='E44', path='E44', source='route.py:80')
        for result in (run('v2', first, moved, decisions=[d]),
                       apply(first, moved, choices=['P1'], decisions=[d])):
            item, = result['items']
            self.assertEqual((item['key'], item['lane']), (d['key'], 'deferred'))
            self.assertEqual(item['ownerScope'], self.item['ownerScope'])
            self.assertFalse(item['reviewReasons'])

    def test_obligation_address_move_needs_independent_alignment(self):
        row = reviewed(profile=self.row['profile'], level='must',
                       obligation=dict(id='DEV-001', promise='one event', source='terms.md:7'))
        d, first = self.approve(row)
        moved = dict(row, obligation=dict(row['obligation'], source='terms.md:12'))
        self.assertReview(run('v2', first, moved, decisions=[d]))
        same = apply(first, moved, choices=['P1'], decisions=[d])
        self.assertEqual(same['items'][0]['lane'], 'accepted-risk')
        self.assertEqual(apply(same, moved, decisions=[d])['items'][0]['lane'], 'accepted-risk')
        old = deepcopy(row)
        del old['obligation']
        for changed in (old, dict(moved, obligation=dict(moved['obligation'], promise='two events')),
                        dict(moved, obligation=dict(moved['obligation'], source='policy.md:12')),
                        dict(moved, level='should'), dict(moved, source='other.py:42')):
            self.assertReview(apply(first, changed, choices=['P1'], decisions=[d]))

    def test_legacy_snapshot_needs_identifiable_evidence_for_migration(self):
        d = decision(self.item['key'])
        self.assertReview(run('v1', None, self.row, decisions=[d]))
        old = deepcopy(self.base)
        item, = old['items']
        item.pop('ownerScope', None)
        # Previous format bound only the listed work and the local contract.
        row, = item['evidence']
        values = [row.get(k) for k in 'backlogKey category priority title cause consequence fix acceptance rootCause basis'.split()]
        values[-1] = dict(values[-1], at='contract.md')
        original = fingerprint([fingerprint(values)])
        item.update(content=original, decision=d, decisionContent=original, lane='deferred',
                    lastDecision=dict(key=fingerprint(d), content=original))
        self.assertEqual(run('v2', old, self.row, decisions=[d])['items'][0]['lane'], 'deferred')
        self.assertReview(run('v2', old, finding('archiver'), decisions=[d]))
        inherited = dict(old, comparison=dict(old['comparison'], previous='v0'),
                         items=[dict(item, change='unchanged')])
        self.assertReview(run('v2', inherited, self.row, decisions=[d]))
        del row['profile']['entries'][0]['component']
        for current in (self.row, finding(None)):
            self.assertReview(run('v2', old, current, decisions=[d]))
        self.assertIsNone(run('v1', None, finding(None))['items'][0]['ownerScope'])
        view = plan(old, finding(None))
        self.assertEqual(view['reserved'], [])
        self.assertTrue(view['jobs'][0]['evidence'][0]['identityIncomplete'])

    def test_matched_legacy_packet_recovers_visible_components_only_from_original_checks(self):
        d, first = self.approve(self.row)
        middle = apply(first, self.row, decisions=[d])
        record = middle['matches']['records'][d['key']]
        del record['evidence'][0]['entries'][0]['component']
        middle['matchDigest'] = continuity.sealed(middle)
        untouched = deepcopy(middle)
        view = plan(middle, finding('archiver'))
        self.assertEqual(view['prior']['P1']['evidence'][0]['entries'][0]['component'], 'sender')
        self.assertEqual(middle, untouched)

    def test_unmatched_decision_cannot_resurface_after_ownerless_snapshot(self):
        d, _ = self.approve(self.row)
        absent = run('v1', None, decisions=[d])
        current = run('v2', absent, self.row)
        self.assertReview(run('v3', current, self.row, decisions=[d]))

    def test_explicit_scope_and_unambiguous_inputs_required(self):
        d, first = self.approve(self.row)
        for value in (None, [], 'unknown', 'x' * 64):
            with self.assertRaises(ValueError):
                run('v2', first, self.row, decisions=[dict(d, scope=value)])
        duplicate = finding()
        duplicate['paths'] = ['E3']
        duplicate['profile']['entries'][0].update(key='E3', path='E3')
        combined = run('v2', first, self.row, duplicate, decisions=[d])
        self.assertIsNone(combined['items'][0]['ownerScope'])
        self.assertReview(combined)
        for render in (backlog.brief, backlog.markdown, backlog.html):
            self.assertIn('Решение требует пересмотра', render(combined))

    def test_merged_decision_does_not_authorize_changed_secondary_member(self):
        first = reviewed(profile=self.row['profile'])
        a, b = [i['key'] for i in run('v1', None, first, self.row)['items']]
        groups = [{'into':a, 'from':[b], 'reason':'common retry guard'}]
        merged = run('v1', None, first, self.row, merges=groups)
        d = consent(merged['items'][0])
        active = run('v1', None, first, self.row, merges=groups, decisions=[d])
        self.assertEqual(active['items'][0]['lane'], 'accepted-risk')
        for i in range(2):
            rows = deepcopy([first, self.row])
            rows[i]['profile'] = finding('archiver')['profile']
            self.assertReview(run('v2', active, *rows, merges=groups, decisions=[d]))

    def test_replay_and_gaps_never_restore_an_old_decision(self):
        d, first = self.approve(self.row)
        same = run('v2', first, self.row)
        self.assertEqual(run('v3', same, self.row, decisions=[d])['items'][0]['lane'], 'accepted-risk')
        for config in ([], [d], [dict(d, reason='unreviewed change')]):
            changed = run('v2', first, finding('archiver'), decisions=config)
            self.assertReview(run('v3', changed, self.row, decisions=[d]))
        newer = dict(d, reason='new owner review')
        updated = run('v2', first, self.row, decisions=[newer])
        self.assertEqual(updated['items'][0]['lane'], 'accepted-risk')
        for prev in (updated, run('v3', updated, self.row)):
            self.assertReview(run('v4', prev, self.row, decisions=[d]))
            self.assertReview(apply(prev, self.row, decisions=[d]))
        switched = run('v2', first, finding('archiver'), decisions=[d])
        renewed = consent(switched['items'][0], reason='reviewed new component')
        fresh = run('v3', switched, finding('archiver'), decisions=[renewed])
        self.assertEqual(fresh['items'][0]['lane'], 'accepted-risk')
        self.assertReview(run('v4', fresh, self.row, decisions=[d]))
