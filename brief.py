"""Render an engineer's findings and, optionally, an unchanged program export."""
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import re
import sys

from assessment import array, fields, require, strings, text
import backlog
from depth import location
import praxislint as pl

FORMAT = 'praxislint-brief-1'
NOTES = 'praxislint-notes-1'
TASK = 'key target basis source cause consequence priority reason fix acceptance counterexample'
STATUS = ('PAUSED', 'INCOMPLETE', 'COMPLETE_WITH_GAPS', 'COMPLETE')


def validate_notes(notes, codes):
    fields(notes, 'format lang revision scope limits tldr keep risks first areas gaps tasks roadmap')
    require(notes['format'] == NOTES, 'Expected ' + NOTES)
    require(notes['lang'] in ('ru', 'en'), 'Use ru or en for lang')
    for field in ('revision', 'scope', 'limits', 'tldr', 'first'):
        text(notes[field])
    for field in ('keep', 'risks', 'gaps'):
        strings(notes[field])
    areas = notes['areas']
    require(isinstance(areas, dict) and areas and areas.keys() <= set(codes),
            'Expected findings indexed by catalog area')
    for finding in areas.values():
        text(finding)
    keys = set()
    for task in array(notes['tasks']):
        fields(task, TASK)
        for value in task.values():
            text(value)
        key = task['key']
        require(re.fullmatch('T[1-9][0-9]*', key) and key not in keys, 'Expected unique T1, T2, ...')
        keys.add(key)
        require(task['priority'] in ('P0', 'P1', 'P2', 'P3'), 'Expected P0 to P3')
        location(task['source'])
    roadmap = notes['roadmap']
    fields(roadmap, 'next later')
    strings(roadmap['next'])
    for step in array(roadmap['later']):
        fields(step, 'action reason source trigger')
        for value in step.values():
            text(value)


def attach(data, report, project, rules, codes):
    require(isinstance(report, dict) and report.get('format') == 'praxislint-report-1'
            and report.get('mode') in ('quick', 'standard', 'deep', 'full', 'exhaustive')
            and report.get('completion') in STATUS, 'Expected program --export')
    require(report.get('revision') == data['revision'] and report.get('digest') == data['digest'],
            'Different revision or catalog')
    for field, key, expected in (('rules', 'id', [r['id'] for r in rules]), ('areas', 'code', codes)):
        rows = array(report.get(field))
        require(all(isinstance(row, dict) for row in rows) and
                [row.get(key) for row in rows] == expected, 'Incomplete program ' + field)
    for name in ('checks', 'blockers', 'gaps', 'untouched', 'criticalRemaining', 'missingVerdicts'):
        array(report.get(name))
    require(isinstance(report.get('byKind'), dict), 'Missing program coverage')
    require(report['mode'] != 'exhaustive' or 'expected' in report,
            'Older Exhaustive export without object coverage. Use its original distribution')
    if report['completion'] in ('COMPLETE', 'COMPLETE_WITH_GAPS'):
        require(not any(report.get(k) for k in (
            'blockers', 'untouched', 'missingVerdicts', 'criticalRemaining', 'unavailable')),
            'Outstanding work in a completed program')
    if report['completion'] == 'COMPLETE':
        require(not any(report.get(k) for k in ('limitedEvidence', 'unconfirmed', 'gaps')),
                'Evidence gaps in a COMPLETE program')
    if 'expected' in report:
        expected = report['expected']
        require(isinstance(expected, dict) and isinstance(expected.get('counts'), dict)
                and type(expected.get('open')) is int and expected['open'] >= 0
                and isinstance(expected.get('objects'), list), 'Missing expected checks')
        require(not expected['open'] or report['completion'] in ('PAUSED', 'INCOMPLETE'),
                'Unstarted checks in a completed program')
    require('projectId' in report, 'Missing program projectId')
    if report['projectId'] is None:
        require(project is None, 'Cannot add a project after the audit')
    else:
        require(isinstance(project, dict) and project.get('id') == report['projectId'],
                'Supply the original --project for this program')
        # Let the existing review gate handle disputed claims, open questions and merges.
        try:
            data['backlog'] = backlog.build(report, project)
        except (AttributeError, KeyError, TypeError, IndexError) as exc:
            raise ValueError('Malformed program or project') from exc
    data.update(program=deepcopy(report), completion=report['completion'])


