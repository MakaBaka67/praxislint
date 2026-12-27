"""The smallest missing object must remain visible across checkpoint boundaries."""
from copy import deepcopy
import unittest

from audit_view import render
from expected import solo
from program import program
from test_audit import practice
from test_waves import plan


class Expected(unittest.TestCase):
    def test_objects_events_and_component_isolation(self):
        m = plan(2)
        m['targets'] = {'system': ['east', 'west'], 'component': ['jobs']}
        first, second = m['audit']['operations']
        first.update(events=['user.changed'], eventSource='diff:1')
        second.update(component='mobile')
        preview = program(m, mode='exhaustive', estimate=True)['expected']
        groups = {(o['scope'], o['target']):o['checks'] for o in preview['objects']}
        self.assertEqual(set(n for s,n in groups if s=='component'), {'test','mobile','jobs'})
        self.assertIn('ARC-001',groups['system','east'])
        self.assertIn('ARC-001',groups['system','west'])
        self.assertNotIn('ARC-001',groups['component','jobs'])
        self.assertIn('DOC-003',groups['operation',first['operation']])
        self.assertNotIn('DOC-003',groups['operation',second['operation']])
        self.assertEqual(groups['change','change']['DOC-003']['level'], 'unknown')
        self.assertEqual(preview['total'],preview['open'])
        state=program(m,mode='exhaustive',width=8)
        job=next(j for j in state['jobs'] if 'ARC' in j['areas'])
        sub=dict(scope='system',target='east',facts={'boundary':True},source='spec:2',
                 checks=[dict(id='ARC-001',status='PASS',source='map:4')])
        paused=program(state,[practice(job,sub)],pause=True)
        out=program(paused,report=True)
        self.assertEqual(out['completion'],'PAUSED')
        self.assertEqual(out['expected']['open'],preview['open']-1)
        self.assertIn('west',render(out))
        self.assertEqual(program(program(paused,resume=True),report=True)['expected'],out['expected'])
        changed=deepcopy(m)
        changed['targets']['system'].pop()
        with self.assertRaisesRegex(ValueError,'policy changed'):
            program(paused,resume=True,expected_map=changed)

    def test_solo_cli_round_trip_in_source_and_installed_skill(self):
        import json
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile
        import bundle

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'skills.zip'
            bundle.build(archive)
            with ZipFile(archive) as skills:
                skills.extractall(root)
            runner = root / bundle.REVIEW / 'scripts' / 'runner.py'
            source = Path(__file__).resolve().parents[1]
            current = source / 'examples' / 'exhaustive.json'
            mapped = json.loads(current.read_text())
            packet = root / 'answers.json'
            flags = ['--expect-map', current, '--revision', mapped['audit']['revision']]

            def invoke(data, *args, reject=False):
                result = subprocess.run([sys.executable, *cmd, 'program', *args],
                                        cwd=root, input=json.dumps(data), text=True, capture_output=True)
                if reject:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual(result.stdout, '')
                    return
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)

            for cmd in (['-EsB', source / 'praxislint.py'], ['-IB', runner]):
                with self.subTest(entry=cmd[-1].name):
                    state = invoke(mapped, '--mode', 'exhaustive', '--width', '8')
                    job = next(j for j in state['jobs'] if 'ARC' in j['areas'])
                    subject = dict(scope='system', target='dispatch', facts={}, source='router.md:4',
                                   checks=[dict(ids=['ARC-001', 'ARC-002'], status='UNKNOWN',
                                                source='router.md:4', shared='Missing boundary',
                                                nextCheck='Read handoff contract')])
                    packet.write_text(json.dumps(dict(replies=[practice(job, subject)])))
                    second = invoke(state, '--solo', packet, *flags)
                    self.assertEqual(len(second['history']), 1)
                    invoke(second, '--solo', packet, *flags, reject=True)
                    paused = invoke(second, '--pause', *flags)
                    report = invoke(paused, '--export')
                    self.assertEqual(report['completion'], 'PAUSED')
                    self.assertEqual(report['expected']['counts']['UNKNOWN'], 2)
                    self.assertEqual(report['expected']['total'], report['expected']['open'] + 2)
                    self.assertEqual(invoke(paused, '--resume', *flags), second)
                    invoke(paused, '--resume', '--revision', 'c' * 40, reject=True)

    def test_solo_expansion_cannot_confirm_or_invent(self):
        state=program(plan(1),mode='exhaustive',width=8,critical=['E1'])
        job=state['jobs'][0]
        sub=dict(scope='system',target='system',facts={},source='spec:2',
                 checks=[dict(ids=['ARC-001','ARC-002'],status='UNKNOWN',source='map:4',
                              shared='External boundaries not listed',nextCheck='Read contracts')])
        packet=dict(replies=[practice(job,sub)])
        before=deepcopy(packet)
        updated=program(state,solo(state,packet))
        self.assertEqual(before,packet)
        self.assertEqual(program(updated,report=True)['expected']['counts']['UNKNOWN'],2)
        with self.assertRaises(ValueError):
            solo(updated,packet)
        sub['checks'][0]['status']='FAIL'
        with self.assertRaises(ValueError):
            solo(state,packet)
        with self.assertRaises(ValueError):
            solo({'jobs':[dict(token='a',role='verify')]},dict(replies=[dict(token='a')]))
        with self.assertRaises(ValueError):
            program(dict(plan(1),targets={'component':[]}),mode='exhaustive')

class SnapshotBoundary(unittest.TestCase):
    def test_sensitive_paths_and_labels_in_both_maps(self):
        import json
        from pathlib import Path
        import subprocess
        from tempfile import TemporaryDirectory
        import discovery
        with TemporaryDirectory() as root:
            def git(*args):
                return subprocess.check_output(['git','-C',root,*args],text=True).strip()
            git('init','-q')
            marker='Z'*36
            Path(root,'credentials.py').write_text('def hidden_job(): pass')
            Path(root,'routes.py').write_text(
                'api.get("/ok")\napi.get("/'+marker+'")\n'+marker+'.get("/hidden")')
            git('add','.')
            git('-c','user.name=Demo','-c','user.email=demo@example.org','-c','commit.gpgsign=false',
                '-c','core.hooksPath=/dev/null','commit','-qm','fixture')
            for extra in (False,True):
                data=discovery.discover(root,git('rev-parse','HEAD'),registrations=extra)
                self.assertNotIn(marker,json.dumps(data))
                self.assertNotIn('credentials.py',json.dumps(data))
                self.assertIn('GET /ok',json.dumps(data))
                self.assertGreater(data['inventory']['stats']['redacted'],0)
                self.assertTrue(program(program(data,mode='exhaustive'),report=True)['limitedEvidence'])
