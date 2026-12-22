"""A promise and a path exclusion each belong to their own subject."""
import json
import unittest

import assessment
import audit
from audit_view import render
from program import program
from test_guidance import fact, plan as request
from test_obligations import promise
from test_program import plan, answer


RULE = 'REL-006'
REASON = '<scope> only synchronous reads'
ROW = dict(id=RULE, status='N/A', source='design:3', exclusion=REASON)
PASS = dict(id=RULE, status='PASS', source='test:5')


def subject(*checks, paths=('E1',), **kwargs):
    return dict(dict(target='run',scope='operation',paths=list(paths),
                     source='design:1',facts={'queue':True},checks=list(checks)),**kwargs)


def roundtrip(s):
    return json.loads(json.dumps(s))


def gaps(report):
    return [g for g in report['gaps'] if g['id']==RULE]


def trace(a,b):
    s=program(plan(2),mode='standard',width=3,size=2,critical=['E1'])
    main,one,two=s['jobs']
    replies=[answer(main),dict(token=one['token'],subjects=[a]),dict(token=two['token'],subjects=[b])]
    t=program(s,replies)
    paused=program(s,[replies[-1]],pause=True)
    assert program(roundtrip(paused),replies[:2],resume=True)==t
    return program(roundtrip(t),report=True)


