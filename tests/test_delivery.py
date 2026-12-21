"""Reading coordinates never substitute for a verdict or a citation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmark import delivery, read, window
from discovery import fingerprint
import flows
import invariants
from test_flows import operation, progress
from test_waves import plan
from program import program


class Delivery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.corpus={'private.py':['one','секрет','three'],'a.md':['two','four']}
        with patch.object(window,'snapshot',return_value=dict(files=self.corpus,revision='b'*40,
                                                            stats={},expectedContracts=[])):
            for name in ('tracked','plain'):
                window.start(self.root/name,'fixture','b'*40,track=name=='tracked')
        self.dir=self.root/'tracked'

    def test_repeats_and_omitted_coordinates(self):
        for method,args in [('tree',[]),('show',['missing']),('show',['private.py:1-2,2','a.md:2']),
                            ('find',['one|three|four']),('find',['unknown'])]:
            self.assertEqual(window.request(self.dir,method,args),window.request(self.root/'plain',method,args))
        self.assertEqual(delivery.counts(self.dir),{('private.py',1):2,('private.py',2):2,
                                                    ('private.py',3):1,('a.md',2):2})
        self.assertEqual(read(self.dir/'usage.json'),read(self.root/'plain/usage.json'))
        with self.assertRaisesRegex(ValueError,'not enabled'):
            delivery.counts(self.root/'plain')
        for p in (self.dir/'delivery').glob('*.json'):
            text=p.read_text()
            for fragment in ['private','missing','unknown','one','three','four','a.md','секрет']:
                self.assertNotIn(fragment,text)

    def test_every_byte_cut(self):
        for mode,args in [('find',['.']),('show',['private.py:1-3'])]:
            body=window.serve(self.corpus,mode,args,1000)[0]
            for n in range(1,len(body.encode())+2):
                loc=[]
                part,cut=window.serve(self.corpus,mode,args,n,delivered=loc)
                self.assertEqual(part,body.encode()[:n].decode(errors='ignore'))
                self.assertEqual(cut,n<len(body.encode()))
                self.assertEqual(len(loc),max(0,part.count('\n')-int(mode=='show')))

    def test_receipt_precedes_commit(self):
        original=Path.replace
        def fail_ledger(p,to):
            if p.name=='usage.json':
                raise OSError('Interrupted')
            return original(p,to)
        with patch.object(Path,'replace',fail_ledger),self.assertRaises(OSError):
            window.request(self.dir,'show',['a.md'])
        self.assertFalse(delivery.counts(self.dir))
        window.request(self.dir,'show',['private.py:3'])
        self.assertEqual(delivery.counts(self.dir),{('private.py',3):1})
        self.assertEqual(read(self.dir/'usage.json')['reads'],1)
        data=read(self.dir/'delivery/1.json')
        for diff in [dict(snapshot='invalid'),dict(number=2),dict(mode='tree'),dict(spans=[[1,3,9]]),
                     dict(spans=[[False,1,1]]),dict(end=1),dict(end=999)]:
            (self.dir/'delivery/1.json').write_text(json.dumps(dict(data,**diff)))
            with self.assertRaises(ValueError):
                delivery.counts(self.dir)

    def test_coordinate_shape_and_minimum_byte_cost(self):
        window.request(self.dir,'show',['private.py:1'])
        path=self.dir/'delivery/1.json'
        original=read(path)
        # Even with an updated checksum a show receipt must include the filename.
        for diff in [dict(number=True),dict(spans={}),dict(spans=''),dict(spans=[None]),
                     dict(spans=[[1,1,1],[1,1,1]]),dict(spans=[[1,1,2]]),dict(mode='tree')]:
            modified=dict(original,**diff)
            del modified['seal']
            modified['seal']=fingerprint(modified)
            path.write_text(json.dumps(modified))
            with self.assertRaises(ValueError):
                delivery.counts(self.dir)
        path.write_text(json.dumps(dict(original,spans=[[0,1,1]])))
        with self.assertRaisesRegex(ValueError,'Changed reading receipt'):
            delivery.counts(self.dir)

    def test_header_and_truncated_source_are_not_evidence(self):
        (self.dir/'job.json').write_text(json.dumps(dict(bytes=15,reads=2)))
        _,cut,usage=window.request(self.dir,'show',['private.py'])
        self.assertTrue(cut)
        self.assertEqual(usage['bytes'],15)
        self.assertFalse(delivery.counts(self.dir))
        with self.assertRaisesRegex(ValueError,'exhausted'):
            window.request(self.dir,'tree',[])

    def test_snapshot_change_and_invalid_query(self):
        with self.assertRaises(ValueError):
            window.request(self.dir,'show',['a.md:bad'])
        self.assertFalse(list((self.dir/'delivery').iterdir()))
        window.request(self.dir,'find',['секрет'])
        data=read(self.dir/'snapshot.json')
        data['files']['a.md'].reverse()
        (self.dir/'snapshot.json').write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'Changed snapshot'):
            delivery.counts(self.dir)


class BoundaryGuidance(unittest.TestCase):
    def test_existing_scenario_protocol_and_local_case(self):
        p=plan(2)
        local=operation(traits=[],risk='low')
        original=flows.compile_map(p,[local])
        self.assertFalse(any('один сигнал' in h for h in invariants.guidance(local)))
        self.assertEqual(original['scenarios'],1)
        initial=progress(program(p,mode='exhaustive',width=8))
        for traits in [[],['output'],['versioned'],['remote','retry'],['effect'],['artifact']]:
            doc=flows.compile_map(p,[operation(traits=traits,risk='medium')])
            task=program(initial,flows=doc)['jobs'][0]
            self.assertNotIn('guidance',task)
            self.assertFalse(invariants.needs_handoff_check(task['flow']))
        for traits in [['handoff'],['effect','retry'],['durable','retry'],['queue','retry'],
                       ['artifact','retry'],['destructive','retry']]:
            op=operation(traits=traits,risk='medium')
            doc=flows.compile_map(p,[op])
            session=program(initial,flows=doc)
            task=session['jobs'][0]
            self.assertEqual(task['scenarios'],flows.scenarios(op))
            self.assertTrue(any('один сигнал' in h for h in task['guidance']))
            self.assertEqual(doc,flows.compile_map(p,[op]))
