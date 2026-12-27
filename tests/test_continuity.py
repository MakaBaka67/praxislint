"""Synthetic, independent repeat-audit observations."""
import json
from unittest import TestCase

import backlog
from test_backlog import decision, initiative, project, report
from test_backlog_p4 import check, custom, reviewed, run


def identity(row):
    return backlog.finding_key('sandbox',row)


def args(prev,rows,config,rev='v2'):
    return dict(report(*rows),revision=rev),project(**config),prev


def plan(prev,*rows,**config):
    return backlog.build(*args(prev,rows,config),match_plan=True)


def answer(view,*choices):
    results=[]
    for job,choice in zip(view['jobs'],choices):
        value=dict(ref=job['ref'],source='old and new contracts')
        if isinstance(choice,str) and choice.startswith('P'):
            value.update(decision='same',prior=choice)
        elif isinstance(choice,list):
            value.update(decision='related',prior=choice)
        else:
            value['decision']=choice
        if choice!='unknown':
            value['counterexample']='different operation unaffected'
        results.append(value)
    return dict(token=view['token'],independent=True,reviewer='reviewer',results=results)


def apply(prev,*rows,choices=(),rev='v2',**config):
    inputs=args(prev,rows,config,rev)
    view=backlog.build(*inputs,match_plan=True)
    reply=answer(view,*choices)
    result=backlog.build(*inputs,matches=reply)
    return json.loads(json.dumps(result))


def question(status='UNKNOWN'):
    return dict(id='DEV-001',category='question',status=status,target='relay',
                scope='operation',source='writer:1',paths=[],nextCheck='trace consumer')


