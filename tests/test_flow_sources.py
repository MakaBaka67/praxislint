"""Coverage of references in business operations on indexed snapshots."""
from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import json
import unittest

import audit
import audit_view
import discovery
import praxislint
from assessment import match
from test_audit import practice
import backlog
import evidence_requests
import flow_sources
import flows
from program import program
from test_backlog import project, report, risk
from test_flows import operation, respond
from test_waves import plan, verdict
import test_depth


def definition(**changes):
    return operation(paths=['E1'], source='routes.py:3', risk='low',
                     stages=[dict(name='start', source='routes.py:1'),
                             dict(name='end', source=changes.get('end', 'routes.py:6'))],
                     cycles=changes.get('cycles', []))


class Coordinates(unittest.TestCase):
    def test_every_list_member_is_checked(self):
        bounds = {'routes.py': 6, 'a b.md': 2, 'b.md': 9, 'Notes (v1).md': 1, 'and file.md': 1,
                  '2026-notes': 1, '123': 1}
        def problems(value):
            return flow_sources.check_map(dict(flows=[definition(end=value)]), bounds)['open']
        for source in ('routes.py:1-6, a b.md:2', 'routes.py:1–3 и a b.md:1–2 ранее 2 раза',
                       'a b.md:2 · read 20 bytes, returned 200', 'a b.md:2 and routes.py:1',
                       'a b.md:2 routes.py:6', 'routes.py:2–3 возвращает 1.', 'routes.py:1 ok, status: 200',
                       'routes.py:1 status: 200', 'routes.py:1 в 9:15', 'routes.py:1 - 2 attempts',
                       'routes.py:1 HTTP/1.1: 200 OK', 'routes.py:1 read/write: 3 calls',
                       'routes.py:1 2026-notes:1', 'routes.py:1 and file.md:1', 'routes.py:1 timeout:30s', 'routes.py:1 response time 3.5s: 4 retries',
                       'routes.py:1 copied, Notes (v1).md:1'):
            self.assertEqual(problems(source), [], source)
        for source in ('routes.py:3-', 'routes.py:3–', 'routes.py:2-0',
                       'routes.py:1.2', 'routes.py:1:900', 'routes.py:3–2', 'routes.py:0',
                       'routes.py:1 и absent:6', '../routes.py:2', 'manual review', '',
                       'https://external.invalid/guide:3', 'routes.py:1,', 'a b.md:3',
                       'routes.py:1 -', 'routes.py:1 –', 'routes.py:1 ok, absent.py#99',
                       'routes.py:1 2worker:99', 'routes.py:1 README:L999', 'routes.py:1 – 987.',
                       'routes.py:1 - 99999', 'routes.py:1 ok, missing.md:3',
                       'routes.py:1 copied, Notes (v1).md:9', 'routes.py:1 copied, file-name:99',
                       'routes.py:1 see `routes.py:99`', 'routes.py:1 · unknown.py:bad',
                       'routes.py:1 — unknown.py:', 'routes.py:1 (routes.py:99)'):
            self.assertTrue(problems(source), source)
        self.assertEqual([row['reason'] for row in problems('routes.py:0 routes.py:9')],
                         ['format', 'outside'])
        for value in ('routes.py:1 2026-notes:99', 'routes.py:1 ok, 2026-notes:99',
                      'routes.py:1 and 123:99'):
            self.assertEqual([row['reason'] for row in problems(value)], ['outside'])
        rows = problems('routes.py:3, a b.md:4, outside.py:1, routes.py:2–1')
        self.assertEqual([(q['index'], q['reason']) for q in rows],
                         [(2,'outside'),(3,'unindexed'),(4,'format')])
        self.assertEqual((rows[0]['limit'], rows[0]['end']), (2, 4))
        self.assertNotIn('outside.py', json.dumps(rows))

    def test_comparison_honors_indexed_names_and_search_notes(self):
        bounds = {'routes.py': 3, 'Plan 2026': 1, '01-import': 1}
        result = dict(flow='ship', case='contract', refs=['F1.1'], source='routes.py:2',
                      comparison=dict(code='routes.py:2', docs='Plan 2026:9', test='12:00 GMT'))
        def gaps():
            return flow_sources.check_map(dict(flows=[definition(end='routes.py:3')]), bounds,
                                          [result], [dict(key='F1.1', source='routes.py:1')])['open']
        row, = gaps()
        self.assertEqual((row['field'], row['reason'], row['limit']), ('comparison/docs', 'outside', 1))
        result['comparison'].update(docs='Plan 2026:1', test='search in tests/file.py: no match')
        self.assertEqual(gaps(), [])
        result['comparison']['docs'] = '01-import:1, Plan 2026:9'
        self.assertEqual(gaps()[0]['index'], 2)

    def test_no_change_to_unindexed_sessions(self):
        m = plan(2)
        document = flows.compile_map(m, [operation()])
        for mode in ('full', 'deep', 'exhaustive'):
            options = dict(mode=mode, flows=document)
            self.assertNotIn('flowSources', program(m, estimate=True, **options))
            self.assertNotIn('flowSources', program(program(m, **options), report=True))
        self.assertNotIn('flowSources', program(m, mode='quick', estimate=True))

    def test_malformed_coverage_is_rejected(self):
        data = report()
        for total in (True, -1, '0'):
            data['flowSources'] = dict(total=total, open=[])
            with self.assertRaisesRegex(ValueError, 'address count'):
                backlog.build(data, project())
        data['flowSources'] = dict(total=1, open=[])
        data['scenarioCoverage'] = dict(results=[dict(sourceIssues=['bad'])])
        with self.assertRaises(ValueError):
            backlog.build(data, project())

    def test_only_linked_actions_are_withheld(self):
        quality = dict.fromkeys(backlog.QUALITY.split(), True)
        def action(key, target):
            return risk(key=key, target=target, challenge=True, quality=quality, decision='confirmed',
                        counterexample='alternative', verification='checked')
        data = report(action('F1.1','one'), action('F1.2','two'))
        data['scenarioCoverage'] = dict(results=[dict(refs=['F1.1'], sourceIssues=['example'])])
        # A second label cannot release an identical mapped remedy.
        self.assertFalse(any(i['readyForHandoff'] for i in backlog.build(data, project())['items']))
        data['checks'][1]['source'] = 'distinct.py:2'
        rows = backlog.build(data, project())['items']
        self.assertEqual({i['evidence'][0]['target']: i['readyForHandoff'] for i in rows},
                         dict(one=False, two=True))


