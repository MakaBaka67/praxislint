"""Synthetic project contracts, readiness and acceptance across audit snapshots."""
import json
import unittest

import backlog
from test_backlog import decision, project, report, risk


def reviewed(**kwargs):
    return dict(risk(challenge=True, decision='confirmed', verification='trace:9',
                     counterexample='no upstream guard', quality=dict(supported=True, minimal=True,
                     testable=True, priority=True, rule=True),
                     rootCause=dict(boundary='queue', mechanism='unguarded retry')), **kwargs)


def custom(**kwargs):
    return dict(reviewed(id='project/write-once', target='writer',
                         basis=dict(promise='one write per id', at='contract.md:9'),
                         consequence='duplicate write'), **kwargs)


def check(item, revision='v3'):
    return dict(key=item['key'], content=item['content'], revision=revision,
                checks=[dict(result='PASS', acceptance='one event', observed='one event on retry',
                             source='test-log:8')])


def run(revision, previous, *rows, **config):
    result = backlog.build(dict(report(*rows), revision=revision), project(**config), previous)
    return json.loads(json.dumps(result))


class BacklogP4(unittest.TestCase):
    def test_semantic_grouping_never_merges_by_itself(self):
        separate = reviewed(id='API-003', fix='guard the independent preview', rootCause=dict(boundary='other', mechanism='unguarded retry'))
        data = run('v1', None, reviewed(), custom(), separate)
        self.assertEqual(len(data['items']), 3)
        group, = data['rootCauseGroups']
        self.assertEqual(len(group['keys']), 2)
        for item in data['items']:
            self.assertEqual(item['readyForHandoff'],item['key'] not in group['keys'])
            self.assertEqual(item['lane'],'proposed')
        self.assertFalse(run('v1', None, risk(), risk(id='API-003'))['rootCauseGroups'])
        for render in (backlog.brief, backlog.markdown, backlog.html):
            view = render(data)
            self.assertIn('unguarded retry', view)
            self.assertIn('Готова к передаче', view)
            if render != backlog.brief:
                self.assertIn('one write per id', view)
                self.assertIn('no upstream guard', view)

        a, b = group['keys']
        merged = run('v2', data, reviewed(), custom(),
                     merges=[{'into': a, 'from': [b], 'reason': 'one guard'}])
        item, = merged['items']
        self.assertTrue(item['readyForHandoff'])
        self.assertEqual(len(item['evidence']), 2)
        self.assertFalse(merged['rootCauseGroups'])
        proof = check(item)
        with self.assertRaises(ValueError):
            run('v3', merged, rechecks=[proof])
        proof['checks'].append(dict(proof['checks'][0], backlogKey=b, source='second trace'))
        self.assertTrue(run('v3', merged, rechecks=[proof])['comparison']['fixed'])

    def test_question_blocks_handoff_but_does_not_change_owner_decision(self):
        first = run('v1', None, reviewed())
        owner = decision(first['items'][0], status='accepted')
        question = dict(id='API-002', scope='operation', target='other', paths=[], status='UNKNOWN',
                        source='file:2', nextCheck='inspect guard', category='question',
                        rootCause=reviewed()['rootCause'])
        second = run('v2', first, reviewed(), question, decisions=[owner])
        self.assertEqual(second['rootCauseGroups'][0]['questions'], [0])
        item, = second['items']
        self.assertFalse(item['readyForHandoff'])
        self.assertEqual(item['lane'], 'accepted')
        self.assertFalse(run('v1', None, risk())['items'][0]['readyForHandoff'])

    def test_missing_or_invalid_quality_fails_closed(self):
        for row in (custom(challenge=False), custom(basis={}), custom(category='recommendation'),
                    reviewed(challenge=1), reviewed(counterexample=''), reviewed(verification=''),
                    reviewed(rootCause=dict(boundary='', mechanism='m')), reviewed(decision='pending'),
                    reviewed(quality={}), custom(quality=dict(custom()['quality'], rule=1))):
            with self.subTest(row=row), self.assertRaises(ValueError):
                run('v1', None, row)

    def test_real_return_requires_acceptance_and_unchanged_identity(self):
        first = run('v1', None, reviewed())
        item, = first['items']
        missing = run('v2', first)
        absent = run('v3', missing)
        self.assertEqual(absent['comparison']['notObserved'], missing['comparison']['notObserved'])
        self.assertFalse(absent['comparison']['fixed'])
        self.assertEqual(run('v4', absent, reviewed())['items'][0]['change'], 'reobserved')
        proof = check(item)
        fixed = run('v3', missing, rechecks=[proof])
        self.assertEqual(fixed['comparison']['fixed'], [proof])
        self.assertFalse(fixed['comparison']['notObserved'])
        gap = run('v4', fixed)
        self.assertFalse(gap['comparison']['fixed'])
        self.assertFalse(run('v5', gap, reviewed(fix='different'))['comparison']['returned'])
        self.assertFalse(run('v3', gap, reviewed())['comparison']['returned'])
        self.assertFalse(run('v1', gap, reviewed())['comparison']['returned'])
        again = run('v5', gap, reviewed(), decisions=[decision(item, status='accepted')])
        self.assertEqual(again['items'][0]['lane'], 'review')
        self.assertEqual(again['items'][0]['change'], 'returned')
        self.assertEqual(again['comparison']['returned'][0]['fixedAt'], 'v3')
        self.assertEqual([e['event'] for e in again['history']['events']], ['fixed', 'returned'])
        for render in (backlog.html, backlog.markdown, backlog.brief):
            self.assertIn('test-log:8', render(fixed))
            self.assertIn('Вернулась после приёмки', render(again))

    def test_prior_approval_cannot_be_reused_after_a_gap_in_decisions_and_findings(self):
        baseline = run('v1', None, reviewed())
        owner = decision(baseline['items'][0], status='accepted')
        accepted = run('v1', baseline, reviewed(), decisions=[owner])
        self.assertEqual(accepted['items'][0]['lane'], 'accepted')
        gap = run('v2', accepted)
        returned = run('v3', gap, reviewed())
        self.assertEqual(returned['items'][0]['lane'], 'proposed')
        restored = run('v3', returned, reviewed(), decisions=[owner])
        self.assertEqual(restored['items'][0]['lane'], 'review')

    def test_stale_conflicting_and_incomplete_proof(self):
        first = run('v1', None, reviewed())
        proof = check(first['items'][0])
        for value in (dict(proof, revision='v2'), dict(proof, content='wrong'), dict(proof, checks=[]),
                      *(dict(proof, checks=[dict(proof['checks'][0], **change)])
                        for change in [dict(result='FAIL'), dict(observed=''), dict(acceptance='other'),
                                       dict(source='')])):
            with self.subTest(value=value), self.assertRaises(ValueError):
                run('v3', first, rechecks=[value])
        with self.assertRaises(ValueError):
            run('v1', first, rechecks=[dict(proof, revision='v1')])
        question = dict(id='DEV-001', scope='operation', target='worker', paths=[], status='PARTIAL',
                        source='file:2', nextCheck='inspect guard', category='question')
        for row in (question, reviewed(), custom()):
            with self.assertRaises(ValueError):
                run('v3', first, row, rechecks=[proof])

    def test_partial_merge_retains_missing_member(self):
        a,b=reviewed(),custom()
        original=run('v0',None,a,b)
        keys={row['evidence'][0]['id']:row['key'] for row in original['items']}
        target,member=keys[a['id']],keys[b['id']]
        groups=[{'into':target,'from':[member],'reason':'common code'}]
        merged=run('v1',None,a,b,merges=groups)
        partial=run('v2',merged,a,merges=groups)
        self.assertEqual([r['key'] for r in partial['comparison']['notObserved']],[member])
        accepted=run('v3',partial,rechecks=[check(partial['items'][0])])
        self.assertEqual([r['key'] for r in accepted['comparison']['notObserved']],[member])
        self.assertEqual([r['key'] for r in accepted['comparison']['fixed']],[target])

    def test_deferred_return_requires_later_confirmation(self):
        initial=run('v1',None,reviewed())
        fixed=run('v3',initial,rechecks=[check(initial['items'][0])])
        question=dict(id='API-002',scope='operation',target='other',paths=[],status='UNKNOWN',
                      source='file:2',nextCheck='inspect',category='question',rootCause=reviewed()['rootCause'])
        pending=run('v4',fixed,reviewed(),question)
        self.assertFalse(pending['comparison']['returned'])
        self.assertFalse(pending['items'][0]['readyForHandoff'])
        repeated=run('v4',pending,reviewed(),question)
        self.assertEqual(repeated['items'][0]['change'],'unchanged')
        for prior in (pending,repeated,run('v5',pending),run('v5',pending,reviewed(),question)):
            confirmed=run('v6',prior,reviewed())
            self.assertEqual(confirmed['items'][0]['change'],'returned')
            self.assertEqual(confirmed['comparison']['returned'][0]['fixedAt'],'v3')
            self.assertFalse(run('v7',confirmed,reviewed())['comparison']['returned'])

    def test_line_move_preserves_contract_and_real_change_does_not(self):
        initial=run('v1',None,custom())
        moved=run('v2',initial,custom(basis=dict(promise='one write per id',at='contract.md:22')))
        self.assertEqual(moved['items'][0]['change'],'unchanged')
        changed=run('v2',initial,custom(basis=dict(promise='one write per user',at='contract.md:9')))
        self.assertEqual(changed['items'][0]['change'],'changed')
