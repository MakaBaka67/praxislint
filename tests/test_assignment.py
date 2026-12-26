"""One issued program job, for a separate reader with no session history."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from discovery import fingerprint
import program as engine
from program import program
from test_program import answer, plan


class Assignment(unittest.TestCase):
    def setUp(self):
        self.m=plan(2)
        self.rev=self.m['audit']['revision']
        self.project=dict(id='private-ledger',stage='Test',constraints=['offline'])
        self.state=program(self.m,width=3,project=self.project,mode='full')

    def pick(self,s,n):
        return engine.assignment(s,n,self.m,self.rev,self.project)

    def test_partial_wave_and_pause(self):
        a,b,c=self.state['jobs']
        s=program(self.state,[answer(b)])
        snapshot=deepcopy(s)
        self.assertEqual(self.pick(s,3),c)
        self.assertEqual(self.pick(s,1),a)
        self.assertEqual(s,snapshot)
        for n in (0,-1,True,1.0,2,4):
            with self.assertRaises(ValueError):
                self.pick(s,n)
        paused=program(s,pause=True)
        with self.assertRaises(ValueError):
            self.pick(paused,1)
        self.assertEqual(self.pick(program(paused,resume=True),1),a)

    def test_context(self):
        for m,r,p in [(None,self.rev,self.project),(dict(self.m,budget=3),self.rev,self.project),
                      (self.m,None,self.project),(self.m,'d'*40,self.project),
                      (self.m,self.rev,None),(self.m,self.rev,dict(self.project,id='other'))]:
            with self.assertRaises(ValueError):
                engine.assignment(self.state,1,m,r,p)
        with patch.object(engine.pl,'digest',return_value='0'*64):
            with self.assertRaisesRegex(ValueError,'Changed catalog'):
                self.pick(self.state,1)
        for bad in (self.m,{},dict(self.state,width=1)):
            with self.assertRaises(ValueError):
                self.pick(bad,1)
        for change in ('duplicate','damaged','extra'):
            bad=deepcopy(self.state)
            job=bad['jobs'][0]
            if change=='duplicate':
                bad['jobs'].append(job)
            elif change=='damaged':
                job['token']='wrong'
            else:
                job['history']=[]
                job.pop('token')
                job['token']=fingerprint([bad['session'],job])[:24]
            bad.pop('seal')
            bad['seal']=fingerprint(bad)
            with self.assertRaises(ValueError):
                self.pick(bad,1)

    def test_retry_replaces_unavailable_assignment(self):
        s=program(self.m,width=8,project=self.project,mode='full')
        while s['jobs'] and s['jobs'][0]['role']!='verify':
            s=program(s,[answer(self.pick(s,j['number'])) for j in s['jobs']])
        job=s['jobs'][0]
        stopped=program(s,[dict(token=job['token'],unavailable='No reader')])
        with self.assertRaises(ValueError):
            self.pick(stopped,job['number'])
        retry=program(stopped,retry=True)
        with self.assertRaises(ValueError):
            self.pick(retry,job['number'])
        replacement=self.pick(retry,retry['jobs'][0]['number'])
        self.assertEqual(replacement['retryOf'],job['number'])
        self.assertNotEqual(job['token'],replacement['token'])
        self.assertTrue(engine.audit.validate_reply(replacement,answer(replacement))['valid'])
        self.assertFalse(program(retry,[answer(replacement)])['jobs'])

    def test_challenge_guides_a_separate_reviewer(self):
        job=dict(token='sample',number=1,revision=self.rev,digest=self.state['digest'],
                 round=1,role='verify',claims=[dict(key='F1.1',challenge=True)])
        reply=answer(job)
        row=reply['verdicts'][0]
        for row['decision'] in ('confirmed','disputed'):
            with self.assertRaisesRegex(ValueError,'counterexample and quality'):
                engine.audit.validate_reply(job,reply)
        row['decision']='invalid'
        with self.assertRaisesRegex(ValueError,'Invalid decision'):
            engine.audit.validate_reply(job,reply)
        row['decision']='unknown'
        self.assertTrue(engine.audit.validate_reply(job,reply)['valid'])
        row.update(decision='disputed',counterexample='client.py:19 returns before write',
                   quality=dict(supported=False,minimal=True,testable=True,priority=False,rule=True))
        self.assertTrue(engine.audit.validate_reply(job,reply)['valid'])

    def test_cli_only_one_job(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for f,obj in [('map',self.m),('project',self.project)]:
                (root/f).write_text(json.dumps(obj),encoding='utf8')
            cli=Path(engine.__file__).with_name('praxislint.py')
            def invoke(*flags):
                return subprocess.run([sys.executable,cli,'program','--assignment','3','--revision',self.rev,
                    '--expect-map','map','--project','project',*flags],text=True,cwd=root,
                    input=json.dumps(self.state),capture_output=True)
            result=invoke()
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),self.state['jobs'][2])
            self.assertNotIn(self.project['id'],result.stdout)
            for flag,value in [('--assignment','3'),('--expect-map','map'),('--revision',self.rev),
                               ('--project','project')]:
                result=invoke(flag,value)
                self.assertEqual(result.returncode,2,flag)
                self.assertEqual(result.stdout,'')
                self.assertIn(flag,result.stderr)
            for args in ['--reply absent','--export','--html','--mode full','--width 0','--limit 0',
                         '--pause','--expand-map','--flows absent','--preview','--retry-unavailable']:
                result=invoke(*args.split())
                self.assertEqual(result.returncode,2,args)
                self.assertEqual(result.stdout,'')
                self.assertIn('--assignment',result.stderr)
                self.assertNotIn('Traceback',result.stderr)
