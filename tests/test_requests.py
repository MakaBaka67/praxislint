"""Synthetic coverage for local collection planning."""
from copy import deepcopy
import json
import unittest

import backlog
import evidence_requests as er


def question(rule, check, **values):
    row = dict(id=rule, key='F1.1', category='question', target='print', scope='operation',
               paths=['E1'], status='UNKNOWN', source='notes:1', nextCheck=check,
               level='unknown', ceiling='must')
    return dict(row, **values)


def snapshot(*rows):
    return backlog.build(dict(checks=list(rows), revision='v1', digest='demo', completion='partial'),
                         dict(id='demo'))


class RequestsTest(unittest.TestCase):
    def test_large_matrix_preserves_exact_input_even_without_keys_or_with_duplicates(self):
        rows = [question('TST-004' if i % 2 else 'TST-001', f'Отчёт прогона теста {i}',
                         key=f'F1.{i+1}', target=f'job{i}', paths=[f'E{i}'],
                         profile=dict(entries=[dict(operation='worker demo')]),
                         status='PARTIAL' if i % 2 else 'UNKNOWN') for i in range(600)]
        del rows[0]['key']
        data = snapshot(*rows, rows[0])
        original = deepcopy(data)
        result = er.build(data)
        self.assertEqual(result, json.loads(json.dumps(er.build(data))))
        group, = result['requests']
        self.assertEqual(result['questionCount'], 601)
        self.assertEqual(group['indices'], list(range(601)))
        self.assertEqual(group['questions'], data['questions'])
        self.assertEqual(group['rules'], ['TST-001', 'TST-004'])
        self.assertEqual(group['context'], ['worker'])
        self.assertEqual(group['priority'], 'clarify')
        group['questions'][0]['profile'].clear()
        self.assertEqual(original, data)

    def test_requested_source_and_context_override_rule_and_existing_source(self):
        base = question('TST-003', 'Показать трассу повтора', source='Отчёт CI')
        rows = [base, dict(base, id='REL-001', nextCheck='Сверить трассу с таймаутом'),
                dict(base, nextCheck='Проверить отчёт CI'),
                dict(base, nextCheck='В коде проследить повтор'),
                dict(base, nextCheck='Получить у владельца фрагмент в коде'),
                dict(base, scope='deployment'), dict(base, profile=dict(entries=[dict(operation='http list')]))]
        result = er.build(snapshot(*rows))
        groups = {tuple(x['indices']): (x['sourceType'], x['recipient']) for x in result['requests']}
        self.assertEqual(groups, {(0, 1): ('runtime', 'owner'), (2,): ('ci', 'owner'),
                                  (3,): ('repository', 'agent'), (4,): ('repository', 'owner'),
                                  (5,): ('runtime', 'owner'), (6,): ('runtime', 'owner')})
        self.assertEqual(sum(g['questionCount'] for g in result['summary']), 7)
        self.assertEqual(sum(g['requestCount'] for g in result['summary']), 6)

    def test_separate_artifacts_for_same_rule(self):
        rows = [question('SEC-001', check) for check in
                ('Проверить исходники', 'Проверить диагностику', 'Проверить исходники и диагностику')]
        rows.append(question('PRV-002', 'Сверить журнал по маркеру'))
        groups = er.build(snapshot(*rows))['requests']
        self.assertEqual({r['evidence']: r['indices'] for r in groups},
                         {'files': [0], 'redaction': [1, 3], 'secrets': [2]})

    def test_independent_review_separate_by_outcome_object_and_paths(self):
        base = question('SEC-004', 'Сверить границы', level='must')
        dispute = dict(base, decision='disputed', verification='Разные версии', reportedStatus='N/A')
        result = er.build(snapshot(base, dispute, dict(dispute, paths=['E2']),
                                   dict(dispute, target='wave'), dict(base, decision='pending'),
                                   dict(base, heldBy='F2.8'), dict(base, decision='unknown')))
        self.assertEqual(len(result['requests']), 6)
        self.assertEqual([r['priority'] for r in result['requests']], ['review'] * 5 + ['must'])
        self.assertEqual(sum(r['evidence'] == 'dispute' for r in result['requests']), 3)
        self.assertEqual(result['requests'][-1]['indices'], [0])

    def test_priorities_and_fallback(self):
        rows = [question('UX-002', 'Навигация', level='may'),
                question('SEC-004', 'Границы', level='should'),
                question('FUT-123', 'Контрольная запись'),
                question('FUT-123', 'Запись о переносе'),
                question('UX-009', 'Порядок перехода', level='must'),
                question('UX-006', 'Узкое окно', level='may')]
        data = snapshot(*rows)
        groups = er.build(data)['requests']
        self.assertEqual([g['priority'] for g in groups], ['must', 'should', 'clarify', 'clarify', 'may'])
        self.assertEqual(groups[0]['indices'], [0, 4])
        self.assertEqual(len({g['key'] for g in groups}), 5)
        self.assertNotEqual(groups[0]['key'], er.build(dict(data, revision='v2'))['requests'][0]['key'])

    def test_untrusted_views_and_links(self):
        payload = '</span><script>danger()</script>\n# bad\n```![](https://example.invalid)'
        data = er.build(snapshot(question('FUT-001', payload, source=payload, target='desk')))
        md, page = er.markdown(data), er.html(data)
        self.assertIn('&lt;script&gt;', page)
        self.assertNotIn('<script', page)
        self.assertNotIn('href="https', page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn('\n# bad', md)
        for view in (md, page):
            for token in ('questions[0]', 'F1.1', 'FUT-001', 'desk', 'E1', 'UNKNOWN', 'v1', 'partial'):
                self.assertIn(token, view)
        for group in data['summary']:
            self.assertIn(f'href="#{group["first"]}"', page)
            self.assertIn(f'id="{group["first"]}"', page)

    def test_empty_backlog_and_malformed_inputs(self):
        result = er.build(snapshot())
        self.assertFalse(result['requests'])
        self.assertFalse(result['summary'])
        self.assertIn('вопросов 0', er.markdown(result))
        self.assertIn('вопросов 0', er.html(result))
        q = question('TST-001', 'Посмотреть отчёт')
        for data in [None, {}, dict(snapshot(), format='wrong'), dict(snapshot(), revision=''),
                     dict(snapshot(), questions=None)] + [
                         dict(snapshot(), questions=[dict(q, **patch)]) for patch in
                         [dict(status='FAIL'), dict(category='risk'), dict(priority='P1'), dict(paths=None),
                          dict(nextCheck=''), dict(profile=None), dict(decision='invented')]]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                er.build(data)

    def test_registry_and_collection_do_not_change_verdicts(self):
        import praxislint as pl
        self.assertEqual(set(er.BY_RULE),{r['id'] for r in pl.load()[2]})
        self.assertEqual(len(er.BY_RULE),sum(len(spec[1].split()) for spec in er.NEEDS.values()))
        data=snapshot(question('TST-001','CI'),question('TST-002','CI'),question('DAT-011','copy'))
        initial=er.build(data)
        materials=[dict(indices=[0,2],source='job <b> stage',environment='test')]
        answer=dict(snapshot=initial['snapshot'],materials=materials)
        result=er.build(data,answer)
        self.assertEqual(result['withMaterial'],2)
        self.assertEqual(sum(g['awaiting'] for g in result['summary']),1)
        self.assertIn('job &lt;b&gt;',er.html(result))
        self.assertIn('questions[2]',er.markdown(result))
        self.assertIn('без материала 1',er.brief(result))
        self.assertNotIn('без материала 0',er.brief(result))
        self.assertEqual([r['questions'] for r in initial['requests']],[r['questions'] for r in result['requests']])
        for indices in [[True],[-1],[3],[0,0],[]]:
            with self.assertRaises(ValueError):
                er.build(data,dict(answer,materials=[dict(materials[0],indices=indices)]))
        with self.assertRaises(ValueError):
            er.build(dict(data,questions=data['questions'][::-1]),answer)

class BriefAddresses(unittest.TestCase):
    def test_missing_and_received_in_same_request(self):
        data = snapshot(*[question('TST-001', 'CI') for i in range(8)])
        initial = er.build(data)
        answer = dict(snapshot=initial['snapshot'], materials=[
            dict(indices=[0, 4, 6, 7], source='private-ref', environment='test'),
            dict(indices=[0], source='other-ref', environment='lab')])
        result = er.build(data, answer)
        req, = result['requests']
        rendered = er.brief(result)
        self.assertIn('На сверку · questions[0,4,6–7]', rendered)
        self.assertIn('Без материала · questions[1–3,5]', rendered)
        self.assertEqual(rendered.count(req['ask']), 1)
        self.assertNotIn('private-ref', rendered)
        self.assertEqual(req['questions'], data['questions'])
        self.assertEqual(req['key'], initial['requests'][0]['key'])
        self.assertEqual(result['snapshot'], initial['snapshot'])

    def test_all_received_do_not_repeat_request(self):
        data = snapshot(question('TST-001', 'CI'))
        result = er.build(data, dict(snapshot=er.build(data)['snapshot'], materials=[
            dict(indices=[0], source='ref', environment='test')]))
        rendered = er.brief(result)
        self.assertIn('На сверку · questions[0]', rendered)
        self.assertNotIn(result['requests'][0]['ask'], rendered)
        self.assertNotIn('Без материала · questions', rendered)
        self.assertIn('questions[0]', er.html(result))

    def test_unknown_check_keeps_internal_note_separate(self):
        note = 'PRIVATE_NOTE <em>draft</em>'
        data = snapshot(question('custom/evidence', note))
        result = er.build(data)
        request, = result['requests']
        self.assertEqual(request['evidence'], 'other')
        self.assertNotIn('PRIVATE_NOTE', request['ask'])
        self.assertNotIn('PRIVATE_NOTE', er.brief(result))
        self.assertNotIn('PRIVATE_NOTE', str(result['summary']))
        self.assertEqual(request['questions'][0]['nextCheck'], note)
        self.assertIn('PRIVATE_NOTE', er.markdown(result))
        self.assertIn('&lt;em&gt;', er.html(result))
        self.assertNotIn('<em>draft', er.html(result))

    def test_detailed_action_only_addresses_open_indices(self):
        data = snapshot(question('TST-001', 'CI'), question('TST-001', 'CI'))
        initial = er.build(data)
        req, = initial['requests']
        for indices in ([0], [0, 1]):
            result = er.build(data, dict(snapshot=initial['snapshot'], materials=[
                dict(indices=indices, source='ref', environment='test')]))
            for view in (er.html, er.markdown):
                text = view(result)
                if indices == [0]:
                    self.assertIn('Без материала · questions[1] · '+req['ask'], text)
                else:
                    self.assertNotIn(req['ask'], text)
                    self.assertIn('Сверьте полученные материалы', text)
