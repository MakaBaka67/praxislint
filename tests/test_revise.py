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
from program import cause_ref, program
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

    def assert_original_reference(self, session, report):
        original = program(session, report=True)['causeIndex']
        self.assertEqual(report['causeIndex'], original)
        row, = report['checks']
        claim = original[row['key']]
        self.assertEqual(cause_ref(report, row, claim), claim['ref'])

    def test_replay_export_and_lineage(self):
        self.assertEqual(self.run_edits(export=True)['checks'],program(self.session,report=True)['checks'])
        self.assertEqual(set(self.review),{'claim','role','revision','token'})
        self.assertEqual(self.review['claim'],dict(self.job['claim'],basis=self.patch['basis']))
        report=self.run_edits([self.patch],[self.success],True)
        self.assert_original_reference(self.session, report)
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
            self.assert_original_reference(self.session, report)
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

    def test_only_rejected_fields_are_editable(self):
        for grades,changes in [
                (dict(minimal=False),dict(fix='keep empty cells')),
                (dict(testable=False),dict(acceptance='a,,b keeps three columns and a,b two')),
                (dict(minimal=False,testable=False),dict(fix='preserve gaps',acceptance='a,,b has 3 columns'))]:
            session=self.fixture(rule=True,**grades)
            job,=self.run_edits(session=session)['jobs']
            self.assertEqual(job['replace'],list(changes))
            patch=dict(key=job['claim']['key'],editor='first',token=job['token'],**changes)
            fresh,=self.run_edits([patch],session=session)['jobs']
            self.assertEqual(set(fresh),{'claim','role','revision','token'})
            self.assertEqual(fresh['claim'],dict(job['claim'],**changes))
            approved=dict(self.success,key=patch['key'],token=fresh['token'])
            report=self.run_edits([patch],[approved],True,session=session)
            self.assert_original_reference(session, report)
            row,=report['checks']
            self.assertEqual(row['amendment']['originalAction'],{k:custom()[k] for k in changes})
            self.assertEqual(row['amendment']['originalReview'],job['objection'])
            self.assertEqual(row['basis'],custom()['basis'])
            data=backlog.build(report,self.project)
            self.assertTrue(data['items'][0]['readyForHandoff'])
            for view in (audit_view.render(report),backlog.markdown(data),backlog.html(data)):
                for k,v in changes.items():
                    self.assertIn(custom()[k],view)
                    self.assertIn(v,view)
            for field in ('fix','acceptance'):
                bad=[dict(patch,**{field:' '})]
                if field in changes:
                    bad.extend([{k:v for k,v in patch.items() if k!=field},
                                dict(patch,**{field:custom()[field].replace(' ','  ')})])
                else:
                    bad.append(dict(patch,**{field:'unrelated change'}))
                for invalid in bad:
                    with self.assertRaises(ValueError):
                        self.run_edits([invalid],session=session)
            for extra in [dict(priority='P1'),dict(nextCheck='why?'),dict(basis=custom()['basis']),
                          dict(consequence='other'),dict(source='new')]:
                with self.assertRaises(ValueError):
                    self.run_edits([dict(patch,**extra)],session=session)
            for invalid in (dict(approved,reviewer='FIRST'),dict(approved,token=job['token'])):
                with self.assertRaises(ValueError):
                    self.run_edits([patch],[invalid],session=session)

    def test_action_questions_and_conflicts_are_not_ready(self):
        for flag in ('supported','priority'):
            session=self.fixture(rule=True,minimal=False,**{flag:False})
            self.assertFalse(self.run_edits(session=session)['jobs'])
        session=self.fixture(rule=True,minimal=False)
        job,=self.run_edits(session=session)['jobs']
        ask=dict(key=job['claim']['key'],editor='first',token=job['token'])
        patch=dict(ask,fix='preserve gaps')
        fresh,=self.run_edits([patch],session=session)['jobs']
        judge=dict(self.success,key=patch['key'],token=fresh['token'])
        for edits,reviews in [([dict(ask,nextCheck='Which reader?')],[]),([patch],[]),
                ([patch],[dict(judge,decision='disputed',quality=dict(judge['quality'],minimal=False))]),
                ([patch],[dict(key=judge['key'],token=judge['token'],reviewer='third',independent=True,
                               decision='unknown',source='missing contract')])]:
            report=self.run_edits(edits,reviews,True,session=session)
            row,=report['checks']
            self.assertEqual(row['status'],'UNKNOWN')
            self.assertFalse(set(row)&{'fix','priority','acceptance','cause','consequence'})
            data=backlog.build(report,self.project)
            self.assertFalse(data['items'])
            self.assertTrue(evidence_requests.build(data)['requests'])
            for view in (audit_view.render(report),backlog.markdown(data),backlog.html(data)):
                self.assertIn(custom()['fix'],view)
                if edits[0]==patch:
                    self.assertIn(patch['fix'],view)
        repeated=self.fixture(custom(id='project/also-empty'),rule=True,minimal=False)
        first=self.run_edits(session=repeated)['jobs'][0]
        patch['token']=first['token']
        job=self.run_edits([patch],session=repeated)['jobs'][0]
        report=self.run_edits([patch],[dict(judge,token=job['token'])],True,session=repeated)
        self.assertTrue(report['checks'][0]['heldBy'])
        self.assertFalse(backlog.build(report,self.project)['items'])

    def test_catalog_action_keeps_the_rule(self):
        from test_audit import practice, proposal
        from test_waves import plan
        m=plan(0)
        state=program(m,mode='full',limit=2,project=self.project)
        state=program(state,[practice(state['jobs'][0],proposal())])
        reply=verify(state['jobs'][0],'disputed')
        reply['verdicts'][0]['quality'].update(supported=True,testable=False)
        opts=dict(plan=m,revision=m['audit']['revision'],session=program(state,[reply]))
        edit,=self.run_edits(**opts)['jobs']
        self.assertEqual(edit['replace'],['acceptance'])
        patch=dict(key=edit['claim']['key'],editor='first',token=edit['token'],
                   acceptance='Map shows both the previous and new connection')
        job,=self.run_edits([patch],**opts)['jobs']
        judge=dict(self.success,key=patch['key'],token=job['token'])
        row,=self.run_edits([patch],[judge],True,**opts)['checks']
        self.assertEqual(row['id'],'ARC-001')
        self.assertEqual(row['acceptance'],patch['acceptance'])

    def test_invisible_changes_and_equivalent_reviewer_ids(self):
        session=self.fixture(rule=True,minimal=False)
        job,=self.run_edits(session=session)['jobs']
        patch=dict(key=job['claim']['key'],token=job['token'],editor='Сергей',fix='keep columns')
        invisible = ['\u200b','\u3164','\uffa0','\u115f','\u1160','\ufe0f','\U000e0100','\u034f']
        for value in invisible+[custom()['fix']+c for c in invisible]+[custom()['fix'].replace(' ','\t')]:
            with self.assertRaises(ValueError):
                self.run_edits([dict(patch,fix=value)],session=session)
        fresh,=self.run_edits([patch],session=session)['jobs']
        for name in ['СЕРГЕИ\u0306','Сер\u200bгей']+invisible+['Сергей'+c for c in invisible]:
            with self.assertRaises(ValueError):
                self.run_edits([patch],[dict(self.success,token=fresh['token'],reviewer=name)],session=session)

    def test_related_question_changes_without_releasing_the_task(self):
        session=self.fixture(custom(id='project/also-empty',cause='second'),rule=True,minimal=False)
        jobs=self.run_edits(session=session)['jobs']
        edits=[dict(key=j['claim']['key'],editor='first',token=j['token'],fix='keep columns') for j in jobs]
        job=self.run_edits(edits,session=session)['jobs'][0]
        judge=dict(self.success,key=edits[0]['key'],token=job['token'])
        previous=None
        for value,change in [('keep fields','baseline'),('reject incomplete rows','changed'),
                             ('reject incomplete rows','unchanged')]:
            edits[1]['fix']=value
            report=self.run_edits(edits,[judge],True,session=session)
            previous=backlog.build(report,self.project,previous)
            item,=previous['items']
            self.assertFalse(item['readyForHandoff'])
            self.assertEqual(item['change'],change)
            page=audit_view.render(report)
            self.assertNotIn('Первый приоритет',page)
            self.assertIn('readyForHandoff',page)
            self.assertIn(value,page)

    def test_approved_edits_to_the_same_effect_need_agreement(self):
        session=self.fixture(custom(id='project/also-empty'),rule=True,minimal=False)
        jobs=self.run_edits(session=session)['jobs']
        edits=[dict(key=j['claim']['key'],editor='first',token=j['token'],fix=fix)
               for j,fix in zip(jobs,['keep columns','drop the row'])]
        reviews=[dict(self.success,key=j['claim']['key'],token=j['token'])
                 for j in self.run_edits(edits,session=session)['jobs']]
        report=self.run_edits(edits,reviews,True,session=session)
        data=backlog.build(report,self.project)
        self.assertTrue(data['items'])
        for item in data['items']:
            self.assertFalse(item['readyForHandoff'])
            self.assertIn('повторы одного эффекта',' '.join(item['handoffBlockers']))

    def test_duplicate_input_selectors_are_never_last_wins(self):
        args=[sys.executable,'praxislint.py','revise','--revision',self.sha,'--expect-map','map.json',
              '--project','project.json','--edits','edits.json','--reviews','reviews.json']
        for flag in ('--revision','--expect-map','--project','--edits','--reviews'):
            result=subprocess.run(args+[flag,'other'],input=b'{}',capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertIn(b'specify only once',result.stderr)
            self.assertFalse(result.stdout)
