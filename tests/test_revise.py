"""The source audit and the editorial round are separate immutable inputs."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile

import audit_view
import backlog
import bundle
import evidence_requests
from program import program
import revise
from test_clarification import custom, verify
import test_depth
from test_program import answer


class Amendments(unittest.TestCase):
    start = test_depth.Depth.start

    def setUp(self):
        test_depth.Depth.setUp(self)
        self.project = dict(id='example')
        self.sha = self.map['audit']['revision']
        self.session = self.fixture()
        self.original = deepcopy(self.session)
        self.job, = self.run_edits()['jobs']
        self.key = self.job['claim']['key']
        self.patch = dict(key=self.key,editor='first',token=self.job['token'],
                          basis=dict(at='routes.py:2',promise='Preserve positions <new>'))
        self.review, = self.run_edits([self.patch])['jobs']
        self.success = dict(key=self.key,token=self.review['token'],reviewer='second',
                            independent=True,decision='confirmed',source='routes.py:1 · schema',
                            counterexample='single field output unchanged',quality=dict(
                            supported=True,rule=True,minimal=True,priority=True,testable=True))

    def fixture(self,extra=None,**grades):
        s=self.start(project=self.project)
        s=program(s,list(map(answer,s['jobs'])))
        j=next(j for j in s['jobs'] if j['intent']=='trace')
        a=answer(j)
        a['subjects'][0]['checks']=[custom()]+([] if extra is None else [extra])
        s=program(s,[a]+[answer(x) for x in s['jobs'] if x!=j])
        job=s['jobs'][0]
        reply=verify(job,'disputed')
        for v in reply['verdicts']:
            v['quality'].update(supported=True,rule=False)
            v['quality'].update(grades)
        return program(s,[reply])

    def run_edits(self,edits=None,reviews=None,export=False,**kw):
        opts=dict(session=self.session,revision=self.sha,plan=self.map,project=self.project)
        return revise.run(**dict(opts,**kw),edits=edits,reviews=reviews,export=export)

    def test_replay_export_and_lineage(self):
        self.assertEqual(self.run_edits(export=True)['checks'],program(self.session,report=True)['checks'])
        self.assertEqual(set(self.review),{'claim','role','revision','token'})
        self.assertEqual(self.review['claim'],dict(self.job['claim'],basis=self.patch['basis']))
        report=self.run_edits([self.patch],[self.success],True)
        row=report['checks'][0]
        self.assertEqual(row['status'],'FAIL')
        self.assertEqual(row['basis'],self.patch['basis'])
        self.assertEqual(row['amendment']['originalBasis'],custom()['basis'])
        self.assertEqual(row['amendment']['originalReview'],self.job['objection'])
        self.assertEqual(row['rootCause'],self.job['objection']['rootCause'])
        self.assertEqual(self.session,self.original)
        self.assertEqual(program(self.session,report=True)['checks'][0]['status'],'UNKNOWN')
        self.assertEqual(report['taskQuality']['decisions'],{'confirmed':1})
        self.assertTrue(all(row['status']=='SKIPPED' for row in report['rules']))
        data=backlog.build(report,self.project)
        self.assertTrue(data['items'][0]['readyForHandoff'])
        self.assertIn('&lt;new&gt;',audit_view.render(report))
        self.assertIn('&lt;new&gt;',backlog.html(data))
        self.assertIn('&lt;empty&gt;',backlog.html(data))
        self.assertIn('Keep <empty> fields',backlog.markdown(data))
        self.assertIn('Первое возражение',audit_view.render(report))
        for view in (audit_view.render(report),backlog.markdown(data),backlog.html(data)):
            self.assertIn('no alternate reader',view)

    def test_no_approval_from_editor_or_missing_review(self):
        ask=dict(key=self.key,token=self.job['token'],editor='first',nextCheck='Missing contract?')
        for edits,reviews,stage in [([],[],'edit'),([ask],[],'question'),([self.patch],[],'review'),
                ([self.patch],[dict(self.success,quality=dict(self.success['quality'],minimal=False),
                                    decision='disputed')],'disputed'),
                ([self.patch],[dict(key=self.key,token=self.review['token'],independent=True,
                                    reviewer='other',decision='unknown',source='missing')],'unknown')]:
            report=self.run_edits(edits,reviews,True)
            self.assertEqual(report['amendments']['counts'],{stage:1})
            row=report['checks'][0]
            self.assertEqual(row['status'],'UNKNOWN')
            self.assertFalse(set(row)&{'priority','cause','fix','acceptance','consequence'})
            self.assertEqual(row['rootCause'],self.job['objection']['rootCause'])
            if stage=='question':
                self.assertEqual(row['nextCheck'],ask['nextCheck'])
            data=backlog.build(report,self.project)
            self.assertFalse(data['items'])
            for view in (audit_view.render(report),backlog.markdown(data),backlog.html(data)):
                self.assertEqual(view.count('no alternate reader'),1)
            self.assertTrue(evidence_requests.build(data)['requests'])

    def test_fixed_snapshot_and_inputs(self):
        for change in [dict(revision='0'*40),dict(project=None),dict(project=dict(id='b')),
                       dict(plan=dict(self.map,budget=3)),dict(session=dict(self.session,status='done')),
                       dict(plan=None),dict(session={})]:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                self.run_edits(**change)
        other=program(self.session,pause=True)
        with self.assertRaises(ValueError):
            self.run_edits([self.patch],session=other)

    def test_reject_tampering_duplicates_and_outside_sources(self):
        for changes in (dict(key='F999.1'),dict(editor=' '),dict(nextCheck='question'),dict(fix='new'),
                        dict(token='bad'),dict(priority='P0'),dict(basis=custom()['basis']),
                        dict(basis=dict(at='daemon.py:10',promise='p')),
                        dict(basis=dict(at='../routes.py:1',promise='p')),
                        dict(basis=dict(at='secret.py:1',promise='p')),
                        dict(basis=dict(at='routes.py:1',promise=' '))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_edits([dict(self.patch,**changes)])
        for changes in (dict(key='F999.1'),dict(reviewer='FIRST'),dict(independent=1),dict(decision='disputed'),
                        dict(token=self.job['token']),dict(counterexample=''),dict(source=''),
                        dict(rootCause=dict(boundary='unrelated',mechanism='x')),
                        dict(quality=dict(self.success['quality'],supported=False)),dict(quality={})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_edits([self.patch],[dict(self.success,**changes)])
        for edits,reviews in (([self.patch]*2,[]),([self.patch],[self.success]*2),([],[self.success]),
                            ([dict(self.patch,basis=dict(at='daemon.py:1',promise='changed'))],[self.success])):
            with self.assertRaises(ValueError):
                self.run_edits(edits,reviews)
        self.assertEqual(self.session,self.original)

    def test_unrelated_objections_and_duplicates(self):
        for grades in [dict(supported=False),dict(testable=False),dict(minimal=False),dict(priority=False)]:
            session=self.fixture(**grades)
            self.assertFalse(self.run_edits(session=session)['jobs'])
            with self.assertRaises(ValueError):
                self.run_edits([self.patch],session=session)
        session=self.fixture(custom(id='project/also-empty'))
        original=self.run_edits(session=session)
        patch=dict(self.patch,token=original['jobs'][0]['token'])
        review=self.run_edits([patch],session=session)['jobs'][0]
        report=self.run_edits([patch],[dict(self.success,token=review['token'])],True,session=session)
        self.assertFalse(backlog.build(report,self.project)['items'])
        self.assertTrue(report['checks'][0]['heldBy'])

    def test_scope_for_both_roles_excludes_owner_decisions(self):
        shared=dict(stage='pilot', constraints=['1 day'], evidence=['decision.md:2'], asOf='2027-01-01')
        self.project.update(shared,signals=['private-marker'])
        session=self.fixture()
        job,=self.run_edits(session=session)['jobs']
        self.assertEqual(job['profile'],shared)
        patch=dict(self.patch,token=job['token'])
        review,=self.run_edits([patch],session=session)['jobs']
        self.assertEqual(review['profile'],shared)
        self.assertNotIn('private-marker',json.dumps([job,review]))
        self.assertNotIn('objection',review)

    def test_mixed_projection_cannot_be_used_for_handoff(self):
        report=self.run_edits([self.patch],[self.success],True)
        for field in ('revision','projectId','digest','checks','amendments','completion','invariantCoverage'):
            mixed=deepcopy(report)
            if field=='checks':
                mixed['checks'][0]['basis']['promise']='Another promise'
            else:
                mixed.pop(field)
            with self.subTest(field=field), self.assertRaises(ValueError):
                backlog.build(mixed,self.project)
        report['amendments']['records']=[]
        with self.assertRaises(ValueError):
            backlog.build(report,self.project)

    def test_packaged_skill_cli(self):
        root=Path(self.root)
        bundle.build(root/'bundle.zip')
        with ZipFile(root/'bundle.zip') as archive:
            archive.extractall(root)
        script=root/'praxislint-review/scripts/runner.py'
        args=[sys.executable,'-I',str(script),'revise','--revision',self.sha]
        for name,data in [('expect-map',self.map),('project',self.project),('edits',[self.patch]),
                          ('reviews',[self.success])]:
            path=root/(name+'.json')
            path.write_text(json.dumps(data))
            args.extend(['--'+name,str(path)])
        for flags in ([],['--export'],['--html']):
            out=subprocess.check_output(args+flags,input=json.dumps(self.session).encode(),cwd=root)
            if flags==['--html']:
                self.assertIn('&lt;new&gt;',out.decode())
            else:
                self.assertEqual(json.loads(out),self.run_edits([self.patch],[self.success],bool(flags)))
