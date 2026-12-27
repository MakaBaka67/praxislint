"""Advice is a replayable, separate projection over a real backlog."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import backlog
import bundle
import roadmap
from test_backlog import decision, initiative, project, report, risk


def proposal(key,timing,**values):
    row=dict(key=key,timing=timing,action='observe <lag>',reason='time in queue',source='notes:4')
    return dict(row,**values)


class Roadmap(unittest.TestCase):
    def setUp(self):
        self.project=project(initiatives=[initiative()],constraints=['one day'],evidence=['notes:4'])
        self.report=report(risk(challenge=True,decision='confirmed',verification='verified',
                                counterexample='single delivery',
                                quality=dict(supported=True,priority=True,minimal=True,testable=True,rule=True)))
        self.data=backlog.build(self.report,self.project)
        self.job=roadmap.assignment(self.data)
        self.key=next(c['key'] for c in self.job['choices'] if c['purpose']=='propose')
        self.first=proposal(self.key,'first',cost='one day')
        self.later=proposal('I-storage','later',trigger='queue above 5 s',after=[self.key],
                            fallback='batch')
        self.reply=dict(token=self.job['token'],steps=[self.first,self.later])

    def test_separate_views_preserve_decisions_and_source(self):
        original=deepcopy(self.data)
        plan=roadmap.apply(self.data,self.reply)
        self.assertEqual(plan['backlog'],original)
        self.assertEqual(self.data,original)
        self.assertEqual([s['purpose'] for s in plan['steps']],['propose','evaluate'])
        for view in (backlog.markdown,backlog.brief,backlog.html):
            s=view(self.data,plan=plan)
            self.assertIn('queue above 5 s',s)
            self.assertIn('time in queue',s)
            self.assertIn(self.key,s)
            self.assertNotIn('queue above 5 s',view(self.data))
        self.assertIn('observe &lt;lag&gt;',backlog.html(self.data,plan=plan))
        self.assertNotIn('<lag>',backlog.html(self.data,plan=plan))
        with self.assertRaises(ValueError):
            backlog.build(self.report,self.project,plan)
        plan['backlog']['items'].clear()
        self.assertEqual(self.data,original)
        self.job['context']['constraints'].clear()
        self.assertEqual(self.data,original)

    def test_stale_evidence_or_context_requires_new_advice(self):
        for change in [dict(stage='pilot'),dict(constraints=['two days']),dict(signals=['capacity']),
                       dict(asOf='2027-03-01'),dict(evidence=['new:1']),dict(decisions=[decision()])]:
            data=backlog.build(self.report,dict(self.project,**change))
            with self.assertRaises(ValueError):
                roadmap.apply(data,self.reply)
        data=backlog.build(dict(self.report,revision='next'),self.project)
        with self.assertRaises(ValueError):
            roadmap.apply(data,self.reply)

    def test_partial_keys_unsupported_input_or_backward_dependencies(self):
        a,b=self.first,self.later
        for steps in [[],[a],[b,a],[a,a],[a,b,b],[a,dict(b,key='I-fake')],[dict(a,timing='next'),b],
                      [dict(a,action=' '),b],[dict(a,owner='me'),b],[dict(a,source='design:4'),b],
                      [dict(a,after=['I-storage']),b],[a,dict(b,after=[self.key,self.key])],
                      [a,dict(b,after=['I-storage'])],[dict(a,trigger='x'),b],[a,dict(b,trigger='')],
                      [a,dict(b,timing='next')],[a,proposal('I-storage','later')]]:
            with self.subTest(steps=steps),self.assertRaises(ValueError):
                roadmap.apply(self.data,dict(self.reply,steps=steps))
        with self.assertRaises(ValueError):
            roadmap.apply(self.data,dict(self.reply,decisions=[]))

    def test_locked_or_due_owner_decisions(self):
        for status in ['deferred','rejected','accepted-risk']:
            owner=decision(status=status,**({'compensation':'manual'} if status=='accepted-risk' else {}))
            config=dict(self.project,decisions=[owner])
            data=backlog.build(self.report,config)
            job=roadmap.assignment(data)
            self.assertEqual(len(job['retained']),1)
            self.assertNotIn('owner',job['retained'][0]['decision'])
            reply=dict(self.reply,token=job['token'])
            with self.assertRaises(ValueError):
                roadmap.apply(data,reply)
            plan=roadmap.apply(data,dict(reply,steps=[self.first]))
            self.assertEqual(plan['backlog'],data)
            self.assertIn('capacity',backlog.brief(data,plan=plan))
            if status=='accepted-risk':
                self.assertIn('manual',backlog.brief(data,plan=plan))
            for raised in [dict(signals=['capacity']),dict(asOf='2027-03-01')]:
                updated=backlog.build(self.report,dict(config,**raised))
                job=roadmap.assignment(updated)
                self.assertEqual(job['retained'],[])
                self.assertEqual(job['choices'][0]['purpose'],'reconsider')
                self.assertNotIn('later',job['choices'][0]['allowed'])
                self.assertEqual(updated['items'][0]['decision'],owner)
                with self.assertRaises(ValueError):
                    roadmap.apply(updated,dict(reply,token=job['token']))

    def test_empty_unconfirmed_and_accepted(self):
        empty=backlog.build(report(),project())
        job=roadmap.assignment(empty)
        self.assertFalse(roadmap.apply(empty,dict(token=job['token'],steps=[]))['steps'])
        hold,=roadmap.assignment(backlog.build(report(risk()),project()))['choices']
        self.assertEqual(hold['purpose'],'verify')
        self.assertNotIn('later',hold['allowed'])
        item=next(i for i in self.data['items'] if i['key']==self.key)
        owner=decision(item,status='accepted',triggers=[],due='2028-02-01')
        planned=backlog.build(self.report,dict(self.project,decisions=[owner]))
        job=roadmap.assignment(planned)
        advice=roadmap.apply(planned,dict(self.reply,token=job['token']))
        for renderer in (backlog.brief,backlog.html,backlog.markdown):
            view=renderer(planned,plan=advice)
            self.assertIn('2028-02-01',view)
            self.assertIn('Предлагаемое действие',view)
        first=roadmap.assignment(backlog.build(self.report,dict(self.project,decisions=[owner])))['choices'][0]
        self.assertEqual(first['purpose'],'accepted')
        self.assertNotIn('later',first['allowed'])

    def test_isolated_replay_and_exclusive_flags(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            bundle.build(root/'kit.zip')
            with ZipFile(root/'kit.zip') as archive:
                archive.extractall(root)
            for name,data in [('project',self.project),('advice',self.reply)]:
                (root/name).write_text(json.dumps(data))
            runner=root/'praxislint-review/scripts/runner.py'
            def run(*args):
                return subprocess.run([sys.executable,'-I',str(runner),'backlog','--project','project',*args],
                                      cwd=root,input=json.dumps(self.report).encode(),capture_output=True)
            self.assertEqual(json.loads(run('--plan-roadmap').stdout),self.job)
            self.assertEqual(json.loads(run('--roadmap','advice').stdout),roadmap.apply(self.data,self.reply))
            for opts in [('--plan-roadmap','--html'),('--match-plan','--plan-roadmap'),
                         ('--roadmap','advice','--roadmap','advice'),('--plan-roadmap','--project','project')]:
                res=run(*opts)
                self.assertEqual(res.returncode,2)
                self.assertFalse(res.stdout)

    def test_source_normalization_and_unresolved_matches(self):
        init=initiative()
        init.update(source='  design:4  ')
        data=backlog.build(report(),project(initiatives=[init]))
        job=roadmap.assignment(data)
        row,=job['choices'][0]['findings']
        self.assertEqual(row['source'],'design:4')
        step=proposal(init['key'],'first',source=row['source'])
        self.assertEqual(roadmap.apply(data,dict(token=job['token'],steps=[step]))['backlog'],data)
        with self.assertRaises(ValueError):
            roadmap.assignment(dict(data,matches=dict(unsettled=True)))

    def test_mixed_initiatives_cannot_hide_review_holds(self):
        for target,source in [(self.key,'I-storage'),('I-storage',self.key),('I-storage','I-missing')]:
            merge={'into':target,'from':[source],'reason':'related'}
            data=backlog.build(self.report,dict(self.project,merges=[merge]))
            choice=next(c for c in roadmap.assignment(data)['choices'] if c['key']==target)
            self.assertEqual(choice['purpose'],'verify')
            self.assertNotIn('later',choice['allowed'])
        view=backlog.brief(self.data,plan=roadmap.apply(self.data,self.reply))
        self.assertIn('backlog.items',view)
