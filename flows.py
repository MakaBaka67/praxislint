"""Evidence-bound business operations and failure scenarios over a frozen map."""
from collections import Counter, defaultdict
from copy import deepcopy
from html import escape
import re

import audit
from assessment import array, fields, require, strings, text
from discovery import fingerprint

FORMAT = 'praxislint-flows-1'
TRAITS = ('effect','remote','retry','concurrent','queue','stream','durable','destructive',
          'batch','handoff','artifact','scheduled')
# Scenario names describe questions, never a finding or its expected answer.
CASES = (
    ('interruption', (), 'Прерви мысленно один шаг. Как различить успех, отказ и неизвестный итог?'),
    ('lost-result', ('effect','retry'), 'Результат потерян после исполнения. Что произойдёт при повторе?'),
    ('partial', ('durable','batch','destructive'), 'Как восстановиться после частичной записи или прерывания серии?'),
    ('dependency', ('remote',), 'Разбери зависание или некорректный ответ зависимости на границе обмена.'),
    ('overlap', ('concurrent','scheduled'), 'Могут ли два исполнителя завершиться в обратном порядке? Что сохранится?'),
    ('delivery', ('queue','handoff'), 'Один участник завершил работу, следующий не подтвердил приём. Кто продолжит?'),
    ('stream-end', ('stream',), 'Что увидят обе стороны при обрыве или неполном завершении потока?'),
    ('readback', ('artifact',), 'Может ли следующий шаг прочитать и проверить результат предыдущего на границе объёма?'),
)


def scenarios(flow):
    traits=set(flow['traits'])
    return [dict(id=key,question=question) for key,when,question in CASES
            if not when or traits.intersection(when)]


def resource(path):
    """Suggest families within a registration site. Do not infer a workflow."""
    label=path.get('label',path['operation'])
    if path.get('surface')=='http':
        parts=label.split(maxsplit=1)
        if len(parts)==2 and parts[1].startswith('/'):
            tokens=[s for s in parts[1].split('/') if s and not re.fullmatch(r'v[0-9]+',s)]
            if tokens:
                return '/'+tokens[0]
    return label


def validate(flow,paths):
    fields(flow,'id name paths effect source risk reason stages traits')
    for k in ('name','effect','source','reason'):
        text(flow[k])
    require(isinstance(flow['id'],str) and re.fullmatch('[a-z][a-z0-9-]{0,62}',flow['id']),
            'Use a stable lowercase operation id')
    require(flow['risk'] in ('high','medium','low'),'Supply a justified risk')
    keys=strings(flow['paths'])
    require(keys and keys==flow['paths'] and set(keys)<=set(paths),'Unknown or empty operation paths')
    traits=strings(flow['traits'])
    require(traits==flow['traits'] and set(traits)<=set(TRAITS),'Unsupported operation trait')
    require(len(array(flow['stages']))>=2,'Identify the entry and the final observable stage')
    for stage in flow['stages']:
        fields(stage,'name source')
        text(stage['source'])
    strings([s['name'] for s in flow['stages']])


def compile_map(plan,selected):
    require(isinstance(plan,dict) and isinstance(plan.get('audit'),dict),'Expected an operation map')
    clean=deepcopy(plan)
    if 'budget' in clean:
        cap=clean.pop('budget')
        require(type(cap) is int and cap>=0,'Invalid map budget')
    audit.start(clean,0,1)
    paths=audit.mapped_paths(plan)
    grouped=defaultdict(list)
    owners=defaultdict(list)
    for flow in array(selected):
        validate(flow,paths)
        for k in flow['paths']:
            owners[k].append(flow['id'])
    strings([f['id'] for f in selected])
    for k,path in paths.items():
        grouped[path['component'],path['operation'],resource(path)].append(k)
    candidates=[dict(component=component,operation=operation,resource=name,paths=keys)
                for (component,operation,name),keys in grouped.items()]
    entries=[dict(key=k,label=p.get('label',p['path']),source=p.get('source',''),
                  operations=owners[k]) for k,p in paths.items()]
    return dict(format=FORMAT,revision=plan['audit']['revision'],mapDigest=fingerprint(clean),
                candidates=candidates,entries=entries,flows=deepcopy(selected),
                unassigned=[k for k in paths if not owners[k]],
                shared=[k for k in paths if len(owners[k])>1],
                scenarios=sum(len(scenarios(f)) for f in selected))


