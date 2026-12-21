"""A study cannot gain credit just by submitting more text."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from benchmark import read, trial, window
from discovery import git


def example():
    manifest=dict(project='sample',revision='v1',limits=trial.LIMITS,reference={'R':'late update'})
    usage=dict(bytes=100,reads=3,reviewers=1)
    task=dict(id='DEV-001',kind='defect',priority='P2',source='store.py:43',title='late',
              cause='stale read',effect='old state wins',fix='guard write',acceptance='reverse commits')
    answer=dict(revision='v1',areas=dict.fromkeys(trial.AREAS,'evidence needed'),
                operations=[dict(name='new order',source='store:1',effect='stored',recovery='redo')],
                unknowns=[],items=[task.copy() for _ in range(4)])
    for i,row in enumerate(answer['items']):
        row['title']+=str(i)
    grades=trial.form(manifest,answer,usage)
    for row in grades['grades']:
        row.update(verdict='supported',note='store:2',**dict.fromkeys(trial.CRITERIA,True))
    a,b,c,d=grades['grades']
    a['family']=b['family']='late'
    c['family'],d['family']='other2','other3'
    a['match']=b['match']='R'
    b['duplicateOf']=1
    c['testable']=False
    d.update(verdict='uncertain',specific=False)
    return manifest,answer,usage,grades


class Trial(unittest.TestCase):
    def test_discovery_quality_and_duplicate_are_separate(self):
        data=example()
        result=trial.score(*data)
        self.assertEqual(result['uniqueSupported'],2)
        self.assertEqual(result['matched'],['R'])
        self.assertEqual(result['duplicates'],[2])
        self.assertEqual(result['ready'],[1])
        self.assertEqual(result['weak']['testable'],[3])
        data[3]['grades'][0]['minimal']=False
        other=trial.score(*data)
        self.assertFalse(other['readyMatches'])
        self.assertEqual(trial.compare(result,other)['both'],['R'])

    def test_two_causes_one_reference(self):
        m,a,u,form=example()
        g=form['grades'][1]
        g.update(family='independent',duplicateOf=None)
        s=trial.score(m,a,u,form)
        self.assertEqual(s['matched'],['R'])
        self.assertEqual(s['readyMatches'],['R'])
        self.assertEqual(s['ready'],[1,2])
        g.update(family=' LATE ')
        with self.assertRaises(ValueError):
            trial.score(m,a,u,form)

    def test_stale_forms_cannot_be_reused(self):
        manifest,answer,usage,grades=example()
        for modified in [dict(answer,revision='v2'),dict(answer,unknowns=['new']),
                         dict(answer,areas={}),dict(answer,items=answer['items']*3)]:
            with self.assertRaises(ValueError):
                trial.score(manifest,modified,usage,grades)
        for invalid in [dict(usage,reads=0),dict(usage,reads=True),dict(usage,bytes=180001),
                        dict(usage,reviewers=2),dict(usage,reads=61)]:
            with self.assertRaises(ValueError):
                trial.form(manifest,answer,invalid)
        for change in [dict(duplicateOf=None),dict(duplicateOf=3),dict(duplicateOf=True),
                       dict(match='missing'),dict(verdict='uncertain'),dict(minimal=1),
                       dict(number=4),dict(note=' ')]:
            g=deepcopy(grades)
            g['grades'][1].update(change)
            with self.assertRaises(ValueError):
                trial.score(manifest,answer,usage,g)
        with self.assertRaises(ValueError):
            trial.score(manifest,answer,usage,dict(grades,grades=grades['grades'][:-1]))
        with self.assertRaises(ValueError):
            trial.score(manifest,answer,dict(usage,bytes=99),grades)

    def test_missing_findings_and_different_limits(self):
        m,a,u,_=example()
        a['items']=[]
        baseline=trial.score(m,a,u,trial.form(m,a,u))
        self.assertFalse(baseline['ready'])
        self.assertEqual(baseline['missed'],['R'])
        for other in [dict(m,revision='v2'),dict(m,limits=dict(m['limits'],bytes=181000)),
                      dict(m,reference={'S':'other case'})]:
            current=dict(a,revision=other['revision'])
            with self.assertRaises(ValueError):
                trial.compare(baseline,trial.score(other,current,u,trial.form(other,current,u)))

    def test_export_frozen_input_and_meter(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            m=trial.prepare('folio',folder/'first')
            self.assertEqual(m,trial.prepare('folio',folder/'second'))
            with self.assertRaises(FileExistsError):
                trial.prepare('folio',folder/'first')
            project=folder/'first'/'project'
            names=git(project,'ls-tree','-r','--name-only',m['revision']).decode()
            self.assertNotIn('judge',names)
            self.assertNotIn('oracle',names)
            (project/'README.md').write_text('different')
            dest=folder/'window'
            window.start(dest,project,m['revision'])
            one,cut,usage=window.request(dest,'show',['README.md:1-2'])
            self.assertIn('# Folio',one)
            self.assertFalse(cut)
            self.assertEqual(usage['bytes'],len(one.encode()))
            result,_,usage=window.request(dest,'find',['def page','feed'])
            self.assertIn('folio/feed.py:',result)
            self.assertEqual(usage['reads'],2)
            self.assertEqual(usage,read(dest/'usage.json'))
            with self.assertRaises(ValueError):
                window.request(dest,'show',['README.md:x'])
            self.assertEqual(usage,read(dest/'usage.json'))
            self.assertIn('unavailable',window.request(dest,'show',['../judge.json'])[0])

    def test_caps_in_bytes_and_no_unbounded_range_allocation(self):
        files={'alpha':['й'*30]*1000}
        value,cut=window.serve(files,'show',['alpha:1-100000000000'],180000)
        self.assertTrue(cut)
        self.assertLessEqual(len(value.encode()),window.MAX_REPLY)
        value,cut=window.serve(files,'tree',[],3)
        self.assertTrue(cut)
        self.assertEqual(value,'alp')
        for mode,args in [('find',['needle']),('show',['a.json'])]:
            value,cut=window.serve({'a.json':['x'*700+'needle']},mode,args,180000)
            self.assertIn('needle',value)
            self.assertFalse(cut)


class Pair(unittest.TestCase):
    def test_masked_packets_order_and_first_occurrence(self):
        from benchmark import pair
        import random
        m,a,u,form=example()
        runs=[(a,u),(dict(a,items=a['items'][:1]),u)]
        packet,key,template=pair.mix(m,runs,random.Random(42))
        self.assertEqual({*packet},{'items','digest','revision','reference'})
        self.assertEqual({*packet['items'][0]},{'tag','task'})
        self.assertNotEqual(key['order'][0],[0,0])
        for mark,(v,i) in zip(template['marks'],key['order']):
            grade=form['grades'][i]
            mark.update({k:grade[k] for k in grade if k not in ('number','duplicateOf')})
            mark['family']='late' if i<2 else 'other'+str(i)
        template['marks'].reverse()
        forms,comparison=pair.split(m,runs,key,template,packet=packet)
        with self.assertRaises(ValueError):
            pair.split(m,runs,key,template,packet=dict(packet,items=[]))
        self.assertEqual(forms[0],form)
        self.assertEqual(comparison['both'],['R'])
        self.assertEqual(comparison['left']['duplicates'],[2])
        self.assertEqual(comparison['right']['ready'],[1])
        for mutate in [dict(template,digest='wrong'),dict(template,marks=template['marks'][:-1]),
                       dict(template,marks=template['marks'][:1]*5)]:
            with self.assertRaises(ValueError):
                pair.split(m,runs,key,mutate)
        with self.assertRaises(ValueError):
            pair.split(m,runs[::-1],key,template)
        with self.assertRaises(ValueError):
            pair.split(m,runs,dict(key,order=[[0,1]]*5),template)

    def test_pair_uses_same_snapshot_and_escapes_html(self):
        from benchmark import pair,view
        m,a,u,_=example()
        with self.assertRaises(ValueError):
            pair.mix(m,[(a,dict(u,snapshot='x')),(a,dict(u,snapshot='y'))])
        with self.assertRaises(ValueError):
            trial.validate(m,a,dict(u,revision='stale'))
        m['project']='<script>study</script>'
        a['items']=a['items'][:1]
        a['items'][0]['title']='<img>'
        runs=[(a,u),(a,u)]
        packet,key,review=pair.mix(m,runs)
        for mark in review['marks']:
            mark.update(family='a',verdict='supported',note='<svg>',**dict.fromkeys(trial.CRITERIA,True))
        forms,comparison=pair.split(m,runs,key,review)
        html=view.render(m,runs,forms,comparison)
        self.assertEqual(list(packet['items'][0]['task']),sorted(a['items'][0]))
        review['marks'][0]['match']='R'
        with self.assertRaises(ValueError):
            pair.split(m,runs,key,review)
        for tag in ('script','img','svg'):
            self.assertIn('&lt;'+tag+'&gt;',html)
            self.assertNotIn('<'+tag+'>',html)

    def test_json_requires_exact_safe_path(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            trial.prepare('parcel',Path(tmp)/'sample')
            project=Path(tmp)/'sample'/'project'
            for name in ('schema.json','other.json','secret.json','openapi.json'):
                (project/name).write_text('{}')
            subprocess.run(['git','add','--','*.json'],cwd=project,check=True)
            subprocess.run(['git','-c','user.name=Example','-c','user.email=example@example.invalid',
                            '-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',
                            'commit','-qm','fixture'],cwd=project,check=True)
            sha=git(project,'rev-parse','HEAD').decode().strip()
            self.assertNotIn('schema.json',window.snapshot(project,sha)['files'])
            self.assertEqual(window.start(Path(tmp)/'default',project,sha)['missingContracts'],['openapi.json'])
            self.assertFalse(window.start(Path(tmp)/'extra',project,sha,['openapi.json'])['missingContracts'])
            files=window.snapshot(project,sha,['schema.json'])['files']
            self.assertEqual(files['schema.json'],['{}'])
            self.assertNotIn('other.json',files)
            for name in ('../schema.json','*.json','secret.json','missing.json','README.md'):
                with self.assertRaises(ValueError):
                    window.snapshot(project,sha,[name])