class PathExclusions(unittest.TestCase):
    def test_report(self):
        r=assessment.run(request(paths=['E1','E2'],facts=[fact('queue',True,'terms')],
                                 observations=[dict(ROW,path='E1')]),True)
        item=r['operations'][0]['selected'][RULE]
        self.assertEqual(item['status'],'SKIPPED')
        self.assertEqual(item['paths'],[dict(ROW,path='E1'),dict(path='E2',status='SKIPPED')])
        self.assertFalse(r['tasks'])
        with self.assertRaises(ValueError):
            assessment.run(request(facts=[fact('queue',True,'terms')],
                                       observations=[dict(ROW,path='path',status='PASS')]),True)

    def test_preflight(self):
        s=audit.audit(plan(2),limit=3,width=2)
        job=s['jobs'][1]
        reply=dict(token=job['token'],subjects=[subject(ROW)])
        self.assertTrue(audit.validate_reply(job,reply)['valid'])
        invalid = [subject(ROW,paths=['E1','E2']),subject(ROW,facts={}),subject(ROW,facts={'queue':False}),
                   subject(ROW,obligations=[promise()]),subject(dict(ROW,aspect='worker')),
                   subject(dict(ROW,status='PASS')),subject(dict(ROW,exclusion='  ')),
                   subject(dict(ROW,exclusion=None)),subject(dict(ROW,source=' ')),
                   subject(dict(PASS,status='N/A')),subject(ROW,PASS)]
        for sub in invalid:
            with self.subTest(sub=sub), self.assertRaises(ValueError):
                audit.validate_reply(job,dict(reply,subjects=[sub]))

    def test_audit(self):
        m=plan(2)
        m['audit']['facts']=[fact('queue',True,'profile')]
        s=audit.audit(m,limit=3,width=2)
        job=s['jobs'][1]
        done=audit.audit(s,[dict(token=job['token'],subjects=[subject(ROW)])])
        r=audit.audit(roundtrip(done),export=True)
        self.assertEqual([g['paths'] for g in gaps(r)],[['E2']])
        self.assertEqual(r['started'],0)
        self.assertEqual(r['byKind']['product']['decided'],0)
        self.assertIn('&lt;scope&gt;',render(r))
        self.assertNotIn(REASON,render(r))
        m['audit']['operations'][0]['obligations']=[promise()]
        s=audit.audit(m,limit=3,width=2)
        with self.assertRaises(ValueError):
            audit.audit(s,[dict(token=s['jobs'][1]['token'],subjects=[subject(ROW)])])

    def test_late_and_reverse(self):
        for other,expected in [(subject(),'N/A'),(subject(PASS),'UNKNOWN'),
                               (subject(obligations=[promise()],target='other'),'UNKNOWN')]:
            for a,b in [(other,subject(ROW)),(subject(ROW),other)]:
                r=trace(a,b)
                row=next(row for row in r['checks'] if 'exclusion' in row)
                self.assertEqual(row['status'],expected)
                self.assertEqual(row['exclusion'],REASON)
                if 'obligations' in other:
                    self.assertEqual(gaps(r)[0]['obligation'],promise())
                    self.assertEqual(row['pendingObligations'][0]['source'],promise()['source'])
                elif not other['checks']:
                    self.assertFalse(gaps(r))
                    self.assertEqual(r['started'],0)
                else:
                    self.assertEqual(r['conflicts'],1)
                    self.assertTrue(all(row['status']=='UNKNOWN' for row in r['checks']))

    def test_grouped(self):
        other=subject(ROW)
        r=trace(subject(PASS,paths=['E1','E2']),other)
        self.assertEqual([g['paths'] for g in gaps(r)],[['E1']])
        self.assertTrue(any(c['status']=='PASS' and c['paths']==['E2'] for c in r['checks']))
        self.assertTrue(all(c['paths']==[v['key'] for v in c['profile']['entries']] for c in r['checks']))

    def test_guarantees(self):
        fail=dict(PASS,status='FAIL',priority='P2',category='risk',cause='receipt',
                  consequence='lost',fix='retry',acceptance='run')
        s=program(plan(1),mode='standard',width=3,critical=['E1'])
        main,one,two=s['jobs']
        s=program(s,[answer(main),dict(token=one['token'],subjects=[subject(ROW)]),
                     dict(token=two['token'],subjects=[subject(fail)])])
        sheet=program(s,conflicts=True)
        groups=[dict(operation='task',condition='queue',stage='step'+str(i),promise='receipt',
                     source='terms:7',checks=[c['key']]) for i,c in enumerate(sheet['checks'])]
        bound=program(s,bind=dict(snapshot=sheet['snapshot'],groups=groups))
        r=program(roundtrip(bound),report=True)
        self.assertEqual(r['conflicts'],1)
        self.assertEqual(len(r['guaranteeCoverage']),2)
        self.assertTrue(all(g['open'] for g in r['guaranteeCoverage']))
        self.assertTrue(all(c['status']=='UNKNOWN' and 'fix' not in c for c in r['checks']))

    def test_bind_only_disputed_path(self):
        s=program(plan(2),mode='standard',width=3,size=2,critical=['E1'])
        main,one,two=s['jobs']
        s=program(s,[answer(main),dict(token=one['token'],subjects=[subject(PASS,paths=['E1','E2'])]),
                     dict(token=two['token'],subjects=[subject(ROW)])])
        sheet=program(s,conflicts=True)
        self.assertEqual([c['paths'] for c in sheet['checks']],[['E1'],['E1']])
        self.assertNotEqual(sheet['snapshot'],s['seal'])
        with self.assertRaisesRegex(ValueError,'Wrong reconciliation snapshot'):
            program(s,bind=dict(snapshot=s['seal'],groups=[]))
        groups=[dict(operation='task',condition='queue',stage='step'+str(i),promise='receipt',
                     source='terms:7',checks=[c['key']]) for i,c in enumerate(sheet['checks'])]
        bound=program(s,bind=dict(snapshot=sheet['snapshot'],groups=groups))
        r=program(roundtrip(bound),report=True)
        self.assertEqual([g['paths'] for g in gaps(r)],[['E1']])
        self.assertTrue(all(c['paths']==['E1'] for g in r['guaranteeCoverage'] for c in g['checks']))
        other,=[c for c in r['checks'] if c['paths']==['E2']]
        self.assertEqual(other['status'],'PASS')
        self.assertNotIn('guarantee',other)
        # A later exclusion must not silently enlarge a linked assertion.
        key=next(c['key'] for c in r['checks'] if c.get('reportedStatus')=='PASS')
        self.assertEqual(bound['boundPartitions'][key],['E1'])

    def test_sampled(self):
        s=program(plan(2),mode='deep',width=8,size=2,critical=['E1'])
        while s['jobs'] and s['jobs'][0]['role']!='verify':
            replies=[]
            for job in s['jobs']:
                reply=answer(job)
                if job['intent']=='trace':
                    reply['subjects']=[subject(PASS,paths=['E1','E2'])]
                if job['intent']=='independent':
                    reply['subjects']=[subject(ROW)]
                replies.append(reply)
            s=program(s,replies)
        self.assertTrue(s['jobs'])
        for decision in ('pending','confirmed','disputed'):
            with self.subTest(decision=decision):
                verified=s
                if decision!='pending':
                    replies=[answer(j) for j in s['jobs']]
                    for reply in replies:
                        for verdict in reply['verdicts']:
                            verdict['decision']=decision
                    verified=program(s,replies)
                report=program(roundtrip(verified),report=True)
                selected=[c for c in report['checks'] if c['id']==RULE]
                other,=[c for c in selected if c['paths']==['E2']]
                self.assertEqual(other['status'],'PASS' if decision=='confirmed' else 'UNKNOWN')
                self.assertEqual(other['decision'],decision)
                original,=[c for c in selected if c['paths']==['E1'] and 'exclusion' not in c]
                self.assertEqual(original['status'],'UNKNOWN')
                self.assertEqual(original['reportedStatus'],'PASS')


