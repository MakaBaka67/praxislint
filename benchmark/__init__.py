"""Blind cases and scoring of independently reviewed PraxisLint answers."""
import hashlib
import json
from pathlib import Path

from praxislint import load, strict_json


ROOT = Path(__file__).resolve().parent
SUITES = {'basic': ROOT, 'advanced': ROOT / 'advanced', 'portable': ROOT / 'portable',
          'systems': ROOT / 'systems'}
VERDICTS = ('defect', 'ok', 'unknown')
QUALITY = ('good', 'weak', 'excessive')
ANSWER = {'id', 'verdict', 'reason', 'effect', 'recommendation', 'rules'}
GRADE = {'reason': None, 'effect': None, 'extra_finding': None, 'recommendation': None, 'note': ''}


def read(path):
    return strict_json(Path(path).read_text(encoding='utf-8'))


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def index(rows, name, fields, expected=None):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f'{name}: expected a nonempty array')
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() != fields or not filled(row.get('id')):
            raise ValueError(f'{name}: expected fields {sorted(fields)}')
        case = row['id']
        if case in result:
            raise ValueError(f'{name}: duplicate {case}')
        result[case] = row
    if expected is not None and result.keys() != expected:
        raise ValueError(f'{name}: missing {sorted(expected - result.keys())}, '
                         f'unknown {sorted(result.keys() - expected)}')
    return result


def inputs(suite='basic'):
    if suite not in SUITES:
        raise ValueError(f'Unknown suite: {suite}')
    rows = read(SUITES[suite] / 'cases.json')
    field = 'files' if suite in ('advanced','systems') else 'source'
    index(rows, 'cases', {'id', 'contract', field})
    for row in rows:
        if not filled(row['contract']):
            raise ValueError('Empty contract')
        if suite in ('advanced','systems'):
            files = row['files']
            if (not isinstance(files, dict) or len(files) < 2
                    or not all(filled(k) and filled(v) for k, v in files.items())):
                raise ValueError('Expected multiple files with text')
        elif not filled(row['source']):
            raise ValueError('Empty source')
    return rows


def review(answers, grades=None, *, suite='basic'):
    cases = inputs(suite)
    ids = {row['id'] for row in cases}
    key = index(read(SUITES[suite] / 'key.json'), 'key', ANSWER, ids)
    responses = index(answers, 'answers', ANSWER, ids)
    catalog = {rule['id'] for rule in load()[2]}
    for name, rows in [('key', key), ('answers', responses)]:
        for case, row in rows.items():
            if row['verdict'] not in VERDICTS or not all(
                    filled(row[k]) for k in ('reason', 'effect', 'recommendation')):
                raise ValueError(f'{name}: invalid verdict or text for {case}')
            rules = row['rules']
            if (not isinstance(rules, list) or (name == 'key' and not rules and suite != 'systems')
                    or not all(filled(r) and r in catalog for r in rules)
                    or len(set(rules)) != len(rules)):
                raise ValueError(f'{name}: invalid or duplicate rules for {case}')

    data = json.dumps([cases, key, responses], sort_keys=True, separators=(',', ':'))
    digest = hashlib.sha256(data.encode()).hexdigest()
    if grades is None:
        return {'digest': digest, 'grades': [dict(id=i, **GRADE) for i in sorted(ids)]}
    if (not isinstance(grades, dict) or grades.keys() != {'digest', 'grades'}
            or grades['digest'] != digest):
        raise ValueError('Expected grades for these cases, key and answers')
    marks = index(grades['grades'], 'grades', {'id', *GRADE}, ids)
    for case, mark in marks.items():
        if (any(type(mark[k]) is not bool for k in ('reason', 'effect', 'extra_finding'))
                or mark['recommendation'] not in QUALITY or not filled(mark['note'])):
            raise ValueError(f'Invalid or incomplete grade for {case}')
    return score(key, responses, marks, suite=suite)


def score(key, responses, marks, *, suite='basic'):
    ids = set(key)
    actual = {i for i in ids if responses[i]['verdict'] == 'defect'}
    expected = {i for i in ids if key[i]['verdict'] == 'defect'}
    justified = {i for i in ids if key[i]['verdict'] == responses[i]['verdict']
                 and marks[i]['reason'] and marks[i]['effect']}
    found = expected & justified
    extra = {i for i in ids if marks[i]['extra_finding']}
    false = (actual - expected) | extra
    result = {
        'cases': len(ids),
        'verdict_matches': sum(key[i]['verdict'] == responses[i]['verdict'] for i in ids),
        'reason_matches': sum(m['reason'] for m in marks.values()),
        'effect_matches': sum(m['effect'] for m in marks.values()),
        'justified': {
            v: {'matched': sum(key[i]['verdict'] == v for i in justified),
                'total': sum(row['verdict'] == v for row in key.values())}
            for v in VERDICTS
        },
        'defect_recall': len(found) / len(expected) if expected else None,
        'defect_precision': len(found) / len(actual) if actual else None,
        'missed_defects': sorted(expected - found),
        'unsupported_diagnoses': sorted((actual & expected) - found),
        'false_findings': sorted(false),
        'extra_findings': sorted(extra),
        'unsupported_ok': sorted(i for i in ids - justified if responses[i]['verdict'] == 'ok'),
        'recommendations': {
            q: sorted(i for i in ids if marks[i]['recommendation'] == q) for q in QUALITY
        },
    }
    if suite != 'basic':
        result['suite'] = suite
        result['complete'] = sorted(i for i in justified - extra if marks[i]['recommendation'] == 'good')
    return result