class Continuity(TestCase):
    def setUp(self):
        self.a=reviewed()
        self.b=reviewed(target='api')
        self.prev=run('v1',None,self.a)

    def test_reuse_only_exact_evidence(self):
        self.assertFalse(plan(self.prev,dict(self.a,key='F3.4'))['jobs'])
        for delta in (dict(source='later:3'),dict(profileSource='docs:2'),
                      dict(profile=dict(self.a['profile'],facts=['api'])),dict(priority='P1')):
            self.assertTrue(plan(self.prev,dict(self.a,**delta))['jobs'])
        before=run('v1',None,custom())
        moved=custom(id='project/another',target='export')
        item,=apply(before,moved,choices=['P1'])['items']
        self.assertEqual(item['key'],identity(custom()))
        self.assertEqual(item['evidence'][0]['naturalKey'],identity(moved))
        self.assertTrue(item['readyForHandoff'])
        with self.assertRaises(ValueError):
            apply(before,self.a,choices=['P1'])

    def test_packet_binds_both_inputs_project_and_review(self):
        view=plan(self.prev,self.b)
        reply=answer(view,'P1')
        for delta in (dict(independent=False),dict(reviewer=' '),dict(results=[]),
                      dict(results=reply['results']*2),dict(results=[dict(reply['results'][0],prior='P7')])):
            with self.assertRaises(ValueError):
                backlog.build(*args(self.prev,[self.b],{}),matches=dict(reply,**delta))
        for changes in ([dict(self.b,source='moved:7')],[dict(self.b,priority='P1')]):
            with self.assertRaises(ValueError):
                backlog.build(*args(self.prev,changes,{}),matches=reply)
        for config,rev in (({},'branch'),(dict(asOf='2028-01-01'),'v2'),(dict(id='other'),'v2')):
            with self.assertRaises(ValueError):
                backlog.build(*args(self.prev,[self.b],config,rev),matches=reply)
        for row in (dict(self.b,naturalKey='x'),dict(self.b,priorSubjects=[])):
            with self.assertRaises(ValueError):
                plan(self.prev,row)
        with self.assertRaises(ValueError):
            apply(self.prev,self.a,self.b,choices=['P1'])
        with self.assertRaises(ValueError):
            apply(self.prev,self.b,reviewed(target='other'),choices=['P1','P1'])
        with self.assertRaises(ValueError):
            plan(dict(self.prev,digest='wrong'),self.b)

    def test_changed_observation_requires_owner_review_even_after_reversal(self):
        for state in ('deferred','accepted-risk'):
            d=decision(self.prev['items'][0],status=state,compensation='monitor')
            first=run('v1',None,self.a,decisions=[d])
            self.assertEqual(first['items'][0]['lane'],state)
            for carried in ([],[d]):
                second=apply(first,self.b,choices=['P1'],decisions=carried)
                third=apply(second,self.a,rev='v3',choices=['P1'],decisions=[d])
                self.assertEqual(third['items'][0]['lane'],'review')
                last=apply(third,self.a,rev='v4',decisions=[dict(d,reason='renewed')])
                self.assertEqual(last['items'][0]['lane'],state)

    def test_unsettled_cannot_release_or_become_baseline(self):
        p=apply(self.prev,self.a,self.b,reviewed(target='other'),choices=['new','unknown'])
        self.assertFalse(any(i['readyForHandoff'] for i in p['items']))
        self.assertFalse(any('mergeToken' in g for g in p['handoffReviews']))
        self.assertEqual(len(p['matches']['held']),1)
        for render in (backlog.brief,backlog.markdown,backlog.html):
            self.assertIn('Предварительный результат',render(p))
        for rows in ([],[self.a]):
            with self.assertRaises(ValueError):
                plan(p,*rows)
        with self.assertRaises(ValueError):
            run('v3',p)
        fixed=apply(self.prev,rechecks=[check(self.prev['items'][0],'v2')])
        pending=apply(fixed,self.a,self.b,rev='v3',choices=['unknown'])
        self.assertFalse(pending['comparison']['returned'])
        self.assertTrue(apply(fixed,self.a,rev='v3')['comparison']['returned'])
        with self.assertRaises(ValueError):
            plan(dict(fixed,revision='other'),self.a)

    def test_related_question_through_gap(self):
        for absent in [run('v2',self.prev),apply(self.prev)]:
            for status in ('UNKNOWN','PARTIAL'):
                q=question(status)
                self.assertEqual(plan(absent,q)['prior']['P1']['revision'],'v1')
                apply(absent,q,choices=[['P1']],rev='v3')
                with self.assertRaises(ValueError):
                    apply(absent,q,choices=[['P1']],rev='v3',rechecks=[check(self.prev['items'][0])])
                for choice in (['P1'],'unknown'):
                    p=apply(self.prev,self.a,q,choices=[choice])
                    self.assertFalse(p['items'][0]['readyForHandoff'])

    def test_mixed_initiative_merge_and_split(self):
        for a,b in [('I-storage',identity(custom())),(identity(custom()),'I-storage')]:
            group={'into':a,'from':[b],'reason':'one plan'}
            first=run('v1',None,custom(),initiatives=[initiative()],merges=[group])
            self.assertEqual(list(plan(first,self.a)['prior']),['P1'])
            item,=apply(first,custom(target='api'),choices=['P1'])['items']
            self.assertEqual(item['change'],'changed')
            self.assertEqual(item['key'],identity(custom()))
            self.assertTrue(plan(first,question())['jobs'])

    def test_different_work_under_same_key_and_replay(self):
        changed=reviewed(cause='different')
        inputs=[changed,self.b]
        first=apply(self.prev,*inputs,choices=['new','new'])
        group,=first['handoffReviews']
        k=next(i['key'] for i in first['items'] if i['title']=='different')
        self.assertNotEqual(k,identity(self.a))
        links=[dict(key=k,ref='task')]
        again=apply(self.prev,*inputs,choices=['new','new'],links=links)
        self.assertFalse(again['unmatched'])
        replay=apply(again,*inputs,links=links)
        self.assertEqual(group['mergeToken'],replay['handoffReviews'][0]['mergeToken'])
        proof=dict(token=group['mergeToken'],reviewer='other',independent=True,
                   source='contract:1',counterexample='no other guard')
        merge={'into':k,'from':[identity(self.b)],'reason':'shared fix','confirmation':proof}
        merged=apply(self.prev,*inputs,choices=['new','new'],links=links,merges=[merge])
        self.assertEqual(merged['items'][0]['links'],['task'])
        self.assertTrue(merged['items'][0]['readyForHandoff'])

    def test_repeated_collision_after_move(self):
        changed=reviewed(cause='replacement')
        second=apply(self.prev,changed,choices=['new'])
        moved=reviewed(cause='replacement',target='api')
        prior=next(k for k,v in plan(second,moved)['prior'].items() if v['revision']=='v2')
        third=apply(second,moved,choices=[prior],rev='v3')
        fourth=apply(third,moved,changed,choices=['new'],rev='v4')
        self.assertEqual(len(fourth['matches']['records']),3)
        self.assertFalse(plan(fourth,changed,moved)['jobs'])

    def test_stale_project_cannot_renew_superseded_decision(self):
        old=decision(self.prev['items'][0])
        current=dict(old,status='accepted',reason='start now')
        first=run('v1',None,self.a,decisions=[old])
        second=apply(first,self.a,decisions=[current])
        self.assertEqual(second['items'][0]['lane'],'accepted')
        for supplied in (old,current,dict(current,reason='new')):
            third=apply(second,self.b,rev='v3',choices=['P1'],decisions=[supplied])
            self.assertEqual(third['items'][0]['lane'],'review')
            fourth=apply(third,self.b,rev='v4',decisions=[old])
            self.assertEqual(fourth['items'][0]['lane'],'review')
            fifth=apply(fourth,self.b,rev='v4',decisions=[decision(fourth['items'][0],reason='revisited')])
            self.assertEqual(fifth['items'][0]['lane'],'deferred')

    def test_open_local_contract_keeps_its_exact_source(self):
        prev=run('v1',None,custom())
        q=dict(question(),id='project/send',gapAt='consumer.py:24',
               paths=['E2'],profile=custom()['profile'])
        job,=plan(prev,q)['jobs']
        self.assertEqual(job['evidence'][0]['gapAt'],q['gapAt'])
        self.assertFalse(apply(prev,custom(),q,choices=[['P1']])['items'][0]['readyForHandoff'])
