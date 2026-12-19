import json
import shutil
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import praxislint as pl
from assessment import run

# Compact counterexamples from the first independent audit. Absent keys are false
# only in these closed fixtures. +/- on a rule is not inferred from its formula.
CASES = [
    ('edge private input', 'SEC-007=must', 'private input'),
    ('auth cache managedview', 'PRV-006=must', 'auth datacopy'),
    ('private cache', 'PRV-005=must', 'cache'),
    ('tenant job', 'PRV-007=must', 'tenant state'),
    ('ai critical', 'AI-008=must', 'ai'),
    ('rag ai auth', 'AI-004=must', 'rag ai'),
    ('lib ci deps publish foreign handoff', 'SUP-003=must SUP-008=must', 'lib deps'),
    ('cli state unique schema prod', 'DAT-004=must DAT-005=must', 'cli state unique prod'),
    ('service deploy prod critical', 'REL-008=should', 'service prod'),
    ('worker queue k8s remote multi cancel', 'OPS-001=must OBS-006=should REL-004=should', 'queue k8s multi'),
    ('iac deploy critical process', 'DEL-006=must', 'iac deploy critical'),
    ('remote effect ci external', 'TST-007=must', 'remote ci'),
    ('agents', 'AGT-005=must AGT-008=must', 'team'),
    ('ui auth irreversible', 'UX-001=must', 'ui auth'),
    ('state concurrent', 'DAT-003=must', 'localrace concurrent'),
    ('state concurrent effect', 'DAT-001=must DAT-003=must', 'team'),
    ('k8s queue worker', 'OPS-001=must', 'k8s queue'),
    ('deploy prod gitops', 'DEL-005=must', 'deploy prod'),
    ('edge service http', 'PERF-003=should SEC-016=should', 'service http'),
    ('ai gpu load stream', 'AI-006=must', 'ai gpu load'),
    ('billed', 'SEC-016=must PERF-003=should', 'service'),
    ('durable', 'DAT-012=must', 'queue'),
    ('retry sharedtarget load', 'REL-003=must', 'retry load'),
    ('cancel', 'REL-004=should', 'worker remote'),
    ('failover', 'REL-008=must', 'continuous'),
    ('latency', 'PERF-002=should', 'limit'),
    ('classes', 'PERF-005=should', 'queue load tenant'),
    ('slo prod errorbudget', 'OBS-005=should', 'slo prod'),
    ('buildstep publish', 'SUP-004=must SUP-010=must', 'ci publish'),
    ('foreign publish', 'SUP-003=must', 'ci publish'),
    ('handoff publish', 'SUP-008=must', 'ci publish'),
    ('k8s continuous', 'OPS-003=must', 'k8s rolling'),
    ('k8s rolling', 'OPS-004=must', 'k8s continuous'),
    ('auth managedview', 'PRV-006=must', 'tenant'),
    ('state concurrent', 'DAT-003=must', 'state localrace'),
    ('ai billed', 'AI-010=must', 'ai'),
]


def example(name='plan'):
    return json.loads((pl.ROOT / 'examples' / (name + '.json')).read_text(encoding='utf8'))


