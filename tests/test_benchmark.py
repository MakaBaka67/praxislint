import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import benchmark


class BlindBenchmark(unittest.TestCase):
    def setUp(self):
        self.answers = benchmark.read(benchmark.ROOT / 'key.json')
        self.grades = benchmark.review(self.answers)
        self.marks = {row['id']: row for row in self.grades['grades']}
        for row in self.marks.values():
            row.update(reason=True, effect=True, extra_finding=False,
                       recommendation='good', note='Контроль расчёта')

    def test_systems_can_use_multi_file_cases_without_exposing_grades(self):
        cases=benchmark.inputs('systems')
        self.assertTrue(all(len(c['files'])>=2 and set(c)=={'id','contract','files'} for c in cases))
        answers=benchmark.read(benchmark.ROOT/'systems'/'key.json')
        form=benchmark.review(answers,suite='systems')
        for row in form['grades']:
            row.update(reason=True,effect=True,extra_finding=False,recommendation='good',note='round trip')
        result=benchmark.review(answers,form,suite='systems')
        self.assertEqual(len(result['complete']),7)
        self.assertEqual(result['suite'],'systems')
        self.assertEqual(set(result['justified']),{'ok','unknown','defect'})

    def test_ascii_contains_non_lf_boundaries(self):
        # Independent reference calculation. Never execute a case as code.
        record='A\x0bB'
        self.assertEqual(record.count('\n')+int(not record.endswith('\n')),1)
        self.assertEqual(len(record.splitlines()),2)
        key=benchmark.read(benchmark.ROOT/'systems'/'key.json')
        self.assertEqual(next(row['verdict'] for row in key if row['id']=='S02'),'defect')

    def test_inputs_are_independent_of_key(self):
        with patch.object(benchmark, 'read', wraps=benchmark.read) as reader:
            cases = benchmark.inputs()
            reader.assert_called_once_with(benchmark.ROOT / 'cases.json')
        self.assertEqual(len(cases), 15)
        self.assertTrue(all(row.keys() == {'id', 'source', 'contract'} for row in cases))
        self.assertEqual(len({row['source'] for row in cases}), len(cases))
        self.assertEqual({row['id'] for row in cases}, self.marks.keys())

    def test_score_joins_by_id_and_separates_verdict_from_evidence(self):
        self.marks['B01']['reason'] = False
        self.marks['B04']['effect'] = False
        self.marks['B06']['recommendation'] = 'excessive'
        self.marks['B08']['extra_finding'] = True
        self.grades['grades'].reverse()
        result = benchmark.review(self.answers[::-1], self.grades)
        self.assertEqual(result['verdict_matches'], 15)
        self.assertEqual(result['reason_matches'], 14)
        self.assertEqual(result['effect_matches'], 14)
        self.assertEqual(result['defect_recall'], 6 / 8)
        self.assertEqual(result['defect_precision'], 6 / 8)
        self.assertEqual(result['justified']['ok'], {'matched': 4, 'total': 4})
        self.assertEqual(result['justified']['unknown'], {'matched': 3, 'total': 3})
        self.assertEqual(result['unsupported_diagnoses'], ['B01', 'B04'])
        self.assertEqual(result['false_findings'], ['B08'])
        self.assertEqual(result['recommendations']['excessive'], ['B06'])

    def test_wrong_verdict_cannot_be_rescued_by_marks_or_rule_ids(self):
        for row in self.answers:
            if row['id'] in {'B02', 'B03'}:
                row['verdict'] = 'defect'
            if row['id'] == 'B07':
                row['verdict'] = 'ok'
            row['rules'] = []
        grades = benchmark.review(self.answers)
        grades['grades'] = self.grades['grades']
        self.marks['B02']['extra_finding'] = True
        result = benchmark.review(self.answers, grades)
        self.assertEqual(result['false_findings'], ['B02', 'B03'])
        self.assertEqual(result['extra_findings'], ['B02'])
        self.assertEqual(result['unsupported_ok'], ['B07'])
        self.assertEqual(result['missed_defects'], ['B07'])
        self.assertEqual(result['defect_precision'], 7 / 9)

    def test_no_defect_predictions(self):
        for row in self.answers:
            row['verdict'] = 'unknown'
        grades = benchmark.review(self.answers)
        grades['grades'] = self.grades['grades']
        result = benchmark.review(self.answers, grades)
        self.assertIsNone(result['defect_precision'])
        self.assertEqual(result['defect_recall'], 0)

    def test_answer_and_grade_validation(self):
        for rows in [self.answers, self.grades['grades']]:
            for broken in [rows[1:], rows + rows[:1], [dict(rows[0], id='X'), *rows[1:]]]:
                with self.assertRaises(ValueError):
                    if rows is self.answers:
                        benchmark.review(broken)
                    else:
                        benchmark.review(self.answers, dict(self.grades, grades=broken))
        for bad in [dict(rules=['DEV-001', 'DEV-001']), dict(rules=['XXX-999']),
                    dict(verdict='maybe'), dict(reason=' '), dict(rules='DEV-001')]:
            with self.assertRaises(ValueError):
                benchmark.review([dict(self.answers[0], **bad), *self.answers[1:]])
        for bad in [dict(note=''), dict(reason=1), dict(effect=None),
                    dict(extra_finding='false'), dict(recommendation=False)]:
            rows = self.grades['grades']
            with self.assertRaises(ValueError):
                benchmark.review(self.answers, dict(self.grades, grades=[dict(rows[0], **bad), *rows[1:]]))
        self.answers[0]['effect'] += ' Изменение после оценки.'
        with self.assertRaises(ValueError):
            benchmark.review(self.answers, self.grades)

    def test_cli_round_trip_and_reject_incomplete_review(self):
        def run(*args):
            return subprocess.run([sys.executable, '-m', 'benchmark', *args],
                                  cwd=benchmark.ROOT.parent, text=True, capture_output=True)

        with TemporaryDirectory() as directory:
            path = Path(directory)
            answers = path / 'answers.json'
            grades = path / 'grades.json'
            answers.write_text(json.dumps(self.answers), encoding='utf-8')
            self.assertEqual(json.loads(run('inputs').stdout), benchmark.inputs())
            grades.write_text(run('grade', answers).stdout, encoding='utf-8')
            self.assertEqual(run('score', answers, grades).returncode, 2)
            grades.write_text(json.dumps(self.grades), encoding='utf-8')
            result = run('score', answers, grades)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['defect_recall'], 1)
            answers.write_text('[{"id":"B01","id":"B02"}]', encoding='utf-8')
            self.assertIn('Duplicate key', run('grade', answers).stderr)


class PortableSuite(unittest.TestCase):
    def test_portable_suite_has_controls_and_blind_input(self):
        with patch.object(benchmark,'read',wraps=benchmark.read) as reader:
            cases=benchmark.inputs('portable')
            reader.assert_called_once_with(benchmark.ROOT/'portable'/'cases.json')
        self.assertTrue(all(set(row)=={'source','contract','id'} for row in cases))
        keys=benchmark.read(benchmark.ROOT/'portable'/'key.json')
        self.assertEqual({row['verdict'] for row in keys},set(benchmark.VERDICTS))
        marks=benchmark.review(keys,suite='portable')
        for m in marks['grades']:
            m.update(reason=True,effect=True,extra_finding=False,recommendation='good',note='fixture')
        result=benchmark.review(keys,marks,suite='portable')
        self.assertEqual(result['suite'],'portable')
        self.assertEqual(len(result['complete']),len(cases))