def assignments(plan,document,size):
    require(isinstance(document,dict) and document.get('flows'),'Confirm at least one business operation')
    expected=compile_map(plan,document['flows'])
    require(fingerprint(document)==fingerprint(expected),'Wrong map or stale business operation index')
    paths=audit.mapped_paths(plan)
    for flow in sorted(expected['flows'],key=lambda f:('high','medium','low').index(f['risk'])):
        require(len(flow['paths'])<=size,'Review the scope or increase --batch-size for this operation')
        yield dict(role='trace',intent='scenario',flow=flow,scenarios=scenarios(flow),
                   paths=[paths[k] for k in flow['paths']])


def validate_results(job,reply,rows):
    """Tie every scenario to specific checks or an explicit evidence gap."""
    require(job['role']=='trace' and job.get('intent')=='scenario','Unexpected scenario answer')
    keys={p['key'] for p in job['paths']}
    validate(job['flow'],keys)
    require(keys==set(job['flow']['paths']) and job['scenarios']==scenarios(job['flow']),
            'Inconsistent scenario assignment')
    expected={c['id'] for c in job['scenarios']}
    refs={(p,r['id']):r for r in rows for p in r['paths']}
    for result in array(reply.get('results')):
        fields(result,'case source','checks fault persisted observed recovery counterexample nextCheck')
        key=text(result['case'])
        require(key==result['case'] and key in expected,'Unknown or duplicate scenario')
        expected.remove(key)
        text(result['source'])
        if 'nextCheck' in result:
            fields(result,'case source nextCheck')
            text(result['nextCheck'])
            continue
        for name in ('fault','persisted','observed','recovery','counterexample'):
            text(result.get(name))
        linked=set()
        for link in array(result.get('checks')):
            fields(link,'path id')
            pair=(text(link['path']),text(link['id']))
            require(pair==(link['path'],link['id']) and pair in refs and pair not in linked
                    and refs[pair]['status']!='N/A','Invalid scenario check reference')
            linked.add(pair)
        require(linked,'Provide a check or a concrete nextCheck')
    require(not expected,'Every assigned scenario needs a result or a specific evidence gap')


def coverage(state,report):
    """Compute outcomes after projection, including any rejected or disputed checks."""
    document=state['flows']
    refs={(r['key'].split('.')[0],k,r['id']):r for r in report['checks'] for k in r['paths']}
    answers={}
    traced=set()
    for item in state['history']:
        job,reply=item['job'],item['reply']
        if job.get('intent')!='scenario':
            continue
        for s in reply.get('subjects',[]):
            if s['scope']=='operation' and any(c['status']!='N/A' for c in s['checks']):
                traced.update((job['flow']['id'],k) for k in s['paths'])
        for row in reply.get('results',[]):
            checks=[refs['F'+str(job['number']),v['path'],v['id']] for v in row.get('checks',[])]
            outcomes={r['status'] for r in checks if r['scope']=='operation'}
            linked={k for r in checks if r['scope']=='operation' for k in r['paths']}
            missing=[k for k in job['flow']['paths'] if k not in linked] if checks else []
            if missing:
                outcomes.add('UNKNOWN')
            if any(r['scope']!='operation' and r['status']!='PASS' for r in checks):
                outcomes.add('UNKNOWN')
            status=('FAIL' if 'FAIL' in outcomes else 'PASS' if outcomes=={'PASS'}
                    else 'PARTIAL' if 'PARTIAL' in outcomes or 'PASS' in outcomes else 'UNKNOWN')
            answers[job['flow']['id'],row['case']]=dict(row,status=status,unlinked=missing,
                    open=not outcomes or bool(outcomes-{'PASS','FAIL'}),refs=[r['key'] for r in checks])
    results=[]
    untraced=[]
    for flow in document['flows']:
        missing=[k for k in flow['paths'] if (flow['id'],k) not in traced]
        untraced.extend(dict(flow=flow['id'],path=k) for k in missing)
        for case in scenarios(flow):
            result=answers.get((flow['id'],case['id']),dict(status='SKIPPED',open=True,refs=[]))
            if missing and result['status'] not in ('UNKNOWN','SKIPPED'):
                result=dict(result,status='FAIL' if result['status']=='FAIL' else 'PARTIAL',open=True)
            results.append(dict(result,flow=flow['id'],case=case['id'],question=case['question']))
    counts=Counter(r['status'] for r in results)
    return dict(results=results,untraced=untraced,counts=dict(counts),total=len(results),open=sum(r['open'] for r in results),
                flows=document['flows'],unassigned=document['unassigned'],shared=document['shared'])