class Assessment(unittest.TestCase):
    def test_contrast_pairs(self):
        facts = pl.load()[0]
        for i, (yes, results, no) in enumerate(CASES, 1):
            for positive, fixture in [(True, yes), (False, no)]:
                with self.subTest(case=i, positive=positive):
                    keys = fixture.split()
                    self.assertFalse(set(keys)-facts.keys())
                    actual = {r['id']: r['level'] for r in pl.select({k:k in keys for k in facts})}
                    for pair in results.split():
                        key, required = pair.split('=')
                        self.assertEqual(actual[key], required if positive else 'na')
                    if i in (15, 16) and positive:
                        self.assertEqual(actual['DEV-006'], 'na')
                    if i == 20 and not positive:
                        self.assertEqual(actual['AI-012'], 'must')

    def test_scope_and_window(self):
        data = example()
        op = data['operations'][0]
        op['events'] = ['docs.changed']
        a = run(data)['operations'][0]
        self.assertIn('DAT-001', a['excluded'])
        self.assertIn('API-002', a['excluded'])
        op['complete'] = False
        self.assertEqual(run(data)['operations'][0]['uncertain']['DAT-001']['window'], 'unknown')
        data['mode'] = 'audit'
        a = run(data)['operations'][0]
        self.assertIn('DAT-001', a['selected'])
        self.assertIn('API-002', a['uncertain'])
        op['events'] = ['api.breaking']
        self.assertIn('API-002', run(data)['operations'][0]['selected'])

    def test_separate_scopes_and_conflict(self):
        data = example()
        op = data['operations'][0]
        data['operations'].append(dict(op, component='other', facts=[
            {'key':'state','value':False,'source':'design2'},
            {'key':'concurrent','value':True,'source':'flow'}]))
        a,b = run(data)['operations']
        self.assertEqual(a['selected']['DAT-003']['level'],'must')
        self.assertEqual(b['conflicts'],['state'])
        self.assertEqual(b['uncertain']['DAT-003']['unknown'],['state'])

    def test_aggregate_paths_and_root_cause(self):
        result = run(example('report'), assess=True)
        op = result['operations'][0]
        self.assertEqual(len(result['tasks']),1)
        self.assertEqual(result['tasks'][0]['ids'],['DAT-001','DAT-003'])
        self.assertEqual(len(result['tasks'][0]['acceptance']),2)
        r = op['selected']['DAT-001']
        self.assertEqual(r['status'],'FAIL')
        self.assertEqual([x['status'] for x in r['paths']],['PASS','FAIL','UNKNOWN'])
        self.assertNotIn('AGT-005', op['selected'])

    def test_no_blanket_pass(self):
        data = example('report')
        op = data['operations'][0]
        op['observations'] = op['observations'][:1]
        r = run(data, True)['operations'][0]['selected']['DAT-001']
        self.assertEqual(r['status'], 'SKIPPED')
        self.assertEqual(r['paths'][0]['status'],'PASS')

    def test_no_silent_bad_data(self):
        for raw in ('{"critical":true,"critical":false}', '{"x":{"a":1,"a":2}}'):
            with self.assertRaises(ValueError):
                pl.strict_json(raw)
        for key, value in [('complete',1),('events',['non.event']),('paths',[]),
                           ('facts',[{'key':'team','value':True}]), ('eventSource','')]:
            data=example()
            data['operations'][0][key]=value
            with self.assertRaises(ValueError):
                run(data)

    def test_no_delegation_without_trigger(self):
        data = example()
        data['kinds'] = ['agent']
        op = data['operations'][0]
        op['facts'].append(dict(key='agents',value=True,source='instructions'))
        op['events']=['agent.run']
        result=run(data)['operations'][0]
        self.assertIn('AGT-005',result['selected'])
        self.assertIn('AGT-008',result['excluded'])

    def test_exception_does_not_hide_failure(self):
        data=example('report')
        data['operations'][0]['observations'][1]['exception']={
            'owner':'team','reason':'approved','review':'2027-01-10','compensation':'manual review'}
        r=run(data,True)['operations'][0]['selected']['DAT-001']
        self.assertEqual(r['status'],'FAIL')
        self.assertIn('exception', r['paths'][1])

    def test_illegal_observations(self):
        for key, value in [('id','AGT-006'),('id','SEC-004'),('path','missing'),('source','')]:
            data = example('report')
            data['operations'][0]['observations'][0][key] = value
            with self.assertRaises(ValueError):
                run(data,True)


class Mutation(unittest.TestCase):
    def test_reject_invalid_inputs(self):
        mutations=[
          ('catalog/rules.tsv','DOC-008\tДокументация','DOC-008\tАрхитектура и границы'),
          ('catalog/examples.json','"Библиотека": [','"bad":{"team":true},"Библиотека": ['),
          ('docs/template.html','/*CATALOG*/','/*MISSING*/'),
          ('docs/template.html','/*CATALOG*/','/*CATALOG*//*CATALOG*/'),
          ('catalog/rules.tsv','AGT-008\t','AGT-088\t'),
          ('catalog/rules.tsv','api.changed','not.valid'),
        ]
        for filename, before, after in mutations:
            with self.subTest(filename=filename,before=before), TemporaryDirectory() as folder:
                root=Path(folder)
                for tree in ['catalog','docs']:
                    shutil.copytree(pl.ROOT/tree, root/tree)
                path=root/filename
                txt=path.read_text(encoding='utf8')
                self.assertIn(before,txt)
                path.write_text(txt.replace(before,after,1),encoding='utf8')
                with patch.object(pl,'ROOT',root),patch.object(pl,'CAT',root/'catalog'):
                    with self.assertRaises(ValueError):
                        pl.render()
