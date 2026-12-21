"""Exercise the coordinator on synthetic snapshots without starting agents."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import bundle
from deep_audit import coverage
from discovery import fingerprint
from waves import wave


def plan(n=6):
    entries = [dict(id=f'E{i}',source=f'route.py:{i}',surface='http',label=f'GET /{i}')
               for i in range(1,n+1)]
    inv = dict(revision='b'*40,entries=entries,stats={})
    ops = [dict(component='test',operation=e['label'],entries=[e['id']],paths=[e['id']])
           for e in entries]
    audit = dict(revision=inv['revision'],window='snapshot',mode='audit',
                 kinds=['product','agent','maturity','change'],operations=ops)
    return dict(inventory=inv,inventoryDigest=fingerprint(inv),audit=audit)


def respond(job, **kwargs):
    check = dict(paths=[p['key'] for p in job['paths']],effect='status',
                 risk='medium',facts=['fallible'],id='DEV-001',status='PASS',
                 source='app.py:8 · separate error')
    return dict(token=job['token'],checks=[dict(check,**kwargs)])


def finding(job, **kwargs):
    issue = dict(status='FAIL',cause='error swallowed',consequence='false success',
                 fix='return failure',acceptance='failure visible, success unchanged',priority='P1')
    return respond(job,**dict(issue,**kwargs))


def verdict(job,decision='confirmed'):
    return dict(token=job['token'],verdicts=[
        dict(key=c['key'],decision=decision,source='client.py:19') for c in job['claims']])


class Waves(unittest.TestCase):
    def test_disjoint_batches_and_resume(self):
        s=wave(plan(),limit=5,width=2)
        self.assertEqual(len(s['jobs']),2)
        self.assertEqual(s['remaining'],3)
        a,b=s['jobs']
        r1,r2=respond(a),respond(b)
        partial=wave(s,[r2])
        self.assertEqual(partial['jobs'],[a])
        self.assertEqual(partial,wave(partial))
        second=wave(partial,[r1])
        self.assertEqual(second,wave(s,[r1,r2]))
        self.assertEqual(second['round'],2)
        jobs=[a,b]+second['jobs']
        keys=[p['key'] for j in jobs for p in j['paths']]
        self.assertEqual(sorted(keys),[f'E{i}' for i in range(1,7)])
        end=wave(second,[respond(j) for j in second['jobs']])
        self.assertEqual(end['jobs'],[])
        self.assertEqual(end['progress']['decided'],6)
        self.assertEqual(wave(end),end)
        report=coverage(wave(end,export=True))
        self.assertEqual(report['states'],{'incomplete':6})

    def test_invalid_responses_are_atomic(self):
        s=wave(plan())
        a,b=s['jobs']
        saved=deepcopy(s)
        for r in [respond(a,paths=[b['paths'][0]['key']]),respond(a,id='bad'),
                  respond(a,status='UNKNOWN'),respond(a,facts=[]),
                  respond(a,status='FAIL'),respond(a,status='SKIPPED')]:
            with self.assertRaises(ValueError):
                wave(s,[respond(b),r])
            self.assertEqual(s,saved)
        with self.assertRaises(ValueError):
            wave(s,[respond(a),respond(a)])
        with self.assertRaises(ValueError):
            wave(s,limit=8)
        s['plan']['audit']['window']='other'
        with self.assertRaises(ValueError):
            wave(s)

    def test_budget_includes_unavailable_and_verification(self):
        s=wave(plan(3),limit=3,width=1)
        s=wave(s,[dict(token=s['jobs'][0]['token'],unavailable='timeout')])
        s=wave(s,[finding(s['jobs'][0])])
        verify=s['jobs'][0]
        self.assertEqual(verify['role'],'verify')
        self.assertEqual(s['remaining'],0)
        self.assertFalse(coverage(wave(s,export=True))['tasks'])
        with self.assertRaises(ValueError):
            wave(s,[dict(token=verify['token'],verdicts=[])])
        for decision in ('confirmed','disputed','unknown'):
            end=wave(s,[verdict(verify,decision)])
            self.assertEqual(len(end['history']),3)
            self.assertEqual(end['status'],'stopped')
            r=coverage(wave(end,export=True))
            self.assertEqual(bool(r['tasks']),decision=='confirmed')
            self.assertEqual(bool(end['progress']['held']),decision!='confirmed')

    def test_one_slot_holds_high_findings(self):
        s=wave(plan(1),limit=1)
        end=wave(s,[finding(s['jobs'][0])])
        self.assertEqual(end['progress']['held'],['F1.1'])
        self.assertFalse(coverage(wave(end,export=True))['tasks'])
        self.assertEqual(wave(plan(1),limit=0)['jobs'],[])

    def test_profile_isolation_and_partial_retry(self):
        p=plan(2)
        ops=p['audit']['operations']
        ops.pop()
        ops[0].update(entries=['E1','E2'],paths=['E1','E2'])
        s=wave(p,limit=3,width=1)
        self.assertEqual(len(s['jobs']),1)
        s=wave(s,[respond(s['jobs'][0],paths=['E1'])])
        self.assertEqual([x['key'] for x in s['jobs'][0]['paths']],['E2'])
        r=coverage(wave(s,export=True))
        self.assertEqual(len(r['operations']),2)
        self.assertIn('DEV-001',r['operations'][1]['matrix']['E2']['SKIPPED'])
        self.assertFalse(r['operations'][1]['facts'])

    def test_manual_paths_do_not_collide(self):
        p=plan(2)
        for op in p['audit']['operations']:
            op['paths'].append('timeout')
            op.update(source='contract',effect='read',risk='high',reason='impact')
        s=wave(p)
        self.assertEqual(len({p['key'] for j in s['jobs'] for p in j['paths']}),4)

    def test_reject_unknown_combinations(self):
        p=plan()
        for budget in [-1,9,True]:
            with self.assertRaises(ValueError):
                wave(p,limit=budget)
        p['audit']['operations'].pop()
        with self.assertRaises(ValueError):
            wave(p)

    def test_isolated_skill_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            bundle.build(folder/'kit.zip')
            with ZipFile(folder/'kit.zip') as z:
                z.extractall(folder)
            helper=folder/'praxislint-review/scripts/runner.py'
            def cmd(data,*args):
                return json.loads(subprocess.check_output(
                    [sys.executable,'-I',helper,*args],cwd=tmp,input=json.dumps(data).encode()))
            s=cmd(plan(1),'wave')
            f=folder/'reply.json'
            f.write_text(json.dumps(respond(s['jobs'][0])))
            final=cmd(s,'wave','--reply',f)
            exported=cmd(final,'wave','--export')
            self.assertEqual(cmd(exported,'coverage'),coverage(exported))

    def test_parallel_sessions_do_not_accept_each_others_responses(self):
        first=wave(plan())
        second=wave(plan())
        with self.assertRaises(ValueError):
            wave(second,[respond(first['jobs'][0])])

    def test_mixed_verdicts_preserve_only_confirmed_fixes(self):
        s=wave(plan(1),limit=2)
        review=s['jobs'][0]
        answer=finding(review)
        answer['checks'].append(finding(review,cause='different cause')['checks'][0])
        s=wave(s,[answer])
        self.assertEqual(s['progress']['decided'],0)
        self.assertEqual(len(coverage(wave(s,export=True))['followUps']),1)
        verification=verdict(s['jobs'][0])
        verification['verdicts'][0]['decision']='disputed'
        end=wave(s,[verification])
        result=coverage(wave(end,export=True))
        self.assertEqual([task['cause'] for task in result['tasks']],['different cause'])
        self.assertEqual(end['progress']['held'],['F1.1'])
        self.assertEqual(end['progress']['decided'],1)

    def test_one_task_across_split_profiles(self):
        p=plan(2)
        p['audit']['operations'].pop()
        p['audit']['operations'][0].update(entries=['E1','E2'],paths=['E1','E2'])
        s=wave(p,limit=1)
        job=s['jobs'][0]
        r=finding(job,priority='P2')
        r['checks']+=respond(job,id='DEV-007',facts=['cli','machineout'],paths=['E2'])['checks']
        result=coverage(wave(wave(s,[r]),export=True))
        self.assertEqual(len(result['operations']),2)
        self.assertEqual(len(result['tasks']),1)
        self.assertEqual({row['path'] for row in result['tasks'][0]['evidence']},{'E1','E2'})

    def test_session_page_shows_held_claim_without_creating_task(self):
        from waves import render_session
        s=wave(plan(1))
        s=wave(s,[finding(s['jobs'][0],cause='<unsafe>')])
        s=wave(s,[verdict(s['jobs'][0],'disputed')])
        page=render_session(s)
        self.assertIn('TL;DR',page)
        self.assertIn('1 из 1</b> начатых путей',page)
        self.assertIn('Оспорено',page)
        self.assertNotIn('<unsafe>',page)
        self.assertIn('&lt;unsafe&gt;',page)
        self.assertIn('задач 0',page)

    def test_disputed_cause_cannot_escape_under_lower_priority(self):
        s=wave(plan(1),limit=2)
        job=s['jobs'][0]
        answer=finding(job)
        answer['checks']+=finding(job,id='DEV-007',priority='P2',facts=['cli','machineout'])['checks']
        s=wave(s,[answer])
        end=wave(s,[verdict(s['jobs'][0],'disputed')])
        self.assertEqual(end['progress']['decided'],0)
        self.assertEqual(coverage(wave(end,export=True))['tasks'],[])

    def test_custom_paths_need_confirmed_profile_and_keep_risk(self):
        p=plan(1)
        op=p['audit']['operations'][0]
        op['paths'].append('timeout')
        with self.assertRaisesRegex(ValueError,'custom paths'):
            wave(p)
        op.update(source='spec:12',effect='read',risk='high',reason='impact')
        s=wave(p,limit=3)
        s=wave(s,[respond(s['jobs'][0],paths=['E1'],risk='low')])
        units=wave(s,export=True)['audit']['operations']
        self.assertEqual(len(units),2)
        for unit in units:
            for k in ['risk','effect','source','reason']:
                self.assertEqual(op[k],unit[k])

    def test_claim_keys_survive_late_earlier_job(self):
        from waves import findings
        s=wave(plan(2),limit=3,width=2)
        a,b=s['jobs']
        early=wave(s,[finding(b,cause='second')])
        both=wave(early,[finding(a,cause='first')])
        self.assertEqual(findings(early)['F2.1'],findings(both)['F2.1'])

    def test_confirmed_scope_and_colliding_operation_label(self):
        p=plan(2)
        one,two=p['audit']['operations']
        one.update(source='contract:3',reason='impact',effect='read',risk='medium')
        one['paths'].append('timeout')
        two['operation']=one['operation']+' [E1]'
        s=wave(p,limit=1)
        job=s['jobs'][0]
        entry=next(v for v in job['paths'] if v['key']=='E1')
        self.assertEqual(entry['source'],'route.py:1')
        self.assertEqual(entry['context']['source'],'contract:3')
        end=wave(s,[respond(job,paths=['E1'])])
        self.assertEqual(len(coverage(wave(end,export=True))['operations']),3)

    def test_unavailable_verifier_leaves_claim_unresolved(self):
        s=wave(plan(1),limit=2)
        s=wave(s,[finding(s['jobs'][0])])
        end=wave(s,[dict(token=s['jobs'][0]['token'],unavailable='no independent reviewer')])
        self.assertEqual(end['progress']['held'],['F1.1'])
        self.assertFalse(coverage(wave(end,export=True))['tasks'])

    def test_legacy_verification_keys_fail_before_losing_verdicts(self):
        s=wave(plan(1),limit=2)
        s=wave(s,[finding(s['jobs'][0])])
        final=wave(s,[verdict(s['jobs'][0])])
        for state in [s,final]:
            verifier=(state['jobs'] or [state['history'][-1]['job']])[0]
            verifier['claims'][0]['key']='F1'
            if not state['jobs']:
                state['history'][-1]['reply']['verdicts'][0]['key']='F1'
            state.pop('seal')
            state['seal']=fingerprint(state)
            with self.assertRaisesRegex(ValueError,'Verification keys changed'):
                wave(state,export=True)

    def test_depth_counts_distinct_ids_per_path_before_adjudication(self):
        from waves import render_session
        s=wave(plan(2),limit=1)
        job=s['jobs'][0]
        answer=finding(job)
        answer['checks']+=finding(job,cause='other')['checks']
        answer['checks']+=respond(job,id='DEV-007',facts=['cli','machineout'],paths=['E2'])['checks']
        page=render_session(wave(s,[answer]))
        self.assertIn('1 из 2</b> начатых путей',page)
