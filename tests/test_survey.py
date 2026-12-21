"""Coverage counts completed evidence, not dispatch or file presence."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import audit
import audit_view
import discovery
import survey
from benchmark import team, trial, window, read
from program import program
from test_waves import plan
from test_program import answer
from test_trial import example


class Navigation(unittest.TestCase):
    def test_rotate_components_and_operations_after_risk(self):
        p=plan(6)
        for i,name in enumerate('aaabbc'):
            p['audit']['operations'][i]['component']=name
        p['audit']['operations'][1]['operation']=p['audit']['operations'][0]['operation']
        paths=list(audit.mapped_paths(p).values())
        self.assertEqual([v['key'] for v in survey.ordered(paths)],
                         ['E1','E4','E6','E3','E5','E2'])
        self.assertEqual(survey.ordered(paths,['E5'])[0]['key'],'E5')
        s=program(plan(6),mode='deep',size=1,critical=['E5'],width=8)
        a,b=[j for j in s['jobs'] if j['role']=='trace'][:2]
        self.assertEqual((a['lens'],b['lens']),('forward','reverse'))
        self.assertEqual([a['paths'][0]['key'],b['paths'][0]['key']],['E5','E5'])
        self.assertNotIn('claims',b)
        self.assertTrue(audit.validate_reply(b,answer(b))['valid'])

    def test_blind_pair_matches_critical_entry_even_when_surfaces_differ(self):
        p=plan(2)
        p['inventory']['entries'][1]['surface']='worker'
        p['inventoryDigest']=discovery.fingerprint(p['inventory'])
        s=program(p,mode='standard',size=1,critical=['E1','E2'],width=4)
        self.assertEqual([j['paths'][0]['key'] for j in s['jobs'] if j['role']=='trace'],['E1','E1'])

    def test_confirmed_location_and_too_many_reviewers(self):
        paths=[dict(key='E1',source='route.py:1',context={'source':'missing.py:9–12'})]
        self.assertEqual(survey.inspect(paths,{'route.py':''})['missing'],['missing.py'])
        with self.assertRaises(ValueError):
            survey.sample(paths,2,90,10)

    def test_quoted_contract_paths(self):
        files={'src/a.go':'//go:embed "two words.json" \x60data/one two.json\x60',
               'src/b.rs':'include_str!("some schema.json")'}
        self.assertEqual(survey.inspect([],files)['missing'],
                         ['src/data/one two.json','src/some schema.json','src/two words.json'])
        broken=survey.inspect([],{'src/c.go':'//go:embed "unfinished quote'})
        self.assertEqual(broken['unresolved'],1)
        self.assertFalse(broken['missing'])

    def test_local_contracts_and_exclusions(self):
        paths=[dict(key='E1',source='service/api.json#/2'),dict(key='E2',source='start.go:5')]
        files={'start.go':'//go:embed rules.json secret.json *.yaml',
               'lib/start.ts':'import schema from "./schema.json"'}
        s=survey.inspect(paths,files)
        self.assertEqual(s['missing'],['lib/schema.json','rules.json','service/api.json'])
        self.assertNotIn('secret.json',str(s))
        self.assertEqual(s['unresolved'],2)
        files.update({name:'' for name in s['missing']})
        self.assertFalse(survey.inspect(paths,files)['missing'])

    def test_revisit_unknown_and_contract_only_once(self):
        p=plan(1)
        inputs=survey.inspect(list(audit.mapped_paths(p).values()),
                              {'route.py':'','openapi.yaml':'paths: {}'})
        with patch('survey.collect',return_value=dict(inputs,stats={})):
            s=program(p,mode='deep',repo='project',width=8,limit=40)
        api=next(j for j in s['jobs'] if 'contracts' in j)
        skipped=dict(answer(api),materials=[dict(file='openapi.yaml',status='unknown',source='pending')])
        for update in [dict(file='else'),dict(status='ok'),dict(source=' ')]:
            bad=deepcopy(skipped)
            bad['materials'][0].update(update)
            with self.assertRaises(ValueError):
                audit.validate_reply(api,bad)
        replies=[]
        for j in s['jobs']:
            r=answer(j) if j!=api else skipped
            if j['role']=='trace':
                r['subjects'][0]['checks'][0].update(status='UNKNOWN',nextCheck='read contract')
            replies.append(r)
        s=program(s,replies)
        self.assertEqual(s['phase'],'follow-up')
        self.assertTrue(any(j.get('paths') for j in s['jobs']))
        j=next(j for j in s['jobs'] if j['intent']=='materials')
        self.assertEqual(j['lens'],'gap')
        r=program(s,report=True)
        self.assertTrue(r['limitedEvidence'])
        self.assertIn('openapi.yaml',audit_view.render(r))
        checked=dict(answer(j),materials=[dict(file='openapi.yaml',status='checked',source='openapi.yaml:1')])
        s=program(s,[checked if x==j else answer(x) for x in s['jobs']])
        while s['jobs']:
            self.assertEqual(s['phase'],'verify')
            s=program(s,list(map(answer,s['jobs'])))
        r=program(s,report=True)
        self.assertFalse(r['contractCoverage']['open'])
        self.assertFalse(r['limitedEvidence'])
        self.assertEqual(r['pathCoverage'][0]['decided'],1)


class Team(unittest.TestCase):
    def test_manual_paths_remain_distinct(self):
        p=plan(0)
        p['audit']['operations']=[dict(component='mail',operation='send',entries=[],
            paths=['retry','cancel'],source='queue.py:6',effect='sent',risk='unknown',reason='review')]
        s=team.prepare(p,{},dict(trial.LIMITS,reviewers=3,items=None))
        self.assertIn('retry',team.job(s,0)['paths']['U1P1'])
        self.assertIn('cancel',team.job(s,1)['paths']['U1P2'])

    def test_budget_and_disjoint_jobs(self):
        paths=list(audit.mapped_paths(plan(11)).values())
        shares=survey.sample(paths,3,101,29)
        self.assertEqual(sum(s['bytes'] for s in shares),101)
        self.assertEqual(sum(s['reads'] for s in shares),29)
        self.assertEqual(shares[-1]['bytes'],20)
        self.assertCountEqual([k for s in shares for k in s['paths']],[p['key'] for p in paths])
        with self.assertRaises(ValueError):
            survey.remaining(paths,['E12'])
        with self.assertRaises(ValueError):
            survey.sample(paths,3,99,3)

    def test_cli_revisit_and_replay(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            info=trial.prepare('parcel',folder/'repo')
            repo=folder/'repo'/'project'
            revision=info['revision']
            window.start(folder/'snapshot',repo,revision,track=True)
            p=plan(7)
            p['inventory']['revision']=p['audit']['revision']=revision
            p['inventoryDigest']=discovery.fingerprint(p['inventory'])
            (folder/'map').write_text(json.dumps(p))
            dest=folder/'team'
            def command(mode,*options):
                subprocess.run([sys.executable,'-m','benchmark.team',mode,dest,*options],
                               capture_output=True,check=True)
            command('start','--map',folder/'map','--window',folder/'snapshot')
            used=set()
            def respond(i):
                dest_i=dest/str(i)
                job=read(dest_i/'job.json')
                self.assertFalse(set(job['paths']) & used)
                if i==3:
                    self.assertEqual(len(job['paths']),5)
                key=next(iter(job['paths']))
                used.add(key)
                from benchmark.delivery import counts
                _,_,meter=window.request(dest_i,'show',['README.md:1'])
                self.assertEqual(counts(dest_i),{('README.md',1):1})
                self.assertEqual(meter['reads'],1)
                a=example()[1]
                a['revision']=revision
                a['operations'][0]['paths']=[key]
                (dest_i/'answer.json').write_text(json.dumps(a))
            respond(1)
            respond(2)
            with self.assertRaises(subprocess.CalledProcessError):
                command('merge')
            command('next')
            respond(3)
            command('merge')
            study=read(dest/'study.json')
            a=read(dest/'merged/answer.json')
            u=read(dest/'merged/usage.json')
            self.assertEqual(len(a['items']),12)
            self.assertEqual(u['reviewers'],3)
            self.assertEqual(len(read(dest/'merged/coverage.json')['remaining']),4)
            trial.validate_answer(revision,study['limits'],a,u)
            runs=[tuple(read(dest/str(i)/(f+'.json')) for f in ('job','answer','usage')) for i in (1,2,3)]
            for change in [dict(bytes=36001),dict(snapshot='changed'),dict(reviewers=2)]:
                invalid=deepcopy(runs)
                invalid[2][2].update(change)
                with self.assertRaises(ValueError):
                    team.combine(study,invalid)
            runs[0][1]['operations'][0]['paths']=['E501']
            with self.assertRaises(ValueError):
                team.combine(study,runs)
