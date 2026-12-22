"""Meter a trusted local snapshot for a controlled reading experiment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from assessment import require
from benchmark import read
from benchmark.trial import LIMITS
import discovery
import evidence

MAX_REPLY = 24000
TEXT = discovery.SOURCES | {'.md','.sql','.yml','.yaml','.toml','.mod','.proto','.sh','.css','.vue'}


def eligible(name):
    p=Path(name)
    return evidence.safe_path(name) and (p.suffix.lower() in TEXT or p.name in ('Dockerfile','Makefile'))


def snapshot(repo,revision,include=(),*,html=()):
    extra=set(include)
    require(all(isinstance(p,str) and evidence.safe_path(p) and p.endswith('.json')
                for p in extra),'Use exact permitted JSON paths')
    documents=set(html)
    require(all(isinstance(p,str) and evidence.safe_path(p) and p.endswith('.html')
                for p in documents),'Use exact permitted HTML paths')
    extra.update(documents)
    stats=Counter()
    expected=set()
    def include_file(name):
        if evidence.safe_path(name) and 'contract' in evidence.path_kinds(name):
            expected.add(name)
        return eligible(name) or name in extra
    files={name:body.splitlines() for name,body in discovery.blobs(repo,revision,stats,select=include_file)}
    require(extra<=files.keys(),'Requested file missing, excluded or over limit')
    return dict(revision=revision,stats=dict(stats),expectedContracts=sorted(expected),files=files)


def records(files,mode,args):
    if mode=='spread':
        from locate import matches
        require(len(args)==1,'Use spread literal')
        for name,n in matches(files,args[0]):
            yield f'{name}:{n} {files[name][n-1]}', (name,n)
        return
    if mode in ('tree','find'):
        require((mode=='tree' and len(args)<=1) or (mode=='find' and len(args) in (1,2)),
                'Use tree [pattern] or find pattern [path pattern]')
        pattern=re.compile(args[0] if args else '.',re.I)
        paths=re.compile(args[1],re.I) if len(args)==2 else None
        for name,body in sorted(files.items()):
            if mode=='tree':
                if pattern.search(name):
                    yield f'{name} ({len(body)})', None
            elif paths is None or paths.search(name):
                for n,line in enumerate(body,1):
                    if pattern.search(line):
                        yield f'{name}:{n} {line}', (name,n)
        return
    require(mode=='show' and args,'Expected show path[:start-end,...]')
    for item in args:
        name,_,span=item.partition(':')
        if name not in files:
            yield 'unavailable '+name, None
            continue
        body=files[name]
        yield name, None
        for part in (span or '1-').split(','):
            require(re.fullmatch('[1-9][0-9]*(?:-[0-9]*)?',part),'Invalid line range')
            a,sep,b=part.partition('-')
            start=int(a)
            end=int(b or (len(body) if sep else a))
            for n in range(start,min(end,len(body))+1):
                yield f'{n} {body[n-1]}', (name,n)


def lines(files,mode,args):
    for line,_ in records(files,mode,args):
        yield line


def serve(files,mode,args,remaining,*,delivered=None):
    cap=min(MAX_REPLY,remaining)
    require(cap>0,'Byte budget exhausted')
    buf=bytearray()
    for line,location in records(files,mode,args):
        buf.extend((line+'\n').encode())
        if len(buf)>cap:
            break
        if location is not None and delivered is not None:
            delivered.append(location)
    if not buf:
        buf.extend(b'\n')
    return buf[:cap].decode(errors='ignore'),len(buf)>cap


def start(directory,repo,revision,include=(),*,track=False,html=()):
    data=snapshot(repo,revision,include,html=html)
    folder=Path(directory)
    folder.mkdir()
    (folder/'snapshot.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    (folder/'usage.json').write_text(json.dumps(dict(reads=0,bytes=0,reviewers=1,revision=revision,snapshot=discovery.fingerprint(data['files']))),encoding='utf8')
    if track:
        (folder/'delivery').mkdir()
    return dict(revision=revision,stats=data['stats'],limits=LIMITS,
                missingContracts=sorted(set(data['expectedContracts'])-data['files'].keys()))


def bounds(folder):
    path=folder/'job.json'
    if not path.exists():
        return LIMITS
    job=read(path)
    require(all(type(job[k]) is int and 0<job[k]<=LIMITS[k] for k in ('reads','bytes')),
            'Invalid window share')
    return job


def request(directory,mode,args):
    folder=Path(directory)
    ledger=folder/'usage.json'
    lock=folder/'reading'
    lock.mkdir()
    try:
        limits=bounds(folder)
        usage=read(ledger)
        require(usage['reads']<limits['reads'],'Read budget exhausted')
        data=read(folder/'snapshot.json')
        require(usage['revision']==data['revision'],'Changed revision')
        require(usage['snapshot']==discovery.fingerprint(data['files']),'Changed input')
        track=(folder/'delivery').is_dir()
        delivered=[] if track else None
        available=limits['bytes']-usage['bytes']
        scheduled=''
        if 'routing' in usage or 'routingDigest' in usage or (folder/'routing.json').exists():
            from benchmark.transitions import checkpoint
            available,scheduled,locations,_,_=checkpoint(folder,usage,data,limits)
        if scheduled:
            require(mode=='next' and not args, 'NEXT: run the next command before further requests')
            body,truncated,delivered=scheduled,False,locations
        else:
            require(mode!='next','No transition pending. Continue with a regular request')
            body,truncated=serve(data['files'],mode,args,available,delivered=delivered)
        require('routing' not in usage or body or not truncated, 'No complete character fits. Request an ASCII prefix or stop')
        usage['reads']+=1
        usage['bytes']+=len(body.encode())
        tmp=lock/'usage.json'
        tmp.write_text(json.dumps(usage),encoding='utf8')
        if track:
            from benchmark.delivery import record
            record(folder,usage,data['files'],mode,delivered)
        tmp.replace(ledger)
        return body,truncated,usage
    finally:
        (lock/'receipt.json').unlink(missing_ok=True)
        (lock/'usage.json').unlink(missing_ok=True)
        lock.rmdir()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    commands=parser.add_subparsers(dest='mode',required=True)
    init=commands.add_parser('start')
    init.add_argument('repo')
    init.add_argument('revision')
    init.add_argument('--track',action='store_true',help='Record complete source line coordinates for later analysis')
    init.add_argument('--include-json',action='append',default=[])
    init.add_argument('--include-html',action='append',default=[])
    usage = {
        'tree': 'List files and line counts, optionally filtered by a path pattern.',
        'show': 'Read paths or inclusive ranges, e.g. show api.py:8-10,15 queue.py:20-30. '
                'Separate numbers are treated as filenames. Every request uses quota.',
        'find': 'Search by line pattern with an optional second pattern for paths.',
        'spread': 'Find a literal across files in rounds.',
        'next': 'Read pending transitions in a configured guided window. No arguments.'
    }
    for mode, description in usage.items():
        commands.add_parser(mode, description=description, help=description).add_argument('args',nargs='*')
    args=parser.parse_args()
    try:
        if args.mode=='start':
            print(json.dumps(start(args.directory,args.repo,args.revision,args.include_json,track=args.track,html=args.include_html)))
        else:
            body,cut,usage=request(args.directory,args.mode,args.args)
            limits=bounds(Path(args.directory))
            print(body,end='')
            if 'routing' in usage:
                if body and not body.endswith('\n'):
                    print()
                from benchmark.transitions import report
                if report(args.directory)['next']=='next':
                    print('NEXT')
            print('TRUNCATED' if cut else 'OK','left:',limits['bytes']-usage['bytes'],
                  'calls:',limits['reads']-usage['reads'])
    except (ValueError,OSError,re.error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
