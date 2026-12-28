"""Intersecting conditions are holds even when one observation becomes a question."""
import json
import unittest

import backlog
import brief
from program import program
from test_backlog_p4 import run
from test_clarification import custom, verify
from test_contract_path import action
from test_handoff import confirmed
from test_late_causes import PROMISE
from test_program import answer
from test_waves import plan
from test_work_identity import pair


PROJECT = dict(id='overlap')


class Intersections(unittest.TestCase):
    def test_outstanding_sibling(self):
        for shared in (False, True):
            for conflict in (False, True):
                with self.subTest(shared=shared, conflict=conflict):
                    state = program(plan(1), width=8, project=PROJECT, critical=['E1'])
                    other = custom(**dict(action(), id='project/boundary'))
                    while state['jobs']:
                        replies = []
                        for job in state['jobs']:
                            reply = answer(job)
                            if job['intent'] == 'independent' and not state['history']:
                                reply = dict(token=job['token'], unavailable='busy')
                            elif job['intent'] == 'trace':
                                reply['subjects'][0]['checks'] = [action(), other]
                            elif job['role'] == 'trace':
                                reply['subjects'] = []
                            elif job['role'] == 'verify':
                                reply = verify(job)
                                if not shared:
                                    for item in reply['verdicts']:
                                        item.pop('rootCause', None)
                            replies.append(reply)
                        state = program(state, replies)
                    before = backlog.build(program(state, report=True), PROJECT)
                    self.assertEqual(len(before['items']), 2)
                    self.assertFalse(any(i['readyForHandoff'] for i in before['items']))
                    state = program(state, retry=True)
                    job, = state['jobs']
                    reply = answer(job)
                    subject, = reply['subjects']
                    if conflict:
                        subject['checks'] = [dict(id='DEV-001', status='PASS', source='control.py:4')]
                    else:
                        subject.update(obligations=[PROMISE], checks=[])
                    after = program(program(state, [reply]), report=True)
                    board = backlog.build(after, PROJECT, before)
                    self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
                    self.assertEqual(len(after['causeIndex']), 2)
                    self.assertFalse(board['comparison']['fixed'])

    def test_adjacent_and_overlapping_ranges(self):
        a, b = pair()
        a['source'] = 'lib.py:2-4'
        for address in ('lib.py:3–4, lib.py:2', 'lib.py:2–3; lib.py:3-4',
                        'lib.py:2–4 · lib.py:3', 'lib.py:2–4, lib.py:4'):
            with self.subTest(address=address):
                board = run('x', None, a, dict(b, source=address))
                self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
        subset = run('x', None, a, dict(b, source='lib.py:2, lib.py:4'))
        self.assertFalse(any(i['readyForHandoff'] for i in subset['items']))
        separate = run('x', None, a, dict(b, source='lib.py:1, lib.py:5'))
        self.assertTrue(all(i['readyForHandoff'] for i in separate['items']))

    def test_same_review_new_merge_token(self):
        a, b = pair()
        old = run('v1', None, a, b)
        x, y = [dict(row, source='worker.py:57') for row in (a, b)]
        new = run('v2', old, x, y)
        self.assertEqual({i['change'] for i in new['items']}, {'unchanged'})
        with self.assertRaises(ValueError):
            run('v2', old, x, y, merges=[confirmed(old['handoffReviews'][0])])

    def test_critical_whitespace_survives_the_human_views(self):
        notes=json.loads((brief.pl.ROOT/'examples/brief.json').read_text())
        sample='before [red blue] after [red\nblue]'
        notes['tasks'][0]['acceptance']=sample
        data=brief.build(notes)
        self.assertNotEqual(backlog.literal(sample), backlog.literal(sample.replace('\n',' ')))
        self.assertNotEqual(backlog.literal(sample), backlog.literal(sample.replace('\n',r'\n')))
        self.assertIn(r'red\nblue',brief.markdown(data))
        self.assertIn(sample, brief.html(data))
        self.assertIn('p{white-space:pre-wrap',brief.html(data))

    def test_shared_source_does_not_change_filename(self):
        import expected
        state = dict(jobs=[dict(token='one',role='trace',intent='trace')])
        def project(at):
            item = dict(ids=['DEV-001'],status='PASS',source=at,shared='visible status')
            packet = dict(replies=[dict(token='one',subjects=[dict(checks=[item])])])
            return expected.solo(state, packet)[0]['subjects'][0]['checks'][0]['source']
        for name in ('check.py:4',' check.py:4'):
            self.assertEqual(project(name), name+' · visible status')

    def test_distinct_repairs_keep_their_own_check(self):
        import audit_view
        from test_audit_view import finding, fixture
        report=fixture()
        report['checks']=[dict(finding(),key='F1.1',fix='first edit',acceptance='first test'),
                          dict(finding(),key='F1.2',fix='second edit',acceptance='second test')]
        page=audit_view.render(report)
        self.assertLess(page.index('first edit'),page.index('first test'))
        self.assertLess(page.index('first test'),page.index('second edit'))
        self.assertLess(page.index('second edit'),page.index('second test'))

    def test_later_bound_observation_does_not_borrow_or_lose_its_verdict(self):
        state = program(plan(1),width=8,critical=['E1'])
        replies=[]
        for job in state['jobs']:
            reply=answer(job)
            if job['intent']=='independent':
                reply['subjects'][0].update(obligations=[PROMISE])
            replies.append(reply)
        report=program(program(state,replies),report=True)
        old,bound=sorted(report['checks'],key=lambda row:bool(row.get('obligation')))
        self.assertIn('pendingObligations',old)
        self.assertNotIn('pendingObligations',bound)
        self.assertEqual(old['status'],'UNKNOWN')
        self.assertEqual(bound['obligation'],PROMISE)

    def test_legacy_export_cannot_release_a_related_task(self):
        from test_handoff import open_check
        first, other = pair()
        for reason in (dict(relatedChecks=['F9.1']), dict(pendingObligations=[PROMISE])):
            question = open_check(reportedStatus='FAIL', **reason)
            result = run('v1',None,question,other)
            item, = result['items']
            self.assertFalse(item['readyForHandoff'])
            self.assertTrue(item['reviewRefs'])
            self.assertTrue(item['handoffBlockers'])
            self.assertFalse(any(r.get('mergeToken') for r in result['handoffReviews']))
            alias = run('v1',None,question,dict(other,target='formatter'))
            self.assertFalse(alias['items'][0]['readyForHandoff'])
            entry, = other['profile']['entries']
            independent = dict(other, target='formatter', paths=['E3'], profile=dict(
                entries=[dict(entry, path='E3', key='E3', label='format')]))
            separate = run('v1',None,question,independent)
            self.assertTrue(separate['items'][0]['readyForHandoff'])


