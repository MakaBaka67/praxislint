"""Non-normative cases and scoped decisions must travel together."""
from copy import deepcopy
import json
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

import assessment
import bundle
import recheck
import praxislint as pl


def plan(**changes):
    sample = dict(component='one', operation='publish', paths=['path'])
    return dict(mode='audit',revision='demo',window='release',operations=[dict(sample,**changes)])


def fact(key,value,source):
    return dict(key=key,value=value,source=source)


class Guidance(unittest.TestCase):
    def test_floor_ceiling_and_sources(self):
        data=plan(facts=[fact('boundary',True,'contract'),fact('critical',False,'owner'),
                         fact('service',True,'unrelated')])
        data['facts']=[fact(' critical ',True,'prior')]
        original=deepcopy(data)
        card=pl.explain('ARC-001',data)
        self.assertEqual(card['format'],'praxislint-explain-1')
        self.assertEqual(data,original)
        row,=card['operations']
        self.assertEqual(row['decision']['level'],'should')
        self.assertEqual(row['decision']['ceiling'],'must')
        self.assertEqual(row['conflicts'],['critical'])
        self.assertEqual([x['source'] for x in row['facts']],['prior','contract','owner'])
        self.assertEqual(row['conditions']['must'],[dict(yes=['boundary'],no=[],unknown=['critical'])])
        self.assertEqual(row['conditions']['should'],[dict(yes=['boundary'],no=[],unknown=[])])
        self.assertNotIn('status',row['decision'])
        self.assertEqual(card['sources'][0]['key'],'23')

    def test_trigger_is_independent_and_scoped(self):
        for complete,events,status in [(False,[],'unknown'),(True,[],'na'),(True,['architecture.changed'],'must')]:
            data=plan(facts=[fact('critical',True,'targets')],events=events,complete=complete,eventSource='diff')
            row,=pl.explain('ARC-003',data)['operations']
            self.assertEqual(row['decision']['level'],status)
            self.assertEqual(row['eventSource'],'diff')
        self.assertEqual(pl.explain('ARC-003',plan())['operations'][0]['decision']['window'],'unknown')
        with self.assertRaisesRegex(ValueError,'kinds'):
            pl.explain('AGT-004',plan())
        with self.assertRaises(ValueError):
            pl.explain('ARC-001',dict(plan(),digest='past'))
        with self.assertRaises(ValueError):
            pl.explain('ARC-888')

    def test_every_id_and_both_skills(self):
        _,_,rules,_=pl.load()
        examples=pl.guidance(rules)
        pack=dict(bundle.files())
        for rule in rules:
            key=rule['id']
            fields=examples[key]
            self.assertEqual(set(fields),{'gap','alternative','missing','outside'})
            for skill in (bundle.INIT,bundle.REVIEW):
                doc=pack[skill+'/references/'+key.split('-')[0]+'.md'].decode()
                for value in fields.values():
                    if value is not None:
                        self.assertIn(value,doc)
        self.assertIsNone(examples['TST-001']['outside'])

    def test_scoped_follow_up(self):
        rule=next(r for r in pl.load()[2] if r['id']=='ARC-008')
        key=rule['id']
        rows=[dict(key='F1.1',id=key,scope='operation',target='load',status='UNKNOWN',paths=['src'])]
        for facts,want in [({'localdep':True},{'critical'}),({'localdep':False},{'critical','remote'}),
                           ({'critical':False,'localdep':True},set())]:
            levels={key:assessment.match(rule,facts,set(),False,'audit')}
            levels[key]['checks']=['F1.1']
            seed={key:assessment.match(rule,{},set(),False,'audit')}
            items=recheck.requests({},rows,[(('operation','load',('src',)),v) for v in (seed,levels)])
            self.assertEqual({q['fact'] for q in items.values()},want)

    def test_catalog_profiles(self):
        fixtures=Path(__file__).parent/'fixtures'/'applicability.json'
        examples=json.loads(fixtures.read_text(encoding='utf8'))
        facts,_,rules,_=pl.load()
        self.assertEqual(list(examples),[r['id'] for r in rules])
        for rule in rules:
            key=rule['id']
            with self.subTest(key=key):
                positive,level,negative=examples[key]
                for profile in (positive,negative):
                    pl.validate_profile(profile,facts)
                events=set() if rule['events']=='-' else pl.expand_events(rule['events'].split(','))
                def result(profile,tags=events,complete=True,mode='audit'):
                    return assessment.match(rule,profile,tags,complete,mode)['level']
                self.assertEqual(result(positive),level)
                self.assertEqual(level,next(l for l in pl.LEVELS if rule[l]!='-'))
                if '*' not in [rule[l] for l in pl.LEVELS]:
                    self.assertEqual(result(negative),'na')
                    self.assertEqual(result({}),'unknown')
                else:
                    self.assertEqual(negative,{})
                if events:
                    self.assertEqual(result(positive,set(),True,'diff'),'na')
                    self.assertEqual(result(positive,set(),False,'diff'),'unknown')
                    gated=rule['kind']!='product'
                    self.assertEqual(result(positive,set()),'na' if gated else level)
                    self.assertEqual(result(positive,set(),False),'unknown' if gated else level)

    def test_invalid_guide(self):
        rule=dict(id='A',must='*',should='-',may='-',kind='product')
        raw='id\tgap\talternative\tmissing\toutside\nA\tOne\tTwo\tThree\t*\n'
        self.assertEqual(pl.parse_guidance(raw,[rule])['A']['gap'],'One')
        for bad in [raw.replace('One',' '),raw.replace('Three','One'),raw.replace('*','None'),
                    raw.replace('One','[x](path)'),raw.replace('Two','Two\tToo'),raw*2,raw.replace('A','B')]:
            with self.assertRaises(ValueError):
                pl.parse_guidance(bad,[rule])

    def test_packaged_explain(self):
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/'kit.zip'
            bundle.build(dest)
            with ZipFile(dest) as z:
                z.extractall(tmp)
            runner=Path(tmp)/'praxislint-review/scripts/runner.py'
            for case in ['ARC-001','DEL-005','AGT-009','DEL-008']:
                cmd=[sys.executable,'-I',str(runner),'explain',case]
                self.assertEqual(json.loads(subprocess.check_output(cmd,cwd=tmp)),pl.explain(case))
                data=dict(plan(),kinds=list(pl.KINDS))
                self.assertEqual(json.loads(subprocess.check_output(cmd+['--plan'],cwd=tmp,
                                  input=json.dumps(data).encode())),pl.explain(case,data))
