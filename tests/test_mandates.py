"""Mandatory checks stay separate from rule coverage and independent verdicts."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import audit
from assessment import match
from audit_view import render
import expected
import praxislint as pl
from program import program
from test_audit import practice
from test_waves import plan, verdict


BASE = dict(id='M1', source='GUIDE.md:8', target='reader', command='inspect data')
DONE = dict(BASE, status='CHECKED', goals=['validate schema', 'compare size'],
            stop='Reject an invalid schema before comparing size',
            static='checks.py:4 returns on invalid schema, otherwise compares header length',
            result='Both required branches present. No execution required for source review')
LATE = dict(id='M2', source='jobs/AGENTS.md:2', target='importer', command='verify fixtures')


def reconcile(state, *items):
    return dict(revision=state['plan']['audit']['revision'], seal=state['seal'],
                items=list(items), review='Reviewed GUIDE.md, nested instructions and CI after tracing')


def complete_program():
    """Close every expected pair in a synthetic one-path world, including blind review."""
    mapped = plan(1)
    at = 'route.py:1'
    mapped['audit']['operations'][0].update(source=at, risk='low', effect='query', reason='local')
    facts, _, rules, _ = pl.load()
    absent = dict.fromkeys(facts, False)
    levels = {r['id']: match(r, absent, set(), True, 'audit')['level'] for r in rules}
    objects = program(mapped, mode='exhaustive', estimate=True)['expected']['objects']

    def reply(job):
        if job['role'] == 'verify':
            return verdict(job)
        subjects = []
        for obj in objects:
            if bool(obj['paths']) != (job['role'] == 'trace'):
                continue
            checks = [dict(id=k, status='N/A' if levels[k] == 'na' else 'PASS', source=at)
                      for k in obj['checks'] if obj['paths'] or audit.prefix(k) in job['areas']]
            if checks:
                subjects.append(dict(scope=obj['scope'], target=obj['target'], paths=obj['paths'],
                                     source=at, facts=absent, complete=True, eventSource=at, checks=checks))
        if job['role'] == 'practice':
            return practice(job, *subjects)
        return dict(token=job['token'], subjects=subjects)

    state = program(mapped, mode='exhaustive', critical=['E1'], width=8)
    while state['jobs']:
        state = program(state, list(map(reply, state['jobs'])))
    return state


class Mandates(unittest.TestCase):
    def setUp(self):
        self.mapped = plan(1)
        self.initial = dict(revision=self.mapped['audit']['revision'], items=[BASE])

    def test_completion_and_external_evidence(self):
        state = complete_program()
        before = program(state, report=True)
        self.assertEqual(before['completion'], 'COMPLETE')
        self.assertNotIn('mandates', before)
        unknown = dict(DONE, status='UNKNOWN', result='Static review only',
                       external='Request a test receipt for both branches on this revision')
        for item, status in ((BASE, 'INCOMPLETE'),
                             (dict(BASE, status='SKIPPED', result='Available but time ran out'), 'INCOMPLETE'),
                             (dict(BASE, status='N/A', result='Only required on release'), 'COMPLETE'),
                             (unknown, 'COMPLETE_WITH_GAPS'), (DONE, 'COMPLETE')):
            with self.subTest(item=item):
                updated = program(state, mandates=reconcile(state, item))
                report = program(updated, report=True)
                self.assertEqual(report['completion'], status)
                self.assertEqual(report['expected'], before['expected'])
                self.assertEqual(report['criticalRemaining'], [])
                expected.validate_mandates(report)
                if status != 'COMPLETE':
                    with self.assertRaises(ValueError):
                        expected.validate_mandates(dict(report, completion='COMPLETE', blockers=[]))
        pending = program(state, mandates=dict(self.initial, items=[DONE], seal=state['seal']))
        self.assertEqual(program(pending, report=True)['blockers'], [dict(reason='mandateReview')])

    def test_initial_and_late_checks_survive_new_answers(self):
        state = program(self.mapped, mandates=self.initial, critical=['E1'])
        job = state['jobs'][0]
        saved = program(state, mandates=reconcile(state, DONE, LATE))
        self.assertEqual(saved['jobs'], state['jobs'])
        report = program(saved, report=True)
        sheet = report['mandates']
        self.assertTrue(sheet['reviewed'])
        self.assertEqual(sheet['counts'], {'CHECKED': 1, 'UNSTARTED': 1})
        self.assertEqual([r['origin'] for r in sheet['items']], ['initial', 'late'])
        self.assertIn(dict(reason='openMandates', count=1), report['blockers'])
        self.assertEqual(report['criticalRemaining'], ['E1'])
        paused = program(saved, [practice(job)], pause=True)
        report = program(paused, report=True)
        self.assertEqual(report['completion'], 'PAUSED')
        self.assertFalse(report['mandates']['reviewed'])
        self.assertEqual(report['mandates']['items'], sheet['items'])
        with self.assertRaisesRegex(ValueError, 'Stale'):
            program(paused, mandates=reconcile(saved, *sheet['items']))
        checked = program(paused, mandates=reconcile(paused, *sheet['items']))
        self.assertEqual(program(checked, report=True)['mandates'], sheet)
        sheet['open'] = 0
        with self.assertRaises(ValueError):
            expected.validate_mandates(dict(report, mandates=sheet))

    def test_no_dropped_or_invalid_evidence(self):
        state = program(self.mapped, mandates=self.initial)
        saved = program(state, mandates=reconcile(state, DONE, LATE))
        snapshot = deepcopy(saved)
        for bad in (BASE, dict(BASE, status='N/A'), dict(BASE, status='SKIPPED', result={}),
                    dict(BASE, static=[]), dict(DONE, command='other'), dict(DONE, origin='late'),
                    dict(DONE, goals=[]), dict(DONE, stop=' '), dict(DONE, static=BASE['command']),
                    dict(DONE, external='still missing'), dict(DONE, status='UNKNOWN'),
                    dict(DONE, status='PASS'), dict(DONE, status='N/A')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                program(saved, mandates=reconcile(saved, bad, LATE))
        for items in ([], [DONE], [LATE], [DONE, LATE, LATE], [DONE, LATE, dict(LATE, id='M3')]):
            with self.assertRaises(ValueError):
                program(saved, mandates=reconcile(saved, *items))
        with self.assertRaises(ValueError):
            program(state, mandates=dict(reconcile(state, DONE), revision='other'))
        with self.assertRaises(ValueError):
            program(state, mandates=reconcile(state, DONE), report=True)
        with self.assertRaises(ValueError):
            program(self.mapped, mandates=dict(self.initial, items=[dict(BASE, source='../unsafe:1')]))
        self.assertEqual(saved, snapshot)

    def test_candidate_sources_and_quick(self):
        sources = dict(revision=self.initial['revision'], base=None, history=None, stats={},
                       sources=[dict(kind='instructions', source='AGENTS.md', match='path')], profileHints=[])
        state = program(self.mapped, mode='standard', sources=sources)
        self.assertFalse(program(state, report=True)['mandates']['reviewed'])
        quick = program(self.mapped, mode='quick', sources=sources)
        self.assertNotIn('mandates', program(quick, report=True))
        with self.assertRaises(ValueError):
            program(self.mapped, mode='quick', mandates=self.initial)
        with self.assertRaises(ValueError):
            program(quick, mandates=reconcile(quick, DONE))

    def test_html_shows_pending_review_and_escapes_all_user_text(self):
        state = program(self.mapped, mandates=self.initial)
        self.assertIn('program --mandates', render(program(state, report=True)))
        danger = '</article><img src=x>'
        item = dict(DONE, id=danger, target=danger, command=danger, status='UNKNOWN', goals=[danger],
                    static='Known scope ' + danger, stop=danger, result=danger, external=danger)
        updated = program(state, mandates=dict(reconcile(state, DONE, item), review=danger))
        page = render(program(updated, report=True))
        self.assertIn('href="#mandates"', page)
        self.assertIn('Добавлено по ходу аудита', page)
        self.assertIn('Исходная проверка', page)
        self.assertIn(BASE['source'], page)
        self.assertNotIn('<img', page)
        self.assertEqual(page.count('&lt;img src=x&gt;'), 9)

    def test_cli_preview_to_export(self):
        def run(payload, *args):
            return json.loads(subprocess.check_output(
                [sys.executable, '-IB', pl.ROOT / 'runner.py', 'program', *args],
                text=True, input=json.dumps(payload)))

        guide = (pl.ROOT / 'docs/expected.md').read_text(encoding='utf8')
        examples = guide.split('## Exhaustive по объектам')[0].split('```json\n')[1:]
        initial, final = [json.loads(x.split('```')[0]) for x in examples]
        initial['revision'] = final['revision'] = self.initial['revision']
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'checks.json'
            path.write_text(json.dumps(initial))
            preview = run(self.mapped, '--mandates', path, '--preview')
            self.assertEqual(preview['mandates']['open'], 1)
            state = run(self.mapped, '--mandates', path)
            path.write_text(json.dumps(dict(final, seal=state['seal'])))
            result = run(run(state, '--mandates', path), '--export')
            self.assertEqual(result['mandates']['items'], [dict(final['items'][0], origin='initial'),
                                                          dict(final['items'][1], origin='late')])
