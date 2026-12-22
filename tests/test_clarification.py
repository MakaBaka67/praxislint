"""Contract findings and the bounded evidence sweep use only synthetic inputs."""
from copy import deepcopy
import unittest

import audit
import audit_view
import backlog
import recheck
import test_depth
from program import program
from test_program import answer
from test_invariants import card, scenario
from test_waves import plan


def custom(**extra):
    return dict(dict(id='project/empty-value',status='FAIL',category='defect',
                     priority='P2',source='routes.py:4 · empty values omitted',
                     basis={'promise':'Keep <empty> fields','at':'daemon.py:1'},
                     cause='empty field skipped',consequence='shifted output',
                     fix='retain positions',acceptance='zero length followed by one value'),**extra)


def verify(j,decision='confirmed'):
    a=answer(j)
    for v,c in zip(a['verdicts'],j['claims']):
        if c.get('challenge'):
            v.update(decision=decision,counterexample='no alternate reader',quality=dict(
                supported=decision=='confirmed',priority=True,rule=True,minimal=True,testable=True),
                rootCause=dict(boundary='reader',mechanism='omitted field'))
    return a


class P4(unittest.TestCase):
    setUp=test_depth.Depth.setUp
    start=test_depth.Depth.start

    def test_custom_action_requires_review_without_catalog_credit(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        j=next(j for j in s['jobs'] if j['intent']=='trace')
        a=answer(j)
        for invalid in (custom(id='project/'),custom(id='unknown'),custom(status='PASS'),
                        custom(priority='urgent'),custom(category='recommendation'),
                        custom(basis=dict(promise='x',at='daemon.py:77')),
                        custom(id='DEV-001'),custom(nextCheck='later')):
            a['subjects'][0]['checks']=[invalid]
            with self.assertRaises(ValueError):
                program(s,[a])
        a['subjects'][0]['checks']=[custom()]
        self.assertTrue(audit.validate_reply(j,a)['valid'])
        s=program(s,[a]+[answer(x) for x in s['jobs'] if x!=j])
        pending=program(s,report=True)
        self.assertEqual(pending['checks'][0]['category'],'question')
        self.assertTrue(all(row['status']=='SKIPPED' for row in pending['rules']))
        j=s['jobs'][0]
        with self.assertRaises(ValueError):
            program(s,[answer(j)])
        for outcome in ('confirmed','disputed'):
            result=program(program(s,[verify(j,outcome)]),report=True)
            self.assertIn('Keep &lt;empty&gt;',audit_view.render(result))
            self.assertEqual(result['checks'][0]['rootCause']['boundary'],'reader')
            b=backlog.build(result,dict(id='strip'))
            if outcome=='confirmed':
                self.assertTrue(b['items'][0]['readyForHandoff'])
            else:
                self.assertEqual(b['items'],[])
                self.assertNotIn('fix',b['questions'][0])

    def test_custom_can_anchor_scenario_and_unconfirmed_cannot_pass(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for j in s['jobs']:
            a=answer(j)
            if 'discover' in j:
                a.update(invariants=[card()])
            replies.append(a)
        s=program(s,replies)
        while s['jobs'][0]['role']=='verify':
            s=program(s,list(map(verify,s['jobs'])))
        j=s['jobs'][0]
        self.assertTrue(j['guidance'])
        a=scenario(j)
        a['subjects'][0]['checks']=[custom()]
        for row in a['results']:
            row['checks'][0]['id']=custom()['id']
        self.assertTrue(audit.validate_reply(j,a)['valid'])
        report=program(program(s,[a]),report=True)
        self.assertGreater(report['scenarioCoverage']['open'],0)

    def test_follow_up_only_uses_the_actual_check(self):
        op=self.map['audit']['operations'][0]
        op.update(operation='run',facts=[dict(key='fallible',value=True,source='contract')])
        s=self.start()
        while s['jobs']:
            replies=[]
            for j in s['jobs']:
                if 'recheck' in j:
                    facts=[q['fact'] for q in j['recheck'] if q['kind']=='fact']
                    self.assertEqual(facts,['critical'])
                    return
                a=scenario(j) if j['intent']=='scenario' else answer(j)
                if j['intent']=='trace':
                    a.update(invariants=[card(risk='medium')])
                    a['subjects'][0].update(paths=['E1'],facts={'localdep':True},checks=[dict(
                        id='ARC-008',status='UNKNOWN',source='routes.py:3',nextCheck='critical?')])
                replies.append(a)
            s=program(s,replies)
            self.assertLess(len(s['history']),60)
        self.fail('Missing follow-up')

    def test_retain_history_without_reopening_old_questions(self):
        old=dict(key='Q-retired',kind='fact',fact='remote',rule='ARC-008',path='E1',target='run')
        a=dict(key=old['key'],status='unknown',note='old evidence')
        state=dict(history=[dict(job=dict(recheck=[old]),reply=dict(clarifications=[a]))])
        result=recheck.coverage(state,[],[])
        self.assertEqual(result['open'],[])
        self.assertEqual(result['questions'],[])
        self.assertEqual(result['retired'],[dict(old,history=[a],status='retired')])
        self.assertIn('old evidence',recheck.section(result))
        self.assertEqual(list(recheck.for_backlog(result)),[])

    def test_one_bounded_sweep_and_manual_revisit(self):
        s=self.start()
        batches=0
        while s['jobs']:
            replies=[]
            for j in s['jobs']:
                a=answer(j)
                if j['intent']=='trace':
                    a.update(invariants=[card(risk='medium')])
                    a['subjects'][0].update(paths=['E1'],facts={},checks=[dict(
                        id='DEV-001',status='UNKNOWN',source='routes.py:3',nextCheck='can fail?')])
                if j['intent']=='scenario':
                    a=scenario(j)
                if 'recheck' in j:
                    batches+=1
                    self.assertIn('E2',j['missingPromises'])
                    self.assertEqual(sorted(q['kind'] for q in j['recheck']),['docs','fact'])
                    fact=next(q for q in j['recheck'] if q['kind']=='fact')
                    self.assertEqual(fact['fact'],'fallible')
                    a['clarifications']=[dict(key=fact['key'],status='verified',at='routes.py:2',note='may fail')]
                    self.assertTrue(audit.validate_reply(j,a)['valid'])
                    bad=deepcopy(a)
                    bad['subjects'][0]['facts']={}
                    with self.assertRaises(ValueError):
                        program(s,[bad])
                    bad=deepcopy(a)
                    bad['clarifications'][0]['at']='routes.py:999'
                    with self.assertRaises(ValueError):
                        program(s,[bad])
                replies.append(a)
            s=program(s,replies)
            self.assertLess(len(s['history']),60)
        self.assertEqual(batches,1)
        r=program(s,report=True)
        self.assertEqual(len(r['clarificationCoverage']['open']),1)
        self.assertIn('may fail',audit_view.render(r))
        self.assertIn(dict(reason='unansweredClarifications',count=1),r['blockers'])
        b=backlog.build(r,dict(id='strip'))
        self.assertEqual([v['id'] for v in b['questions'] if v['id'].startswith('evidence/')],['evidence/docs','evidence/promise'])
        import evidence_requests
        self.assertTrue(evidence_requests.build(b)['requests'])
        t=program(s,revisit=True)
        self.assertEqual([q['kind'] for j in t['jobs'] for q in j.get('recheck',[])],['docs'])

    def test_same_question_survives_partial_resolution(self):
        q=dict(paths=['E1','E2'],unknown='Where is the consumer?')
        b=backlog.build(dict(digest='catalog',revision='test',checks=[],
            invariantCoverage=dict(assigned=['E1','E2'],open=['E2','E3'],unknown={'E2':[q]})),dict(id='strip'))
        self.assertEqual([v['paths'] for v in b['questions']],[['E2'],['E3']])
        self.assertEqual(b['questions'][0]['nextCheck'],q['unknown'])
        self.assertEqual(len(list(recheck.promise_questions(dict(
            open=['E1','E2'],unknown={'E1':[q],'E2':[q]})))),1)

    def test_unassigned_questions_rejected_and_quick_unaffected(self):
        with self.assertRaises(ValueError):
            recheck.validate(dict(role='trace',intent='trace'),{'clarifications':[]},None)
        self.assertEqual(program(plan(),mode='quick')['jobs'],[])

    def test_conflicting_catalog_result_blocks_related_project_task(self):
        s=self.start()
        while s['jobs']:
            replies=[]
            for j in s['jobs']:
                a=verify(j) if j['role']=='verify' else answer(j)
                if j['intent']=='trace':
                    t=a['subjects'][0]
                    t['target']='reader'
                    t['checks'][0].update(status='FAIL',category='risk',priority='P2',
                        cause='error',consequence='missing entry',fix='guard',acceptance='retry')
                    a['subjects'].append(dict(t,target='import',checks=[custom()]))
                replies.append(a)
            s=program(s,replies)
        r=program(s,report=True)
        b=backlog.build(r,dict(id='strip'))
        self.assertFalse(b['items'][0]['readyForHandoff'])
        self.assertEqual(len(b['rootCauseGroups']),1)
        self.assertTrue(b['rootCauseGroups'][0]['questions'])
