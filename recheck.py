"""One evidence-directed sweep after discovery. Missing answers are never passes."""
from collections import defaultdict
from html import escape

import depth
from assessment import array, fields, require, text
from discovery import fingerprint


def requests(state, rows, profiles):
    result={}
    def add(**spec):
        key='Q-'+fingerprint(spec)[:20]
        result[key]=dict(key=key,**spec)
    # A missing attachment is a prompt to look for evidence, not a deficiency.
    for flow in state.get('flows',{}).get('flows',[]):
        if 'evidence' not in flow:
            continue
        attached={r['kind'] for r in flow['evidence']}
        for kind in ('docs','test'):
            if kind not in attached:
                add(kind=kind,path=flow['paths'][0],flow=flow['id'],paths=flow['paths'],
                    promise=flow['name'],source=flow['source'])
    # Narrow only unresolved, actually attempted operation checks. Never infer
    # facts for a sibling entry, different target or the whole repository.
    questions={(k,r['target'],r['id']) for r in rows if r['scope']=='operation'
               and r['status'] in ('PARTIAL','UNKNOWN') for k in r['paths']}
    for (scope,target,paths),levels in profiles:
        if scope!='operation' or not paths:
            continue
        path=paths[0]
        for rule,level in levels.items():
            if (path,target,rule) not in questions or level['ceiling'] not in ('must','should'):
                continue
            for fact in level['unknown']:
                add(kind='fact',path=path,fact=fact,target=target,rule=rule)
    return result


def validate(job,reply,bounds):
    if 'clarifications' not in reply:
        return
    require(job.get('intent')=='follow-up' and job['role']=='trace' and job.get('recheck'),
            'Clarifications require an assigned follow-up')
    pending={q['key']:q for q in job['recheck']}
    for row in array(reply['clarifications']):
        fields(row,'key status note','at')
        key=text(row['key'])
        require(key==row['key'] and key in pending,'Unexpected clarification')
        question=pending.pop(key)
        status=row['status']
        text(row['note'])
        require(status in ('verified','excluded','unknown'),'Invalid clarification status')
        if status!='unknown' or 'at' in row:
            depth.location(row.get('at'),bounds)
        if question['kind']=='fact' and status!='unknown':
            require(status=='verified' and any(
                isinstance(s,dict) and s.get('scope')=='operation' and s.get('target')==question['target']
                and question['path'] in array(s.get('paths',[])) and isinstance(s.get('facts'),dict)
                and type(s['facts'].get(question['fact'])) is bool
                and any(isinstance(c,dict) and c.get('id')==question['rule']
                        for c in array(s.get('checks'))) for s in array(reply.get('subjects'))),
                'Restate the scoped fact and reassess the affected check')


def coverage(state,rows,profiles):
    questions=requests(state,rows,profiles)
    answers=defaultdict(list)
    for record in state['history']:
        for reply in record['reply'].get('clarifications',[]):
            answers[reply['key']].append(reply)
    pending=[]
    for key,q in questions.items():
        history=answers[key]
        q['history']=history
        q['status']=history[-1]['status'] if history else 'unanswered'
        if q['status'] in ('unanswered','unknown'):
            pending.append(key)
    return dict(questions=list(questions.values()),open=pending)


def jobs(state,report,paths,coverage):
    """Batch by entry. Include unresolved promises even after blind retries."""
    todo=defaultdict(list)
    for key in report['invariantCoverage']['open']+report['untouched']:
        todo[key]
    pending=set(coverage['open'])
    for q in coverage['questions']:
        if q['key'] in pending:
            todo[q['path']].append({k:v for k,v in q.items() if k not in ('history','status')})
    ordered=sorted(todo,key=lambda k:k not in state['critical'])
    for i in range(0,len(ordered),state['batchSize']):
        group=ordered[i:i+state['batchSize']]
        yield dict(role='trace',intent='follow-up',paths=[paths[k] for k in group],
                   recheck=[q for k in group for q in todo[k]])


def section(data):
    labels={'docs':'Документы','test':'Тесты','fact':'Факт профиля'}
    rows=['<details class="block"><summary>Дополнительная сверка · открыто '
          f'{len(data["open"])} из {len(data["questions"])}</summary>']
    for q in data['questions']:
        title=q['promise'] if 'promise' in q else ' · '.join((q['target'],q['rule'],q['fact']))
        rows.append('<p><b>'+labels[q['kind']]+'</b> · '+escape(q['path'])+' · '+
                    escape(title)+' · '+escape(q['status'])+'</p>')
        for a in q['history']:
            rows.append('<p>'+escape(a.get('at',''))+' · '+escape(a['note'])+'</p>')
    return ''.join(rows)+'</details>'
