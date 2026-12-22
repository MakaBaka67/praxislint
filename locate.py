"""Spread candidate locations across files. A literal occurrence is not a dependency."""
from collections import Counter, deque

from assessment import fields, require, strings, text
import discovery
import depth
import evidence


def literal(term):
    require(text(term)==term and term.isprintable() and 2<=len(term)<=128,
            'Supply one printable literal of 2 to 128 characters')
    return term.casefold()


def matches(files, term):
    """One matching line per file per round in stable path order."""
    needle=literal(term)

    def scan(path):
        for n,line in enumerate(files[path],1):
            if needle in line.casefold():
                yield path,n

    scans=deque(scan(path) for path in sorted(files))
    while scans:
        current=scans.popleft()
        hit=next(current,None)
        if hit is not None:
            yield hit
            scans.append(current)


def locate(repo,revision,request):
    fields(request,'term','limit paths cursor')
    term=literal(request['term'])
    limit=request.get('limit',40)
    require(type(limit) is int and 1<=limit<=500,'Use a page size of 1 to 500')
    allowed=None
    if 'paths' in request:
        names=strings(request['paths'])
        require(names and names==request['paths'] and all(evidence.safe_path(p) for p in names),
                'Expected a nonempty list of exact permitted paths')
        allowed=set(names)
    stats=Counter()
    def eligible(name):
        return (allowed is None or name in allowed) and depth.include(name)
    files={name:body.splitlines() for name,body in discovery.blobs(repo,revision,stats,select=eligible)}
    missing=sorted(allowed-files.keys()) if allowed else []
    context=discovery.fingerprint(['praxislint-locations-1',revision,term,
                                   sorted(allowed) if allowed else None,sorted(files)])
    start=0
    if 'cursor' in request:
        cursor=request['cursor']
        fields(cursor,'offset token')
        start=cursor['offset']
        require(type(start) is int and start>0 and
                cursor['token']==discovery.fingerprint([context,start]), 'Stale or invalid cursor')
    hits=[]
    total=0
    for name,n in matches(files,request['term']):
        if start<=total<start+limit:
            hits.append(dict(path=name,line=n))
        total+=1
    require(start==0 or start<total,'Past last occurrence')
    end=start+len(hits)
    more=None if end==total else dict(offset=end,token=discovery.fingerprint([context,end]))
    return dict(format='praxislint-locations-1',revision=revision,offset=start,total=total,
                candidates=hits,next=more,missing=missing,stats=dict(stats))
