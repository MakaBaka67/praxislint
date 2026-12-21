"""Replay contract amendments against an immutable audit and its original verdicts."""
from collections import Counter
from copy import deepcopy
from pathlib import Path

import audit
import depth
from assessment import array, fields, require, text
from discovery import fingerprint

FORMAT = 'praxislint-revision-1'


def indexed(replies):
    result = {}
    for reply in array(replies):
        require(isinstance(reply, dict), 'Expected an amendment response')
        key = text(reply.get('key'))
        require(key == reply['key'] and key not in result, 'Invalid or duplicate amendment key')
        result[key] = reply
    return result


def identity(name):
    require(text(name) == name, 'Use a canonical participant ID')
    return name.casefold()


def check_review(job, response, editor, original):
    """Use the same five tests and counterexample policy as the first verification."""
    fields(response, 'key token reviewer independent decision source', 'quality counterexample rootCause')
    require(response['token'] == job['token'], 'Stale review')
    require(response['independent'] is True and identity(response['reviewer']) != identity(editor),
            'A separate reviewer must attest independence')
    verdict = {k:v for k,v in response.items() if k not in ('token','reviewer','independent')}
    claim = job['claim']
    verify = dict(role='verify',number=1,claims=[claim],token=job['token'])
    audit.accept(dict(jobs=[verify],history=[]),dict(token=job['token'],verdicts=[verdict]))
    if 'rootCause' in original:
        require(verdict.get('rootCause',original['rootCause']) == original['rootCause'],
                'Reconcile a different root cause separately')
        verdict['rootCause'] = original['rootCause']
    return verdict


def step(context, rows, decisions, checks, bounds, edits, reviews, profile=None):
    """Project a single editorial round. Inputs other than responses come from the coordinator."""
    pending, judgments = indexed(edits), indexed(reviews)
    raw = {r['key']:r for r in rows}
    records, jobs = {}, []
    for check in checks:
        if not check.get('revisionNeeds'):
            continue
        key = check['key']
        record = records[key] = dict(key=key, stage='manual')
        if (check['revisionNeeds'] != ['rule'] or not check['id'].startswith('project/')
                or 'heldBy' in check or check.get('relatedChecks')):
            continue
        claim, first = raw[key], decisions[key]
        record.update(stage='edit',originalBasis=claim['basis'],originalReview=first)
        editor_job = dict(role='edit',revision=context['revision'],claim=claim,objection=first)
        if profile:
            editor_job['profile'] = profile
        editor_job['token'] = fingerprint([FORMAT,context,editor_job])
        edit = pending.pop(key,None)
        if edit is None:
            jobs.append(editor_job)
            continue
        fields(edit,'key token editor','basis nextCheck')
        identity(edit['editor'])
        require(edit['token']==editor_job['token'], 'Stale amendment')
        record['edit'] = edit
        if 'nextCheck' in edit:
            require('basis' not in edit,'Choose an amendment or an open question')
            text(edit['nextCheck'])
            record['stage'] = 'question'
            continue
        basis = edit.get('basis')
        fields(basis,'promise at')
        require(text(basis['promise'])==basis['promise'], 'Expected a specific promise')
        depth.location(basis['at'],bounds)
        require(basis['at']!=claim['basis']['at'] or basis['promise']!=text(claim['basis']['promise']),
                'Unchanged contract')
        candidate = dict(claim,basis=basis)
        # Only the current proposal goes to the new judge. No prior verdict or edit history.
        job = dict(role='review',revision=context['revision'],claim=candidate)
        if profile:
            job['profile'] = profile
        job['token'] = fingerprint([FORMAT,context,edit,job])
        record['stage'] = 'review'
        response = judgments.pop(key,None)
        if response is None:
            jobs.append(job)
            continue
        verdict = check_review(job,response,edit['editor'],first)
        record.update(stage=verdict['decision'],review=response)
        # Even a failed second review must be reflected in the question queue.
        raw[key] = candidate
        decisions[key] = verdict
    require(not pending and not judgments, 'Unexpected amendment or review')
    result = dict(format=FORMAT,context=context,jobs=jobs,records=list(records.values()),
                  counts=dict(Counter(r['stage'] for r in records.values())))
    return result, [raw[r['key']] for r in rows]


