"""Preserve the owner's original words without implying a current approval."""
import unittest

import backlog
import brief
import roadmap
from program import program
from test_backlog import decision, initiative, project, report
from test_contract_path import action
from test_late_causes import pick, reviewed, waiting, PROJECT
from test_roadmap import proposal


class DecisionViews(unittest.TestCase):
    def test_review_is_not_an_active_decision(self):
        result = program(reviewed(waiting(action())), report=True)
        item, = backlog.build(result, PROJECT)['items']
        config = dict(PROJECT, decisions=[decision(item['key'])])
        data = brief.build(pick(result), result, config)
        held, = data['backlog']['items']
        self.assertEqual(held['lane'], 'review')
        for view in (brief.markdown(data), brief.html(data)):
            self.assertIn('Prior decision under review', view)
        self.assertIn(('reviewReasons', held['reviewReasons'][0]),
                      dict(brief.sections(data))[item['key']])

    def test_timing_and_compensation_on_a_stale_decision(self):
        owner = decision(status='accepted-risk', compensation='monitor', due='2027-02-02')
        for signals in ([], ['capacity']):
            board = backlog.build(report(), project(initiatives=[initiative()], signals=signals,
                                                    decisions=[owner]))
            job = roadmap.assignment(board)
            steps = [proposal('I-storage', 'first', source='design:4')] if signals else []
            plan = roadmap.apply(board, dict(token=job['token'], steps=steps))
            rows = dict(roadmap.rows(plan))
            if signals:
                self.assertIn('Прежнее решение на пересмотре', rows)
                self.assertIn('Причина пересмотра', rows)
                self.assertNotIn('Согласованный срок', rows)
            else:
                self.assertIn('Сохранено решение', rows)
                self.assertIn('Согласованный срок', rows)
