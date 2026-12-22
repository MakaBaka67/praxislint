"""Only observed coordinates guide the next reading. They are not verdicts."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmark import delivery, read, transitions as tr, window
import flows
from test_flows import operation
from test_waves import plan


def write(path, obj):
    path.write_text(json.dumps(obj), encoding='utf8')


class TransitionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.files = {'api':['entry']*10, 'job':['x']*8, 'large':['z'*300]}
        self.mapping = plan(2)
        self.data = dict(files=self.files,revision='b'*40,expectedContracts=[],stats={})
        self.doc = flows.compile_map(self.mapping,[operation(source='api:1')])
        self.links = [dict(operation='ship',after=1,condition='passes batch ID',at='api:9')]

    def make(self, policy='guided', name='test', total=160, reads=6):
        d = self.root/name
        with patch.object(window,'snapshot',return_value=self.data):
            window.start(d,'empty',self.data['revision'],track=True)
        write(d/'job.json',dict(bytes=total,reads=reads))
        if policy:
            tr.configure(d,self.mapping,self.doc,self.links,policy)
        return d

    def phase(self,d):
        _,cut,u = window.request(d,'show',['api:10','large'])
        self.assertTrue(cut)
        self.assertEqual(u['bytes'],120)
        self.assertEqual(delivery.counts(d),{('api',10):1})

    def test_priority_resume_and_accounting(self):
        d = self.make()
        self.phase(d)
        args = [sys.executable,'-m','benchmark.transitions',d,'report']
        before = json.loads(subprocess.check_output(args))
        self.assertEqual((before['next'],before['pending']),('next',1))
        with self.assertRaisesRegex(ValueError,'NEXT'):
            window.request(d,'tree',[])
        self.assertEqual(tr.report(d),before)
        b,_,usage = window.request(d,'next',[])
        self.assertIn('job:3 x',b)
        self.assertEqual(usage['bytes'],120+len(b.encode()))
        after = json.loads(subprocess.check_output(args))
        self.assertEqual((after['both'],after['neither'],after['pending']),(1,0,0))
        self.assertEqual(after['guided'][0]['targets'],['job:3'])
        self.assertEqual(max(delivery.counts(d).values()),1)
        with self.assertRaises(ValueError):
            window.request(d,'next',[])
        self.assertEqual(after,tr.report(d))

    def test_comparison_has_same_cut_and_free_remainder(self):
        d = self.make('free')
        self.phase(d)
        self.assertEqual(tr.report(d)['next'],'free')
        self.assertEqual(window.request(d,'show',['job:3'])[0],'job\n3 x\n')
        self.assertEqual(tr.report(d)['guided'],[])

    def test_missing_unaffordable_and_already_seen(self):
        for n,args in enumerate([['large'],['api:10','job:3','large']]):
            d = self.make(name=str(n))
            window.request(d,'show',args)
            report = tr.report(d)
            self.assertEqual(report['next'],'free')
            self.assertEqual(report['both'],n)
            self.assertEqual(report['neither'],1-n)
        self.files['job'][2]='n'*45
        d = self.make()
        self.phase(d)
        self.assertEqual(tr.report(d)['pending'],1)
        self.assertEqual(tr.report(d)['next'],'free')
        window.request(d,'show',['job:3'])
        self.assertEqual(tr.report(d)['pending'],1)
        self.assertEqual(tr.report(d)['next'],'stop')

    def test_reverse_and_shared_targets(self):
        edge = dict(start='m:1',end='q:1')
        reverse = dict(start='q:1',end='m:1')
        next_edge = dict(start='q:1',end='p:1')
        self.assertEqual(list(tr.pending([edge,reverse,next_edge],{('m',1)})),[('q',1)])
        self.assertEqual(list(tr.pending([edge,reverse,next_edge],{('q',1)})),[('m',1),('p',1)])

    def test_explicit_links_only_and_risk_order(self):
        low = operation(id='low',source='api:1',risk='low')
        high = operation(id='risk',source='api:1',risk='high')
        high['stages'][1]['source']='job:8'
        self.doc = flows.compile_map(self.mapping,[low,high])
        self.links = [dict(self.links[0],operation=k) for k in ('low','risk')]
        d = self.make()
        self.assertEqual([r['operation'] for r in tr.report(d)['links']],['risk','low'])
        self.links=[]
        other = self.make(name='other')
        self.phase(other)
        self.assertEqual(tr.report(other)['next'],'free')

    def test_invalid_or_stale_sources(self):
        for patch0 in (dict(after=True),dict(after=2),dict(at='job:100'),dict(at='../bad:1'),
                       dict(operation='other'),dict(condition=' ')):
            with self.subTest(patch0),self.assertRaises(ValueError):
                tr.plan(self.mapping,self.doc,[dict(self.links[0],**patch0)],self.data,dict(bytes=30,reads=4),'free')
        d = self.make(None)
        for links in [self.links*2,[dict(self.links[0],after=0)]]:
            with self.assertRaises(ValueError):
                tr.configure(d,self.mapping,self.doc,links,'free')
        self.doc['flows'][0]['risk']='low'
        # Regenerate and compare against the pinned document, including derived counts.
        self.doc['scenarios']+=1
        with self.assertRaises(ValueError):
            tr.configure(d,self.mapping,self.doc,self.links,'guided')

    def test_atomic_commit_and_changed_policy(self):
        d = self.make()
        self.phase(d)
        original = Path.replace
        def fail(path,to):
            if path.name=='usage.json':
                raise OSError('pause')
            return original(path,to)
        with patch.object(Path,'replace',fail), self.assertRaises(OSError):
            window.request(d,'next',[])
        self.assertEqual(tr.report(d)['reads'],1)
        window.request(d,'next',[])
        self.assertEqual(tr.report(d)['reads'],2)
        with self.assertRaises(ValueError):
            tr.configure(d,self.mapping,self.doc,self.links,'free')
        saved = read(d/'usage.json')
        for key,change in [('routingDigest','old'),('routing',dict(saved['routing'],policy='free'))]:
            write(d/'usage.json',dict(saved,**{key:change}))
            with self.assertRaises(ValueError):
                tr.report(d)
        write(d/'usage.json',saved)
        write(d/'job.json',dict(bytes=161,reads=6))
        with self.assertRaises(ValueError):
            tr.report(d)

    def test_html_requires_exact_opt_in(self):
        with patch('discovery.blobs') as blobs:
            blobs.return_value=[]
            with self.assertRaises(ValueError):
                window.snapshot('unused','unused',html=['../index.html'])
            blobs.assert_not_called()
            with self.assertRaises(ValueError):
                window.snapshot('unused','unused',html=['index.md'])
            window.snapshot('unused','unused')
            self.assertFalse(blobs.call_args.kwargs['select']('index.html'))
            blobs.return_value=[('index.html','<p>test</p>')]
            window.snapshot('unused','unused',html=['index.html'])
            self.assertTrue(blobs.call_args.kwargs['select']('index.html'))
            self.assertFalse(blobs.call_args.kwargs['select']('other.html'))

    def test_three_bytes_before_threshold_and_chained_transfers(self):
        self.files.update(a=['x'*29], b=['xxx'], f=['x'*99])
        flow=operation(source='api:1', stages=[dict(name=str(i),source=v)
                       for i,v in enumerate(['api:10','a:1','b:1'])])
        self.doc=flows.compile_map(self.mapping,[flow])
        self.links.append(dict(self.links[0], after=2))
        d=self.make()
        _,cut,u=window.request(d,'show',['api:10','f'])
        self.assertFalse(cut)
        self.assertEqual(u['bytes'],117)
        self.assertEqual(tr.report(d)['next'],'free')
        window.request(d,'tree',[])
        window.request(d,'next',[])
        report=tr.report(d)
        self.assertEqual(report['next'],'free')
        self.assertLessEqual(sum(row['bytes'] for row in report['guided']),40)
        self.assertEqual(report['pending'],1)

    def test_missing_routing_cannot_enable_plain_requests(self):
        d=self.make()
        self.phase(d)
        u=read(d/'usage.json')
        for field in ('routing','routingDigest'):
            del u[field]
        write(d/'usage.json',u)
        with self.assertRaises(ValueError):
            window.request(d,'tree',[])

    def test_consistent_prefix_during_new_commit(self):
        d=self.make()
        self.phase(d)
        counts=delivery.counts
        def concurrent(*args, **kwargs):
            with patch.object(delivery,'counts',counts):
                window.request(d,'next',[])
            return counts(*args,**kwargs)
        with patch.object(delivery,'counts',concurrent):
            earlier=tr.report(d)
        self.assertEqual((earlier['reads'],earlier['both'],earlier['guided']),(1,0,[]))
        self.assertEqual(tr.report(d)['reads'],2)

    def test_cli_separates_incomplete_body_from_next(self):
        d=self.make()
        result=subprocess.check_output([sys.executable,'-m','benchmark.window',d,'show',
                                        'api:10','large'],text=True)
        self.assertEqual(result.splitlines()[-2],'NEXT')
        self.assertEqual(result.splitlines()[-1],'TRUNCATED left: 40 calls: 5')

    def test_uncharged_retry_after_interrupted_setup(self):
        d=self.make(None)
        original=Path.replace
        def interrupt(path,to):
            if path.name=='usage.json':
                raise OSError('pause')
            return original(path,to)
        with patch.object(Path,'replace',interrupt),self.assertRaises(OSError):
            tr.configure(d,self.mapping,self.doc,self.links,'free')
        with self.assertRaises(ValueError):
            window.request(d,'tree',[])
        with self.assertRaises(ValueError):
            tr.configure(d,self.mapping,self.doc,self.links,'guided')
        tr.configure(d,self.mapping,self.doc,self.links,'free')
        self.assertEqual(tr.report(d)['reads'],0)

    def test_reader_can_discover_range_syntax_without_spending_quota(self):
        d=self.make()
        for command,example in [('show','api.py:8-10'),('find','pattern'),
                                ('tree','pattern'),('spread','literal'),('next','pending')]:
            help_text=subprocess.check_output([sys.executable,'-m','benchmark.window',d,
                                              command,'--help'],text=True)
            self.assertIn(example,help_text)
        self.assertEqual(tr.report(d)['reads'],0)
