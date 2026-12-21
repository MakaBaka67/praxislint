from copy import deepcopy
import unittest

import audit
import audit_view
import backlog
import flows
import guarantees
import lifecycle
from program import program
from test_flows import operation, progress, respond
from test_waves import plan, verdict


def cycle(kind='data'):
    return dict(id='delivery',name='Delivery manifest',kind=kind,
                steps={k:dict(stage='register',paths=['E1']) for k in lifecycle.PHASES[kind]})


def assignment(**kwargs):
    p=plan(2)
    doc=flows.compile_map(p,[operation(**kwargs)])
    s=program(p,flows=doc,width=8)
    j=next(j for j in s['jobs'] if j['intent']=='scenario')
    return s,j,respond(j)


def conflict(severity='P2',decision='confirmed'):
    s,j,a=assignment()
    first=a['subjects'][0]['checks'][0]
    first['aspect']='register'
    second=dict(first,aspect='dispatch',status='FAIL',priority=severity,category='risk',
                cause='no ID',consequence='duplicate',fix='record ID',acceptance='play twice')
    a['subjects'][0]['checks'].append(second)
    for r in a['results']:
        r['checks'][0]['aspect']='dispatch'
    s=program(s,[a])
    while s['jobs']:
        s=program(s,[verdict(j,decision) if j['role']=='verify' else respond(j) for j in s['jobs']])
    sheet=program(s,conflicts=True)
    groups=[]
    for tag in ('register','dispatch'):
        keys=[v['key'] for v in sheet['checks'] if v.get('aspect','register')==tag]
        groups.append(dict(operation='ship',stage=tag,condition='retry',promise='once',
                           source='task:34',checks=keys))
    return s,dict(snapshot=sheet['snapshot'],groups=groups)


class Lifecycles(unittest.TestCase):
    def test_bg_and_data_steps_and_exclusion(self):
        bg=cycle('background')
        data=cycle()
        data.update(id='file',name='<manifest>')
        data['steps']['restore']=dict(excluded='rebuild',source='doc:45')
        s,j,a=assignment(cycles=[bg,data])
        self.assertEqual(len(j['scenarios']),4+5+4)
        self.assertIn('delivery/restart',[c['id'] for c in j['scenarios']])
        self.assertNotIn('file/restore',[c['id'] for c in j['scenarios']])
        report=program(program(s,[a]),report=True)
        summary=report['scenarioCoverage']['cycles'][1]
        self.assertEqual(summary['steps'][-1]['status'],'N/A')
        self.assertIn('&lt;manifest&gt;',audit_view.render(report))
        self.assertIn('rebuild',flows.html(s['flows']))

    def test_scoped_links_and_missing_input_questions(self):
        s,j,a=assignment(cycles=[cycle()])
        a['subjects'][0]['paths']=['E1']
        a['results'][-1]=dict(case='delivery/restore',source='export:2',nextCheck='restore log')
        b=deepcopy(a)
        b['results'][4]['checks'][0]['path']='E2'
        b['subjects'][0]['paths'].append('E2')
        with self.assertRaisesRegex(ValueError,'scenario check'):
            audit.validate_reply(j,b)
        report=program(program(s,[a]),report=True)
        self.assertEqual(report['scenarioCoverage']['counts'],dict(PARTIAL=4,PASS=4,UNKNOWN=1))
        board=backlog.build(report,dict(id='test'))
        self.assertEqual([q['paths'] for q in board['questions'] if q['id'].endswith('/restore')],[['E1']])

    def test_no_silent_exclusion_or_invented_stage(self):
        bad=[dict(cycle(),kind='none'),dict(cycle(),id='a/b'),dict(cycle(),steps={})]
        for step in [dict(excluded='reason'),dict(stage='missing',paths=['E1']),
                     dict(stage='register',paths=['E100']),dict(stage='send',paths=[])]:
            bad.append(dict(cycle(),steps=dict(cycle()['steps'],read=step)))
        bad.append(dict(cycle(),steps={k:dict(excluded='all',source='x') for k in cycle()['steps']}))
        for c in bad:
            with self.assertRaises(ValueError):
                assignment(cycles=[c])
        with self.assertRaises(ValueError):
            assignment(cycles=[cycle(),cycle()])

    def test_append_preserves_previous_questions_and_evidence(self):
        p=plan(2)
        s=progress(program(p,flows=flows.compile_map(p,[operation()]),mode='exhaustive',width=8))
        extra=operation(id='sync',cycles=[cycle('background')])
        with self.assertRaises(ValueError):
            program(s,flows=flows.compile_map(p,[operation(name='changed'),extra]))
        t=program(s,flows=flows.compile_map(p,[operation(),extra]))
        self.assertEqual(t['history'],s['history'])
        self.assertEqual([j['flow']['id'] for j in t['jobs']],['sync'])
        self.assertEqual(program(t,report=True)['scenarioCoverage']['counts'],dict(PASS=4,SKIPPED=9))
        self.assertEqual(program(progress(t),report=True)['scenarioCoverage']['counts'],dict(PASS=13))


