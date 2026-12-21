"""Build portable local planning artifacts from a projected audit report."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from html import escape
import re

from assessment import array, fields, require, strings, text
from discovery import fingerprint

FORMAT = 'praxislint-backlog-1'
STATES = {'accepted': 'Принято в работу', 'deferred': 'Отложено',
          'accepted-risk': 'Риск принят', 'rejected': 'Отклонено'}
LANES = {'review': 'Пересмотреть решение', 'accepted': STATES['accepted'],
         'proposed': 'Предложения для обсуждения', 'deferred': STATES['deferred'],
         'accepted-risk': STATES['accepted-risk'], 'rejected': STATES['rejected']}
DETAILS = 'cause consequence fix acceptance'


def key(value):
    require(re.fullmatch(r'B-[a-f0-9]{24}|I-[A-Za-z0-9][A-Za-z0-9._-]*', text(value))
            and value.strip() == value, 'Invalid backlog key')
    return value


def unique(rows, field='key'):
    by_key = {}
    for row in array(rows):
        require(isinstance(row, dict), 'Expected backlog object')
        name = key(row.get(field))
        require(name not in by_key, f'Duplicate backlog key {name}')
        by_key[name] = row
    return by_key


def validate_project(project):
    fields(project, 'id', 'stage constraints asOf signals evidence initiatives merges decisions links')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', text(project['id']))
            and project['id'] == project['id'].strip(), 'Expected stable ASCII project id')
    if 'stage' in project:
        text(project['stage'])
    if 'asOf' in project:
        require(date.fromisoformat(text(project['asOf'])).isoformat() == project['asOf'],
                'Expected asOf YYYY-MM-DD')
    for field in ('constraints', 'signals', 'evidence'):
        if field in project:
            require(strings(project[field]) == project[field], f'Invalid {field}')
    for name, item in unique(project.get('initiatives', [])).items():
        fields(item, 'key title source ' + DETAILS)
        require(name.startswith('I-'), 'Initiative keys start with I-')
        for value in item.values():
            text(value)

    members, aliases = set(), set()
    for name, group in unique(project.get('merges', []), 'into').items():
        fields(group, 'into from reason', 'review')
        if 'review' in group:
            text(group['review'])
        text(group['reason'])
        others = strings(group['from'])
        require(others and others == group['from'], 'Expected merge sources')
        require(name not in others and not members.intersection([name, *others]),
                'Use disjoint merges with a single canonical key')
        members.update([name, *map(key, others)])
        aliases.update(others)

    for name, decision in unique(project.get('decisions', [])).items():
        fields(decision, 'key status owner reason cost benefit horizon review triggers', 'due compensation')
        require(name not in aliases, 'Put the owner decision on the canonical key')
        for field, value in decision.items():
            if field != 'triggers':
                text(value)
        status = decision['status']
        require(status in STATES, 'Unknown decision')
        if status == 'accepted-risk':
            text(decision.get('compensation'))
        for field in ('due', 'review'):
            if field in decision:
                value = decision[field]
                require(date.fromisoformat(value).isoformat() == value, 'Expected YYYY-MM-DD')
        triggers = strings(decision['triggers'])
        require(triggers == decision['triggers'] and (triggers or status not in ('deferred', 'accepted-risk')),
                'Declare explicit review triggers')
    seen = set()
    for link in array(project.get('links', [])):
        fields(link, 'key ref')
        pair = (key(link['key']), text(link['ref']))
        require(pair not in seen, 'Duplicate backlog link')
        seen.add(pair)


def finding_key(project, row):
    # Inventory numbers, job keys, file line numbers and prose vary between audits.
    profile = row.get('profile', {})
    require(isinstance(profile, dict), 'Expected audit profile')
    entries = array(profile.get('entries', []))
    paths = []
    for entry in entries:
        require(isinstance(entry, dict) and isinstance(entry.get('source', ''), str),
                'Expected audit path')
        label = text(entry.get('label') or entry.get('path'))
        source = re.sub(r'(?::\d+|#/\d+)$', '', entry.get('source', ''))
        paths.append((text(entry.get('operation')), label, source))
    require(len(paths) == len(row['paths']), 'Expected audit path descriptions')
    identity = [project, row['scope'], row['target'], row['id'], sorted(paths)]
    if 'guarantee' in row:
        from guarantees import identity as guarantee_identity
        fields(row['guarantee'],'operation stage condition promise source checks')
        identity.append(guarantee_identity(row['guarantee']))
    elif 'aspect' in row:
        identity.append(text(row['aspect']))
    return 'B-' + fingerprint(identity)[:24]


def candidates(report, project):
    findings, items, questions = {}, {}, []
    for row in array(report.get('checks')):
        require(isinstance(row, dict), 'Expected audit check')
        for field in ('id', 'scope', 'target', 'status', 'category', 'source'):
            text(row.get(field))
        strings(row.get('paths'))
        if 'verification' in row:
            text(row.get('decision'))
            text(row['verification'])
        status, kind = row['status'], row['category']
        if status in ('UNKNOWN', 'PARTIAL'):
            require(kind == 'question' and not set(DETAILS.split() + ['priority']).intersection(row),
                    'Expected audit question')
            text(row.get('nextCheck'))
            questions.append(row)
            continue
        if (status == 'PASS' and kind in ('observation', 'strength')) or (status == 'N/A' and kind == 'excluded'):
            continue
        require((status == 'FAIL' and kind in ('risk', 'defect', 'recommendation'))
                or (status == 'PASS' and kind == 'opportunity'), 'Unexpected audit category')
        for field in DETAILS.split():
            text(row.get(field))
        priority = row.get('priority')
        require(priority in ('P0', 'P1', 'P2', 'P3'), 'Invalid priority')
        require(kind != 'opportunity' or priority == 'P3', 'Expected P3 for opportunity')
        require(kind != 'recommendation' or priority in ('P2', 'P3'), 'Expected P2/P3 for recommendation')
        if priority in ('P0', 'P1') or kind in ('recommendation', 'opportunity'):
            require(row.get('decision') == 'confirmed', 'Use a projected audit export')
            text(row.get('verification'))
        require(row.get('decision', '') in ('', 'confirmed') and 'heldBy' not in row,
                'Unverified action')
        name = finding_key(project['id'], row)
        # An independent trace may confirm the same finding. Keep both sources.
        effect = tuple(text(row[k]) for k in ('category', 'cause', 'consequence'))
        findings.setdefault(name, {}).setdefault(effect, []).append(row)
    for anchor, variants in findings.items():
        for effect, checks in variants.items():
            name = anchor if len(variants) == 1 else 'B-' + fingerprint([anchor, effect])[:24]
            require(name not in items, 'Ambiguous finding key')
            items[name] = checks
    for row in project.get('initiatives', []):
        items[row['key']] = [dict(row, category='initiative')]
    return items, questions


def review_reasons(decision, project):
    reasons = []
    if decision:
        if not project.get('asOf'):
            reasons.append('Для проверки срока нужна дата asOf')
        elif decision['review'] <= project['asOf']:
            reasons.append('Наступила дата пересмотра')
        for signal in decision['triggers']:
            if signal in project.get('signals', []):
                reasons.append('Сработало условие · ' + signal)
    return reasons


def previous_items(previous, project_id):
    if previous is None:
        return {}
    require(isinstance(previous, dict) and previous.get('format') == FORMAT
            and previous.get('project') == project_id, 'Expected a previous backlog for this project')
    text(previous.get('revision'))
    text(previous.get('digest'))
    old = unique(previous.get('items'))
    for item in old.values():
        text(item.get('title'))
        text(item.get('content'))
        if item.get('decision'):
            text(item.get('decisionContent'))
    return old


def build(report, project, previous=None):
    """Pure projection. Only the current project supplies decisions and links."""
    validate_project(project)
    require(isinstance(report, dict), 'Expected audit export')
    project_id = project['id']
    require(report.get('format', 'praxislint-report-1') == 'praxislint-report-1',
            'Expected audit or program report')
    require(report.get('projectId') in (None, project_id), 'Wrong project')
    old = previous_items(previous, project_id)
    current, questions = candidates(report, project)
    scenario=report.get('scenarioCoverage',{})
    require(isinstance(scenario,dict),'Invalid scenario coverage')
    operations={}
    for flow in array(scenario.get('flows',[])):
        require(isinstance(flow,dict),'Expected a business operation')
        operations[text(flow.get('id'))]=flow
    for result in array(scenario.get('results',[])):
        require(isinstance(result,dict),'Expected a scenario result')
        missing=strings(result.get('unlinked',[]))
        if 'nextCheck' not in result and not missing:
            continue
        flow_id=text(result.get('flow'))
        require(flow_id in operations,'Invalid open scenario')
        flow=operations[flow_id]
        paths=strings(result.get('paths',flow.get('paths')))
        require(paths and set(paths)<=set(strings(flow.get('paths'))),'Invalid scenario paths')
        if missing:
            require(set(missing)<=set(paths) and result.get('open') is True
                    and result.get('refs') and 'nextCheck' not in result,
                    'Invalid missing scenario links')
            paths=missing
            action='Сверить в коде недостающие входы и связать проверки со сценарием. '+text(result.get('question'))
        else:
            require(result.get('status')=='UNKNOWN' and not result.get('refs'),'Invalid open scenario')
            action=text(result['nextCheck'])
        label='scenario/'+text(result.get('case'))
        questions.append(dict(id=label,key=flow_id+'/'+label,flow=flow_id,scope='operation',
                              category='question',target=text(flow.get('name')),status='UNKNOWN',
                              paths=paths,source=text(result.get('source')),nextCheck=action))
    decisions = unique(project.get('decisions', []))
    groups = unique(project.get('merges', []), 'into')
    aliases = {name: target for target, group in groups.items() for name in group['from']}
    links = {}
    for link in project.get('links', []):
        links.setdefault(link['key'], []).append(link['ref'])

    # Apply only fully matched merges. An omitted path must not transfer an owner
    # decision to the remaining reports under a different scope.
    unresolved = sorted((set(groups) | set(aliases) | set(links) | set(decisions)) - current.keys())
    active = {name: group for name, group in groups.items()
              if name in current and all(k in current for k in group['from'])}
    items = []
    for name in sorted(current):
        target = aliases.get(name, name)
        if name != target and target in active:
            continue
        group = active.get(name)
        members = [name, *sorted(group['from'])] if group else [name]
        evidence = [dict(row, backlogKey=k) for k in members for row in current[k]]
        priority = min((e['priority'] for e in evidence if 'priority' in e), default=None)
        decision = decisions.get(name)
        reasons = review_reasons(decision, project)
        if group and group.get('review'):
            reasons.append(group['review'])
        if target in groups and target not in active:
            reasons.append('Не все ключи для объединения найдены')
        dimensions = ('backlogKey category priority title ' + DETAILS).split()
        content = fingerprint(sorted({fingerprint([e.get(f) for f in dimensions]) for e in evidence}))
        before = old.get(name)
        decision_content = content if decision else None
        if previous and not before and decision:
            # Keep the need for owner review across repeated identical exports.
            decision_content = 'unmatched'
        # An intervening report can omit the decision while retaining the finding.
        # Carry only its prior binding, never an active authorization.
        binding = (before or {}).get('lastDecision')
        if before and before.get('decision'):
            binding = dict(key=fingerprint(before['decision']), content=before['decisionContent'])
        if binding is not None:
            fields(binding,'key content')
            text(binding['key'])
            text(binding['content'])
        if decision:
            if binding and binding['key']==fingerprint(decision):
                decision_content=binding['content']
            binding=dict(key=fingerprint(decision),content=decision_content)
        if decision and decision_content == 'unmatched':
            reasons.append('В прошлом срезе задача отсутствовала. Сверьте решение владельца')
        elif decision and decision_content != content:
            reasons.append('Изменилось содержание задачи')
        lane = decision['status'] if decision else 'proposed'
        if reasons:
            lane = 'review'
        item = dict(key=name, title=evidence[0]['title'] if name.startswith('I-') else evidence[0]['cause'],
                    priority=priority, content=content, evidence=evidence, merge=group,
                    links=[ref for member in members for ref in links.get(member, [])],
                    decision=decision, decisionContent=decision_content, lastDecision=binding, lane=lane, reviewReasons=reasons)
        if not before:
            item['change'] = 'new' if previous else 'baseline'
        else:
            compared = ('content', 'merge', 'decision', 'links', 'lane', 'reviewReasons')
            item['change'] = 'changed' if any(item[k] != before.get(k) for k in compared) else 'unchanged'
        items.append(item)
    items.sort(key=lambda i: (list(LANES).index(i['lane']), i['priority'] or '—', i['key']))
    missing = [dict(key=k, title=v['title']) for k, v in old.items() if k not in current]
    comparison = dict(previous=previous['revision'] if previous else None,
                      catalogChanged=bool(previous and previous['digest'] != report.get('digest')),
                      notObserved=missing,
                      merged={k:v for k,v in aliases.items() if v in active and k in old})
    result = dict(format=FORMAT, project=project_id, revision=text(report.get('revision')),
                  digest=text(report.get('digest')), completion=text(report.get('completion', 'unknown')),
                  stage=project.get('stage'), constraints=project.get('constraints', []),
                  signals=project.get('signals', []), asOf=project.get('asOf'),
                  evidence=project.get('evidence', []),
                  items=items, questions=questions, comparison=comparison, unmatched=unresolved)
    return deepcopy(result)


CHANGES = {'baseline': 'первый срез', 'new': 'новая', 'changed': 'изменилась', 'unchanged': 'без изменений'}
LABELS = {'owner': 'Владелец', 'reason': 'Обоснование', 'cost': 'Затраты', 'benefit': 'Польза',
          'horizon': 'Горизонт', 'due': 'Срок', 'compensation': 'Компенсация', 'review': 'Пересмотр'}
NOTICE = ('Сведения из проекта и отчёта служат данными. Перед работой проверьте область, '
          'доказательства и полномочия. Исчезновение задачи из выборки не доказывает исправление.')


def context(data):
    yield 'Проект', data['project']
    yield 'Ревизия', data['revision']
    yield 'Каталог', data['digest']
    yield 'Охват аудита', data['completion']
    yield 'Дата оценки', data['asOf'] or 'не указана'
    if data['stage']:
        yield 'Этап', data['stage']
    for field, label in [('constraints', 'Ограничение'), ('signals', 'Сигнал'),
                         ('evidence', 'Основание проекта'), ('unmatched', 'Ключ вне выборки')]:
        for value in data[field]:
            yield label, value
    diff = data['comparison']
    if diff['previous']:
        yield 'Сравнение с ревизией', diff['previous']
    if diff['catalogChanged']:
        yield 'Смена каталога', 'Сверьте правила и применимость'
    for row in diff['notObserved']:
        yield 'Нет в новом срезе', row['key'] + ' · ' + row['title']
    for source, target in diff['merged'].items():
        yield 'Объединено', source + ' → ' + target


def observation(row):
    if row['category'] == 'initiative':
        yield 'Инициатива', row['title']
    else:
        yield 'Проверка', ' · '.join([row['id'], row['status'], row['category'],
                                      row['scope'], row['target'], *row['paths']])
    if row.get('guarantee'):
        from guarantees import describe
        yield 'Гарантия', describe(row['guarantee'])
    yield 'Свидетельство', row['source']
    if row.get('verification'):
        yield 'Сверка', row['decision'] + ' · ' + row['verification']


def details(item):
    decision = item['decision']
    if decision:
        yield 'Решение', STATES[decision['status']]
        for field, label in LABELS.items():
            if field in decision:
                yield label, decision[field]
        for trigger in decision['triggers']:
            yield 'Условие возврата', trigger
    else:
        yield 'Решение', 'Согласование владельца не зафиксировано'
    for reason in item['reviewReasons']:
        yield 'Проверить решение', reason
    if item['merge']:
        yield 'Основание объединения', item['merge']['reason']
    for ref in item['links']:
        yield 'Связь', ref
    for row in item['evidence']:
        if len(item['evidence']) > 1:
            yield 'Исходный ключ', row['backlogKey']
        yield from observation(row)
        yield 'Причина', row['cause']
        yield 'Последствие', row['consequence']
        yield 'Предложение', row['fix']
        yield 'Приёмка', row['acceptance']


def sections(data):
    for lane, title in LANES.items():
        items = [item for item in data['items'] if item['lane'] == lane]
        if items:
            cards = []
            for item in items:
                heading = ' · '.join(filter(None, [item['priority'], item['key'], CHANGES[item['change']]]))
                cards.append((heading, item['title'], details(item)))
            yield title, cards
    if data['questions']:
        yield 'Требуют проверки', [(row['status'], row['nextCheck'], observation(row))
                                   for row in data['questions']]


def literal(value):
    """One Markdown code span even for multiline input containing backticks."""
    fence = '`' * (1 + max(map(len, re.findall(r'`+', value)), default=0))
    return fence + ' ' + ' '.join(value.splitlines()) + ' ' + fence


def brief(data):
    """Stable item index for a small context. Keep the full evidence in JSON."""
    lines=['# PraxisLint · краткая передача', '', NOTICE, '',
           'Используйте items из сопутствующего JSON по точному key. Перед переносом сверьте '
           'evidence, решение владельца, связи, приёмку и совпадения в трекере. '
           'Вопросы не включайте в задачи исправления.', '']
    lines.extend(f'- **{k}** · {literal(v)}' for k,v in context(data))
    lines.append(f"- Предложений и инициатив · {len(data['items'])}")
    for lane,title in LANES.items():
        cards=[i for i in data['items'] if i['lane']==lane]
        if cards:
            lines.extend(['', f'## {title} · {len(cards)}', ''])
        for item in cards:
            label=' · '.join(filter(None,[item['priority'],item['key'],CHANGES[item['change']]]))
            lines.append(f"- {label} · {literal(item['title'])}")
            for reason in item['reviewReasons']:
                lines.append(f"  - {literal(reason)}")
    counts=Counter(r['id'] for r in data['questions'])
    if counts:
        lines.extend(['', f"## Вопросы по правилам · {len(data['questions'])}", '',
                      'Смотрите questions в JSON по полю id. Один ID может относиться к разным объектам.', ''])
        lines.extend(f'- {literal(k)} · {n}' for k,n in counts.most_common())
    return '\n'.join(lines)+'\n'


def markdown(data):
    lines = ['# Бэклог PraxisLint', '', NOTICE, '']
    lines.extend(f'- **{k}** · {literal(v)}' for k, v in context(data))
    lines.append(f"- Задач и инициатив · {len(data['items'])}. Вопросов · {len(data['questions'])}.")
    for title, cards in sections(data):
        lines.extend(['', f'## {title} · {len(cards)}'])
        for heading, name, rows in cards:
            lines.extend(['', '### ' + heading, '', literal(name), ''])
            lines.extend(f'- **{k}** · {literal(v)}' for k, v in rows)
    return '\n'.join(lines) + '\n'


def html(data):
    from audit_view import HEAD

    def listing(rows):
        return ''.join(f'<div class="rule"><b>{label}</b><span>{escape(value)}</span></div>'
                       for label, value in rows)

    groups = list(sections(data))
    counts=Counter(i['lane'] for i in data['items'])
    changes=Counter(i['change'] for i in data['items'])
    metrics=[(len(data['items']),'Задачи и инициативы'),(counts['review'],'На пересмотр'),
             (counts['deferred'],'Отложено'),(len(data['questions']),'Открытые вопросы')]
    page = [HEAD.replace('Углублённый аудит', 'Дорожная карта'),
            '<header><b>PraxisLint · TL;DR</b><h1>Дорожная карта · ' + escape(data['project']) + '</h1>',
            '<p>Охват · '+escape(data['completion'])+'</p>',
            '<div class="metrics">' + ''.join(f'<div><b>{n}</b>{label}</div>' for n,label in metrics)+'</div>']
    if data['comparison']['previous']:
        page.append(f'<p>Новых · {changes["new"]} · Изменилось · {changes["changed"]} · '
                    f'Без изменений · {changes["unchanged"]} · Вне выборки · '
                    f'{len(data["comparison"]["notObserved"])}</p>')
    page.append('<nav>')
    for n, (title, cards) in enumerate(groups):
        page.append(f'<a href="#s{n}">{title} · {len(cards)}</a>')
    page += ['</nav></header>', f'<p class="notice">{NOTICE}</p>',
             '<article>' + listing(context(data)) + '</article>']
    for n, (title, cards) in enumerate(groups):
        page.append(f'<h2 id="s{n}">{title} · {len(cards)}</h2>')
        if cards[0][0] in ('UNKNOWN','PARTIAL'):
            by_rule=defaultdict(list)
            for row in data['questions']:
                by_rule[row['id']].append(row)
            for rule,group in sorted(by_rule.items(),key=lambda pair:-len(pair[1])):
                page.append(f'<details class="block"><summary>{escape(rule)} · {len(group)}</summary>')
                for row in group:
                    page.append(f'<details class="row"><summary>{escape(row["status"])} · '
                                f'{escape(row["target"])}</summary><p>{escape(row["nextCheck"])}</p>'
                                f'{listing(observation(row))}</details>')
                page.append('</details>')
        else:
            for heading, name, rows in cards:
                page.append(f'<article class="action"><span class="tag">{escape(heading)}</span>'
                            f'<h3>{escape(name)}</h3>{listing(rows)}</article>')
        page.append('<a href="#top">К сводке ↑</a>')
    page.append('</body></html>')
    return ''.join(page)
