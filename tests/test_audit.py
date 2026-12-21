"""Portfolio coverage is independent of path discovery and agent runtime."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bundle
from audit import audit, validate_reply
from test_waves import plan
from audit_view import render


def practice(job,*subjects):
    return dict(token=job['token'],notes={a:'sample' for a in job['areas']},subjects=list(subjects))


def sample(key='ARC-001',status='PASS',**extra):
    return dict(scope='system',target='service',source='contract:7',facts={'boundary':True},
                checks=[dict(id=key,status=status,source='README:5',**extra)])


def proposal(**extra):
    return sample(status='FAIL',category='recommendation',priority='P2',cause='outdated map',
                  consequence='missing owner',fix='show link',acceptance='new link and old link')


class Portfolio(unittest.TestCase):
    def test_assignment_all_areas_even_with_reduced_budget(self):
        for limit in range(9):
            s=audit(plan(),limit=limit,width=2)
            scheduled=s['jobs']+s['queue']
            areas=[a for job in scheduled for a in job.get('areas',[])]
            self.assertEqual(len(areas),17 if limit else 0)
            self.assertEqual(len(set(areas)),len(areas))
            self.assertLessEqual(len(scheduled)+int(limit>1),limit)
            keys=[p['key'] for j in scheduled for p in j.get('paths',[])]
            self.assertEqual(len(set(keys)),6 if limit>=3 else 0)
            self.assertEqual(len(keys),len(set(keys)))

    def test_missing_directions_never_look_assessed(self):
        s=audit(plan(),limit=1)
        out=audit(audit(s,[practice(s['jobs'][0])]),export=True)
        self.assertEqual(len(out['rules']),181)
        self.assertTrue(all(r['status']=='SKIPPED' for r in out['rules']))
        self.assertEqual(out['started'],0)
        self.assertIn('TL;DR',render(out))

    def test_scoped_gaps_and_events(self):
        s=audit(plan(),limit=1)
        sub=sample()
        sub['facts'].update(multi=True,critical=True)
        a=sample('ARC-003')
        a.update(scope='change',events=['architecture.changed'],eventSource='diff:5')
        end=audit(s,[practice(s['jobs'][0],sub,a)])
        report=audit(end,export=True)
        self.assertIn(('ARC-002','must'),[(r['id'],r['level']) for r in report['gaps']])
        self.assertEqual([c['level'] for c in report['checks']],['must','should'])
        del a['events']
        with self.assertRaises(ValueError):
            audit(s,[practice(s['jobs'][0],a)])

    def test_exclusion_and_optional_opportunity(self):
        s=audit(plan(),limit=2)
        sub=proposal()
        sub.update(scope='repository',facts={'docset':True})
        row=sub['checks'][0]
        row.update(id='DOC-008')
        with self.assertRaises(ValueError):
            audit(s,[practice(s['jobs'][0],sub)])
        row.update(status='PASS',category='opportunity',priority='P3')
        excluded=sample(status='N/A')
        excluded['facts']['boundary']=False
        v=audit(s,[practice(s['jobs'][0],sub,excluded)])
        self.assertEqual(v['jobs'][0]['role'],'verify')
        self.assertEqual(audit(v,export=True)['checks'][1]['status'],'N/A')

    def test_held_until_sufficient_verification(self):
        s=audit(plan(),limit=2)
        reply=practice(s['jobs'][0],proposal())
        v=audit(s,[reply])
        self.assertEqual(audit(v),v)
        self.assertNotIn('fix',audit(v,export=True)['checks'][0])
        job=v['jobs'][0]
        for decision in ('confirmed','disputed','unknown'):
            res=dict(token=job['token'],verdicts=[dict(key='F1.1',decision=decision,source='test:7')])
            self.assertTrue(validate_reply(job,res)['valid'])
            end=audit(v,[res])
            r=audit(end,export=True)
            self.assertEqual(end['status'],'stopped')
            self.assertEqual('fix' in r['checks'][0],decision=='confirmed')
            self.assertEqual(bool([g for g in r['gaps'] if g['id']=='ARC-001']),decision!='confirmed')
        with self.assertRaises(ValueError):
            audit(v,[dict(token=job['token'],verdicts=[])])

    def test_closed_world_and_resume(self):
        s=audit(plan(),limit=5,width=3)
        x,y,z=s['jobs']
        a,b,c=[practice(j) for j in (x,y,z)]
        bad=sample()
        bad['scope']='deployment'
        for reply in [practice(x,bad),practice(y,sample()),dict(a,notes={}),
                      practice(x,sample(status='N/A')),practice(x,sample(status='PARTIAL'))]:
            with self.assertRaises(ValueError):
                audit(s,[reply])
        old=deepcopy(s)
        with self.assertRaises(ValueError):
            audit(s,[b,b])
        self.assertEqual(s,old)
        t=audit(s,[a,b,c])
        self.assertEqual(t,audit(audit(s,[b]),[c,a]))
        j=t['jobs'][0]
        self.assertEqual(j['role'],'trace')
        sub=sample('DEV-001')
        sub.update(scope='operation',facts={'fallible':True},paths=['E99'])
        res=dict(token=j['token'],subjects=[sub])
        with self.assertRaises(ValueError):
            audit(t,[res])
        sub.update(paths=['E2'])
        self.assertEqual(audit(audit(t,[res]),export=True)['started'],1)
        t['history'][0]['reply']['notes']['ARC']='edited'
        with self.assertRaises(ValueError):
            audit(t)

    def test_packaged_audit(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            bundle.build(root/'kit.zip')
            with ZipFile(root/'kit.zip') as z:
                z.extractall(root)
            def run(data,*args):
                return subprocess.check_output([sys.executable,'-I',root/'praxislint-review/scripts/runner.py',
                       'audit',*args],input=json.dumps(data).encode(),cwd=tmp)
            state=json.loads(run(plan(0)))
            job=state['jobs'][0]
            response=practice(job,sample())
            (root/'job.json').write_text(json.dumps(job))
            self.assertTrue(json.loads(run(response,'--validate','job.json'))['valid'])
            (root/'reply.json').write_text(json.dumps(response))
            end=json.loads(run(state,'--reply','reply.json'))
            self.assertIn('TL;DR',run(end,'--html').decode())
            self.assertEqual(json.loads(run(end,'--export')),audit(end,export=True))

    def test_preserve_seeded_gaps_for_each_path(self):
        p=plan(2)
        p['audit']['facts']=[dict(key='fallible',value=True,source='contract')]
        p['audit']['operations'][1]['facts']=[dict(key='effect',value=True,source='contract')]
        s=audit(p,limit=3,width=2)
        sub=sample('DEV-001')
        sub.update(paths=['E1'],scope='operation',facts={})
        j=s['jobs'][1]
        def reply(*subs):
            return dict(token=j['token'],subjects=list(subs))
        with self.assertRaises(ValueError):
            audit(s,[reply(sub,dict(sub,target='other',paths=['E1','E2']))])
        with self.assertRaises(ValueError):
            audit(s,[reply(dict(sub,paths=['E2'],facts=dict(effect=False)))])
        t=audit(s,[reply(sub)])
        gaps=audit(t,export=True)['gaps']
        for key in ('DEV-001','DAT-001'):
            self.assertEqual([g['paths'] for g in gaps if g['id']==key],[['E2']])

    def test_path_verdict_isolation(self):
        s=audit(plan(2),limit=3,width=2)
        a,b=s['jobs']
        sub=proposal()
        sub.update(scope='operation',facts=dict(effect=True))
        sub['checks'][0].update(id='DAT-001',category='risk',priority='P1')
        t=audit(s,[practice(a),dict(token=b['token'],subjects=[dict(sub,paths=[k]) for k in ('E1','E2')])])
        j=t['jobs'][0]
        reply=dict(token=j['token'],verdicts=[dict(key=c['key'],decision=d,source='review:8')
                     for c,d in zip(j['claims'],['confirmed','disputed'])])
        r=audit(audit(t,[reply]),export=True)
        self.assertEqual([x['status'] for x in r['checks']],['FAIL','UNKNOWN'])

    def test_all_candidates_excluded(self):
        p=plan(1)
        p['audit']['operations']=[]
        p['excluded']=[dict(entries=['E1'],source='client:5',reason='outbound')]
        self.assertTrue(audit(p)['jobs'])
        with self.assertRaises(ValueError):
            audit(dict(p,excluded=p['excluded']*2))

    def test_session_cannot_expand_explicit_budget(self):
        p=dict(plan(),budget=1)
        with self.assertRaises(ValueError):
            audit(p,limit=5)
        self.assertEqual(audit(p)['limit'],1)

    def test_verify_retains_minimal_profile(self):
        s=audit(plan(),limit=2)
        sub=proposal()
        sub['checks'][0].update(id='ARC-003')
        sub.update(scope='change',facts=dict(critical=True,team=True),
                   events=['architecture.changed'],eventSource='diff:3',complete=True)
        t=audit(s,[practice(s['jobs'][0],sub)])
        context=t['jobs'][0]['claims'][0]['profile']
        self.assertEqual(context['facts'],dict(critical=True))
        self.assertEqual(context['events'],['architecture.changed'])
        self.assertTrue(context['complete'])
        self.assertIn('diff:3',render(audit(t,export=True)))

    def test_overview_and_counted_checks_are_different(self):
        s=audit(plan(),limit=1)
        sub=sample(status='UNKNOWN',nextCheck='inspect data')
        other=sample(status='N/A')
        other.update(target='offline',facts=dict(boundary=False))
        end=audit(s,[practice(s['jobs'][0],sub,other)])
        out=audit(end,export=True)
        self.assertEqual(out['byKind']['product'],dict(reviewed=1,decided=0,total=150))
        self.assertTrue(all(a['overview'] for a in out['areas']))
        self.assertIn('0 из 181 ID',render(out))

    def test_nested_samples_cannot_hide_conflicting_events_or_facts(self):
        s=audit(plan(2),limit=3,width=2)
        j=s['jobs'][1]
        single=sample('DAT-001')
        single.update(scope='operation',paths=['E1'],facts=dict(effect=True,retry=True),
                      events=['user.changed'],eventSource='diff:5')
        multiple=sample('DOC-003',status='N/A')
        multiple.update(scope='operation',paths=['E1','E2'],complete=True,eventSource='history')
        mismatch=sample('REL-002',status='N/A')
        mismatch.update(scope='operation',paths=['E1','E2'],facts=dict(retry=False))
        for group in (multiple,mismatch):
            for subjects in ([group,single],[single,group]):
                with self.assertRaisesRegex(ValueError,'conflicting shared'):
                    validate_reply(j,dict(token=j['token'],subjects=subjects))

    def test_group_hold_does_not_overwrite_individual_verdict(self):
        s=audit(plan(1),limit=3,width=2)
        a,b=s['jobs']
        sub=proposal()
        sub.update(scope='operation',facts=dict(effect=True,retry=True),paths=['E1'])
        sub['checks']=[dict(sub['checks'][0],id=k,priority='P1',category='risk')
                       for k in ['DAT-001','REL-002']]
        s=audit(s,[practice(a),dict(token=b['token'],subjects=[sub])])
        j=s['jobs'][0]
        v=[dict(key=c['key'],decision=d,source=d+' source')
           for c,d in zip(j['claims'],['confirmed','disputed'])]
        end=audit(s,[dict(token=j['token'],verdicts=v)])
        first,second=audit(end,export=True)['checks']
        self.assertEqual(first['decision'],'confirmed')
        self.assertEqual(first['verification'],'confirmed source')
        self.assertEqual(first['heldBy'],second['key'])
        self.assertEqual(first['category'],'question')
        self.assertEqual(second['decision'],'disputed')
