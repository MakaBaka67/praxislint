"""Rule obligations follow individual checks through reports and handoff."""
from html import escape
import unittest

import audit_view
import backlog
from test_audit_view import fixture
from test_backlog import decision
from test_backlog_p4 import custom, reviewed, run
from test_handoff import open_check


RULE = 'API-010'
OBLIGATION = dict(id=RULE, promise='One event per request', source='contract.md:4')


class ObligationDelivery(unittest.TestCase):
    def test_validate_per_check_including_questions(self):
        for value in (None, [], {}, dict(OBLIGATION, extra='x'), dict(OBLIGATION, id='API-011'),
                      dict(OBLIGATION, id=' '+RULE), dict(OBLIGATION, id=[]),
                      dict(OBLIGATION, promise=' '), dict(OBLIGATION, source=42)):
            for make in (reviewed, open_check):
                with self.subTest(value=value, make=make), self.assertRaises(ValueError):
                    run('v1', None, make(id=RULE, obligation=value))
        row = custom()
        with self.assertRaises(ValueError):
            run('v1', None, dict(row, obligation=dict(OBLIGATION, id=row['id'])))

    def test_changed_or_removed_obligation_requires_owner_review_on_same_key(self):
        row = reviewed(id=RULE)
        key = run('v1', None, row)['items'][0]['key']
        original = run('v1', None, dict(row, obligation=OBLIGATION))['items'][0]
        owner = decision(original, status='accepted')
        first = run('v1', None, dict(row, obligation=OBLIGATION), decisions=[owner])
        self.assertEqual(first['items'][0]['lane'], 'accepted')
        for updated in (row, dict(row, obligation=dict(OBLIGATION, source='contract.md:5')),
                        dict(row, obligation=dict(OBLIGATION, promise='One event per user'))):
            with self.subTest(updated=updated.get('obligation')):
                item, = run('v2', first, updated, decisions=[owner])['items']
                self.assertEqual((item['key'], item['change'], item['lane']), (key, 'changed', 'review'))
                self.assertNotEqual(item['content'], first['items'][0]['content'])

    def test_question_changes_review_reference_only(self):
        row, question = reviewed(id=RULE), open_check(id=RULE)
        first = run('v1', None, row, dict(question, obligation=OBLIGATION))
        before, = first['items']
        self.assertTrue(before['reviewRefs'])
        for updated in (question, dict(question, obligation=dict(OBLIGATION, source='contract.md:5')),
                        dict(question, obligation=dict(OBLIGATION, promise='One event per user'))):
            item, = run('v2', first, row, updated)['items']
            self.assertNotEqual(item['reviewRefs'], before['reviewRefs'])
            self.assertEqual(item['content'], before['content'])
            self.assertFalse(item['readyForHandoff'])

    def test_literal_values_stay_on_their_own_check(self):
        task = dict(OBLIGATION, promise='<script>task</script>', source='doc ``\n# heading')
        pending = dict(OBLIGATION, promise='`\n[question](url)', source='<img src=x>')
        rows = [reviewed(id=RULE, level='must', obligation=task),
                open_check(id=RULE, key='F2.1', level='must', decision='', obligation=pending)]
        data = run('v1', None, *rows)
        self.assertEqual(data['items'][0]['evidence'][0]['obligation'], task)
        self.assertEqual(data['questions'][0]['obligation'], pending)
        for page, divider in ((audit_view.render(dict(fixture(), checks=rows)), '<h2 id="questions">'),
                              (backlog.html(data), 'questions[0] · UNKNOWN')):
            self.assertNotIn('<script>', page)
            self.assertNotIn('<img', page)
            left, right = page.split(divider)
            for part, obligation in ((left, task), (right, pending)):
                for field in ('promise', 'source'):
                    value = escape(obligation[field])
                    self.assertIn(value, part)
                    self.assertEqual(page.count(value), 1)
        md = backlog.markdown(data)
        self.assertIn('` <script>task</script> `', md)
        self.assertIn(r'``` doc ``\n# heading ```', md)
        self.assertIn(r'`` `\n[question](url) ``', md)
        self.assertNotIn('\n# heading', md)
        self.assertNotIn('\n[question](url)', md)
        self.assertIn('` <img src=x> `', md)
