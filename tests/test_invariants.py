"""Portable, evidence-based failure plans on arbitrary inputs."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import audit
import audit_view
import depth
import discovery
import flows
from program import program
from test_program import answer
from test_waves import plan
from test_audit import proposal,practice
import test_depth


def card(**values):
    obj=dict(paths=['E1'],promise='Every accepted item has one receipt',effect='Caller sees a receipt',
             at='daemon.py:1',risk='high',reason='Effects cannot be undone',
             traits=['effect','concurrent','deadline'],evidence=[dict(kind='test',at='routes.py:2')])
    obj.update(values)
    return obj


def scenario(job):
    reply=answer(job)
    reply['results']=[]
    for case in job['scenarios']:
        row=dict(case=case['id'],source='app.ts:3',checks=[dict(id='DEV-001',path='E1')],
                 fault='check '+case['id'],persisted='value',observed='result',
                 recovery='restart',counterexample='independent keys')
        if case['id']=='contract':
            row['comparison']=dict(docs='guide:6',code='app.ts:3',test='test.ts:4')
        reply['results'].append(row)
    return reply


class Invariants(unittest.TestCase):
    setUp=test_depth.Depth.setUp
    start=test_depth.Depth.start

    def test_profile_changes_questions_even_without_parser(self):
        for surface in ('library','script','event','device','pipeline'):
            p=plan(1)
            p['inventory']['entries'][0].update(surface=surface,source='module.any:2')
            p['inventoryDigest']=discovery.fingerprint(p['inventory'])
            for traits,expected,absent in [
                    (['output'],['consumer'],['lost-result','delivery']),
                    (['rollback','versioned'],['stale','compensation'],['consumer']),
                    (['batch','collection'],['membership','boundary','partial'],['expiry']),
                    (['queue','retry'],['delivery','lost-result'],['compensation']),
                    (['stream','deadline'],['expiry','stream-end'],['membership']),
                    (['artifact','bounded'],['boundary','readback'],['expiry']),
                    (['optional','validation'],['missing-value','input-domain'],['delivery'])]:
                flow=flows.from_cards(p,[card(traits=traits)])['flows'][0]
                cases={c['id'] for c in flows.scenarios(flow)}
                self.assertTrue(set(expected)<=cases)
                self.assertFalse(cases.intersection(absent))

    def test_discover_then_reverse_without_leaking_prior_answers(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for job in s['jobs']:
            row=answer(job)
            if 'discover' in job:
                row.update(invariants=[card(),card()])
                row['subjects'][0]['source']='not-a-hint'
            replies.append(row)
        s=program(s,replies,pause=True)
        self.assertEqual(program(s,report=True)['completion'],'PAUSED')
        s=program(s,resume=True)
        while s['jobs'][0]['role']=='verify':
            s=program(s,list(map(answer,s['jobs'])))
        self.assertEqual(len(s['jobs']),1)
        j=s['jobs'][0]
        self.assertEqual(j['intent'],'scenario')
        self.assertEqual(j['lens'],'reverse')
        self.assertNotIn('not-a-hint',str(j))
        self.assertEqual(s['critical'],['E1'])
        a=scenario(j)
        self.assertTrue(audit.validate_reply(j,a)['valid'])
        bad=deepcopy(a)
        del bad['results'][0]['comparison']
        with self.assertRaises(ValueError):
            audit.validate_reply(j,bad)
        bad=deepcopy(a)
        bad['results'][1]['fault']=bad['results'][0]['fault']
        with self.assertRaises(ValueError):
            audit.validate_reply(j,bad)
        # The old fixture cites two files outside this commit. Neither an
        # accepted result nor a valid job envelope can resolve those links.
        pending = program(program(s,[a]),report=True)
        self.assertEqual(pending['scenarioCoverage']['open'],len(a['results']))
        self.assertEqual({r['reason'] for r in pending['flowSources']['open']},{'unindexed'})
        for result in a['results']:
            result['source']='routes.py:2–3, daemon.py:1'
        a['subjects'][0]['checks'][0]['source']='routes.py:3 observable return'
        contract = program(program(s,[a]), report=True)
        self.assertEqual(contract['scenarioCoverage']['open'],1)
        self.assertEqual({r['field'] for r in contract['flowSources']['open']},
                         {'comparison/code','comparison/docs','comparison/test'})
        a['results'][0]['comparison']=dict(code='routes.py:3',docs='no published guide',test='daemon.py:2')
        s=program(s,[a])
        r=program(s,report=True)
        self.assertEqual(r['invariantCoverage']['assigned'],['E1'])
        self.assertEqual(r['invariantCoverage']['open'],['E2'])
        self.assertEqual(r['scenarioCoverage']['open'],0)
        self.assertIn('test.ts:4',audit_view.render(contract))
        self.assertIn('no published guide',audit_view.render(r))
        self.assertTrue(any(job['intent']=='independent' for job in s['jobs']))

    def test_small_scope_unknown_and_critical(self):
        for critical in ([],['E1']):
            s=self.start(critical=critical)
            s=program(s,list(map(answer,s['jobs'])))
            j=next(j for j in s['jobs'] if j['intent']=='trace')
            for invalid in [card(paths=['Z']),card(at='routes.py:7'),card(traits=['vendor']),
                            card(evidence=[dict(kind='docs',at='else:8')]),card(promise=' ')]:
                with self.assertRaises(ValueError):
                    program(s,[dict(answer(j),invariants=[invalid])])
            s=program(s,[dict(answer(j),invariants=[dict(paths=['E1'],simple='local read only',at='daemon.py:1'),
                                                  dict(paths=['E2'],unknown='missing client')])])
            r=program(s,report=True)
            self.assertEqual(r['invariantCoverage']['simple'],[] if critical else ['E1'])
            self.assertIn('E2',r['invariantCoverage']['open'])
            self.assertNotIn('scenarioCoverage',r)
        self.assertNotIn('discoverPromises',program(self.map,mode='quick'))

    def test_generated_scenarios_preserve_final_verification_slot(self):
        s=program(self.map,mode='exhaustive',repo=self.root,width=1,limit=13)
        while s['phase']=='search':
            job=s['jobs'][0]
            reply=answer(job)
            if job['intent']=='trace':
                reply.update(subjects=[],invariants=[card(),card(promise='Different commitment')])
            s=program(s,[reply])
        self.assertEqual(s['remaining'],1)
        reply=scenario(s['jobs'][0])
        reply['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P3',
            cause='late write',consequence='lost result',fix='guard',acceptance='retry')
        s=program(s,[reply])
        self.assertEqual(s['jobs'][0]['role'],'verify')
        v=answer(s['jobs'][0])
        v['verdicts'][0]['decision']='unknown'
        s=program(s,[v])
        self.assertEqual(s['status'],'limited')
        self.assertEqual(program(s,extend=2)['jobs'][0]['intent'],'scenario')

    def test_unknown_on_assigned_path_needs_explicit_resolution(self):
        s=self.start(critical=['E1'])
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        question='Which <reader> uses the output?'
        for j in s['jobs']:
            a=answer(j)
            if j['intent']=='trace':
                a['invariants']=[card()]
            if j['intent']=='independent':
                self.assertNotIn('questions',j)
                a['invariants']=[dict(paths=['E1'],unknown=' '+question+' ')]
            replies.append(a)
        s=program(s,replies)
        while s['phase']=='interim':
            s=program(s,[scenario(j) if j['intent']=='scenario' else answer(j) for j in s['jobs']])
        r=program(s,report=True)
        self.assertIn('E1',r['invariantCoverage']['open'])
        self.assertIn('Which &lt;reader&gt;',audit_view.render(r))
        j=next(j for j in s['jobs'] if 'E1' in j.get('missingPromises',[]))
        self.assertEqual(j['questions'],{'E1':[question]})
        a=answer(j)
        with self.assertRaises(ValueError):
            program(s,[dict(a,invariants=[card(resolves=['unrelated'])])])
        for fields,expected in [({},True),({'resolves':[question]},False),({'resolves':[question+' ']},False)]:
            reply=dict(a,invariants=[card(**fields)])
            self.assertTrue(audit.validate_reply(j,reply)['valid'])
            data=program(program(s,[reply]),report=True)['invariantCoverage']
            self.assertEqual('E1' in data['open'],expected)

    def test_conflicts_stay_disputed_across_verification(self):
        s=self.start(critical=['E1'])
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for job in s['jobs']:
            reply=answer(job)
            if job['intent']=='independent':
                reply['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P3',
                    cause='late write',consequence='lost result',fix='guard',acceptance='retry')
            replies.append(reply)
        s=program(s,replies)
        for decision in (None,'confirmed','unknown','disputed'):
            replies=[]
            if decision:
                for job in s['jobs']:
                    reply=answer(job)
                    for v,c in zip(reply['verdicts'],job['claims']):
                        if c.get('challenge'):
                            v['decision']=decision
                            if decision!='unknown':
                                v.update(counterexample='alternate writer',quality=dict(
                                    supported=decision=='confirmed',rule=True,minimal=True,testable=True,priority=True))
                    replies.append(reply)
            r=program(program(s,replies) if replies else s,report=True)
            conflict=next(row for row in r['checks'] if row.get('challenge'))
            self.assertEqual(conflict['decision'],'disputed')
            self.assertEqual(conflict['category'],'question')
            self.assertNotIn('fix',conflict)
            if decision:
                self.assertEqual(conflict['independentReview']['decision'],decision)

    def test_task_quality_requires_independent_disproof_attempt(self):
        s=self.start()
        sub=proposal(priority='P3',category='risk')
        s=program(s,[practice(s['jobs'][0],sub),*map(answer,s['jobs'][1:])])
        s=program(s,list(map(answer,s['jobs'])))
        j=s['jobs'][0]
        self.assertTrue(j['claims'][0]['challenge'])
        reply=answer(j)
        with self.assertRaises(ValueError):
            audit.validate_reply(j,reply)
        v=reply['verdicts'][0]
        quality=dict(supported=True,rule=True,minimal=True,testable=False,priority=True)
        v.update(counterexample='other trigger is excluded',quality=quality)
        with self.assertRaises(ValueError):
            program(s,[reply])
        v['decision']='disputed'
        r=program(program(s,[reply]),report=True)
        self.assertEqual(r['taskQuality']['failed'],dict(testable=1))
        self.assertNotIn('fix',r['checks'][0])
        v['decision']='confirmed'
        quality['testable']=True
        r=program(program(s,[reply]),report=True)
        self.assertEqual(r['taskQuality']['decisions'],dict(confirmed=1))
        self.assertIn('fix',r['checks'][0])

    def test_frozen_map_adds_one_entry_per_confirmed_location(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for job in s['jobs']:
            a=answer(job)
            if 'probes' in job:
                a['probes']=[dict(key=q['key'],at=q['source'],note='another trigger',
                    status='checked',unmapped=True,entry=dict(name='Trigger',at='routes.py:4'))
                    for q in job['probes']]
            replies.append(a)
        s=program(s,replies)
        updated=depth.expand_map(s)
        self.assertEqual(len(updated['inventory']['entries']),3)
        self.assertEqual(len(s['plan']['inventory']['entries']),2)
        self.assertEqual(program(updated,estimate=True)['paths'],3)
        self.assertEqual(updated['inventory']['entries'][-1]['id'],'E3')
        self.assertEqual(len(program(s,report=True)['depthCoverage']['unmapped']),2)

    def test_cli_binds_cards_to_map(self):
        draft=flows.compile_map(self.map,[])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'input.json'
            def run(digest):
                path.write_text(json.dumps(dict(revision=draft['revision'],mapDigest=digest,items=[card()])))
                return subprocess.run([sys.executable,'praxislint.py','flows','--invariants',str(path)],
                    input=json.dumps(self.map),capture_output=True,text=True)
            self.assertNotEqual(run('wrong').returncode,0)
            self.assertEqual(len(json.loads(run(draft['mapDigest']).stdout)['flows']),1)

    def test_explicit_input_without_a_language_detector(self):
        root=Path(self.root)
        (root/'pack.any').write_text('function pack()\nreturn value')
        (root/'sample.any').write_text('assert pack()')
        subprocess.run(['git','-C',self.root,'add','pack.any','sample.any'],check=True)
        subprocess.run(['git','-C',self.root,'-c','user.name=test','-c','user.email=t@example.org',
                        'commit','-qm','fixture'],check=True)
        rev=subprocess.check_output(['git','-C',self.root,'rev-parse','HEAD']).decode().strip()
        m=discovery.discover(self.root,rev)
        m['audit']['operations'].append(dict(component='local',operation='pack',entries=[],
            paths=['pack'],source='pack.any:1',risk='low',effect='return',reason='pure'))
        s=program(m,mode='exhaustive',repo=self.root,support=['sample.any'])
        self.assertEqual(s['depthPlan']['bounds']['pack.any'],2)
        self.assertEqual(s['depthPlan']['bounds']['sample.any'],1)
        for bad in ['secret.py','../sample.any','absent.any','*.any']:
            with self.assertRaises(ValueError):
                program(m,mode='exhaustive',repo=self.root,support=[bad])
        with self.assertRaises(ValueError):
            program(m,mode='quick',support=['sample.any'])

    def test_late_high_promise_is_scheduled_once_with_independent_coverage(self):
        s=self.start()
        while s['jobs'] and s['phase']!='follow-up':
            s=program(s,[answer(j) for j in s['jobs']])
        self.assertEqual(s['phase'],'follow-up')
        found=False
        seen=[]
        for _ in range(16):
            if not s['jobs']:
                break
            replies=[]
            for j in s['jobs']:
                a=answer(j)
                if j['intent']=='scenario':
                    seen.append('scenario')
                    a=scenario(j)
                elif 'discover' in j and 'E1' in j['depth']:
                    a.update(invariants=[card()])
                    found=True
                    seen.append(j['intent'])
                replies.append(a)
            s=program(s,replies)
        self.assertTrue(found)
        self.assertEqual(seen.count('scenario'),1)
        self.assertEqual(seen.count('independent'),2)
        self.assertEqual(s['phase'],'done')
        self.assertEqual(program(s,report=True)['criticalRemaining'],['E1'])

    def test_untrusted_import_cannot_bypass_repository_bounds(self):
        doc=flows.from_cards(self.map,[card(at='routes.py:900')])
        with self.assertRaises(ValueError):
            self.start(flows=doc)
