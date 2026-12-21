"""Scheduling hints must not count as completed reviews."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import bundle
import chains
import flows
from test_flows import operation
from test_waves import plan


def cases(n=4):
    return [operation(id='flow-'+str(i), paths=['E'+str(i)], effect='effect '+str(i),
                      source=f'service:{i}', stages=[dict(name='entry', source=f'api:{i}'),
                                                     dict(name='exit', source=f'service:{i}')])
            for i in range(1,n+1)]


class Chains(unittest.TestCase):
    def test_real_stage_across_files_beats_coincidence(self):
        p=plan()
        ops=cases()
        ops[2]['stages'][0]['source']=ops[0]['source']
        ops[3]['effect']='unrelated effect'
        doc=flows.compile_map(p,ops)
        frozen=deepcopy(doc)
        result=chains.plan(p,doc,2)
        self.assertEqual(doc,frozen)
        self.assertEqual(result['unassigned'],['E5','E6'])
        self.assertEqual(result['candidates']['flow-1'][0]['clues'],{'location':['service:1']})
        self.assertFalse(result['candidates']['flow-4'])
        self.assertEqual(result['groups'][0]['operations'],['flow-1','flow-3'])
        self.assertEqual(result['groups'],chains.plan(p,flows.compile_map(p,ops[::-1]),2)['groups'])
        self.assertEqual(sum(g['scenarios'] for g in result['groups']), doc['scenarios'])

    def test_link_between_stage_and_reference_counted_once(self):
        from test_invariants import card
        p=plan(2)
        doc=flows.from_cards(p,[
            card(at='a:1',effect='first',evidence=[dict(kind='code',at='b:2')]),
            card(paths=['E2'],at='b:2',effect='second',evidence=[])])
        for candidates in chains.plan(p,doc,1)['candidates'].values():
            only,=candidates
            self.assertEqual(only['clues'],{'location':['b:2']})
            self.assertEqual(only['score'],10)

    def test_distinctive_terms_are_only_hints(self):
        p=plan()
        ops=cases()
        ops[0]['effect']='Покупатель читает статус выгрузки'
        ops[1]['effect']='Оператор ЧИТАЕТ статус ВЫГРУЗКИ'
        # Three rare shared words, no shared source or entry.
        ops[2]['effect']='Оператор видит состояние'
        doc=flows.compile_map(p,ops)
        r=chains.plan(p,doc,1)
        self.assertEqual(r['candidates']['flow-1'][0]['id'],'flow-2')
        self.assertFalse(r['candidates']['flow-3'])
        self.assertNotIn('coverage',r)

    def test_large_hub_and_uneven_costs(self):
        ops=cases(100)
        for f in ops:
            f['source']='shared:1'
        ops[0]['traits']=list(flows.TRAITS)
        p=plan(len(ops))
        doc=flows.compile_map(p,ops)
        for count in (1,3,10,100):
            groups=chains.plan(p,doc,count)['groups']
            self.assertEqual(len(groups),count)
            self.assertTrue(all(g['operations'] for g in groups))
            self.assertCountEqual([k for g in groups for k in g['operations']],[f['id'] for f in ops])

    def test_wrong_inputs(self):
        p=plan()
        doc=flows.compile_map(p,cases())
        for n in (0,-1,True,5):
            with self.assertRaises(ValueError):
                chains.plan(p,doc,n)
        for bad in (None,{},flows.compile_map(p,[]),dict(doc,revision='stale')):
            with self.assertRaises(ValueError):
                chains.plan(p,bad,1)

    def test_cli_and_skill_are_identical(self):
        p=plan()
        doc=flows.compile_map(p,cases())
        with TemporaryDirectory() as directory:
            out=Path(directory)
            bundle.build(out/'bundle.zip')
            with ZipFile(out/'bundle.zip') as z:
                z.extractall(out)
            path=out/'operations.json'
            path.write_text(json.dumps(doc))
            for script in (Path('praxislint.py'),out/bundle.REVIEW/'scripts/runner.py'):
                result=subprocess.check_output([sys.executable,*(['-I'] if script.is_absolute() else []),
                    str(script),'chains','--workers','2','--flows',str(path)],input=json.dumps(p),text=True)
                self.assertEqual(json.loads(result),chains.plan(p,doc,2))


class ReadingLedger(unittest.TestCase):
    def setUp(self):
        p=plan()
        self.doc=flows.compile_map(p,cases())
        self.routing=chains.plan(p,self.doc,2)

    def run_ledger(self, receipts=(), **opts):
        defaults=dict(reads=20,bytes_limit=100)
        state=chains.budgeted(self.routing,self.doc,receipts=receipts,**{**defaults,**opts})
        for k,n in state['cap'].items():
            self.assertEqual(n,state['available'][k]+state['outstanding'][k]+state['used'][k])
        return state

    def receipt(self, job, keep=0, **changes):
        ids=job['operations']
        return dict(dict(token=job['token'], reads=2, bytes=10, finished=ids[keep:],
                         pending={k:'Inspect the consumer' for k in ids[:keep]}),**changes)

    def test_checkpoint_redistributes_all_unspent_resources(self):
        first,second=self.run_ledger()['jobs']
        self.assertEqual(first['limit'],dict(reads=8,bytes=40))
        a=self.receipt(first,1)
        b=self.receipt(second)
        part=self.run_ledger([a])
        self.assertEqual(part['jobs'],[second])
        self.assertEqual(part['available'],dict(reads=10,bytes=50))
        state=self.run_ledger([a,b])
        self.assertEqual(state['jobs'],self.run_ledger([b,a])['jobs'])
        follow,=state['jobs']
        self.assertEqual(follow['limit'],dict(reads=16,bytes=80))
        self.assertEqual(follow['focus'],a['pending'])
        self.assertEqual(follow['operations'],list(a['pending']))
        end=self.run_ledger([a,b,self.receipt(follow)])
        self.assertEqual(end['status'],'returned')
        self.assertEqual(end['used'],dict(reads=6,bytes=30))
        self.assertEqual(len(end['history']),3)
        self.assertFalse(end['pending'])
        self.assertNotIn('coverage',end)

    def test_same_total_changed_receipts_invalidates_later_wave(self):
        a,b=[self.receipt(j,1) for j in self.run_ledger()['jobs']]
        later=[self.receipt(j) for j in self.run_ledger([a,b])['jobs']]
        self.assertEqual(self.run_ledger([b,a]+later)['status'],'returned')
        with self.assertRaisesRegex(ValueError,'Stale'):
            self.run_ledger([dict(a,reads=3),dict(b,reads=1)]+later)

    def test_stall_and_exhaustion_preserve_open_focus(self):
        jobs=self.run_ledger()['jobs']
        stalled=self.run_ledger([self.receipt(j,2,reads=0,bytes=0) for j in jobs])
        self.assertEqual(stalled['status'],'stalled')
        self.assertEqual(len(stalled['pending']),4)
        jobs=self.run_ledger(reserve=0)['jobs']
        end=self.run_ledger([self.receipt(j,1,**j['limit']) for j in jobs],reserve=0)
        self.assertEqual(end['status'],'limited')
        self.assertEqual(len(end['pending']),2)

    def test_budget_and_receipt_identity(self):
        first,second=self.run_ledger()['jobs']
        a=self.receipt(first)
        for opt in (dict(reads=1), dict(bytes_limit=None), dict(reserve=100), dict(reserve=True)):
            with self.assertRaises(ValueError):
                self.run_ledger(**opt)
        for bad in ([a,a], [dict(a,reads=True)], [dict(a,bytes=41)], [dict(a,reads=0)],
                    [dict(a,pending={a['finished'][0]:'again'})], [dict(a,finished=[])],
                    [dict(a,finished=second['operations'])], [self.receipt(first,2,pending={})]):
            with self.assertRaises(ValueError):
                self.run_ledger(bad)
        with self.assertRaises(ValueError):
            self.run_ledger([a],reads=21)

    def test_residual_smaller_than_worker_count(self):
        jobs=self.run_ledger(reserve=0)['jobs']
        replies=[self.receipt(j,2,reads=j['limit']['reads']-i) for i,j in enumerate(jobs)]
        state=self.run_ledger(replies,reserve=0)
        self.assertEqual(len(state['jobs']),1)
        self.assertEqual(len(state['pending']),4)
        self.assertEqual(state['jobs'][0]['limit']['reads'],1)


class ScenarioRecovery(unittest.TestCase):
    def checkpoint(self):
        from program import program
        from test_flows import progress, respond
        p=plan(2)
        s=progress(program(p,mode='exhaustive',width=8))
        s=program(s,flows=flows.compile_map(p,[operation(risk='medium')]))
        a=respond(s['jobs'][0])
        a['results'][0]=dict(case='interruption',source='job:3',nextCheck='Check the receipt')
        return progress(program(s,[a]))

    def test_targeted_replay_preserves_evidence_and_history(self):
        import audit
        from program import program
        from test_flows import progress, respond
        s=self.checkpoint()
        before=program(s,report=True)['scenarioCoverage']['results']
        t=program(s,questions=True)
        self.assertEqual(t['history'],s['history'])
        job,=t['jobs']
        self.assertEqual(job['resumeCases'],{'interruption':'Check the receipt'})
        self.assertEqual([c['id'] for c in job['scenarios']],['interruption'])
        self.assertTrue(audit.validate_reply(job,respond(job))['valid'])
        with self.assertRaises(ValueError):
            audit.validate_reply(dict(job,resumeCases={}),respond(job))
        u=progress(program(t,[dict(token=job['token'],unavailable='offline')]))
        with self.assertRaises(ValueError):
            program(u,questions=True)
        u=program(u,retry=True)
        self.assertEqual(u['jobs'][0]['resumeCases'],job['resumeCases'])
        end=progress(u)
        details=program(end,report=True)['scenarioCoverage']
        self.assertEqual(details['results'][1:],before[1:])
        self.assertEqual(details['counts'],{'PASS':4})
        with self.assertRaises(ValueError):
            program(end,questions=True)

    def test_controls(self):
        from program import program
        s=self.checkpoint()
        for incompatible in (dict(report=True),dict(revisit=True),dict(resume=True),dict(retry=True)):
            with self.assertRaises(ValueError):
                program(s,questions=True,**incompatible)
        with self.assertRaises(ValueError):
            program(program(s,questions=True),questions=True)

    def test_no_recycled_explanation_across_waves(self):
        from program import program
        from test_flows import progress
        from test_invariants import card, scenario
        p=plan(1)
        s=progress(program(p,mode='exhaustive',width=8))
        doc=flows.from_cards(p,[card(risk='medium')])
        s=program(s,flows=doc)
        reply=scenario(s['jobs'][0])
        row=next(r for r in reply['results'] if r['case']=='stale')
        row.clear()
        row.update(case='stale',source='job:3',nextCheck='Check stale receipt')
        s=program(progress(program(s,[reply])),questions=True)
        job,=s['jobs']
        lost=program(s,[dict(token=job['token'],unavailable='offline')])
        retry=program(progress(lost),retry=True)
        for state in (s,retry):
            answer=scenario(state['jobs'][0])
            answer['results'][0]['fault']='  CHECK   contract '
            with self.assertRaisesRegex(ValueError,'reuse one result'):
                program(state,[answer])
            end=progress(program(state,[scenario(state['jobs'][0])]))
            details=program(end,report=True)['scenarioCoverage']
            self.assertEqual(details['counts'],{'PASS':details['total']})
