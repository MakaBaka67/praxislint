"""Direct promises belong to one subject and cannot borrow an earlier verdict."""
import unittest

import expected
import flows
from program import program
from test_audit import practice
from test_flows import operation, respond
from test_mandates import complete_program
from test_program import answer
from test_waves import plan


RULE = 'DEV-002'
TERM = dict(id=RULE, promise='Use one rounding rule for the local and shared readers', source='terms.md:2')


def check_one(state):
    obj, = [o for o in program(state, report=True)['expected']['objects']
            if o['scope'] == 'operation' and o['paths'] == ['E1']]
    return obj['checks'].get(RULE, {})


def traces(mapped, **options):
    state = program(mapped, mode='exhaustive', width=8, **options)
    while state['jobs'] and not any(j['role'] == 'trace' for j in state['jobs']):
        state = program(state, list(map(answer, state['jobs'])))
    return state


class LateLedger(unittest.TestCase):
    def test_unmapped_condition_stays_visible_even_if_applicability_is_unknown(self):
        state = traces(plan(1))
        self.assertFalse(check_one(state))
        job, = state['jobs']
        for facts, level in [({}, 'unknown'), ({'multirule': False}, 'na'), ({'multirule': True}, 'must')]:
            with self.subTest(facts=facts):
                reply = answer(job)
                reply['subjects'][0].update(obligations=[TERM], facts=facts, checks=[])
                after = program(state, [reply])
                cell = check_one(after)
                self.assertEqual(cell.get('obligation'), TERM)
                self.assertEqual((cell['status'], cell['level']), ('SKIPPED', level))
                mapped = plan(1)
                mapped['audit']['operations'][0].update(obligations=[TERM], facts=[
                    dict(key=k, value=v, source=TERM['source']) for k, v in facts.items()])
                initial = check_one(program(mapped, mode='exhaustive'))
                self.assertEqual(cell, dict(initial, obligationTarget='run'))
                pending = expected.outstanding(program(after, report=True)['expected'])
                self.assertTrue(any(g.get('obligation') == TERM for g in pending))
                focused = [g for j in after['jobs'] for g in j.get('focus', []) if g.get('obligation') == TERM]
                self.assertEqual([g['target'] for g in focused], ['run'])

    def test_late_contract_does_not_close_the_event_window(self):
        state = traces(plan(1))
        job, = state['jobs']
        term = dict(id='DOC-003', promise='Describe the destructive change', source='terms.md:3')
        for complete, window in [(False, 'unknown'), (True, 'excluded')]:
            reply = answer(job)
            reply['subjects'][0].update(obligations=[term], facts={'destructive': True}, checks=[],
                                        complete=complete, eventSource='changes.md:1')
            ledger = program(program(state, [reply], pause=True), report=True)['expected']
            obj, = [o for o in ledger['objects'] if o['paths'] == ['E1']]
            cell = obj['checks']['DOC-003']
            self.assertEqual((cell['status'], cell['window'], cell['matched']), ('SKIPPED', window, []))

    def test_extra_component_cannot_borrow_a_default_component_result(self):
        state = program(plan(1), mode='exhaustive', width=8)
        job = next(j for j in state['jobs'] if 'DEV' in j['areas'])
        item = dict(scope='component', target='alternate', source='terms.md:2', facts={},
                    checks=[], obligations=[TERM])
        base = dict(item, target='test', facts={'multirule': False}, obligations=[],
                    checks=[dict(id=RULE, status='N/A', source='local.py:1')])
        state = program(state, [practice(job, item, base)], pause=True)
        ledger = program(state, report=True)['expected']
        pending = [g for g in expected.outstanding(ledger) if g.get('obligation') == TERM]
        self.assertEqual([g['target'] for g in pending], ['alternate'])
        extra, = [o for o in ledger['objects'] if o['target'] == 'alternate']
        self.assertEqual(list(extra['checks']), [RULE])
        self.assertEqual(program(program(state, resume=True), report=True)['expected'], ledger)

    def test_alternate_scopes_do_not_expand_the_whole_catalog(self):
        pairs = [('repository', 'ARC-009'), ('system', 'ARC-003'), ('deployment', 'ARC-002'),
                 ('change', 'DEV-010'), ('process', 'ARC-005'), ('component', 'DEV-004')]
        state = program(plan(1), mode='exhaustive', width=8)
        before = program(state, report=True)['expected']
        replies = []
        for job in state['jobs']:
            items = [dict(scope=scope, target='other', source='terms.md:7', facts={}, checks=[],
                          obligations=[dict(id=key, promise='Review this boundary', source='terms.md:7')])
                     for scope, key in pairs if key.split('-')[0] in job['areas']]
            replies.append(practice(job, *items))
        state = program(state, replies, pause=True)
        ledger = program(state, report=True)['expected']
        self.assertEqual(ledger['open'], before['open'] + len(pairs))
        self.assertEqual(ledger['total'], before['total'] + len(pairs))
        self.assertCountEqual([(g['scope'], g['id']) for g in expected.outstanding(ledger)
                               if g['target'] == 'other'], pairs)

    def test_ordinary_gap_on_another_alias_does_not_replace_the_promise(self):
        state = traces(plan(1), critical=['E1'])
        first, second = map(answer, state['jobs'])
        first['subjects'][0].update(target='other', facts={'multirule': True}, checks=[])
        second['subjects'][0].update(target=' reader ', facts={}, obligations=[TERM], checks=[])
        state = program(state, [first, second])
        pairs = [(g, j) for j in state['jobs'] for g in j.get('focus', [])
                 if g['id'] == RULE and g.get('paths') == ['E1']]
        (gap, job), = pairs
        self.assertEqual((gap['target'], gap['obligation']), ('reader', TERM))
        self.assertTrue(any(c['target'] == 'reader' and TERM in c['obligations'] for c in job['contexts']))

    def test_alias_keeps_obligation_on_follow_up_but_an_unbound_check_is_separate(self):
        initial = traces(plan(1), critical=['E1'])
        for earlier, outcome in [('N/A', 'N/A'), ('PASS', 'UNKNOWN')]:
            with self.subTest(earlier=earlier):
                direct, blind = map(answer, initial['jobs'])
                direct['subjects'][0].update(target='reader', facts={}, obligations=[TERM], checks=[])
                blind['subjects'][0].update(target='other', facts={'multirule': earlier == 'PASS'},
                                            checks=[dict(id=RULE, status=earlier, source='foreign.py:4')])
                state = program(initial, [direct, blind])
                cell = check_one(state)
                self.assertEqual((cell['status'], cell['refs']), ('SKIPPED', []))
                job, = [j for j in state['jobs'] if any(g.get('obligation') == TERM for g in j.get('focus', []))]
                self.assertIn('reader', [c['target'] for c in job['contexts']])
                reply = answer(job)
                reply['subjects'][0].update(target='reader', facts={'multirule': False},
                                            checks=[dict(id=RULE, status='N/A', source='reader.py:5')])
                after = program(state, [reply])
                cell = check_one(after)
                self.assertEqual((cell['status'], len(cell['refs'])), (outcome, 1))
                rows = program(after, report=True)['checks']
                result, = [r for r in rows if r['key'] in cell['refs']]
                self.assertEqual(result['obligation'], TERM)
                self.assertNotIn('pendingObligations', result)
                prior, = [r for r in rows if r['target'] == 'other']
                self.assertEqual((prior['status'], prior['reportedStatus']), ('UNKNOWN', earlier))
                if earlier == 'PASS':
                    self.assertEqual(result['reportedStatus'], 'N/A')
                    self.assertTrue(result['applicabilitySources'])

    def test_revoked_role_and_active_role_are_different_paths(self):
        mapped = plan(1)
        mapped['audit']['operations'][0]['facts'] = [dict(key='privileged', value=True, source='roles.md:1')]
        mapped['audit']['operations'].append(dict(component='test', operation='revoked', entries=[],
            paths=['after revocation'], source='roles.md:2', reason='revoked role', risk='medium', effect='read'))
        state = traces(mapped)
        term = dict(id='SEC-008', promise='Revoke inherited permissions too', source='roles.md:2')
        replies = []
        for job in state['jobs']:
            reply = answer(job)
            subjects = []
            for path in job['paths']:
                active = path['key'] == 'E1'
                subjects.append(dict(scope='operation', target='read', source='roles.md:2', paths=[path['key']],
                    facts={'privileged': True} if active else {}, obligations=[] if active else [term],
                    checks=[dict(id='SEC-008', status='PASS', source='acl.py:8')] if active else []))
            replies.append(dict(reply, subjects=subjects))
        ledger = program(program(state, replies, pause=True), report=True)['expected']
        pending = [g for g in expected.outstanding(ledger) if g.get('obligation') == term]
        self.assertEqual([g['paths'] for g in pending], [['U2P1']])
        first, = [o for o in ledger['objects'] if o['paths'] == ['E1']]
        self.assertEqual(first['checks']['SEC-008']['status'], 'PASS')
        self.assertNotIn('obligation', first['checks']['SEC-008'])

    def test_scenario_can_reopen_a_completed_program(self):
        saved = complete_program()
        doc = flows.compile_map(saved['plan'], [operation(paths=['E1'], risk='medium', traits=[])])
        state = program(saved, flows=doc)
        job, = state['jobs']
        reply = respond(job)
        subject, = reply['subjects']
        subject.update(facts={}, target='reader')
        subject['checks'][0]['id'] = 'TST-001'
        for result in reply['results']:
            result['checks'][0]['id'] = 'TST-001'
        control = program(state, [reply])
        self.assertEqual(program(control, report=True)['completion'], 'COMPLETE')
        subject['obligations'] = [TERM]
        opened = program(state, [reply])
        follow, = opened['jobs']
        self.assertEqual(follow['focus'][0]['obligation'], TERM)
        skipped = program(opened, [dict(token=follow['token'], subjects=[])])
        report = program(skipped, report=True)
        self.assertEqual(report['completion'], 'INCOMPLETE')
        self.assertEqual(report['blockers'], [dict(reason='unstartedObjects', count=1)])
        reply_na = answer(follow)
        reply_na['subjects'][0].update(target='reader', facts={'multirule': False},
                                       checks=[dict(id=RULE, status='N/A', source='reader.py:5')])
        resolved = program(opened, [reply_na])
        self.assertEqual(check_one(resolved)['status'], 'N/A')
        self.assertEqual(program(resolved, report=True)['completion'], 'COMPLETE')
        subject['checks'].append(dict(id=RULE, status='UNKNOWN', source='terms.md:2', nextCheck='Compare readers'))
        checked = program(state, [reply])
        self.assertEqual(program(checked, report=True)['completion'], 'COMPLETE_WITH_GAPS')
        self.assertEqual(check_one(checked)['status'], 'UNKNOWN')