def run(session, revision, plan, project=None, edits=None, reviews=None, export=False):
    """The original session is always the authority. Never import a modified worksheet."""
    import program
    require(isinstance(session,dict) and session.get('format')==program.FORMAT
            and isinstance(plan,dict) and revision, 'Expected a saved program, map and revision')
    options = {} if project is None else dict(project=project)
    original = program.program(session, report=True, expected_revision=revision, expected_map=plan, **options)
    context = dict(revision=revision,session=session['seal'],map=fingerprint(plan),
                   catalog=original['digest'],project=original['projectId'])
    rules,data = program.review_inputs(deepcopy(session))
    rows,profiles,notes,decisions = data
    sheet,rows = step(context,rows,decisions,original['checks'],session.get('depthPlan',{}).get('bounds'),
                      [] if edits is None else deepcopy(edits),[] if reviews is None else deepcopy(reviews),
                      program.review_profile(deepcopy(project)))
    if not export:
        return sheet
    result = program.export(session,(rows,profiles,notes,decisions),rules)
    result['amendments'] = {k:v for k,v in sheet.items() if k!='jobs'}
    records = {r['key']:r for r in sheet['records']}
    for row in result['checks']:
        record = records.get(row['key'])
        if not record or record['stage'] in ('edit','manual'):
            continue
        row['amendment'] = record
        if record['stage']=='question':
            row['nextCheck'] = record['edit']['nextCheck']
        if record['stage']=='review':
            row['nextCheck'] = 'Повторно и независимо проверить предложенное основание.'
    # Catch accidental edits or mixing a different projection into a handoff.
    result['amendments']['digest'] = projection_digest(result)
    return result


def projection_digest(report):
    section = report['amendments']
    return fingerprint(dict(report, amendments={k:v for k,v in section.items() if k!='digest'}))


def validate_projection(report):
    section = report.get('amendments')
    if 'amendments' not in report:
        require(not any(isinstance(r,dict) and 'amendment' in r for r in array(report.get('checks'))),
                'Missing amendment history')
        return
    fields(section,'format context records counts digest')
    require(section['format']==FORMAT and section['digest']==projection_digest(report),
            'Changed amendment export. Replay from the original session')


def configure(actions):
    parser=actions.add_parser('revise')
    parser.add_argument('--revision',required=True)
    parser.add_argument('--expect-map',type=Path,required=True)
    for name in ('project','edits','reviews'):
        parser.add_argument('--'+name,type=Path)
    output=parser.add_mutually_exclusive_group()
    output.add_argument('--export',action='store_true')
    output.add_argument('--html',action='store_true')


def command(args,session,read):
    def load(path):
        if path:
            values=read(path)
            array(values)
            return values
    result=run(session,args.revision,read(args.expect_map),read(args.project) if args.project else None,
               load(args.edits),load(args.reviews),args.export or args.html)
    if args.html:
        from audit_view import render
        return render(result)
    return result


def history(row):
    """Use the same wording in the audit and both backlog renderers."""
    if 'amendment' not in row:
        return
    item = row['amendment']
    require(isinstance(item,dict) and item.get('key')==row.get('key'), 'Invalid amendment history')
    labels = dict(question='Открытый вопрос',review='Ждёт повторной сверки',
                  confirmed='Подтверждено',disputed='Оспорено',unknown='Недостаточно данных')
    stage = text(item.get('stage'))
    basis = item.get('originalBasis')
    fields(basis,'promise at')
    first = item.get('originalReview')
    require(stage in labels and isinstance(first,dict), 'Invalid amendment stage')
    yield 'Уточнение основания', labels[stage]
    yield 'Первоначальная версия', text(basis['promise'])+' · '+text(basis['at'])
    yield 'Первое возражение', text(first.get('source'))
    if first.get('counterexample') != row.get('counterexample'):
        yield 'Первый контрпример', text(first.get('counterexample'))
    if stage=='review':
        edit = item.get('edit')
        require(isinstance(edit,dict),'Expected proposed basis')
        basis = edit.get('basis')
        fields(basis,'promise at')
        yield 'На сверке', text(basis['promise'])+' · '+text(basis['at'])
