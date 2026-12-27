"""Object-level coverage of the agreed Exhaustive map, independent of job counts."""
from collections import Counter, defaultdict
from copy import deepcopy

import audit
import praxislint as pl
from assessment import PRECEDENCE, array, fields, match, obligations, require, strings, text


def targets(plan):
    """Scopes are ordered in the catalog. The first is the default unit."""
    names = plan.get('targets', {})
    require(isinstance(names, dict) and names.keys() <= set(pl.SCOPES) - {'operation'},
            'Expected scope names in targets. Operations come from the map')
    for scope, items in names.items():
        require(strings(items) == items and items, 'Expected unique non-empty target names')
    for scope in pl.SCOPES:
        if scope == 'operation':
            continue
        if scope == 'component':
            items = [text(op['component']) for op in plan['audit']['operations']]
            items.extend(names.get(scope, []))
        else:
            items = names.get(scope, [scope])
        for name in dict.fromkeys(items):
            yield scope, name


def subjects(plan, rules, facts):
    by_scope = defaultdict(list)
    for rule in rules:
        by_scope[rule['scopes'][0]].append(rule)
    for scope, name in targets(plan):
        yield dict(scope=scope, target=name, paths=[]), by_scope[scope], {}
    for path, ref in audit.mapped_paths(plan).items():
        values, conflicts, events, complete = audit.inherited(ref, facts)
        promises = obligations(ref.get('context', {}).get('obligations', []),
                               {r['id'] for r in rules if 'operation' in r['scopes']})
        # Also carry direct obligations and applicable alternate scales, including
        # changes triggered on this path. A window elsewhere cannot resolve them.
        selected = []
        levels = {}
        for rule in rules:
            if 'operation' not in rule['scopes']:
                continue
            key = rule['id']
            info = match(rule, values, events, complete, 'audit', obligation=promises.get(key))
            if (rule['scopes'][0] == 'operation' or key in promises or
                    info['level'] in ('must', 'should') or info['matched'] and rule['kind']=='change'):
                selected.append(rule)
                levels[key] = info
        obj = dict(scope='operation', component=ref['component'], target=ref['operation'],
                   paths=[path], conflicts=conflicts)
        yield obj, selected, levels


def ledger(state, rows=()):
    facts, _, catalog, _ = pl.load()
    evidence = defaultdict(list)
    for row in rows:
        for path in row['paths'] or [None]:
            key = audit.subject_key(row['scope'], row['target'], path)
            evidence[key, row['id']].append(row)
    counts = Counter()
    kinds = {k: Counter() for k in pl.KINDS}
    objects = []
    for obj, rules, levels in subjects(state['plan'], catalog, facts):
        ident = audit.subject_key(obj['scope'], obj['target'], next(iter(obj['paths']), None))
        checks = {}
        for rule in rules:
            key = rule['id']
            seen = evidence[ident, key]
            info = levels.get(key, {})
            status = min((r['status'] for r in seen), key=PRECEDENCE.index, default='SKIPPED')
            level = info.get('level', 'unknown')
            if seen:
                reported = {r['level'] for r in seen}
                level = next(iter(reported)) if len(reported) == 1 else 'unknown'
            cell = dict(level=level, status=status, refs=[r['key'] for r in seen])
            if info:
                cell.update(window=info['window'], matched=info['matched'])
                if 'obligation' in info:
                    cell['obligation'] = info['obligation']
            checks[key] = cell
            counts[status] += 1
            kinds[rule['kind']][status] += 1
        objects.append(dict(obj, checks=checks))
    return dict(objects=objects, counts=dict(counts), byKind=kinds, total=sum(counts.values()),
                open=counts['SKIPPED'], uncertain=counts['UNKNOWN'] + counts['PARTIAL'])


def outstanding(ledger):
    for obj in ledger['objects']:
        for key, cell in obj['checks'].items():
            if cell['status'] == 'SKIPPED':
                gap = dict(scope=obj['scope'], target=obj['target'], paths=obj['paths'],
                           id=key, level=cell['level'])
                if 'obligation' in cell:
                    gap['obligation'] = cell['obligation']
                yield gap


def solo(state, packet):
    """Expand shared evidence only for explicitly listed checks in the current wave."""
    fields(packet, 'replies', 'unavailable')
    jobs = {job['token']: job for job in state['jobs']}
    replies = []
    for raw in array(packet['replies']):
        reply = deepcopy(raw)
        require(isinstance(reply, dict), 'Expected reply')
        job = jobs.pop(text(reply.get('token')), None)
        require(job is not None and job['role'] != 'verify' and job['intent'] != 'independent',
                'Expected one own search job per token. Use --reply for independent answers')
        for subject in array(reply.get('subjects', [])):
            require(isinstance(subject, dict), 'Expected subject')
            expanded = []
            for row in array(subject.get('checks')):
                require(isinstance(row, dict), 'Expected check')
                if 'ids' not in row:
                    expanded.append(row)
                    continue
                fields(row, 'ids status source shared', 'nextCheck')
                ids = strings(row.pop('ids'))
                require(ids and row['status'] in ('PASS', 'UNKNOWN', 'PARTIAL', 'N/A'),
                        'List explicit checks. Keep violations separate')
                row['source'] = text(row['source']) + ' · ' + text(row.pop('shared'))
                expanded.extend(dict(row, id=key) for key in ids)
            subject['checks'] = expanded
        replies.append(reply)
    if 'unavailable' in packet:
        reason = text(packet['unavailable'])
        replies.extend(dict(token=token, unavailable=reason) for token, job in jobs.items()
                       if job['role'] == 'verify' or job['intent'] == 'independent')
    require(replies, 'No matching solo replies')
    return replies