class Index(unittest.TestCase):
    setUp = test_depth.Depth.setUp

    def start(self, op, **kwargs):
        return program(self.map, mode='exhaustive', repo=self.root, width=8,
                       flows=flows.compile_map(self.map, [op]), **kwargs)

    def test_preview_pause_export_and_questions(self):
        op = definition(end='routes.py:7, unknown.ext:9')
        preview = self.start(op, estimate=True)
        state = self.start(op)
        self.assertEqual(program(state, report=True)['completion'], 'INCOMPLETE')
        paused = program(state, pause=True)
        self.assertEqual(program(paused, report=True)['completion'], 'PAUSED')
        state = program(paused, resume=True)
        before = deepcopy(state)
        data = program(state, report=True)
        self.assertEqual(state, before)
        self.assertEqual(preview['flowSources'], data['flowSources'])
        self.assertEqual(data['flowSources']['total'], 4)
        self.assertTrue(data['limitedEvidence'])
        board = backlog.build(data, project())
        self.assertEqual([q['id'] for q in board['questions']],
                         ['evidence/promise', 'location/stage/2/1', 'location/stage/2/2'])
        requests = evidence_requests.build(board)
        self.assertEqual(requests['questionCount'], 3)
        group, = [r for r in requests['requests'] if r['evidence']=='location']
        self.assertEqual((group['sourceType'], group['recipient']), ('repository', 'agent'))
        self.assertEqual(group['indices'], [1, 2])
        for q in board['questions'][1:]:
            for rendered in (audit_view.render(data), backlog.markdown(board), backlog.html(board),
                             evidence_requests.markdown(requests), evidence_requests.html(requests)):
                self.assertIn(q['key'], rendered)
        self.assertNotIn('unknown.ext', json.dumps(board['questions']))

    def test_excluded_phase_is_not_a_completed_exclusion(self):
        steps = {k: dict(paths=['E1'], stage='end') for k in ('write','store','read','delete')}
        steps['restore'] = dict(excluded='regenerate', source='routes.py:7')
        op = definition(cycles=[dict(id='copy', name='Copy', kind='data', steps=steps)])
        data = program(self.start(op), report=True)
        row, = data['flowSources']['open']
        self.assertEqual(row['field'], 'cycle/copy/restore')
        cycle, = data['scenarioCoverage']['cycles']
        phase, = [s for s in cycle['steps'] if s['phase']=='restore']
        self.assertEqual((phase['status'], phase['reportedStatus']), ('UNKNOWN', 'N/A'))
        self.assertEqual(phase['sourceIssues'], [row['key']])
        page = audit_view.render(data)
        self.assertIn(row['key'], page)
        self.assertIn('href="#flow-ship"', page)
        self.assertIn('id="flow-ship"', page)
        self.assertIn('id="next">Следующие шаги</h2><div class="block">', page)

    def test_same_check_on_two_paths_exports_one_address_question(self):
        state = self.start(dict(definition(end='routes.py:7'), paths=['E1', 'E2']))
        while state['jobs'] and not any(j.get('intent')=='scenario' for j in state['jobs']):
            state = program(state, list(map(respond, state['jobs'])))
        job = next(j for j in state['jobs'] if j.get('intent')=='scenario')
        reply = respond(job)
        for result in reply['results']:
            result['source'] = 'routes.py:1-2'
            result['checks'].append(dict(id='DEV-001', path='E2'))
        reply['subjects'][0]['checks'][0]['source'] = 'routes.py:3'
        data = program(program(state, [reply]), report=True)
        refs = data['scenarioCoverage']['results'][0]['refs']
        self.assertEqual(refs, [refs[0], refs[0]])
        row, = data['flowSources']['open']
        question, = [q for q in backlog.build(data, project())['questions'] if q['key']==row['key']]
        self.assertEqual(question['evidenceKeys'], [refs[0]])
        self.assertIn(question['key'], audit_view.render(data))

    def test_shared_check_has_one_question(self):
        op = definition()
        state = self.start(op)
        while state['jobs'] and not any(j.get('intent')=='scenario' for j in state['jobs']):
            state = program(state, list(map(respond, state['jobs'])))
        job = next(j for j in state['jobs'] if j.get('intent')=='scenario')
        reply = respond(job)
        for result in reply['results']:
            result['source'] = 'routes.py:1-2'
        reply['subjects'][0]['checks'][0]['source'] = 'routes.py:10 not in snapshot'
        state = program(state, [reply])
        data = program(state, report=True)
        row, = data['flowSources']['open']
        self.assertTrue(row['field'].startswith('check/F'))
        self.assertGreater(len(reply['results']), 1)
        for result in data['scenarioCoverage']['results']:
            self.assertEqual(result['sourceIssues'], [row['key']])
            self.assertEqual(result['status'], 'PARTIAL')
        self.assertEqual([q['id'] for q in backlog.build(data, project())['questions']],
                         ['evidence/promise', 'location/'+row['field']+'/1'])

    def test_revisit_only_the_latest_result_and_append(self):
        old = definition()
        state = self.start(old)
        def finish(s, question=False):
            for _ in range(40):
                if not s['jobs']:
                    return s
                replies = []
                for job in s['jobs']:
                    reply = respond(job)
                    if job.get('intent') == 'scenario':
                        reply['subjects'][0]['checks'][0]['source'] = 'routes.py:3'
                        for row in reply['results']:
                            row['source'] = 'routes.py:1-6'
                        if question:
                            reply['results'][0] = dict(case=reply['results'][0]['case'],
                                                       source='pending', nextCheck='verify the caller')
                    replies.append(reply)
                s = program(s, replies)
            self.fail('queue did not stop')

        saved = finish(state, True)
        before = deepcopy(saved)
        data = program(saved, report=True)
        self.assertEqual(data['scenarioCoverage']['open'], 1)
        self.assertEqual(data['flowSources']['open'], [])
        fresh = finish(program(saved, questions=True))
        self.assertEqual(saved, before)
        current = program(fresh, report=True)
        self.assertEqual(current['scenarioCoverage']['open'], 0)
        self.assertEqual(current['flowSources']['open'], [])
        with self.assertRaisesRegex(ValueError, 'No standalone'):
            program(fresh, questions=True)
        new = dict(definition(end='routes.py:10'), id='second')
        combined = flows.compile_map(self.map, [old, new])
        after = program(fresh, flows=combined)
        expanded = program(finish(after), report=True)
        gap, = expanded['flowSources']['open']
        self.assertEqual(gap['flow'], 'second')
        for row in expanded['scenarioCoverage']['results']:
            self.assertEqual(row['open'], row['flow']=='second')

    def test_complete_queue_cannot_hide_missing_location(self):
        # Closed synthetic world, including all practices. Only the final address varies.
        facts, _, rules, _ = praxislint.load()
        absent = dict.fromkeys(facts, False)
        at = 'routes.py:1'

        def subject(scope, **kw):
            return dict(scope=scope, target=component if scope=='component' else scope, source=at, facts=absent, complete=True,
                        eventSource=at, checks=[], **kw)

        def close(job):
            if job['role'] == 'verify':
                return verdict(job, 'confirmed')
            if job['role'] == 'practice':
                groups = {}
                for rule in rules:
                    if audit.prefix(rule['id']) in job['areas']:
                        scope = rule['scopes'][0]
                        level = match(rule, absent, set(), True, 'audit')['level']
                        groups.setdefault(scope, subject(scope))['checks'].append(dict(
                            id=rule['id'], status='N/A' if level=='na' else 'PASS', source=at))
                if 'SEC' in job['areas']:
                    checks = groups.setdefault('operation', subject('operation'))['checks']
                    if not any(c['id'] == 'SEC-001' for c in checks):
                        checks.append(dict(id='SEC-001', status='PASS', source=at))
                return practice(job, *groups.values())
            paths = [r['key'] for r in job['paths']]
            row = subject('operation', paths=paths)
            row['checks'] = [dict(id=k, status='PASS', source=at) for k in ('TST-001', 'SEC-001')]
            if job['intent'] == 'trace':
                for rule in rules:
                    if rule['scopes'][0]=='operation' and rule['id'] not in ('TST-001','SEC-001'):
                        level = match(rule, absent, set(), True, 'audit')['level']
                        row['checks'].append(dict(id=rule['id'], status='N/A' if level=='na' else 'PASS', source=at))
            reply = dict(token=job['token'], subjects=[row])
            if 'scenarios' in job:
                reply['results'] = [dict(case=c['id'], source=at, fault='no output',
                    persisted='unchanged', observed='clear error', recovery='retry',
                    counterexample='normal output', checks=[dict(id='TST-001', path='E1')])
                    for c in job['scenarios']]
            else:
                reply['traces'] = [test_depth.chain(k) for k in paths]
            return reply

        with tempfile.TemporaryDirectory() as root:
            def git(*args):
                return subprocess.check_output(['git', '-C', root, *args], text=True).strip()
            git('init', '-q')
            Path(root, 'routes.py').write_text('@api.get("/show")\ndef get():\n    return 1\n')
            git('add', 'routes.py')
            git('-c', 'user.name=test', '-c', 'user.email=t@example.org', 'commit', '-qm', 'fixture')
            data = discovery.discover(root, git('rev-parse', 'HEAD'))
            component = data['audit']['operations'][0]['component']
            data['audit']['operations'][0].update(source=at, effect='read', reason='local', risk='low')
            states = []
            for address in ('routes.py:3', 'routes.py:4', 'missing.py:1', 'routes.py:1 -'):
                doc = flows.compile_map(data, [definition(end=address)])
                state = program(data, mode='exhaustive', repo=root, width=8, flows=doc)
                for _ in range(40):
                    if not state['jobs']:
                        break
                    state = program(state, list(map(close, state['jobs'])))
                self.assertFalse(state['jobs'])
                states.append(state)
        for state, reason in zip(states, (None, 'outside', 'unindexed', 'format')):
            data = program(state, report=True)
            self.assertEqual(data['completion'], 'COMPLETE_WITH_GAPS' if reason else 'COMPLETE')
            self.assertEqual([q['reason'] for q in data['flowSources']['open']],
                             [reason] if reason else [])