def build(notes, report=None, project=None):
    rules = pl.load()[2]
    codes = list(dict.fromkeys(r['id'].split('-')[0] for r in rules))
    validate_notes(notes, codes)
    data = deepcopy(notes)
    data.update(format=FORMAT, digest=pl.digest(), completion='SAMPLE',
                areas={code: notes['areas'].get(code, 'SKIPPED') for code in codes})
    for task in data['tasks']:
        task['readyForHandoff'] = False
    if report is not None:
        attach(data, report, project, rules, codes)
    else:
        require(project is None, 'Use --project only with --program')
    return data


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def sections(data):
    """All headings are local. All values, even identifiers, are untrusted data."""
    def label(ru, en):
        return en if data['lang'] == 'en' else ru

    def listing(values):
        return [('', v) for v in values] or [('', '—')]

    report = data.get('program')
    summary = [('', data['tldr']), (label('Сначала', 'First'), data['first']),
               (label('Статус', 'Status'), data['completion'])]
    if report:
        summary.extend((k, compact(report[k])) for k in ('blockers', 'limitedEvidence') if report.get(k))
    yield 'TLDR', summary
    yield label('Границы проверки', 'Scope'), [
        (label('Ревизия', 'Revision'), data['revision']),
        (label('Объект и цель', 'Purpose and scope'), data['scope']),
        (label('Ограничения', 'Limitations'), data['limits']),
        (label('Каталог', 'Catalog'), data['digest'])]
    yield label('Сохранить', 'Keep'), listing(data['keep'])
    yield label('Главные риски', 'Main risks'), listing(data['risks'])
    yield label('Направления в выборке', 'Sample by area'), list(data['areas'].items())
    yield label('Пробелы и следующие проверки', 'Gaps and next checks'), listing(data['gaps'])
    yield label('Предложения', 'Proposals'), [
        ('', label('Требуется независимая проверка. Решение остаётся за владельцем.',
                   'Independent review required. The owner decides whether to proceed.')),
        (label('Карточек', 'Cards'), str(len(data['tasks'])))]
    for task in data['tasks']:
        yield task['key'] + ' · ' + task['priority'], [
            (label('Объект', 'Target'), task['target']),
            (label('Требование', 'Basis'), task['basis']),
            (label('Источник', 'Source'), task['source']),
            (label('Причина', 'Cause'), task['cause']),
            (label('Последствие', 'Consequence'), task['consequence']),
            (label('Почему такой приоритет', 'Priority rationale'), task['reason']),
            (label('Изменение', 'Minimal change'), task['fix']),
            (label('Приёмка', 'Acceptance'), task['acceptance']),
            (label('Контроль', 'Counterexample'), task['counterexample'])]
    yield label('Сейчас', 'Now'), [('', data['first'])]
    yield label('Затем', 'Next'), listing(data['roadmap']['next'])
    later = []
    for step in data['roadmap']['later']:
        later.extend([(label('Действие', 'Action'), step['action']),
                      (label('Основание', 'Reason'), step['reason']),
                      (label('Источник', 'Source'), step['source']),
                      (label('Вернуться при условии', 'Revisit when'), step['trigger'])])
    yield label('Отложить', 'Later'), later or [('', '—')]
    if report:
        coverage = [(k, compact(report[k])) for k in (
            'mode', 'projectId', 'paths', 'started', 'queued', 'waiting', 'byKind',
            'untouched', 'unconfirmed', 'criticalRemaining', 'missingVerdicts',
            'unavailable', 'excluded') if k in report]
        coverage.append(('gaps', str(len(report['gaps']))))
        if 'expected' in report:
            coverage.extend(('expected.' + k, compact(report['expected'][k]))
                            for k in ('counts', 'open'))
        yield label('Покрытие программы', 'Program coverage'), coverage
    if 'backlog' in data:
        board = data['backlog']
        for item in board['items']:
            card = [('readyForHandoff', compact(item['readyForHandoff'])),
                    ('lane', item['lane']), ('decision', compact(item['decision']))]
            card.extend(('handoffBlockers', reason) for reason in item['handoffBlockers'])
            for observation in item['evidence']:
                card.extend((k, observation[k]) for k in (
                    'id', 'target', 'source', 'priority', 'cause', 'consequence', 'fix',
                    'acceptance', 'verification', 'counterexample') if k in observation)
            yield item['key'], card
        yield label('Открытые вопросы программы', 'Open program questions'), listing([
            row['id'] + ' · ' + row['nextCheck'] for row in board['questions']])


