"""Real local Git snapshot plus synthetic review evidence."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from unittest.mock import patch

import bundle
from deep_audit import coverage
import discovery
import praxislint as pl


class Discovery(unittest.TestCase):
    def test_commit_only_and_packaged_helper(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git','-C',tmp,*args]).decode().strip()
            git('init','-q')
            (repo/'cli.py').write_text("raise Exception()\nparser.add_parser('print')\n")
            (repo/'web.go').write_text('r.POST("/ticket", print)\n')
            (repo/'web_test.go').write_text('r.GET("/ignored", ignored)\n')
            (repo/'ignored.py').symlink_to('web.go')
            (repo/'config.env').write_text('HIDDEN')
            git('add','.')
            git('-c','user.name=Demo','-c','user.email=demo@example.org',
                '-c','commit.gpgsign=false','-c','core.hooksPath=/dev/null','commit','-qm','fixture')
            sha = git('rev-parse','HEAD')
            (repo/'sub').mkdir()
            with self.assertRaisesRegex(ValueError,'root'):
                discovery.discover(str(repo/'sub'),sha)
            (repo/'cli.py').write_text('uncommitted')
            helper = repo/'helper.py'
            archive=repo/'skills.zip'
            bundle.build(archive)
            with ZipFile(archive) as z:
                helper.write_bytes(z.read('praxislint-review/scripts/discovery.py'))
            def invoke(*args, **kwargs):
                return json.loads(subprocess.check_output([sys.executable,*args],**kwargs))
            data = invoke(pl.ROOT/'praxislint.py','map',tmp,sha)
            self.assertEqual(data, invoke('-I',helper,tmp,sha))
            self.assertEqual([e['label'] for e in data['inventory']['entries']],
                             ['cli.py','print','POST /ticket'])
            self.assertEqual(data['inventory']['stats']['nonRegular'],1)
            self.assertNotIn('HIDDEN', json.dumps(data))
            result = invoke(pl.ROOT/'praxislint.py','coverage',input=json.dumps(data).encode())
            self.assertEqual(result['states'],{'candidate':3})
            with patch.object(discovery,'MAX_BYTES',1):
                self.assertEqual(discovery.discover(tmp,sha)['inventory']['stats']['overLimit'],2)

    def test_dynamic_routes_are_not_guessed(self):
        self.assertFalse(list(discovery.signals('app.py','@router.get(path)')))
        self.assertEqual(list(discovery.signals('tasks/jobs.py','async def work(ctx):')),
                         [('worker','work','work',':1')])
        self.assertEqual(list(discovery.signals('app.py','@router.post(\n "/ship")')),
                         [('http','router','POST /ship',':1')])
        self.assertEqual(list(discovery.signals('routes.py','@router.post("")')),
                         [('http','router','POST <mount>',':1')])
        self.assertFalse(list(discovery.signals('client.py','client.get("")')))
        self.assertFalse(list(discovery.signals('commands.json','{}')))
        self.assertFalse(list(discovery.signals('commands.json','[] bad')))
        self.assertFalse(discovery.eligible('vendor/router.go'))

    def test_bad_revision_never_starts_git(self):
        with patch.object(discovery,'git') as git:
            for value in ['HEAD','../main','--help','a'*41]:
                with self.assertRaises(ValueError):
                    discovery.discover('.',value)
            git.assert_not_called()


def demo():
    return json.loads((pl.ROOT/'examples/deep.json').read_text())


class Coverage(unittest.TestCase):
    def test_path_coverage_and_risk_queue(self):
        data = demo()
        orig = deepcopy(data)
        r = coverage(data)
        self.assertEqual(orig, data)
        self.assertEqual(len(r['tasks']),1)
        self.assertEqual(len(r['followUps']),1)
        self.assertEqual(r['nextBatch'][0]['operation'],'print')
        self.assertEqual(len(r['deferred']),1)
        m = r['operations'][0]['matrix']
        self.assertIn('DAT-001',m['E1']['FAIL'])
        self.assertIn('DAT-001',m['late']['UNKNOWN'])
        self.assertIn('DAT-001',m['parallel']['SKIPPED'])
        self.assertEqual(r['operations'][0]['state'],'incomplete')
        self.assertEqual(sum(sum(group.values()) for group in r['coverageByKind'].values()),
                         4*len(pl.load()[2]))

    def test_revision_and_inventory_validation(self):
        for key,value in [('revision','other'),('kinds',['product']),('mode','diff')]:
            data=demo()
            data['audit'][key]=value
            with self.assertRaises(ValueError):
                coverage(data)
        data=demo()
        data['inventory']['entries'].pop()
        with self.assertRaises(ValueError):
            coverage(data)

    def test_do_not_hide_or_double_assign(self):
        data = demo()
        op = data['audit']['operations'].pop()
        self.assertEqual(coverage(data)['unassigned'], ['E2'])
        data['excluded'] = [dict(entries=['E2'],reason='outbound',source='client.py')]
        self.assertFalse(coverage(data)['unassigned'])
        data['audit']['operations'].append(op)
        with self.assertRaises(ValueError):
            coverage(data)
        data.pop('excluded')
        op['paths']=['generic']
        with self.assertRaises(ValueError):
            coverage(data)

    def test_require_confirmation_and_support_manual_paths(self):
        data = demo()
        op = data['audit']['operations'][1]
        op['observations'] = []
        with self.assertRaises(ValueError):
            coverage(data)
        op.update(entries=[],paths=['custom'],source='contract',effect='read',
                  risk='medium',reason='used by staff')
        self.assertEqual(coverage(data)['operations'][1]['state'],'pending')
        self.assertEqual(coverage(data)['unassigned'],['E2'])

    def test_budget(self):
        data=demo()
        for n in [-1,True,None,9]:
            with self.assertRaises(ValueError):
                coverage(dict(data,budget=n))
        r=coverage(dict(data,budget=0))
        self.assertEqual(r['nextBatch'],[])
        self.assertEqual(len(r['deferred']),2)

    def test_same_cell_remains_open_when_issue_and_partial_coexist(self):
        data=demo()
        op=data['audit']['operations'][0]
        op['paths']=['E1']
        failure=op['observations'][0]
        op['observations']=[failure,dict(failure,status='PARTIAL',cause='another mechanism')]
        r=coverage(data)
        self.assertIn('DAT-001',r['operations'][0]['matrix']['E1']['FAIL'])
        self.assertEqual(len(r['tasks']),1)
        self.assertEqual(len(r['followUps']),1)

    def test_html_escapes_untrusted_text(self):
        from deep_audit import render
        data=demo()
        data['audit']['operations'][0]['operation']='<script>alert(1)</script>'
        page=render(data)
        self.assertNotIn('<script>',page)
        self.assertIn('&lt;script&gt;',page)
        self.assertIn('DAT-001',page)

    def test_all_assessed_requires_every_path(self):
        data=demo()
        op=data['audit']['operations'][0]
        op['observations']=[]
        op['facts']=[dict(key=k,value=False,source='contract') for k in pl.load()[0]]
        op.update(complete=True,eventSource='snapshot')
        op['paths']=['E1']
        data['audit']['operations']=[op]
        ids=coverage(data)['operations'][0]['matrix']['E1']['SKIPPED']
        op['observations']=[dict(id=k,path='E1',status='PASS',source='contract') for k in ids]
        self.assertEqual(coverage(data)['states'],{'assessed':1})
        op['paths'].append('new')
        self.assertEqual(coverage(data)['states'],{'incomplete':1})

    def test_queue_diversity(self):
        d=demo()
        d['budget']=2
        d['audit']['operations']=[
            dict(component=c,operation=o,entries=[],paths=['p'],source='contract',
                 effect='output',risk='medium',reason='medium risk')
            for c,o in [('one','a'),('one','b'),('two','a')]]
        self.assertEqual([x['component'] for x in coverage(d)['nextBatch']],['one','two'])

    def test_policy_survives_without_finding(self):
        from deep_audit import render
        data=demo()
        baseline=render(data)
        data['audit']['adopted']=['DAT-003']
        r=coverage(data)
        self.assertTrue(r['operations'][0]['rules']['DAT-003']['adopted'])
        self.assertEqual(r['operations'][0]['rules']['DAT-001']['level'],'must')
        self.assertFalse(r['operations'][0]['rules']['DAT-001']['adopted'])
        self.assertNotEqual(render(data),baseline)
        data['audit']['adopted'].append('DAT-001')
        self.assertIn('Принято · DAT-001',render(data))

    def test_next_pass_prefers_untouched_component_at_equal_risk(self):
        d=demo()
        ops=d['audit']['operations']
        ops[1].update(operation='api',risk='high',source='doc',effect='read',reason='critical')
        ops.append(dict(component='print.py',operation='copy',entries=[],paths=['copy'],
                        source='contract',effect='print',risk='high',reason='duplicate'))
        result=coverage(d)
        self.assertEqual(result['nextBatch'][0]['component'],'status.py')
        ops[1]['risk']='medium'
        self.assertEqual(coverage(d)['nextBatch'][0]['component'],'print.py')