class Guarantees(unittest.TestCase):
    def test_local_tags_do_not_resolve_conflicts(self):
        s,answer=conflict()
        sheet=program(s,conflicts=True)
        self.assertTrue(all('status' not in row and 'priority' not in row for row in sheet['checks']))
        old=program(s,report=True)
        self.assertEqual(old['scenarioCoverage']['counts'],dict(UNKNOWN=4))
        t=program(s,bind=answer)
        self.assertEqual(s['history'],t['history'])
        r=program(t,report=True)
        self.assertEqual(r['scenarioCoverage']['counts'],dict(FAIL=4))
        self.assertEqual(r['conflicts'],0)
        self.assertIn('dispatch',audit_view.render(r))
        self.assertEqual(len(r['guaranteeCoverage']),2)
        self.assertFalse(any(g['open'] for g in r['guaranteeCoverage']))
        self.assertIn('id="guarantees"',audit_view.render(r))
        b=backlog.build(r,dict(id='demo'))
        self.assertEqual(len(b['items']),1)
        self.assertIn('task:34',backlog.markdown(b))
        self.assertNotIn('guarantees',s)
        for groups in [answer['groups'][:1], [dict(answer['groups'][0],
                        checks=[r['key'] for r in sheet['checks']])]]:
            u=program(s,bind=dict(answer,groups=groups))
            self.assertTrue(program(u,report=True)['conflicts'])

    def test_cannot_reverse_independent_verdict_or_replay_stale_bindings(self):
        s,answer=conflict('P1','disputed')
        t=program(s,bind=answer)
        r=program(t,report=True)
        self.assertEqual(r['scenarioCoverage']['counts'],dict(UNKNOWN=4))
        self.assertFalse(backlog.build(r,dict(id='demo'))['items'])
        first=answer['groups'][0]
        for bad in [dict(answer,snapshot='x'),dict(answer,groups=[first,first]),
                    dict(answer,groups=[dict(first,source='')]),dict(answer,groups=[]),
                    dict(answer,groups=[dict(first,checks=['bad'])]),
                    dict(answer,groups=[first,dict(first,stage='other')])]:
            with self.assertRaises(ValueError):
                program(s,bind=bad)
        with self.assertRaises(ValueError):
            program(s,bind=answer,report=True)
        with self.assertRaises(ValueError):
            program(t,bind=answer)
        with self.assertRaises(ValueError):
            program(program(plan()),conflicts=True)

    def test_unknown_or_ambiguous_local_reference(self):
        _,j,a=assignment()
        for aspect in ['bad label',None,'dispatch']:
            b=deepcopy(a)
            b['subjects'][0]['checks'][0]['aspect']=aspect
            with self.assertRaises(ValueError):
                audit.validate_reply(j,b)

    def test_distinct_guarantees_cannot_share_decisions_through_wording(self):
        s,answer=conflict()
        report=program(program(s,bind=answer),report=True)
        row=next(c for c in report['checks'] if c['status']=='FAIL')
        other=dict(row,guarantee=dict(row['guarantee'],stage='authorize'))
        board=backlog.build(dict(report,checks=[row,other]),dict(id='demo'))
        self.assertEqual(len(board['items']),2)
        first=backlog.finding_key('demo',row)
        self.assertEqual(first,backlog.finding_key('demo',dict(row,aspect='alt')))
        self.assertNotEqual(first,backlog.finding_key('demo',other))

    def test_same_guarantee_conflicts_even_across_inputs(self):
        p=plan(2)
        flows_doc=flows.compile_map(p,[operation(paths=['E1']),operation(id='copy',paths=['E2'])])
        s=program(p,mode='exhaustive',width=8,size=1,flows=flows_doc)
        while s['jobs']:
            replies=[]
            for j in s['jobs']:
                a=respond(j)
                if j['intent']=='scenario':
                    a['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P2',
                        cause='no record',consequence='retry',fix='record',acceptance='check')
                    for v in a['results']:
                        v['checks'][0]['path']=j['paths'][0]['key']
                replies.append(a)
            s=program(s,replies)
        sheet=program(s,conflicts=True)
        groups=[]
        for path in ('E1','E2'):
            members=[v['key'] for v in sheet['checks'] if (path in v['paths'])==('flow' in v)]
            groups.append(dict(operation='delivery',stage='stored',promise='once',condition=path,
                               source='job:44',checks=members))
        updated=program(s,bind=dict(snapshot=s['seal'],groups=groups))
        r=program(updated,report=True)
        self.assertEqual(r['conflicts'],2)
        self.assertTrue(all(v['status']=='UNKNOWN' for v in r['checks'] if v.get('guarantee')))

    def test_incremental_binding_does_not_reassign_previous_checks(self):
        state,binding=conflict()
        one,two=binding['groups']
        partially=program(state,bind=dict(binding,groups=[one]))
        again=program(partially,conflicts=True)
        self.assertEqual(again['known'],[one])
        with self.assertRaises(ValueError):
            program(partially,bind=dict(snapshot=again['snapshot'],groups=[one]))
        final=program(partially,bind=dict(snapshot=again['snapshot'],groups=[two]))
        self.assertFalse(program(final,report=True)['conflicts'])
