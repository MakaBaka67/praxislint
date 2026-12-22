"""Object-local promises never stand in for an applicability fact or verdict."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

from assessment import run
import praxislint as pl
from audit import audit
from deep_audit import coverage
from program import program
from test_audit import sample, practice
from test_clarification import verify
from test_guidance import plan as request, fact
from test_program import answer
from test_waves import plan


def promise(key='REL-006'):
    return dict(id=key, promise='Finish accepted work after restart', source='terms:1')


def operation():
    return json.loads((pl.ROOT/'examples'/'obligations.json').read_text(encoding='utf8'))


class Obligations(unittest.TestCase):
    def test_same_reference_separate_domains(self):
        data=operation()
        original=deepcopy(data)
        report=run(data)
        card=pl.explain('REL-006',data)
        self.assertEqual([op['decision'] for op in card['operations']],
                         [op['selected']['REL-006'] for op in report['operations']])
        a,b=[op['decision'] for op in card['operations']]
        self.assertEqual((a['level'],b['level']),('must','should'))
        self.assertEqual(a['catalogDecision']['level'],'should')
        self.assertFalse(a['adopted'])
        self.assertNotIn('obligation',b)
        self.assertEqual(data,original)
        modified=operation()
        modified['operations'][0].pop('obligations')
        old=run(modified)
        for item in report['operations'],old['operations']:
            item[0]['selected'].pop('REL-006')
        self.assertEqual(report,old)

    def test_bound_does_not_assert_applicability(self):
        for value,expect in [(None,'unknown'),(False,'na'),(True,'must')]:
            data=request(obligations=[promise()],facts=[fact('queue',value,'terms')])
            item=pl.explain('REL-006',data)['operations'][0]['decision']
            self.assertEqual(item['level'],expect)
            self.assertEqual(item['unknown'],['queue'] if value is None else [])
            self.assertEqual(item['ceiling'],'na' if value is False else 'must')
        for complete,events,expect in [(False,[],'unknown'),(True,[],'na'),(True,['agent.run'],'must')]:
            data=dict(request(obligations=[promise('AGT-001')],facts=[fact('agents',True,'process')],
                              events=events,complete=complete,eventSource='records'),kinds=['agent'])
            item=pl.explain('AGT-001',data)['operations'][0]['decision']
            self.assertEqual(item['level'],expect)
            self.assertEqual(item['catalogDecision']['level'],'should' if expect=='must' else expect)

    def test_sensitive_change_and_only_with_event(self):
        for name in ['irreversible','destructive']:
            for events,level in [([], 'na'),(['user.changed'],'must')]:
                data=request(facts=[fact(name,True,'command')],complete=True,eventSource='log',events=events)
                self.assertEqual(pl.explain('DOC-003',data)['operations'][0]['decision']['level'],level)
        self.assertEqual(pl.explain('DOC-003',request(complete=True,events=['user.changed'],
                         eventSource='diff'))['operations'][0]['decision']['level'],'should')

    def test_bad_promises_and_wrong_scope(self):
        for value in [None,{},['invalid'],[promise('AGT-001')],[promise('ABC-002')],[promise(),promise()],
                      [dict(promise(),source=' ')],[dict(promise(),promise=False)],[dict(promise(),level='must')]]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                run(request(obligations=value))
        with self.assertRaises(ValueError):
            run(dict(request(),obligations=[promise()]))
        data=plan(1)
        data['audit']['operations'][0]['obligations']=[promise('AGT-001')]
        with self.assertRaises(ValueError):
            program(data)

    def test_no_global_escalation_or_bare_exclusion(self):
        data=operation()
        op=data['operations'][0]
        row=dict(id='REL-006',source='log',status='N/A',path=op['paths'][0],exclusion='other path')
        op['observations']=[row]
        with self.assertRaisesRegex(ValueError,'Split paths'):
            run(data,True)
        row.pop('exclusion')
        row.update(status='FAIL',priority='P2',cause='lost',consequence='gap',acceptance='retry',fix='persist')
        result=run(data,True)
        issue,=result['tasks']
        self.assertEqual(issue['evidence'][0]['obligation'],op['obligations'][0])
        self.assertEqual(issue['priority'],'P2')

    def test_map_paths_cannot_smuggle_promises_across_objects(self):
        m=plan(2)
        m['audit']['facts']=[fact('queue',True,'design')]
        m['audit']['operations'][0]['obligations']=[promise()]
        a,b=coverage(m)['operations']
        self.assertEqual(a['rules']['REL-006']['obligation'],promise())
        self.assertNotIn('obligation',b['rules']['REL-006'])
        s=audit(m,limit=3,width=2)
        j=s['jobs'][1]
        sub=dict(sample('REL-006'),scope='operation',facts={},paths=['E1','E2'])
        def reply(**options):
            return dict(token=j['token'],subjects=[dict(sub,**options)])
        with self.assertRaisesRegex(ValueError,'split paths'):
            audit(s,[reply()])
        with self.assertRaisesRegex(ValueError,'Conflicting obligation'):
            audit(s,[reply(paths=['E1'],obligations=[dict(promise(),source='other')])])
        result=audit(audit(s,[reply(paths=['E1'])]),export=True)
        self.assertEqual(result['checks'][0]['obligation'],promise())

    def test_program_requires_independent_review_for_local_strengthening(self):
        s=program(plan(1),mode='exhaustive',width=8)
        attached=False
        for _ in range(24):
            replies=[]
            for j in s['jobs']:
                if j['role']=='verify':
                    replies.append(verify(j))
                    continue
                response=answer(j)
                if j['intent']=='trace' and not attached:
                    sub=dict(sample('REL-006','FAIL',category='defect',priority='P2',fix='save',
                                    acceptance='restart',cause='no log',consequence='lost'),
                             scope='operation',facts={'queue':True},paths=['E1'],obligations=[promise()])
                    response.update(subjects=[sub])
                    attached=True
                replies.append(response)
            if not replies:
                break
            s=program(s,replies)
        self.assertTrue(attached)
        self.assertFalse(s['jobs'])
        entry,=[r for r in program(s,report=True)['checks'] if r['id']=='REL-006']
        self.assertEqual((entry['decision'],entry['level'],entry['priority']),('confirmed','must','P2'))
        self.assertEqual(entry['obligation'],promise())
        self.assertTrue(entry['challenge'])

    def test_unreviewed_map_and_targeted_reply_keep_source(self):
        import audit_view
        m=plan(1)
        op=m['audit']['operations'][0]
        op.update(facts=[fact('queue',True,'schema')],obligations=[promise()])
        s=program(m,mode='quick')
        report=program(s,report=True)
        gap,=[g for g in report['gaps'] if g['id']=='REL-006']
        self.assertEqual(gap['obligation'],promise())
        self.assertIn('terms:1',audit_view.render(report))
        self.assertEqual(gap['catalogDecision']['level'],'should')

    def test_follow_up_uses_explicit_assignment(self):
        import audit as engine
        import recheck
        subject=dict(sample('REL-006',status='UNKNOWN',nextCheck='queue?'),facts={},
                     scope='operation',target='run',paths=['E1'],obligations=[promise()])
        s=audit(plan(1),limit=3,width=2)
        j=s['jobs'][1]
        s=audit(s,[dict(token=j['token'],subjects=[subject])])
        f,_,rules,_=pl.load()
        rules={r['id']:r for r in rules}
        rows,profiles,*_=engine.review_data(s,rules,f)
        q,=recheck.requests(s,rows,profiles).values()
        self.assertEqual((q['fact'],q['obligation']),('queue',promise()))
        final=dict(subject,obligations=[],facts=dict(queue=True),
                   checks=[dict(id='REL-006',status='PASS',source='run:7')])
        for extra in [dict(recheck=[q]),dict(focus=[dict(id='REL-006',paths=['E1'],scope='operation',
                                                         target='run',obligation=promise())])]:
            checked,_=engine.assess(dict(j,**extra),dict(token=j['token'],subjects=[final]),rules,f)
            self.assertEqual(checked[0]['level'],'must')
            self.assertEqual(checked[0]['obligation'],promise())
        with self.assertRaisesRegex(ValueError,'Reconcile conflicting map'):
            recheck.validate(dict(role='trace',intent='follow-up',recheck=[dict(q,mapConflict=True)]),
                             dict(clarifications=[dict(key=q['key'],status='verified',note='test',at='log:3')]),None)

    def test_late_obligation_cannot_mask_other_paths_or_borrow_verdict(self):
        import audit as engine
        import audit_view
        s=audit(plan(2),limit=3,width=2)
        j=s['jobs'][1]
        first=dict(sample('REL-006'),scope='operation',facts=dict(queue=True),paths=['E1','E2'])
        second=dict(first,paths=['E1'],obligations=[promise()],checks=[])
        for pair in ((first,second),(second,first)):
            records=[dict(job=dict(j,number=i,intent='independent'),
                          reply=dict(token=j['token'],subjects=[sub])) for i,sub in enumerate(pair)]
            f,_,rules,_=pl.load()
            rules={r['id']:r for r in rules}
            state=dict(s,history=records)
            view=engine.summarize(state,rules,engine.review_data(state,rules,f))
            results={tuple(row['paths']):row for row in view['checks']}
            self.assertEqual(results['E2',]['status'],'PASS')
            pending=results['E1',]
            self.assertEqual(pending['status'],'UNKNOWN')
            self.assertIn(promise()['promise'],pending['nextCheck'])
            self.assertIn(promise()['promise'],audit_view.render(view))
            self.assertEqual(pending['pendingObligations'][0]['path'],'E1')
            self.assertEqual([g['paths'] for g in view['gaps'] if g['id']=='REL-006'],[['E1']])

    def test_wave_does_not_release_local_fail_without_review(self):
        from waves import wave
        from test_waves import finding
        m=plan(1)
        m['audit']['operations'][0]['obligations']=[promise()]
        s=wave(m,limit=2)
        reply=finding(s['jobs'][0],id='REL-006',facts=['queue'],priority='P2')
        s=wave(s,[reply])
        self.assertEqual(s['jobs'][0]['role'],'verify')
        self.assertFalse(coverage(wave(s,export=True))['tasks'])

    def test_one_reply_cannot_depend_on_subject_order(self):
        s=audit(plan(2),limit=3,width=2)
        job=s['jobs'][1]
        check=dict(sample('REL-006'),scope='operation',facts=dict(queue=True),paths=['E1'])
        shared=dict(check,paths=['E1','E2'],obligations=[promise()],checks=[])
        for pair in ((check,shared),(shared,check)):
            state=audit(s,[dict(token=job['token'],subjects=list(pair))])
            row,=audit(state,export=True)['checks']
            self.assertEqual((row['level'],row['obligation']),('must',promise()))
        check['paths'],shared['paths']=shared['paths'],check['paths']
        for pair in ((check,shared),(shared,check)):
            with self.assertRaisesRegex(ValueError,'split paths'):
                audit(s,[dict(token=job['token'],subjects=list(pair))])
