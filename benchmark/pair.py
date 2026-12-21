"""Hide version labels for a human judge. Keep the mapping with the coordinator."""
import argparse
import json
from pathlib import Path
import random
from assessment import array, fields, require, text
from benchmark import read, trial
from discovery import fingerprint


def mix(manifest, runs, rng=None):
    require(len(runs)==2,'Provide two submissions')
    submissions=[trial.validate(manifest,*run) for run in runs]
    require(runs[0][1].get('snapshot')==runs[1][1].get('snapshot'),'Different source snapshots')
    order=[(v,i) for v,(answer,_) in enumerate(runs) for i in range(len(answer['items']))]
    (rng or random.SystemRandom()).shuffle(order)
    items=[dict(tag='T'+str(n),task=dict(sorted(runs[v][0]['items'][i].items()))) for n,(v,i) in enumerate(order,1)]
    # The packet id binds grades to the shuffled order without including the version names.
    packet=dict(reference=manifest['reference'],items=items,revision=manifest['revision'])
    token=fingerprint(packet)
    packet['digest']=token
    mapping=dict(digest=token,submissions=submissions,order=[list(pair) for pair in order])
    template=dict(digest=token,marks=[dict(tag=v['tag'],family='',verdict=None,match=None,note='',
                  **dict.fromkeys(trial.CRITERIA)) for v in items])
    return packet,mapping,template


def split(manifest,runs,mapping,review,*,packet=None):
    fields(review,'digest marks')
    fields(mapping,'digest submissions order')
    require(len(runs)==2 and mapping['submissions']==[trial.validate(manifest,*run) for run in runs],
            'Different submission or usage')
    expected={(v,i) for v,(answer,_) in enumerate(runs) for i in range(len(answer['items']))}
    order=array(mapping['order'])
    require(all(isinstance(p,list) and len(p)==2 and all(type(x) is int for x in p)
                for p in order) and len(order)==len(expected) and set(map(tuple,order))==expected,
            'Invalid permutation')
    items=[dict(tag='T'+str(n),task=dict(sorted(runs[v][0]['items'][i].items()))) for n,(v,i) in enumerate(order,1)]
    token=fingerprint(dict(reference=manifest['reference'],items=items,revision=manifest['revision']))
    require(token==review['digest']==mapping['digest'],'Grades do not match the packet')
    if packet is not None:
        require(packet==dict(reference=manifest['reference'],items=items,revision=manifest['revision'],digest=token),
                'Saved packet differs from the graded inputs')
    marks={}
    for mark in array(review['marks']):
        fields(mark,'tag family verdict match note '+' '.join(trial.CRITERIA))
        tag=text(mark['tag'])
        require(tag==mark['tag'] and tag not in marks,'Duplicate or invalid task tag')
        text(mark['family'])
        marks[tag]=mark
    require(set(marks)=={item['tag'] for item in items},'Grade every task once')
    forms=[trial.form(manifest,*run) for run in runs]
    seen=[{},{}]
    decisions={}
    # Grade the first submitted occurrence, never cherry-pick the best wording.
    for n,(v,i) in sorted(enumerate(order,1),key=lambda pair:pair[1]):
        mark=marks['T'+str(n)]
        identity=' '.join(mark['family'].casefold().split())
        key=fingerprint(items[n-1]['task'])
        decision=(identity,mark['verdict'],mark['match'],*[mark[k] for k in trial.CRITERIA])
        require(decisions.setdefault(key,decision)==decision,
                'Reconcile inconsistent grading of identical tasks')
        grade=forms[v]['grades'][i]
        grade['family']=mark['family']
        for key in ('verdict','note','match',*trial.CRITERIA):
            grade[key]=mark[key]
        grade['duplicateOf']=seen[v].get(identity)
        seen[v].setdefault(identity,i+1)
    scores=[trial.score(manifest,*run,grade) for run,grade in zip(runs,forms)]
    return forms,trial.compare(*scores)


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['mix','split'])
    for name in ('manifest','left','right','directory'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--html',action='store_true',help='Render the graded pair as HTML')
    args=parser.parse_args()
    if args.html and args.mode!='split':
        parser.error('--html requires split')
    try:
        manifest=read(args.manifest)
        runs=[(read(p/'answer.json'),read(p/'usage.json')) for p in (args.left,args.right)]
        folder=args.directory
        if args.mode=='mix':
            packet,mapping,template=mix(manifest,runs)
            folder.mkdir()
            for n,v in [('packet',packet),('private',mapping),('marks',template)]:
                save(folder/(n+'.json'),v)
        else:
            packet=read(folder/'packet.json')
            require(isinstance(packet,dict),'Missing packet')
            forms,scores=split(manifest,runs,read(folder/'private.json'),read(folder/'marks.json'),packet=packet)
            if args.html:
                from benchmark.view import render
                print(render(manifest,runs,forms,scores))
            else:
                print(json.dumps(dict(forms=forms,comparison=scores),ensure_ascii=False,indent=2))
    except (OSError,ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