class AdditionalEvidence(unittest.TestCase):
    def test_review_all_connected_citations_without_auto_merge(self):
        from itertools import permutations
        a, b = pair()
        a.update(source='worker.py:3-5')
        b.update(source='worker.py:5, cases.py:8', acceptance='verify cancellations too')
        for rows in permutations([a,b]):
            board = run('v1', None, *rows)
            self.assertEqual(len(board['items']),2)
            self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
            review, = board['handoffReviews']
            merged = run('v1', board, *rows, merges=[confirmed(review)])
            card, = merged['items']
            self.assertTrue(card['readyForHandoff'])
            self.assertEqual({r['acceptance'] for r in card['evidence']},{a['acceptance'],b['acceptance']})
        for extra in (dict(source='worker.py:6, cases.py:8'), dict(fix='another implementation')):
            self.assertTrue(all(i['readyForHandoff'] for i in run('v1',None,a,dict(b,**extra))['items']))

    def test_overlapping_evidence_cannot_close_open_work(self):
        import handoff
        from discovery import fingerprint
        from test_backlog_p4 import check
        from test_handoff import open_check
        a,b = pair()
        a['source']='worker.py:3-5'
        b.update(source='cases.py:44, worker.py:3-5', consequence='more detail',cause='another view')
        q = open_check(id=b['id'],basis=b['basis'],profile=b['profile'],source=b['source'],
                       reportedStatus='FAIL',withheldWorkVersion=handoff.WORK_VERSION,
                       withheldWork=handoff.same_work(b)[2],
                       withheldEffect=fingerprint(handoff.effect_identity(b)))
        self.assertFalse(run('v1',None,a,q)['items'][0]['readyForHandoff'])
        start = run('v1', None, a)
        proof=check(start['items'][0])
        gap=run('v2',start)
        for prior in (start,gap):
            for row in (b,q):
                with self.assertRaisesRegex(ValueError,'conflicts with acceptance'):
                    run('v3',prior,row,rechecks=[proof])
        gap['history']['absent'][0]['subjects']=[s for s in gap['history']['absent'][0]['subjects']
                                                 if s[:2]!=['remedy','extent']]
        with self.assertRaisesRegex(ValueError,'prior|acceptance'):
            run('v3',gap,b,rechecks=[proof])

    def test_explanation_does_not_erase_a_valid_site(self):
        import handoff
        from test_backlog_p4 import check
        from test_handoff import open_check
        from discovery import fingerprint
        a,b = pair()
        a['source']='worker.py:30'
        prior=run('v1',None,a)
        proof=check(prior['items'][0])
        for suffix in (' at 08:30 - 09:30', ' at 08:30 – 09:30', ' - 2 attempts', ''):
            for sep in (', ', ',\u00a0', ';\n ', ' · '):
                b.update(source='checks.py:1'+sep+a['source']+suffix,consequence='another symptom')
                with self.subTest(source=b['source']):
                    board=run('v1',None,a,b)
                    self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
                    with self.assertRaisesRegex(ValueError,'conflicts with acceptance'):
                        run('v3',prior,b,rechecks=[proof])
        # A prior reader lost one of these two locations from its digest.
        b['source']='checks.py:1, worker.py:30 at 08:30 - 09:30'
        old=open_check(id=b['id'],basis=b['basis'],profile=b['profile'],source=b['source'],
                       reportedStatus='FAIL',withheldWorkVersion=3,
                       withheldWork=handoff.same_work(dict(b,source='checks.py:1'))[2],
                       withheldEffect=fingerprint(handoff.effect_identity(b)))
        self.assertFalse(run('v1',None,a,old)['items'][0]['readyForHandoff'])

    def test_prose_is_not_shared_implementation_evidence(self):
        from test_backlog_p4 import check
        a,b = pair()
        a.update(source='worker.py:30 failed at 9:15, 11:45 UTC')
        b.update(source='preview.py:30 failed at 10:15, 11:45 UTC',consequence='no preview')
        self.assertTrue(all(i['readyForHandoff'] for i in run('v1',None,a,b)['items']))
        prior = run('v1',None,a)
        proof=check(prior['items'][0])
        self.assertEqual(run('v3',prior,b,rechecks=[proof])['comparison']['fixed'],[proof])

    def test_gap_from_old_parser_does_not_disprove_a_disputed_remedy(self):
        import handoff
        from discovery import fingerprint
        from test_backlog_p4 import check
        from test_handoff import open_check
        a,b = pair()
        a['source']='checks.py:1, worker.py:30 after 08:10 - 09:40'
        b.update(source=a['source'], consequence='second impact')
        prior = run('v1',None,a)
        gap = run('v2',prior)
        proof = check(prior['items'][0])
        for s in gap['history']['absent'][0]['subjects']:
            if s[:2]==['remedy','address']:
                s[4]=handoff.same_work(dict(a,source='checks.py:1'))[2]
        q=open_check(id=b['id'],basis=b['basis'],profile=b['profile'],source=b['source'],
                     reportedStatus='FAIL',withheldWorkVersion=handoff.WORK_VERSION,
                     withheldWork=handoff.same_work(b)[2],
                     withheldEffect=fingerprint(handoff.effect_identity(b)))
        with self.assertRaisesRegex(ValueError,'conflicts with acceptance'):
            run('v3',gap,q,rechecks=[proof])
