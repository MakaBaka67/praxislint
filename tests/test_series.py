"""Repeated trials compare identical editions and keep disputed cases visible."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

import audit
from benchmark import read, series, trial, window
from benchmark.pair import save
from discovery import fingerprint
import survey
from test_waves import plan


def study_data():
    mapping=plan(5)
    m=dict(project='demo',revision='b'*40,reference={'miss':'event missed','stale':'stale write'},
           controls={'ok':'retry already checked'},limits=dict(trial.LIMITS,reviewers=2,items=None))
    files={'route.py':['']*5}
    study=series.plan(m,mapping,dict(files=files,revision=m['revision']))
    runs={}
    for key,jobs in study['assignments'].items():
        runs[key]=[]
        for job in jobs:
            meter=dict(reads=1,bytes=100,reviewers=1,snapshot=study['snapshot'],revision=m['revision'])
            items=[dict.fromkeys(series.FIELDS.split(),key+next(iter(job['paths'])))]
            a=dict(visited=list(job['paths']),items=items,unknowns=[])
            runs[key].append(dict(job=job,answer=a,usage=meter))
    return study,runs


def reviewed():
    s,r=study_data()
    q,m=series.mix(s,r,random.Random(120))
    review=series.blank(q)
    for row in review['marks']:
        mode,i,n=m['links'][row['tag']]
        row.update(family='missing',verdict='supported',match='miss',note='worker.py:4',
                   **dict.fromkeys(series.QUALITY,True))
        if mode=='team-1' and i==1:
            row.update(verdict='rejected',control='ok',match=None,family='good')
        if mode=='solo-1':
            row.update(verdict='uncertain',match=None)
    second=series.second(s,r,m,q,review)
    rows={v['tag']:v for v in review['marks']}
    extra=dict(digest=second['digest'],marks=[dict(rows[orig['tag']],tag='R'+str(i))
        for i,orig in enumerate(series.selection(s,r,m,q,review),1)])
    return s,r,m,q,review,second,extra


class Repeated(unittest.TestCase):
    def test_scores_and_false_alarms(self):
        data=reviewed()
        with self.assertRaises(ValueError):
            series.score(*data[:-1],data[4])
        result=series.score(*data)
        solo=result['modes']['solo']
        team=result['modes']['team']
        self.assertEqual(solo['frequency'],{'miss':1,'stale':0})
        self.assertEqual(solo['cases']['ratio'],0)
        self.assertEqual(team['cases']['ratio'],1)
        self.assertEqual(team['controlAlerts'],{'ok':1})
        self.assertEqual(team['hits'],2)
        self.assertEqual(team['possible'],4)
        self.assertEqual(result['runs']['team-2']['duplicates'],1)
        self.assertEqual(result['rechecked'],6)
        self.assertEqual(result['agreement']['exact'],6)
        self.assertEqual(result['agreement']['complete']['both'],4)
        from benchmark.view import repetitions
        result['items'][0]['anotherNote']='<script>'
        html=repetitions(data[0],data[1],result)
        self.assertIn('Согласие проверяющих',html)
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertIsNone(series.stability([set(),set()])['ratio'])

    def test_detected_without_usable_task_is_retained(self):
        data=reviewed()
        for row in data[-1]['marks']:
            row['testable']=False
        result=series.score(*data)
        stages=result['modes']['team']['outcomes']
        self.assertEqual(stages['detected']['every'],['miss'])
        self.assertEqual(stages['detected']['stableRecall'],.5)
        self.assertEqual(stages['accepted']['every'],[])
        self.assertTrue(stages['runs']['team-1']['lost']['miss'])
        from benchmark.view import repetitions
        page=repetitions(data[0],data[1],result)
        self.assertIn('Нашли, но задача требует доработки',page)
        self.assertIn('Приёмка',page)

    def test_conservative_disputes(self):
        data=reviewed()
        for row in data[-1]['marks']:
            row['minimal']=False
            if row['control']:
                row.update(verdict='supported',control=None)
            elif row['match']:
                row.update(match='stale')
        result=series.score(*data)
        self.assertEqual(result['disputed'],6)
        self.assertEqual(result['modes']['team']['hits'],0)
        summary=result['modes']['team']['outcomes']
        self.assertEqual(sum(len(r['disagreements']) for r in summary['runs'].values()),3)
        self.assertFalse(summary['detected']['any'])
        self.assertEqual(result['modes']['team']['controlAlerts']['ok'],0)
        self.assertEqual(result['runs']['team-1']['verdicts']['uncertain'],1)
        self.assertTrue(all(not r['usable'] for r in result['items']))

    def test_reject_ambiguous_case_ids_before_collecting_runs(self):
        study,_=study_data()
        manifest=study['manifest']
        snapshot=dict(files={'route.py':['']*5},revision=manifest['revision'])
        for field in ('reference','controls'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                bad=dict(manifest,**{field:{**manifest[field],' padded ':'example'}})
                series.plan(bad,plan(5),snapshot)

    def test_reject_stale_or_incomplete_inputs(self):
        for mutate in [lambda d:d[0]['manifest']['reference'].clear(),
                       lambda d:d[1]['team-1'].pop(), lambda d:d[2]['links'].pop('T1'),
                       lambda d:d[3]['items'].reverse(),lambda d:d[4]['marks'].pop(),
                       lambda d:d[5]['items'].pop(),lambda d:d[6]['marks'][0].update(verdict='skip'),
                       lambda d:d[6]['marks'][0].update(match='unexpected'),
                       lambda d:d[6]['marks'][0].update(testable=1)]:
            data=reviewed()
            mutate(data)
            with self.assertRaises(ValueError):
                series.score(*data)
        for change in [dict(snapshot='other'),dict(bytes=90001),dict(reads=31),dict(reviewers=True)]:
            s,r=study_data()
            r['team-1'][0]['usage'].update(change)
            with self.assertRaises(ValueError):
                series.mix(s,r)

    def test_recheck_binds_first_grade_even_for_one_item(self):
        s,r=study_data()
        for team in list(r.values())[1:]:
            for worker in team:
                worker['answer']['items']=[]
        q,key=series.mix(s,r)
        first=series.blank(q)
        row=first['marks'][0]
        row.update(family='shared',verdict='supported',note='path:2',**dict.fromkeys(series.QUALITY,True))
        packet=series.second(s,r,key,q,first)
        other=series.blank(packet)
        other['marks'][0].update(row,tag='R1',minimal=False)
        self.assertEqual(series.score(s,r,key,q,first,packet,other)['agreement']['exact'],0)
        row['minimal']=False
        updated=series.second(s,r,key,q,first)
        self.assertEqual(packet['items'],updated['items'])
        with self.assertRaisesRegex(ValueError,'first review'):
            series.score(s,r,key,q,first,packet,other)
        with self.assertRaisesRegex(ValueError,'Wrong review packet'):
            series.score(s,r,key,q,first,updated,other)

    def test_show_worker_and_missing_counter(self):
        s,r=study_data()
        for name in ['reads','bytes']:
            meter=r['team-2'][1]['usage']
            before=meter[name]
            meter[name]=0
            with self.assertRaisesRegex(ValueError,f'team-2/2.*{name}'):
                series.mix(s,r)
            meter[name]=before

    def test_empty_study_and_sampling(self):
        s,r=study_data()
        s['manifest'].pop('controls')
        s.pop('seal')
        s['seal']=fingerprint(s)
        for team in r.values():
            for sub in team:
                sub['answer']['items']=[]
        q,m=series.mix(s,r)
        empty=series.blank(q)
        second=series.second(s,r,m,q,empty)
        res=series.score(s,r,m,q,empty,second,series.blank(second))
        self.assertEqual(res['modes']['solo']['hits'],0)
        self.assertEqual(res['agreement']['paired'],0)
        _,r=study_data()
        q,m=series.mix(s,r)
        first=series.blank(q)
        for row in first['marks']:
            row.update(verdict='supported',family=row['tag'],note='check',**dict.fromkeys(series.QUALITY,True))
        self.assertEqual(len(series.second(s,r,m,q,first)['items']),4)

    def test_console_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            meta=trial.prepare('harbor',root/'fixture')
            repo=root/'fixture/project'
            import discovery
            mapping=discovery.discover(repo,meta['revision'])
            save(root/'map.json',mapping)
            window.start(root/'source',repo,meta['revision'],track=True)
            m=read(root/'fixture/judge.json')
            m['limits'].update(reviewers=2,items=None)
            save(root/'manifest.json',m)
            folder=root/'series'
            def run(*args):
                return subprocess.check_output([sys.executable,'-m','benchmark.series',folder,*args])
            run('start','--manifest',root/'manifest.json','--window',root/'source','--map',root/'map.json')
            for job in folder.glob('*/*/job.json'):
                from benchmark.delivery import counts
                window.request(job.parent,'show',['README.md:1'])
                self.assertEqual(counts(job.parent),{('README.md',1):1})
                save(job.parent/'answer.json',dict(visited=[],items=[],unknowns=['unknown']))
            run('mix')
            run('second')
            self.assertEqual(json.loads(run('score'))['project'],'harbor')


class Handlers(unittest.TestCase):
    def test_aliased_handlers_and_single_owner(self):
        paths=list(audit.mapped_paths(plan(4)).values())
        files={'route.py':['@r.get("/a")','@r.post("/b")','def same():','pass']}
        groups=survey.mechanisms(paths,files)
        self.assertEqual(groups[0]['paths'],['E1','E2'])
        batches=survey.partition(paths,files,2,17,5)
        self.assertEqual(sum(j['bytes'] for j in batches),17)
        self.assertEqual(sum(j['reads'] for j in batches),5)
        self.assertEqual(sum(len(j['shared']) for j in batches),1)
        self.assertTrue(any({'E1','E2'}<=j['paths'].keys() for j in batches))
        for n,p in enumerate(paths):
            p.update(surface='command',source=f'commands.json#/{n}',label='GET dir '+str(n))
        groups=survey.partition(paths,{'commands.json':[]},2,20,8)
        self.assertEqual(sum(j['shared'][0]['owner'] for j in groups),1)
        self.assertEqual(sum(len(j['paths']) for j in groups),4)

    def test_production_batches_keep_risk_and_blindness(self):
        from unittest.mock import patch
        from program import program
        from test_program import answer
        p=plan(6)
        shared=[dict(paths=['E2','E6'],file='route.py',kind='handler',name='checkout')]
        inv=dict(files=[],stats={},missing=[],unresolved=0,shared=shared)
        with patch('survey.collect',return_value=inv):
            s=program(p,mode='deep',repo='fixture',width=8,size=2,critical=['E1'])
        jobs=[j for j in s['jobs']+s['queue'] if j['role']=='trace']
        self.assertEqual([j['intent'] for j in jobs[:2]],['trace','independent'])
        self.assertEqual([p['key'] for p in jobs[1]['paths']],['E1'])
        chosen=next(j for j in jobs if 'shared' in j)
        self.assertEqual(chosen['shared'][0]['paths'],['E2','E6'])
        self.assertTrue(chosen['shared'][0]['owner'])
        self.assertTrue(audit.validate_reply(chosen,answer(chosen))['valid'])
        self.assertCountEqual([p['key'] for j in jobs if j['intent']=='trace' for p in j['paths']],
                              ['E1','E2','E3','E4','E5','E6'])

    def test_go_distinct_files_and_handlers(self):
        files={'one.go':['api.GET("/a", s.View)','api.GET("/b", s.View)','api.GET("/c", s.Edit)'],
               'two.go':['api.GET("/a", s.View)']}
        paths=[dict(key=str(i),source=name+':'+str(n+1),surface='http')
               for i,(name,n) in enumerate([('one.go',0),('one.go',1),('one.go',2),('two.go',0)])]
        self.assertEqual(survey.mechanisms(paths,files),
                         [dict(file='one.go',name='s.View',kind='handler',paths=['0','1'])])

    def test_probes_include_every_control_once(self):
        from benchmark import probes
        questions=probes.prepare(random.Random(13))
        response=dict(digest=fingerprint(questions),answers=[
            dict(id=k,verdict='defect',source='test') for k in questions])
        r=probes.grade(questions,response)
        self.assertEqual((r['found'],len(r['falseAlarms'])),(7,9))
        for row in response['answers']:
            row['verdict']='unknown'
        r=probes.grade(questions,response)
        self.assertEqual((r['found'],r['correctControls'],len(r['unknown'])),(0,0,16))
        with self.assertRaises(ValueError):
            probes.grade(questions,dict(response,digest='stale'))


class Reproduction(unittest.TestCase):
    def test_rejection_of_sample_applies_to_exact_copies(self):
        s,r=study_data()
        s['manifest'].pop('controls')
        s.pop('seal')
        s['seal']=fingerprint(s)
        task=r['solo-1'][0]['answer']['items'][0]
        for team in r.values():
            for sub in team:
                sub['answer']['items']=[task,task]
        q,key=series.mix(s,r,random.Random(40))
        key=json.loads(json.dumps(key,sort_keys=True))
        first=series.blank(q)
        for row in first['marks']:
            row.update(family='shared',verdict='supported',note='path:2',**dict.fromkeys(series.QUALITY,True))
        packet=series.second(s,r,key,q,first)
        other=series.blank(packet)
        for row in other['marks']:
            row.update(family='copy',verdict='rejected',note='note-'+row['tag'],**dict.fromkeys(series.QUALITY,False))
        result=series.score(s,r,key,q,first,packet,other)
        originals=series.selection(s,r,key,q,first)
        result_rows={row['tag']:row for row in result['items']}
        from benchmark.view import repetitions
        page=repetitions(s,r,result)
        for i,item in enumerate(originals,1):
            row=result_rows[item['tag']]
            self.assertEqual(row['anotherNote'],'note-R'+str(i))
            self.assertIn(row['anotherNote'],page)
            self.assertTrue(row['sampled'])
        self.assertEqual(sum(r['sampled'] for r in result_rows.values()),4)
        self.assertIn('По дословной копии',page)
        self.assertEqual(result['disputed'],12)
        self.assertEqual(result['agreement']['selected'],4)
        self.assertEqual(result['agreement']['paired'],1)
        self.assertEqual(result['agreement']['exact'],0)
        self.assertEqual(result['agreement']['complete']['primaryOnly'],1)
        self.assertEqual(len(result['agreement']['criteria']['verdict']['different']),1)
        self.assertFalse(result['modes']['solo']['findings']['union'])

    def test_reject_conflicting_reference_mappings(self):
        s,r,key,q,first,_,_=reviewed()
        for row in first['marks']:
            if key['links'][row['tag']][0]=='team-2' and key['links'][row['tag']][1]:
                row['match']='stale'
        check=series.second(s,r,key,q,first)
        rows={v['tag']:v for v in first['marks']}
        second=dict(digest=check['digest'],marks=[dict(rows[orig['tag']],tag='R'+str(i))
            for i,orig in enumerate(series.selection(s,r,key,q,first),1)])
        with self.assertRaisesRegex(ValueError,'Multiple case IDs'):
            series.score(s,r,key,q,first,check,second)

    def test_counter_is_stable_when_json_keys_are_sorted(self):
        files={'z.py':['zz'],'a.py':['aa']}
        for cmd,args in [('tree',[]),('find',['.'])]:
            self.assertEqual(window.serve(files,cmd,args,10),
                             window.serve(dict(sorted(files.items())),cmd,args,10))
