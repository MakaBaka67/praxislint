import unittest
from collections import defaultdict

import assessment
import praxislint as pl


# Expected level of the finding and outcome of its independent counterexample.
PAIRS = {
    'ARC-001': ('must', 'PASS'),
    'ARC-003': ('must', 'N/A'),
    'DOC-001': ('should', 'PASS'),
    'DOC-003': ('must', 'PASS'),
    'DEV-011': ('must', 'N/A'),
    'TST-006': ('should', 'PASS'),
    'SEC-003': ('must', 'PASS'),
    'PRV-002': ('must', 'N/A'),
    'API-002': ('must', 'N/A'),
    'DAT-003': ('must', 'N/A'),
    'REL-002': ('must', 'N/A'),
    'PERF-004': ('must', 'N/A'),
    'OBS-010': ('should', 'N/A'),
    'OBS-001': ('must', 'PASS'),
    'OBS-003': ('must', 'N/A'),
    'DEL-005': ('must', 'N/A'),
    'SUP-011': ('must', 'N/A'),
    'OPS-001': ('must', 'N/A'),
    'UX-002': ('should', 'PASS'),
    'AI-004': ('must', 'N/A'),
    'AGT-004': ('should', 'PASS'),
    'AGT-006': ('must', 'PASS'),
    'AGT-008': ('must', 'N/A'),
}


def directions():
    path = pl.ROOT / 'examples' / 'directions.json'
    return pl.strict_json(path.read_text(encoding='utf8'))


class DirectionExamples(unittest.TestCase):
    def test_pairs_cover_catalog_and_only_failures_create_tasks(self):
        data = directions()
        report = assessment.run(data, assess=True)
        rules = {r['id']: r for r in pl.load()[2]}
        self.assertEqual({rules[key]['area'] for key in PAIRS},
                         {r['area'] for r in rules.values()})
        tasks = {(t['component'], t['operation']): t for t in report['tasks']}
        self.assertEqual(len(report['tasks']), len(PAIRS))
        outcomes = defaultdict(list)
        for op, scope in zip(data['operations'], report['operations'], strict=True):
            row, = op['observations']
            key = row['id']
            with self.subTest(rule=key, operation=op['operation']):
                bucket = 'excluded' if row['status'] == 'N/A' else 'selected'
                item = scope[bucket][key]
                outcomes[key].append(item['status'])
                self.assertEqual(item['status'], row['status'])
                self.assertIn(key, scope['coverageByKind'][rules[key]['kind']][item['status']])
                target = (op['component'], op['operation'])
                if item['status'] == 'FAIL':
                    self.assertEqual(item['level'], PAIRS[key][0])
                    task = tasks[target]
                    self.assertEqual(task['adoptedIDs'], [key])
                    self.assertEqual(task['evidence'][0]['source'], row['source'])
                    self.assertEqual(task['fixes'], [row['fix']])
                    self.assertEqual(task['acceptance'], [row['acceptance']])
                else:
                    self.assertNotIn(target, tasks)
        self.assertEqual(outcomes.keys(), PAIRS.keys())
        for key, (_, counterexample) in PAIRS.items():
            with self.subTest(rule=key):
                self.assertCountEqual(outcomes[key], ['FAIL', counterexample])

    def test_event_window_with_same_facts(self):
        data = directions()
        targets = []
        for op in data['operations']:
            row, = op.pop('observations')
            if row['status'] == 'FAIL':
                targets.append((row['id'], op))
        for complete, bucket in [(True, 'excluded'), (False, 'uncertain')]:
            data['operations'] = [
                dict(op, events=[], complete=complete, eventSource='Проверка окна без событий')
                for _, op in targets
            ]
            scopes = assessment.run(data)['operations']
            for (key, _), scope in zip(targets, scopes, strict=True):
                with self.subTest(rule=key, complete=complete):
                    item = scope[bucket][key]
                    self.assertEqual(item['window'], 'excluded' if complete else 'unknown')

    def test_each_scenario_uses_an_independent_expected_scale(self):
        from audit import audit, validate_reply
        from test_waves import plan
        from test_audit import practice
        expected = {
            'system': 'ARC-001 PERF-004', 'change': 'ARC-003 DOC-003 API-002',
            'component': 'DOC-001 TST-006 OBS-001 OBS-003',
            'operation': 'DEV-011 SEC-003 PRV-002 DAT-003 REL-002 UX-002 AI-004',
            'deployment': 'DEL-005 OPS-001', 'repository': 'AGT-004',
            'process': 'OBS-010 SUP-011 AGT-006 AGT-008',
        }
        primary = {k:scale for scale,keys in expected.items() for k in keys.split()}
        self.assertEqual(set(primary),set(PAIRS))
        job=audit(plan(0),limit=1)['jobs'][0]
        rules={r['id']:r for r in pl.load()[2]}
        for obj in directions()['operations']:
            row,=obj['observations']
            key=row['id']
            row.pop('path')
            if row['status']=='FAIL':
                row['category']='risk'
            subject=dict(target=obj['operation'],source=obj['eventSource'],scope=primary[key],
                         events=obj['events'],eventSource=obj['eventSource'],complete=obj['complete'],
                         facts={r['key']:r['value'] for r in obj['facts']},checks=[row])
            with self.subTest(rule=key,status=row['status']):
                self.assertEqual(rules[key]['scopes'][0],primary[key])
                self.assertTrue(validate_reply(job,practice(job,subject))['valid'])
                wrong=next(s for s in expected if s not in rules[key]['scopes'])
                with self.assertRaisesRegex(ValueError,'incompatible scope'):
                    validate_reply(job,practice(job,dict(subject,scope=wrong)))
