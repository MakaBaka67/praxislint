"""Run independent samples against the same private window, then revisit gaps."""
import argparse
from pathlib import Path

import audit
import discovery
import survey
from assessment import array, fields, require, strings
from benchmark import read, trial, window
from benchmark.pair import save


def prepare(plan,files,limits,expected=()):
    audit.start(plan,0,1)
    paths=list(audit.mapped_paths(plan).values())
    require(type(limits.get('reviewers')) is int and 2<=limits['reviewers']<=9,
            'Expected primary reviewers and one gap reviewer')
    inventory=survey.inspect(paths,files,expected)
    slots=survey.sample(paths,limits['reviewers']-1,limits['bytes'],limits['reads'])
    return dict(revision=plan['audit']['revision'],inventory=inventory,paths=paths,
                snapshot=discovery.fingerprint(files),slots=slots,limits=limits)


def job(study,index,visited=()):
    slot=study['slots'][index]
    keys=slot['paths']
    if slot['lens']=='gap':
        keys=survey.remaining(study['paths'],visited)
    lookup={p['key']:p for p in study['paths']}
    def label(path):
        name=path.get('label') or ' · '.join([path['component'],path['operation'],path['path']])
        return name+' · '+path['source']
    labels={k:label(lookup[k]) for k in keys}
    return dict(slot,paths=labels,revision=study['revision'],direction=survey.LENSES[slot['lens']],
                contracts=[dict(file=r['file'],available=r['available'])
                           for r in study['inventory']['files'] if r['contract']])


def inspect_runs(study,runs):
    """Rebuild each assignment from the same plan. Keep all candidate tasks for grading."""
    size=len(study['slots'])
    require(len(runs) in (size-1,size),'Missing reviewer')
    visited=set()
    result=dict(revision=study['revision'],areas={},operations=[],items=[],unknowns=[])
    usage=dict(reads=0,bytes=0,reviewers=len(runs),revision=study['revision'],snapshot=study['snapshot'])
    for i,(task,answer,meter) in enumerate(runs):
        expected=job(study,i,visited)
        require(task==expected,'Changed or stale assignment')
        require(isinstance(answer,dict) and isinstance(meter,dict),'Invalid response or usage')
        require(meter.get('snapshot')==study['snapshot'] and meter.get('revision')==study['revision'],
                'Different snapshot or revision')
        bounds=dict(reads=task['reads'],bytes=task['bytes'],items=None,reviewers=1)
        ops=[]
        for op in array(answer.get('operations')):
            fields(op,'paths name source effect recovery')
            keys=strings(op['paths'])
            require(keys and keys==op['paths'] and set(keys)<=task['paths'].keys(),'Unassigned path')
            visited.update(keys)
            ops.append({k:v for k,v in op.items() if k!='paths'})
        trial.validate_answer(study['revision'],bounds,dict(answer,operations=ops),meter)
        result['operations'].extend(ops)
        for k,note in answer['areas'].items():
            result['areas'][k]=(result['areas'].get(k,'')+f' [{i+1}] '+note).strip()
        for k in ('items','unknowns'):
            result[k].extend(answer[k])
        for k in ('reads','bytes'):
            usage[k]+=meter[k]
    return result,usage,visited


def combine(study,runs):
    size=len(study['slots'])
    result,usage,visited=inspect_runs(study,runs)
    pending=job(study,-1,visited)
    require(len(runs)==size or not pending['paths'],'Run the outstanding gap review')
    return result,usage,dict(visited=sorted(visited),remaining=list(pending['paths']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['start','next','merge'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('--map',type=Path)
    parser.add_argument('--window',type=Path)
    parser.add_argument('--primary',type=int)
    args=parser.parse_args()
    folder=args.directory
    try:
        def issue(index,task):
            dest=folder/str(index+1)
            dest.mkdir()
            save(dest/'job.json',task)
            save(dest/'usage.json',dict(reads=0,bytes=0,reviewers=1,revision=study['revision'],
                                        snapshot=study['snapshot']))
            save(dest/'snapshot.json',snapshot)
            if study.get('track'):
                (dest/'delivery').mkdir()
        if args.mode=='start':
            require(args.map and args.window,'Supply --map and --window')
            snapshot=read(args.window/'snapshot.json')
            count=2 if args.primary is None else args.primary
            study=prepare(read(args.map),snapshot['files'],dict(trial.LIMITS,items=None,reviewers=count+1),
                          snapshot.get('expectedContracts',[]))
            require(study['revision']==snapshot['revision'],'Different revision')
            if (args.window/'delivery').is_dir():
                study['track']=True
            folder.mkdir()
            save(folder/'study.json',dict(study,seal=discovery.fingerprint(study)))
            for i in range(count):
                issue(i,job(study,i))
            print('Missing',study['inventory']['missing'],'unresolved',study['inventory']['unresolved'])
            return
        require(args.map is None and args.window is None and args.primary is None,'Start options only')
        study=read(folder/'study.json')
        seal=study.pop('seal',None)
        require(discovery.fingerprint(study)==seal,'Changed study')
        count=len(study['slots'])-1
        def read_run(i):
            return tuple(read(folder/str(i+1)/(k+'.json')) for k in ('job','answer','usage'))
        runs=[read_run(i) for i in range(count)]
        if args.mode=='next':
            _,_,visited=inspect_runs(study,runs)
            task=job(study,-1,visited)
            if not task['paths']:
                combine(study,runs)
                print('No remaining paths')
                return
            snapshot=read(folder/'1'/'snapshot.json')
            require(discovery.fingerprint(snapshot['files'])==study['snapshot'],'Changed snapshot')
            issue(count,task)
            return
        if (folder/str(count+1)).exists():
            runs.append(read_run(count))
        answer,usage,coverage=combine(study,runs)
        dest=folder/'merged'
        dest.mkdir()
        for name,data in [('answer',answer),('usage',usage),('coverage',coverage)]:
            save(dest/(name+'.json'),data)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
