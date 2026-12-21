"""Synthetic reports for the offline audit view."""
from copy import deepcopy
from html.parser import HTMLParser
import unittest

from audit_view import render


def fixture():
    return dict(revision='demo', digest='abc', status='waiting', used=1, limit=3,
                remaining=1, waiting=1, paths=1, started=0, untouched=['E1'], unavailable=[],
                checks=[], gaps=[],
                areas=[dict(code='ARC', area='Архитектура', reviewed=0, total=1, fail=0,
                            missingMust=0, missingShould=0, reason='Нужна схема')],
                rules=[dict(id='ARC-001', area='Архитектура', kind='product', scopes=['system'],
                            status='SKIPPED', counts={}, requirement='Показать границу',
                            missingMust=0, missingShould=0)])


def finding():
    return dict(key='F1.1', scope='system', target='Доставка', level='should', id='ARC-001',
                source='Схема, с. 2', decision='', status='FAIL', category='risk', priority='P2',
                cause='Пропущен адресат', consequence='Изменение контракта затронет клиента',
                fix='Указать клиента', acceptance='Все связи есть на схеме')


class Markup(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.links, self.ids, self.tags = [], [], []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            if name == 'href':
                self.links.append(value)
            if name == 'id':
                self.ids.append('#' + value)


class AuditView(unittest.TestCase):
    def test_no_active_content_or_private_session_dump(self):
        attack = '"><script>1</script><img src=x onerror="alert(1)">'
        report = fixture()
        report.update(revision=attack, session='DO_NOT_EMIT', unavailable=[attack])
        report['areas'][0].update(reason=attack)
        report['rules'][0].update(requirement=attack)
        report['checks'] = [dict(finding(), cause=attack, source=attack, acceptance=attack)]
        page = render(report)
        dom = Markup(page)
        self.assertNotIn('DO_NOT_EMIT', page)
        self.assertNotIn('script', dom.tags)
        self.assertNotIn('img', dom.tags)
        self.assertIn('Content-Security-Policy', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertTrue(dom.links)
        self.assertTrue(set(dom.links) <= set(dom.ids))

    def test_distinguish_partial_coverage_and_missing_outcomes(self):
        report = fixture()
        report['areas'][0].update(reviewed=1, fail=1, missingMust=1, missingShould=1)
        report['rules'][0].update(status='FAIL', counts={'PASS': 2, 'FAIL': 1},
                                  missingMust=1, missingShould=1)
        report['gaps'] = [dict(id='ARC-001', scope='system', target='Склад', paths=['E3'], level='must'),
                          dict(id='ARC-001', scope='system', target='Касса', level='should')]
        page = render(report)
        for label in ('PASS 2', 'FAIL 1', 'MUST 1', 'SHOULD 1', 'Склад · E3', 'Касса',
                      'Границы аудита', 'Нужна схема', 'Ожидаются ответы', 'E1'):
            self.assertIn(label, page)

    def test_merge_only_same_target_and_keep_priority_acceptance_and_sources(self):
        report = fixture()
        report['checks'] = [finding(), dict(finding(), key='F1.2', id='ARC-002', priority='P1',
                                          source='Вторая схема', acceptance='Проверить направление',
                                          decision='confirmed', verification='Контракт'),
                            dict(finding(), key='F1.3', target='Расчёты')]
        before = deepcopy(report)
        page = render(report)
        self.assertEqual(report, before)
        self.assertEqual(page.count('<article'), 2)
        self.assertIn('Первый приоритет · P1', page)
        self.assertIn('ARC-002 · ARC-001', page)
        for label in ('Вторая схема', 'Контракт', 'Все связи есть на схеме', 'Проверить направление'):
            self.assertIn(label, page)

    def test_pending_decisions_never_enter_tasks_or_headline(self):
        report = fixture()
        for decision in ('pending', 'unknown', 'disputed'):
            report['checks'] = [dict(finding(), status='UNKNOWN', category='question',
                                     decision=decision, verification='Сверить адресата')]
            page = render(report)
            self.assertNotIn('Указать клиента', page)
            self.assertNotIn('Пропущен адресат', page)
            self.assertIn('Открытые вопросы · 1', page)
            self.assertIn('Сверить адресата', page)

    def test_pass_with_optional_idea_is_separate_from_strength(self):
        report = fixture()
        report['checks'] = [dict(finding(), category='opportunity', status='PASS',
                                 decision='confirmed', priority='P3'),
                            dict(finding(), key='F1.2', category='strength', status='PASS',
                                 source='Зафиксирован владелец')]
        page = render(report)
        self.assertIn('Возможности улучшения · 1', page)
        self.assertIn('Сильные стороны · 1', page)
        self.assertIn('Зафиксирован владелец', page)
        self.assertEqual(page.count('<article'), 1)
