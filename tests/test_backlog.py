"""Synthetic checks for the local planning projection."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import backlog
from audit import audit
from program import program
from test_audit import practice, proposal, sample
from test_waves import plan


def report(*checks):
    return dict(revision='v1', digest='catalog', completion='partial', checks=list(checks))


def risk(**values):
    row = dict(key='F1.2', target='worker', scope='operation', id='DEV-001', status='FAIL',
               category='risk', priority='P2', cause='retry', consequence='extra event',
               fix='guard', acceptance='one event', source='worker.py:42', paths=['E2'],
               profile=dict(entries=[dict(key='E2', path='E2', label='publish',
                                         operation='send', source='worker.py:10', component='sender')]))
    return dict(row, **values)


def initiative():
    return dict(key='I-storage', title='Migrate', source='design:4', cause='slow reads',
                consequence='late updates', fix='new store', acceptance='no lost data')


def decision(name='I-storage', **values):
    if isinstance(name, dict):
        values['scope'] = name['ownerScope']
        name = name['key']
    row = dict(key=name, status='deferred', owner='team', reason='pilot', cost='3 days',
               benefit='lower latency', horizon='after pilot', review='2027-03-01',
               triggers=['capacity'])
    return dict(row, **values)


def project(**values):
    return dict(dict(id='sandbox', asOf='2027-02-01'), **values)


class Portable(unittest.TestCase):
    def test_cli_with_documented_project(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root/'docs/backlog.md').read_text().split('```json')[1].split('```')[0])
        state = program(plan(), mode='quick', project=config)
        export = program(state, report=True)
        with TemporaryDirectory() as directory:
            path = Path(directory)
            def run(*args):
                return subprocess.check_output([sys.executable, '-B', root/'praxislint.py', 'backlog',
                                                '--project', 'project.json', *args],
                                               input=json.dumps(export), cwd=path, text=True)
            (path/'project.json').write_text(json.dumps(config))
            initial = run()
            self.assertEqual(json.loads(initial)['items'][0]['lane'], 'deferred')
            (path/'previous.json').write_text(initial)
            config['signals'] = ['pilot-ended']
            (path/'project.json').write_text(json.dumps(config))
            for option in ('--html', '--markdown', '--brief'):
                view = run('--previous', 'previous.json', option)
                self.assertIn('Пересмотреть решение', view)
                self.assertIn('Сработало условие · pilot-ended', view)
            self.assertEqual(sorted(p.name for p in path.iterdir()), ['previous.json', 'project.json'])

    def test_real_export_separates_proposal_verification_and_owner_decision(self):
        state = audit(plan(), limit=2)
        observed = sample(status='PARTIAL', nextCheck='check contract')
        observed['target'] = 'gateway'
        state = audit(state, [practice(state['jobs'][0], proposal(), observed)])
        data = backlog.build(audit(state, export=True), project())
        self.assertEqual(data['items'], [])
        self.assertEqual([q['status'] for q in data['questions']], ['UNKNOWN', 'PARTIAL'])
        self.assertNotIn('show link', backlog.markdown(data))
        verify = dict(token=state['jobs'][0]['token'], verdicts=[
            dict(key='F1.1', decision='confirmed', source='contract:8')])
        export = audit(audit(state, [verify]), export=True)
        new = backlog.build(export, project(), data)
        item, = new['items']
        self.assertEqual((item['lane'], item['change'], item['decision']), ('proposed', 'new', None))
        self.assertIn('contract:8', backlog.html(new))
        config = project(decisions=[decision(item, status='accepted')])
        accepted, = backlog.build(export, config, new)['items']
        self.assertEqual(accepted['lane'], 'accepted')

    def test_basic_checks_and_pass_opportunity(self):
        checks = [risk(status='PASS', category='opportunity', priority='P3',
                       decision='confirmed', verification='proof'),
                  risk(status='N/A', category='excluded'), risk(status='PASS', category='strength')]
        item, = backlog.build(report(*checks), project())['items']
        self.assertEqual(item['evidence'][0]['status'], 'PASS')
        self.assertEqual(item['lane'], 'proposed')
        for row in [risk(priority='P0'), risk(decision='unknown'), risk(heldBy='F1.1'),
                    risk(category='recommendation'), risk(status='UNKNOWN'), risk(profile=None)]:
            with self.assertRaises(ValueError):
                backlog.build(report(row), project())

    def test_stable_across_inventory_lines_and_numbering_but_not_target_or_project(self):
        row = risk()
        first = backlog.build(report(row), project())
        original = first['items'][0]['key']
        moved = risk(key='F2.4', source='worker.py:99', paths=['E88'])
        moved['profile']['entries'][0].update(key='E88', path='E88', source='worker.py:77')
        other = risk(target='receiver')
        later = dict(report(other, moved), revision='v2', digest='catalog2')
        second = backlog.build(later, project(), first)
        self.assertTrue(second['comparison']['catalogChanged'])
        self.assertEqual({i['key']: i['change'] for i in second['items']}[original], 'unchanged')
        self.assertEqual(len(second['items']), 2)
        self.assertNotEqual(backlog.build(report(row), project(id='other'))['items'][0]['key'], original)

    def test_independent_evidence_and_different_causes_on_same_target(self):
        one, = backlog.build(report(risk(), risk(source='second:7')), project())['items']
        self.assertEqual([r['source'] for r in one['evidence']], ['worker.py:42', 'second:7'])
        left, right = risk(), risk(cause='different')
        a = backlog.build(report(left, right), project())
        b = backlog.build(report(right, left), project())
        self.assertEqual(a, b)
        self.assertEqual(len(a['items']), 2)
        self.assertTrue(all(i['key'] != one['key'] for i in a['items']))

    def test_omission_never_closes_an_issue(self):
        first = backlog.build(report(risk()), project())
        name = first['items'][0]['key']
        later = backlog.build(report(), project(decisions=[decision(name)]), first)
        self.assertEqual(later['items'], [])
        self.assertEqual(later['comparison']['notObserved'], [dict(key=name, title='retry')])
        self.assertEqual(later['unmatched'], [name])
        self.assertIn('не доказывает исправление', backlog.markdown(later))
        for wrong in [dict(first, project='other'), dict(first, format='v2'), {}, dict(first, items=[{}])]:
            with self.assertRaises(ValueError):
                backlog.build(report(), project(), wrong)

    def test_explicit_merge_preserves_both_sources_links_and_highest_priority(self):
        high = risk(priority='P1', decision='confirmed', verification='manual',
                    id='DAT-001', source='broker:17', acceptance='no duplicates')
        data = report(risk(), high)
        first = backlog.build(data, project())
        alias, name = [item['key'] for item in first['items']]
        merge = {'into': name, 'from': [alias], 'reason': 'same transaction'}
        config = project(merges=[merge], links=[dict(key=alias, ref='TEAM-42')])
        before = deepcopy((data, config, first))
        new = backlog.build(data, config, first)
        self.assertEqual((data, config, first), before)
        self.assertEqual(json.loads(json.dumps(new)), new)
        item, = new['items']
        self.assertEqual((item['key'], item['priority'], item['links']), (name, 'P1', ['TEAM-42']))
        self.assertEqual([r['source'] for r in item['evidence']], ['worker.py:42', 'broker:17'])
        self.assertEqual(new['comparison']['merged'], {alias: name})
        self.assertEqual(new['comparison']['notObserved'], [])
        for render in (backlog.markdown, backlog.html):
            view = render(new)
            for value in (name, alias, 'no duplicates', 'one event', 'manual', 'same transaction', 'TEAM-42'):
                self.assertIn(value, view)
        partial = backlog.build(report(risk()), config, new)
        self.assertEqual(partial['items'][0]['lane'], 'review')
        self.assertEqual(partial['unmatched'], [alias])
        new['items'][0]['evidence'][0]['profile'].clear()
        self.assertEqual((data, config, first), before)

    def test_owner_initiative_review_by_date_signal_or_content(self):
        config = project(initiatives=[initiative()], decisions=[decision()])
        first = backlog.build(report(), config)
        item, = first['items']
        self.assertEqual((item['lane'], item['priority']), ('deferred', None))
        for options in [dict(asOf='2027-03-01'), dict(signals=['capacity']),
                        dict(initiatives=[dict(initiative(), fix='different store')])]:
            changed = dict(config, **options)
            new = backlog.build(report(), changed, first)
            again = backlog.build(report(), changed, new)
            for data in (new, again):
                updated, = data['items']
                self.assertEqual(updated['lane'], 'review')
                self.assertEqual(updated['decision']['status'], 'deferred')
                self.assertTrue(updated['reviewReasons'])
        self.assertEqual(first, backlog.build(report(), config))

    def test_malformed_declarations_fail_closed(self):
        one = {'into': 'I-a', 'from': ['I-b'], 'reason': 'duplicate'}
        two = {'into': 'I-b', 'from': ['I-c'], 'reason': 'duplicate'}
        for row in [dict(id='a b'), dict(stage=[]), dict(asOf='2027-W01-2'), dict(extra=''),
                    dict(evidence=['']), dict(signals=['a', 'a']), dict(constraints={}),
                    dict(merges=[one, two]), dict(merges=[one], decisions=[decision('I-b')]),
                    dict(merges=[dict(one, into='I-b')]), dict(links=[dict(key='x', ref='bad')]),
                    dict(initiatives=[initiative()] * 2), dict(decisions=[decision()] * 2),
                    dict(decisions=[decision(status='accepted-risk')]),
                    dict(decisions=[decision(cost='')]), dict(decisions=[decision(triggers=[])]),
                    dict(decisions=[decision(review='2027-W01-2')])]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                backlog.validate_project(project(**row))

    def test_untrusted_text_remains_inert(self):
        payload = '</span><script>danger()</script>\n# injected\n```![](https://example.invalid)'
        config = project(stage=payload, links=[dict(key='I-storage', ref=payload)],
                         initiatives=[dict(initiative(), title=payload)])
        data = backlog.build(report(risk(source=payload)), config)
        page = backlog.html(data)
        self.assertIn('&lt;script&gt;', page)
        self.assertNotIn('<script', page)
        self.assertNotIn('href="https', page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn('\n# injected', backlog.markdown(data))

    def test_owner_decision_cannot_skip_over_a_missing_observation(self):
        first=backlog.build(report(risk()),project())
        config=project(decisions=[decision(first['items'][0])])
        accepted=backlog.build(report(risk()),config,first)
        self.assertEqual(accepted['items'][0]['lane'],'deferred')
        absent=backlog.build(report(),config,accepted)
        current=report(risk(cause='different',fix='adapt'))
        returned=backlog.build(current,config,absent)
        self.assertEqual(returned['items'][0]['lane'],'review')
        self.assertEqual(backlog.build(current,config,returned)['items'][0]['lane'],'review')

    def test_restored_decision_does_not_authorize_changed_finding(self):
        first=backlog.build(report(risk()),project())
        config=project(decisions=[decision(first['items'][0],status='accepted')])
        accepted=backlog.build(report(risk()),config,first)
        self.assertEqual(accepted['items'][0]['lane'],'accepted')
        current=report(risk(cause='different',fix='adapt'))
        without=backlog.build(current,project(),accepted)
        self.assertEqual(without['items'][0]['lane'],'proposed')
        returned=backlog.build(current,config,without)
        self.assertEqual(returned['items'][0]['lane'],'review')
        refreshed=project(decisions=[decision(returned['items'][0],status='accepted',reason='updated')])
        self.assertEqual(backlog.build(current,refreshed,returned)['items'][0]['lane'],'accepted')

    def test_merge_can_require_owner_review_of_alternative_fixes(self):
        data=report(risk(),risk(id='API-004',fix='change contract'))
        before=backlog.build(data,project())
        a,b=[i['key'] for i in before['items']]
        merge={'into':a,'from':[b],'reason':'one failure','review':'Which contract applies?'}
        combined=backlog.build(data,project(merges=[merge]),before)['items'][0]
        out=backlog.build(data,project(merges=[merge],decisions=[decision(combined,status='accepted')]),before)
        item,=out['items']
        self.assertEqual(item['lane'],'review')
        self.assertIn(merge['review'],backlog.html(out))
        self.assertIn(merge['review'],backlog.markdown(out))

    def test_question_index_does_not_copy_raw_evidence(self):
        question=dict(scope='operation',target='print',paths=[],source='raw <notes>',status='UNKNOWN',
                      id='DEV-001',category='question',nextCheck='check output')
        b=backlog.build(report(risk(),question,dict(question,target='run')),project())
        concise=backlog.brief(b)
        self.assertIn(b['items'][0]['key'],concise)
        self.assertIn('DEV-001',concise)
        self.assertNotIn('raw <notes>',concise)
        self.assertIn('DEV-001 · 2',backlog.html(b))
        self.assertIn('raw &lt;notes&gt;',backlog.html(b))
        self.assertNotIn('raw <notes>',backlog.html(b))
