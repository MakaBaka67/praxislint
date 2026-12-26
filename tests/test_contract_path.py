"""A question, a catalog check and a local violation are separate observations."""
from copy import deepcopy
import unittest

import audit
import audit_view
import backlog
import evidence_requests
from discovery import fingerprint
from program import program
from test_clarification import custom, verify
from test_flows import operation, respond
from test_program import answer
from test_waves import plan
import flows


def question(**kw):
    return dict(dict(id='project/empty-value',status='UNKNOWN',source='field missing',
                     gapAt='routes.py:4',nextCheck='Does the legacy reader require empty fields?'),**kw)


def action():
    row=custom(id='DEV-001',source='client:4',cause='error suppressed',
               consequence='invalid data accepted',fix='return error',
               acceptance='reject invalid data and accept ordinary input')
    del row['basis']
    return row


def submit(s,checks):
    replies=[]
    for job in s['jobs']:
        reply=answer(job)
        if job['intent']=='trace':
            reply['subjects'][0]['checks']=checks
        replies.append(reply)
    return program(s,replies)


class ContractPath(unittest.TestCase):
    def setUp(self):
        self.project=dict(id='demo')
        self.s=program(plan(1),width=8,project=self.project)
        self.j=next(j for j in self.s['jobs'] if j['intent']=='trace')
        self.ok=answer(self.j)['subjects'][0]['checks'][0]

    def report(self,s):
        return program(s,report=True)

    def test_gap_alone_cannot_start_path_or_answer_scenario(self):
        s=submit(self.s,[question()])
        r=self.report(s)
        self.assertEqual(r['untouched'],['E1'])
        self.assertEqual(r['pathCoverage'][0]['checked'],0)
        self.assertTrue(all(row['status']=='SKIPPED' for row in r['rules']))
        self.assertTrue(any(j['role']=='trace' for j in s['jobs']))
        doc=flows.compile_map(plan(1),[operation(paths=['E1'],traits=[])])
        scenario=next(j for j in program(plan(1),flows=doc,width=8)['jobs'] if j['intent']=='scenario')
        reply=respond(scenario)
        reply['subjects'][0]['checks']=[question()]
        reply['results'][0]['checks'][0]['id']=question()['id']
        with self.assertRaisesRegex(ValueError,'scenario check reference'):
            audit.validate_reply(scenario,reply)

    def test_open_question_keeps_pass_and_survives_handoff(self):
        s=submit(self.s,[self.ok,question()])
        while s['jobs']:
            s=program(s,list(map(answer,s['jobs'])))
        r=self.report(s)
        self.assertEqual([x['status'] for x in r['checks'][:2]],['PASS','UNKNOWN'])
        self.assertEqual(r['pathCoverage'][0]['checked'],1)
        data=backlog.build(r,self.project)
        self.assertFalse(data['items'])
        self.assertEqual(data['questions'][0]['id'],question()['id'])
        for view in (audit_view.render(r),backlog.markdown(data),backlog.html(data),
                     evidence_requests.markdown(evidence_requests.build(data))):
            self.assertIn(question()['nextCheck'],view)
            self.assertIn('routes.py:4',view)

    def test_open_question_cannot_assert_or_override_a_promise(self):
        a=answer(self.j)
        for changes in (dict(id='DEV-001'),dict(basis=custom()['basis']),dict(status='FAIL'),
                        dict(category='defect'),dict(gapAt='../file:1'),dict(priority='P1'),
                        dict(status='PASS'),dict(nextCheck='')):
            a['subjects'][0]['checks']=[question(**changes)]
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                audit.validate_reply(self.j,a)
        r=self.report(submit(self.s,[question()]))
        for changes in (dict(basis=custom()['basis']),dict(id='DEV-001'),dict(status='FAIL'),
                        dict(challenge=True),dict(decision='confirmed'),dict(gapAt='../file:1'),
                        dict(profile={}),dict(paths=['E9'])):
            forged=deepcopy(r)
            forged['checks'][0].update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                backlog.build(forged,self.project)

    def test_same_promise_stays_blocked(self):
        s=submit(self.s,[question()])
        for unused in range(5):
            if not s['jobs']:
                break
            replies=[]
            for j in s['jobs']:
                a=verify(j) if j['role']=='verify' else answer(j)
                if j['role']=='trace':
                    a['subjects'][0]['checks']=[custom()]
                replies.append(a)
            s=program(s,replies)
        data=backlog.build(self.report(s),self.project)
        self.assertFalse(data['items'][0]['readyForHandoff'])
        self.assertTrue(data['handoffReviews'])

    def test_review_low_priority_catalog_action_before_handoff(self):
        for mode in ('deep','full','exhaustive'):
            s=program(plan(1),mode=mode,width=8,project=self.project)
            while not any(j['intent']=='trace' for j in s['jobs']):
                s=program(s,list(map(answer,s['jobs'])))
            s=submit(s,[action()])
            while s['jobs'] and s['jobs'][0]['role']!='verify':
                replies=[dict(token=j['token'],subjects=[]) if j['role']=='trace' else answer(j)
                         for j in s['jobs']]
                s=program(s,replies)
            j=s['jobs'][0]
            self.assertTrue(j['claims'][0]['challenge'])
            self.assertFalse(backlog.build(self.report(s),self.project)['items'])
            with self.assertRaises(ValueError):
                program(s,[answer(j)])
            saved=program(program(s,pause=True),resume=True)
            for decision,ready in [('confirmed',True),('disputed',False)]:
                result=program(s,[verify(j,decision)])
                self.assertEqual(result,program(saved,[verify(j,decision)]))
                items=backlog.build(self.report(result),self.project)['items']
                self.assertEqual([i['readyForHandoff'] for i in items],[True] if ready else [])

    def test_frozen_policy_and_limits(self):
        for mode in ('quick','standard'):
            self.assertNotIn('reviewActions',program(plan(1),mode=mode,project=self.project))
        self.assertNotIn('reviewActions',program(plan(1)))
        older=deepcopy(self.s)
        del older['reviewActions'],older['seal']
        older['seal']=fingerprint(older)
        r=self.report(submit(older,[action()]))
        self.assertNotIn('challenge',r['checks'][0])
        self.assertFalse(backlog.build(r,self.project)['items'][0]['readyForHandoff'])
        s=program(plan(1),project=self.project,width=8,limit=5)
        s=submit(s,[action()])
        self.assertLessEqual(len(s['jobs'])+len(s['history']),5)
        self.assertTrue(s['jobs'][0]['claims'][0]['challenge'])

    def test_alias_does_not_clear_a_local_question(self):
        from test_backlog_p4 import run, custom as issue, check, reviewed
        a=issue()
        b=reviewed()
        q=dict(question(),target='another label',category='question',scope='operation',
               paths=['E9'],id=a['id'],profile=deepcopy(a['profile']))
        q['profile']['entries'][0].update(key='E9',path='E9',source='worker.py:50')
        raw=run('v1',None,a,b,q)
        self.assertFalse(any(i['readyForHandoff'] for i in raw['items']))
        self.assertFalse(any('mergeToken' in g for g in raw['handoffReviews']))
        links=[g for g in raw['handoffReviews'] if g['kind']=='entry']
        self.assertEqual(links[0]['questions'],[0])
        self.assertIn('worker.py',backlog.markdown(raw))
        prior=run('v1',None,a)
        proof=check(prior['items'][0])
        for last in (prior,run('v2',prior)):
            with self.assertRaisesRegex(ValueError,'unresolved check'):
                run('v3',last,q,rechecks=[proof])
        old=run('v2',prior)
        snapshot=old['history']['absent'][0]
        snapshot['subjects']=[s for s in snapshot['subjects'] if s[0]!='entry']
        with self.assertRaisesRegex(ValueError,'Missing prior entry'):
            run('v3',old,q,rechecks=[proof])
        self.assertTrue(run('v3',old,dict(q,id='project/different'),rechecks=[proof])['comparison']['fixed'])
        q['profile']['entries'][0]['label']='another entry'
        self.assertTrue(run('v2',None,a,q)['items'][0]['readyForHandoff'])
        self.assertTrue(run('v3',prior,q,rechecks=[proof])['comparison']['fixed'])

    def test_invalid_external_question_location(self):
        r=self.report(submit(self.s,[question()]))
        data=backlog.build(r,self.project)
        for value in ([1],'../x:1','x:0'):
            data['questions'][0]['gapAt']=value
            with self.assertRaises(ValueError):
                evidence_requests.build(data)
