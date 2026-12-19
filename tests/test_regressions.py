"""Review regressions. Expected outcomes are independent of the rule expressions."""
import json
import unittest

from assessment import run
import praxislint as pl


def fixture():
    return json.loads((pl.ROOT / 'examples/report.json').read_text(encoding='utf8'))


class Review(unittest.TestCase):
    def test_events(self):
        checks = {
            'api.breaking': ('API-002', 'API-003'),
            'ci.gate': ('SUP-007','SUP-003'),
            'deploy.changed': ('DEL-009',),
            'index.changed': ('AI-003','AI-011'),
            'deps.changed': ('SEC-007',),
            'code.changed': ('SEC-007','SUP-004','SUP-010'),
        }
        for event, required in checks.items():
            ids = {r['id'] for r in pl.select({}, events=[event])}
            self.assertTrue(set(required) <= ids, event)
        for event, key in [('ci.changed','SUP-007'), ('api.changed','API-002')]:
            self.assertNotIn(key, {r['id'] for r in pl.select({}, events=[event])})

    def test_reporting_kinds_and_unvisited_paths(self):
        data = fixture()
        data['kinds'] = list(pl.KINDS)
        del data['operations'][0]['observations']
        op = run(data, True)['operations'][0]
        self.assertEqual(set(op['coverage']), {'SKIPPED','N/A'})
        self.assertTrue(op['uncertain'])
        self.assertTrue(all(x['status']=='SKIPPED' for x in op['uncertain'].values()))
        for r in pl.load()[2]:
            state = 'N/A' if r['id'] in op['excluded'] else 'SKIPPED'
            self.assertIn(r['id'], op['coverageByKind'][r['kind']][state])

    def test_split_and_merge(self):
        data = fixture()
        data['adopted'] = ['DAT-001']
        rows = data['operations'][0]['observations']
        rows[1]['subgroup'] = ' current '
        rows[2]['subgroup'] = 'current'
        rows.append(dict(rows[1],subgroup='legacy',fix='separate fix'))
        tasks = run(data, True)['tasks']
        self.assertEqual(len(tasks), 2)
        first = next(t for t in tasks if t['subgroup']=='current')
        self.assertEqual(first['adoptedIDs'], ['DAT-001'])
        self.assertEqual(first['proposalIDs'], ['DAT-003'])
        self.assertEqual(first['evidence'][0]['kind'],'product')
        rows.append(dict(rows[1]))
        with self.assertRaises(ValueError):
            run(data, True)

    def test_invalid_input(self):
        for value in ('NaN','Infinity','-Infinity'):
            with self.assertRaises(ValueError):
                pl.strict_json('{"cause":'+value+'}')
        for extra in [dict(status='N/A'),dict(cause=123),dict(priority='P7')]:
            data = fixture()
            data['operations'][0]['observations'][0].update(extra)
            with self.assertRaises(ValueError):
                run(data, True)
        data = fixture()
        data['operations'][0]['observations'][0].update(status='N/A',exclusion='External read-only path')
        run(data, True)

    def test_calendar_date_required(self):
        for value in ('2026-W48-4', '20261210', '2026-02-29'):
            data = fixture()
            data['operations'][0]['observations'][1]['exception'] = dict(
                owner='team', reason='approved', compensation='check', review=value)
            with self.assertRaises(ValueError):
                run(data, True)

    def test_prior_revision(self):
        data = fixture()
        data['digest'] = 'old'
        with self.assertRaises(ValueError):
            run(data,True)

    def test_exact_event_scope(self):
        data = fixture()
        data['kinds'] = list(pl.KINDS)
        op = data['operations'][0]
        op.pop('observations')
        op['facts'] = []
        data['facts'] = []
        for event in pl.mapping('events.tsv'):
            op['events'] = [event]
            candidates = {r['id'] for r in pl.select({}, events=[event])}
            for assess in (False, True):
                scope = run(data, assess)['operations'][0]
                self.assertEqual(candidates, set(scope['selected']) | set(scope['uncertain']), event)

    def test_docs_and_review_map(self):
        import re
        ids = set(pl.mapping('ids.tsv'))
        for p in [*pl.ROOT.glob('*.md'), *(pl.ROOT / 'docs').glob('*.md')]:
            body = p.read_text(encoding='utf8')
            for link in re.findall(r'\]\(([^)]+)\)', body):
                if not link.startswith('https://'):
                    self.assertTrue((p.parent / link.split('#')[0]).exists(), (p, link))
            for key in re.findall(r'\b[A-Z]+-\d{3}\b', body):
                if key != 'SHA-256':
                    self.assertIn(key, ids, p)
        # This inventory describes the previous review, not a rule count quota.
        review = (pl.ROOT / 'docs/review-0.2.md').read_text(encoding='utf8')
        self.assertEqual(re.findall(r'^\| (G\d+) \|', review, re.MULTILINE),
                         [f'G{i:02}' for i in range(1,28)])
