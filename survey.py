"""Balance review effort and flag missing evidence without evaluating a project."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import re

import discovery
import evidence
from assessment import require
from deep_audit import RISKS

LENSES = {
    'forward': 'От публичного входа проследи основной эффект до потребителя. Сверь контракт, отказ и повтор.',
    'reverse': 'Начни с наблюдаемого результата. Проследи назад, кто его пишет, что происходит при сбое, опоздании и восстановлении.',
    'gap': 'Проверь пропущенные операции и связанные источники. Разбери границу между компонентами и соседний штатный сценарий.',
}
DECLARATION = re.compile(
    r'(?m)^[ \t]*//go:embed[ \t]+([^\r\n]+)|'
    r"""(?:include_(?:str|bytes)!\(\s*|(?:from|import)\s+|require\(\s*)['"](\.?[\w. /()-]+\.(?:json|ya?ml|graphql|proto|sql))['"]"""
)


def ordered(paths, critical=(), reverse=False):
    """Rotate components, then operations within a component, in each risk tier."""
    critical=set(critical)
    counts=Counter()
    ranked=[]
    for p in paths:
        tier=-1 if p['key'] in critical else RISKS.index(p['risk'])
        key=tier,p['component'],p['operation']
        primary=('worker','screen','entry') if reverse else ('http','command','entry')
        ranked.append((tier,counts[key],int(p.get('surface') not in primary),p))
        counts[key]+=1
    result=[]
    per_component=Counter()
    for tier,_,_,p in sorted(ranked,key=lambda r:r[:3]):
        key=tier,p['component']
        result.append((tier,per_component[key],p))
        per_component[key]+=1
    return [p for _,_,p in sorted(result,key=lambda r:r[:2])]


def divide(total, parts):
    require(type(total) is int and total>=0 and type(parts) is int and parts>0,'Invalid allocation')
    q,r=divmod(total,parts)
    return [q+int(i<r) for i in range(parts)]


def sample(paths, reviewers, byte_limit, read_limit):
    """A bounded pilot. Reserve one fifth for a fresh look at unvisited paths."""
    require(type(reviewers) is int and 1<=reviewers<=8,'Expected 1..8 reviewers')
    require(len(paths)>=reviewers,'Use at most one primary reviewer per path')
    require(all(type(n) is int and n>=reviewers+1 for n in (byte_limit,read_limit)),
            'Allow each reviewer and follow-up to read')
    def shares(total):
        reserve=max(1,total//5)
        return divide(total-reserve,reviewers)+[reserve]
    buckets=[[] for _ in range(reviewers)]
    taken=set()
    sequences=[iter(ordered(paths,reverse=bool(i%2))) for i in range(reviewers)]
    while len(taken)<len(paths):
        before=len(taken)
        for group,seq in zip(buckets,sequences):
            p=next((p for p in seq if p['key'] not in taken),None)
            if p:
                group.append(p['key'])
                taken.add(p['key'])
        require(len(taken)>before,'Duplicate path key')
    return [dict(lens='gap' if i==reviewers else ('reverse' if i%2 else 'forward'),
                 paths=ids,bytes=b,reads=r) for i,(ids,b,r) in enumerate(
                 zip(buckets+[[]],shares(byte_limit),shares(read_limit)))]


def remaining(paths,visited):
    taken=set(visited)
    require(taken<={p['key'] for p in paths},'Unknown visited path')
    return [p['key'] for p in ordered(paths) if p['key'] not in taken]


EMBED = re.compile(r'(?:"([^"\\]*)"|\x60([^\x60]*)\x60|([^\s"\x60]+))(?:[ \t]+|$)')


def literals(match):
    if match[2]:
        return [match[2]]
    raw=match[1].strip()
    pos=0
    names=[]
    while pos<len(raw):
        part=EMBED.match(raw,pos)
        if not part:
            return ['']
        names.append(next(v for v in part.groups() if v is not None))
        pos=part.end()
    return names or ['']


def inspect(paths,files,expected=()):
    """Inspect a filtered read window. Retain locations, never source text."""
    sources=defaultdict(list)
    unresolved=0
    for p in paths:
        locations=[p.get('source','')]
        if 'source' in p.get('context',{}):
            locations.append(p['context']['source'])
        for ref in dict.fromkeys(locations):
            name=re.split(r':\d+(?:[-–]\d+)?$|#/',ref,maxsplit=1)[0]
            if not name or not evidence.safe_path(name):
                unresolved+=1
                continue
            if p['key'] not in sources[name]:
                sources[name].append(p['key'])
    contracts=defaultdict(set)
    for name in expected:
        if isinstance(name,str) and evidence.safe_path(name):
            contracts[name]
        else:
            unresolved+=1
    for name,body in files.items():
        if not evidence.safe_path(name):
            continue
        if 'contract' in evidence.path_kinds(name):
            contracts[name]
        if PurePosixPath(name).suffix not in discovery.SOURCES:
            continue
        if isinstance(body,list):
            body='\n'.join(body)
        for match in DECLARATION.finditer(body):
            for value in literals(match):
                path=PurePosixPath(value)
                target=str(PurePosixPath(name).parent/path)
                if not value or path.is_absolute() or not evidence.safe_path(target):
                    unresolved+=1
                    continue
                contracts[target].add(name)
    rows=[]
    for name in sorted(set(contracts)|sources.keys()):
        rows.append(dict(file=name,available=name in files,paths=sources.get(name,[]),
                         consumers=sorted(contracts.get(name,())),contract=name in contracts
                         or 'contract' in evidence.path_kinds(name) or name.endswith('.json')))
    return dict(files=rows,unresolved=unresolved,
                missing=[r['file'] for r in rows if not r['available']])


def collect(repo,revision,paths):
    stats=Counter()
    paths=list(paths)
    def select(name):
        return evidence.safe_path(name) and (discovery.eligible(name) or
                                              'contract' in evidence.path_kinds(name))
    files=dict(discovery.blobs(repo,revision,stats,select=select))
    result=inspect(paths,files)
    # Second bounded read only for declared or mapped inputs outside the initial filter.
    needed={name for name in result['missing'] if not select(name)}
    if needed:
        extra=Counter()
        files.update(discovery.blobs(repo,revision,extra,select=needed.__contains__))
        for k in ('overLimit','binary','read'):
            stats[k]+=extra[k]
        result=inspect(paths,files)
    return dict(result,stats=dict(stats))


def contracts(state):
    return [row for row in state.get('inventoryCheck',{}).get('files',[]) if row['contract']]


def coverage(state):
    """A declaration, a queued review and a confirmed reading are distinct."""
    last={}
    for record in state['history']:
        for item in record['reply'].get('materials',[]):
            last[item['file']]=item
    opened=[]
    for row in contracts(state):
        if last.get(row['file'],{}).get('status') not in ('checked','excluded'):
            opened.append(row['file'])
    return dict(total=len(contracts(state)),open=opened,observations=list(last.values()))
