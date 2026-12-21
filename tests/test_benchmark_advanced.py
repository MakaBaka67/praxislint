import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import benchmark


class AdvancedBenchmark(unittest.TestCase):
    def setUp(self):
        self.root = benchmark.ROOT / 'advanced'
        self.answers = benchmark.read(self.root / 'key.json')

    def test_export_is_clean_and_never_reads_key(self):
        with patch.object(benchmark, 'read', wraps=benchmark.read) as reader:
            cases = benchmark.inputs(suite='advanced')
            reader.assert_called_once_with(self.root / 'cases.json')
        self.assertEqual(len(cases), 10)
        self.assertEqual({row['id'] for row in cases}, {row['id'] for row in self.answers})
        self.assertFalse({row['id'] for row in cases} & {row['id'] for row in benchmark.inputs()})
        for row in cases:
            self.assertEqual(row.keys(), {'id', 'contract', 'files'})
            self.assertEqual(len(row['files']), 4)
            self.assertNotRegex(json.dumps(row), r'\b(defect|unknown|ok)\b|[A-Z]{3,4}-\d{3}')
        self.assertEqual({row['verdict'] for row in self.answers}, set(benchmark.VERDICTS))

    def test_reject_unexpected_suite_leaked_key_and_malformed_files(self):
        with self.assertRaises(ValueError):
            benchmark.inputs(suite='../advanced')
        case = benchmark.inputs(suite='advanced')[0]
        for malformed in [dict(case, verdict='ok'), dict(case, files=['a', 'b']),
                          dict(case, files={'a': 'A'}), dict(case, files={'a': ' ', 'b': 'B'}),
                          dict(case, files={'': 'A', 'b': 'B'}), dict(case, contract='')]:
            with patch.object(benchmark, 'read', return_value=[malformed]):
                with self.assertRaises(ValueError):
                    benchmark.inputs(suite='advanced')

    def test_grade_bound_to_files_key_answers_and_suite(self):
        form = benchmark.review(self.answers, suite='advanced')
        with self.assertRaises(ValueError):
            benchmark.review(self.answers)
        with self.assertRaises(ValueError):
            benchmark.review(self.answers, benchmark.review(benchmark.read(benchmark.ROOT / 'key.json')),
                             suite='advanced')
        self.assertEqual(form, benchmark.review(self.answers[::-1], suite='advanced'))
        for path in ['cases.json', 'key.json']:
            changed = benchmark.read(self.root / path)
            if path == 'cases.json':
                changed[0]['files']['consumer.py'] += '\nack(message)'
            else:
                changed[0]['effect'] += ' Уточнение.'
            read = benchmark.read
            with patch.object(benchmark, 'read', side_effect=lambda p: changed if p.name == path else read(p)):
                self.assertNotEqual(form['digest'], benchmark.review(self.answers, suite='advanced')['digest'])
                with self.assertRaisesRegex(ValueError, 'Expected grades'):
                    benchmark.review(self.answers, form, suite='advanced')

    def test_advanced_cli_complete_requires_all_dimensions(self):
        def run(command, *paths):
            return subprocess.run([sys.executable, '-m', 'benchmark', command, '--suite', 'advanced', *paths],
                                  cwd=benchmark.ROOT.parent, text=True, capture_output=True, check=True)

        exported = run('inputs').stdout
        self.assertEqual(json.loads(exported), benchmark.inputs(suite='advanced'))
        self.assertEqual(run('inputs').stdout, exported)
        with TemporaryDirectory() as directory:
            answers = Path(directory) / 'answers.json'
            grades = Path(directory) / 'grades.json'
            self.answers[0]['verdict'] = 'defect'
            answers.write_text(json.dumps(self.answers), encoding='utf-8')
            form = json.loads(run('grade', answers).stdout)
            for row in form['grades']:
                row.update(reason=True, effect=True, extra_finding=False,
                           recommendation='good', note='Контроль расчёта')
            marks = {row['id']: row for row in form['grades']}
            marks['A02']['reason'] = False
            marks['A03']['effect'] = False
            marks['A04']['extra_finding'] = True
            marks['A05']['recommendation'] = 'weak'
            marks['A06']['recommendation'] = 'excessive'
            grades.write_text(json.dumps(form), encoding='utf-8')
            result = json.loads(run('score', answers, grades).stdout)
            self.assertEqual(result['suite'], 'advanced')
            self.assertEqual(result['complete'], ['A07', 'A08', 'A09', 'A10'])
            self.assertEqual(result['false_findings'], ['A01', 'A04'])
            self.assertEqual(result['defect_recall'], 3 / 4)
            self.assertEqual(result['justified']['unknown'], {'matched': 2, 'total': 3})