def section(data):
    grouped=defaultdict(list)
    for r in data.get('results',[]):
        grouped[r['flow']].append(r)
    html=['<h2 id="scenarios">Бизнес-операции и сценарии отказа</h2>']
    html.append(f'<p>Операций · {len(data["flows"])} · Входов вне выбранных операций · '
                f'{len(data["unassigned"])} · Общих входов · {len(data["shared"])}</p>')
    if 'total' in data:
        html.append(f'<p>Сценариев · {data["total"]} · Незакрытых · {data["open"]}</p>')
    for flow in data['flows']:
        html.append(f'<article><span class="tag">{escape(flow["risk"])}</span>'
                    f'<h3>{escape(flow["name"])}</h3><p>{escape(flow["effect"])}</p>'
                    f'<p>{escape(flow["reason"])}</p><small>{escape(flow["source"])}</small>'
                    f'<p>Входы · {escape(", ".join(flow["paths"]))}</p><ol>')
        for stage in flow['stages']:
            html.append(f'<li>{escape(stage["name"])} · <small>{escape(stage["source"])}</small></li>')
        html.append('</ol>')
        missed=[v['path'] for v in data.get('untraced',[]) if v['flow']==flow['id']]
        if missed:
            html.append('<p class="notice">Без проверки операции · '+escape(', '.join(missed))+'</p>')
        if 'results' not in data:
            html.extend('<p>'+escape(c['question'])+'</p>' for c in scenarios(flow))
        for r in grouped[flow['id']]:
            label=r['status']+(' · есть вопросы' if r['status']=='FAIL' and r['open'] else '')
            html.append(f'<details class="row"><summary>{escape(label)} · {escape(r["question"])}</summary>')
            for field,title in [('fault','Отказ'),('persisted','Состояние'),('observed','Результат'),
                                ('recovery','Восстановление'),('counterexample','Контрпример'),
                                ('source','Основание'),('nextCheck','Что выяснить')]:
                if field in r:
                    html.append(f'<p><b>{title}</b> · {escape(r[field])}</p>')
            if r.get('unlinked'):
                html.append('<p>Без связанной проверки · '+escape(', '.join(r['unlinked']))+'</p>')
            html.append('<small>'+escape(', '.join(r['refs']))+'</small></details>')
        html.append('</article>')
    return ''.join(html)


def html(document):
    from audit_view import HEAD
    body=[HEAD.replace('Углублённый аудит','Карта операций'),'<header><b>PraxisLint · Карта операций</b>',
          f'<h1>{len(document["entries"])} входов · {document["scenarios"]} сценариев</h1>',
          '<p>'+escape(document['revision'])+'</p></header>',section(document),
          '<h2>Кандидаты по месту регистрации и ресурсу</h2>',
          '<p>Группировка служит ориентиром. Подтвердите результат и связи по коду и контрактам.</p>']
    by_key={e['key']:e for e in document['entries']}
    for group in document['candidates']:
        body.append('<details class="block"><summary>'+escape(group['resource'])+' · '+
                    escape(group['component'])+f' · {len(group["paths"])}</summary>')
        for key in group['paths']:
            entry=by_key[key]
            body.append('<p>'+escape(' · '.join([key,entry['label'],entry['source'],
                        ', '.join(entry['operations']) or 'Вне выборки']))+'</p>')
        body.append('</details>')
    return ''.join(body)+'</body></html>'