def appendices(data):
    # Keep even newly added types of gaps and evidence in the portable views.
    for name in ('program', 'backlog'):
        if name in data:
            yield name, json.dumps(data[name], ensure_ascii=False, allow_nan=False, indent=2)


def markdown(data):
    lines = ['# PraxisLint', '']
    for title, pairs in sections(data):
        lines.extend(['## ' + title, ''])
        for key, value in pairs:
            lines.append('- ' + ('**' + key + '** · ' if key else '') + backlog.literal(value))
        lines.append('')
    for name, raw in appendices(data):
        fence = '`' * max(3, 1 + max(map(len, re.findall('`+', raw)), default=0))
        lines.extend(['## ' + name, '', fence + 'json', raw, fence, ''])
    return '\n'.join(lines)


def html(data):
    body = list(sections(data))
    parts = [
        '<!doctype html><html lang="' + data['lang'] + '"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        '<title>PraxisLint</title><style>body{max-width:52rem;margin:auto;padding:1rem;'
        'font:1rem/1.55 system-ui;color:#152b39;overflow-wrap:anywhere}h2{font-size:1.25rem;'
        'border-top:1px solid #b8cccf;padding-top:1rem}a{color:#005c76}nav{display:flex;'
        'flex-wrap:wrap;gap:.35rem 1rem}p{margin:.5rem 0}b{color:#30576b}'
        'pre{white-space:pre-wrap}summary{cursor:pointer;padding:1rem 0}</style>',
        '<body><h1>PraxisLint</h1><nav>']
    parts.extend(f'<a href="#s{i}">{escape(title)}</a>' for i, (title, _) in enumerate(body))
    parts.append('</nav>')
    for i, (title, pairs) in enumerate(body):
        parts.append(f'<h2 id="s{i}">{escape(title)}</h2>')
        for key, value in pairs:
            heading = f'<b>{escape(key)}</b> · ' if key else ''
            parts.append(f'<p>{heading}{escape(value)}</p>')
    for name, raw in appendices(data):
        parts.append(f'<details><summary>{name} · JSON</summary><pre>{escape(raw)}</pre></details>')
    return ''.join(parts) + '</body></html>'


def configure(actions):
    cli = actions.add_parser('brief', help='Render engineering notes and optional program coverage')
    cli.add_argument('--program', type=Path, help='JSON from program --export')
    cli.add_argument('--project', type=Path, help='Original project JSON for that program')
    output = cli.add_mutually_exclusive_group()
    output.add_argument('--html', action='store_true')
    output.add_argument('--markdown', action='store_true')


def command(args):
    def read(path):
        if path is None:
            return None
        value = pl.strict_json(path.read_text(encoding='utf8'))
        require(isinstance(value, dict), 'Expected a JSON object')
        return value

    data = build(pl.strict_json(sys.stdin.read()), read(args.program), read(args.project))
    return html(data) if args.html else markdown(data) if args.markdown else data