class ResumedGuarantees(unittest.TestCase):
    def reconcile(self,n,extra=False,contrary=False,initial=True):
        from test_flows import respond
        paths=[f'E{i+1}' for i in range(n)]
        state=program(plan(n),mode='exhaustive',width=8,size=n,critical=paths)
        sent=False
        while state['jobs']:
            replies=[]
            for job in state['jobs']:
                reply=respond(job)
                if job['intent']=='trace':
                    reply['subjects']=[subject(PASS,paths=paths)]
                if initial and job['intent']=='independent' and len(job['paths'])==n and not sent:
                    sent=True
                    reply['subjects']=[subject(ROW)]
                    if extra:
                        failure=dict(PASS,status='FAIL',category='risk',priority='P2',
                                     cause='dropped',consequence='lost',fix='retry',acceptance='run')
                        reply['subjects'].append(subject(failure,paths=['E2']))
                if contrary and job['role']=='verify':
                    for verdict in reply['verdicts']:
                        if verdict['key'].endswith('-other'):
                            verdict.update(decision='disputed',source='evidence for E2')
                replies.append(reply)
            state=program(state,replies)
        if contrary or not initial:
            return roundtrip(state)
        for path in paths[:2 if extra else 1]:
            rows=program(state,report=True)['checks']
            key=next(c['key'] for c in rows if c['id']==RULE and c.get('reportedStatus')=='PASS'
                     and c['paths']==[path])
            sheet=program(state,conflicts=True)
            group=dict(operation='work',stage=path,condition='queue',promise='receipt',
                       source='terms:7',checks=[key])
            state=program(state,bind=dict(snapshot=sheet['snapshot'],groups=[group]))
        return roundtrip(state)

    def resume(self,state,path,contract=True):
        import flows
        from test_flows import operation, respond
        document=flows.compile_map(state['plan'],[operation(paths=[path],risk='medium')])
        state=program(state,flows=document)
        while state['jobs']:
            replies=[]
            for job in state['jobs']:
                reply=respond(job)
                if job['intent']=='scenario':
                    for result in reply['results']:
                        result['checks'][0]['path']=path
                    target=reply['subjects'][0]
                    target['facts']['queue']=True
                    if contract:
                        target['obligations']=[promise()]
                    else:
                        target['checks'].append(ROW)
                replies.append(reply)
            state=program(state,replies)
        return program(roundtrip(state),report=True)

    def test_late_contract_never_moves_a_bound_claim(self):
        for extra in (False,True):
            with self.subTest(extra=extra):
                state=self.reconcile(2,extra)
                report=self.resume(state,'E1')
                coverage=report['guaranteeCoverage']
                self.assertEqual(len(coverage),2 if extra else 1)
                for group in coverage:
                    self.assertTrue(group['open'])
                    claim,=group['checks']
                    self.assertEqual(claim['paths'],state['boundPartitions'][claim['key']])
                self.assertEqual(coverage[0]['checks'][0]['paths'],['E1'])

    def test_late_exclusion_keeps_other_paths(self):
        report=self.resume(self.reconcile(3),'E2',False)
        third,=[r for r in report['checks'] if r['id']==RULE and 'E3' in r['paths']]
        self.assertEqual((third['paths'],third['status']),(['E3'],'PASS'))

    def test_all_paths_excluded_after_opposite_verdicts_keep_both_reviews(self):
        state=self.reconcile(2,contrary=True)
        report=self.resume(state,'E2',False)
        decisions={tuple(r['paths']):r['independentReview']['decision'] for r in report['checks']
                   if r['id']==RULE and r.get('independentReview')}
        self.assertEqual(decisions,{('E1',):'confirmed',('E2',):'disputed'})

    def test_split_after_verification_preserves_shared_source(self):
        state=self.reconcile(2,initial=False)
        for path in ('E1','E2'):
            report=self.resume(state,path,False)
            conflict,=[r for r in report['checks'] if r['id']==RULE and r['paths']==[path]
                       and r.get('reportedStatus')=='PASS']
            self.assertEqual(conflict['status'],'UNKNOWN')
            self.assertEqual(conflict['independentReview']['decision'],'confirmed')
            self.assertIn(conflict['independentReview']['source'],conflict['verification'])
