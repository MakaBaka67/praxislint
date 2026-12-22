"""Repeated discovery trials. The coordinator keeps the plan and mapping private."""
import argparse
from collections import Counter
from pathlib import Path
import json
import random

from assessment import array, fields, require, strings, text
from benchmark import agreement, read, trial
from benchmark.pair import save
from benchmark.outcomes import outcomes
from discovery import fingerprint
import audit
import survey

FIELDS = 'title source cause effect fix acceptance'
QUALITY = ('specific','minimal','testable')
FORMAT = 'praxislint-series-1'


def plan(manifest,mapping,snapshot,repeats=2):
    require(type(repeats) is int and repeats>=2,'Run at least twice per mode')
    trial.validate_manifest(manifest)
    audit.start(mapping,0,1)
    require(manifest['revision']==mapping['audit']['revision']==snapshot['revision'],'Different revisions')
    limits=manifest['limits']
    fields(limits,'items reads bytes reviewers')
    require(type(limits['reviewers']) is int and limits['reviewers']==2 and limits['items'] is None,
            'Use reviewers=2 and items=null for this study')
    for k in ('reads','bytes'):
        require(type(limits[k]) is int and 2<=limits[k]<=trial.LIMITS[k],'Invalid reading limit')
    paths=list(audit.mapped_paths(mapping).values())
    files=snapshot['files']
    inventory=survey.inspect(paths,files,snapshot.get('expectedContracts',[]))
    require(not inventory['missing'],'Missing mapped files or contracts. Check the input window')
    revision=manifest['revision']
    assignments={}
    for mode,count in [('solo',1),('team',2)]:
        jobs=survey.partition(paths,files,count,limits['bytes'],limits['reads'])
        if count==1:
            jobs[0].pop('shared')
        for i in range(repeats):
            key=mode+'-'+str(i+1)
            assignments[key]=[dict(job,revision=revision,contracts=[
                r['file'] for r in inventory['files'] if r['contract']]) for job in jobs]
    info=dict(format=FORMAT,manifest=manifest,snapshot=fingerprint(files),inventory=inventory,
              repeats=repeats,assignments=assignments)
    return dict(info,seal=fingerprint(info))


def validate(study,runs):
    require(study['format']==FORMAT and study['seal']==fingerprint(
        {k:v for k,v in study.items() if k!='seal'}),'Study has changed')
    require(isinstance(runs,dict) and runs.keys()==study['assignments'].keys(),'Missing or unexpected runs')
    records={}
    for key,jobs in study['assignments'].items():
        require(len(array(runs[key]))==len(jobs),'Incomplete run')
        totals=Counter()
        visited=set()
        for i,(job,run) in enumerate(zip(jobs,runs[key])):
            fields(run,'job usage answer')
            require(run['job']==job,'Wrong assignment')
            meter=run['usage']
            fields(meter,'revision snapshot reviewers reads bytes')
            require(meter['revision']==job['revision'] and meter['snapshot']==study['snapshot'],
                    'Changed snapshot or revision')
            require(type(meter['reviewers']) is int and meter['reviewers']==1,'Expected one reviewer')
            for name in ('bytes','reads'):
                require(type(meter[name]) is int and 0<meter[name]<=job[name],
                        f'Invalid usage in {key}/{i+1} for {name}. Expected 1 to {job[name]} from the assigned window')
                totals[name]+=meter[name]
            a=run['answer']
            fields(a,'visited items unknowns')
            keys=strings(a['visited'])
            require(keys==a['visited'] and set(keys)<=job['paths'].keys(),'Unassigned entry')
            visited.update(keys)
            for question in array(a['unknowns']):
                text(question)
            for item in array(a['items']):
                fields(item,FIELDS)
                for v in item.values():
                    text(v)
        records[key]=dict(visited=sorted(visited),usage=dict(totals))
    return records


def tasks(runs):
    return {(key,i,n):item for key,team in runs.items() for i,run in enumerate(team)
            for n,item in enumerate(run['answer']['items'])}


def packet(study,items):
    manifest=study['manifest']
    payload=dict(reference=manifest['reference'],controls=manifest.get('controls',{}),
                 revision=manifest['revision'],items=items)
    return dict(payload,digest=fingerprint(payload))


def mix(study,runs,rng=None):
    validate(study,runs)
    raw=tasks(runs)
    order=list(raw)
    (rng or random.SystemRandom()).shuffle(order)
    links={f'T{i}':list(key) for i,key in enumerate(order,1)}
    q=packet(study,[dict(tag=tag,task=dict(sorted(raw[tuple(idx)].items()))) for tag,idx in links.items()])
    return q,dict(links=links,digest=q['digest'],inputs=fingerprint([study,runs]))


def verify(study,runs,mapping,q):
    records=validate(study,runs)
    fields(mapping,'links inputs digest')
    require(mapping['inputs']==fingerprint([study,runs]),'Answers, counters or plan changed')
    links=mapping['links']
    raw=tasks(runs)
    require(isinstance(links,dict) and len(links)==len(raw) and
            all(isinstance(x,list) and len(x)==3 and type(x[0]) is str and
                all(type(n) is int for n in x[1:]) for x in links.values())
            and set(map(tuple,links.values()))==set(raw),'Incomplete mapping')
    tags=['T'+str(i) for i in range(1,len(raw)+1)]
    require(set(tags)==links.keys(),'Unexpected or missing tag')
    expected=packet(study,[dict(tag=tag,task=raw[tuple(links[tag])]) for tag in tags])
    require(q==expected and q['digest']==mapping['digest'],'Wrong packet or task order')
    return records


def marks(q,review):
    fields(review,'digest marks')
    require(q['digest']==review['digest'],'Wrong review packet')
    index={}
    items={r['tag']:r['task'] for r in q['items']}
    same={}
    for m in array(review['marks']):
        fields(m,'tag family verdict match control note '+' '.join(QUALITY))
        tag=text(m['tag'])
        require(tag==m['tag'] and tag in items and tag not in index,'Unexpected task')
        require(m['verdict'] in ('supported','uncertain','rejected'),'Unknown verdict')
        require(all(type(m[k]) is bool for k in QUALITY),'Incomplete quality review')
        for field,verdict,keys in [('match','supported','reference'),('control','rejected','controls')]:
            if m[field] is not None:
                require(text(m[field]) in q[keys] and m[field] in q[keys] and m['verdict']==verdict,
                        'Incorrect case or verdict')
        text(m['note'])
        family=' '.join(text(m['family']).casefold().split())
        row=dict(m,family=family)
        decision={k:v for k,v in row.items() if k not in ('tag','note')}
        require(same.setdefault(fingerprint(items[tag]),decision)==decision,
                'Inconsistent review of identical text')
        index[tag]=row
    require(index.keys()==items.keys(),'Incomplete review')
    return index


def selection(study,runs,mapping,q,review):
    """Hide all decisions. Recheck disputes, hits, controls, weak items and a sample."""
    verify(study,runs,mapping,q)
    index=marks(q,review)
    chosen=set()
    sample={}
    for tag,row in index.items():
        if (row['verdict']!='supported' or row['match'] or
                not all(row[k] for k in QUALITY) or q['controls']):
            chosen.add(tag)
        else:
            key=mapping['links'][tag][0]
            sample.setdefault(key,[]).append(tag)
    chosen.update(min(group,key=lambda tag:fingerprint([q['digest'],tag])) for group in sample.values())
    seed=fingerprint([q['digest'],index])
    return sorted((i for i in q['items'] if i['tag'] in chosen),
                  key=lambda row:fingerprint([row['tag'],seed]))


def second(study,runs,mapping,q,review):
    return _second_packet(study,selection(study,runs,mapping,q,review),mapping,review)


def _second_packet(study,selected,mapping,first):
    check=packet(study,[dict(tag='R'+str(i),task=row['task'])
                         for i,row in enumerate(selected,1)])
    # Bind the first sheet even when a change would leave the same rows in order.
    # Only the digest travels to the second reviewer.
    check['digest']=fingerprint(['second-2',check['digest'],mapping,first])
    return check


def blank(q):
    return dict(digest=q['digest'],marks=[dict(tag=r['tag'],family='',note='',match=None,
        control=None,verdict=None,**dict.fromkeys(QUALITY)) for r in q['items']])


def stability(sets):
    union=set.union(*sets)
    common=set.intersection(*sets)
    return dict(union=sorted(union),every=sorted(common),
                ratio=len(common)/len(union) if union else None)


def _agreement(selected, primary, by_text):
    # marks() guarantees identical decisions for copies within each sheet.
    # Keep a real sampled T tag, never a copy outside the second packet.
    tags = {}
    for item in selected:
        tags.setdefault(fingerprint(item['task']), item['tag'])

    def grade(tag, row):
        return dict(id=tag, verdict=row['verdict'], quality={k:row[k] for k in QUALITY})

    report = agreement.compare(list(tags.values()), list(QUALITY),
        [grade(tag, primary[tag]) for tag in tags.values()],
        [grade(tag, by_text[key]) for key, tag in tags.items()])
    return dict(report, selected=len(selected))


def score(study,runs,mapping,q,first,check,other):
    records=verify(study,runs,mapping,q)
    selected=selection(study,runs,mapping,q,first)
    require(check==_second_packet(study,selected,mapping,first),
            'Old or changed recheck packet or first review. Start a new series')
    primary=marks(q,first)
    regraded=marks(check,other)
    # A sampled verdict also applies to every exact copy of that submission.
    direct={}
    by_text={}
    for original, repeated in zip(selected,check['items']):
        grade=regraded[repeated['tag']]
        direct[original['tag']]=grade
        by_text.setdefault(fingerprint(original['task']),grade)
    secondary=dict(direct)
    for item in q['items']:
        grade=by_text.get(fingerprint(item['task']))
        if grade:
            secondary.setdefault(item['tag'],grade)
    rows=[]
    for tag,(key,i,n) in sorted(mapping['links'].items(),key=lambda link:link[1]):
        left=primary[tag]
        right=secondary.get(tag)
        row=dict(left,run=key,reviewer=i+1,number=n+1,reviewed=right is not None,disagreements=[])
        if right:
            row['recheckTag']=right['tag']
            row['sampled']=tag in direct
            row['anotherNote']=right['note']
            for field in ('verdict','match','control',*QUALITY):
                if row[field]!=right[field]:
                    row['disagreements'].append(field)
                    row[field]=('uncertain' if field=='verdict' else False if field in QUALITY else None)
        if row['verdict']!='supported':
            row['match']=None
        if row['verdict']!='rejected':
            row['control']=None
        row['usable']=row['verdict']=='supported' and all(row[k] for k in QUALITY)
        rows.append(row)
    for key,record in records.items():
        group=[r for r in rows if r['run']==key]
        evidence={}
        for row in group:
            for field in ('match','control'):
                if row[field] is not None:
                    require(evidence.setdefault(row['family'],(field,row[field]))==(field,row[field]),
                            'Multiple case IDs for one cause in the same run')
        families={r['family'] for r in group if r['verdict']=='supported'}
        record.update(items=len(group),verdicts=dict(Counter(r['verdict'] for r in group)),
                      families=sorted(families),
                      matched=sorted({r['match'] for r in group if r['match']}),
                      falseAlarms=sorted({r['control'] for r in group if r['control']}),
                      usable=sorted({r['family'] for r in group if r['usable']}),
                      duplicates=sum(r['verdict']=='supported' for r in group)-len(families))
    summary={}
    for mode in ('solo','team'):
        group=[r for name,r in records.items() if name.startswith(mode+'-')]
        def frequency(field,keys):
            return {k:sum(k in r[field] for r in group) for k in keys}
        reference=frequency('matched',study['manifest']['reference'])
        alarms=frequency('falseAlarms',study['manifest'].get('controls',{}))
        proposals={name:[] for name in records if name.startswith(mode+'-')}
        for row in rows:
            if row['run'] in proposals:
                tag=row['tag']
                proposal=dict(id=tag,supported=row['verdict']=='supported',
                              match=primary[tag]['match'],quality={k:row[k] for k in QUALITY})
                if tag in secondary:
                    proposal['recheck']=secondary[tag]['match']
                proposals[row['run']].append(proposal)
        summary[mode]=dict(repeats=len(group),frequency=reference,controlAlerts=alarms,
            outcomes=outcomes(list(reference),proposals,list(QUALITY)),
            hits=sum(reference.values()),possible=len(reference)*len(group),
            cases=stability([set(r['matched']) for r in group]),
            findings=stability([set(r['families']) for r in group]))
    return dict(project=study['manifest']['project'],revision=study['manifest']['revision'],
                seal=study['seal'],runs=records,modes=summary,items=rows,
                agreement=_agreement(selected,primary,by_text),
                rechecked=len(secondary),disputed=sum(bool(r['disagreements']) for r in rows))


def start(folder,manifest,mapping,snapshot,repeats,*,track=False):
    study=plan(manifest,mapping,snapshot,repeats)
    folder.mkdir()
    save(folder/'study.json',study)
    for key,jobs in study['assignments'].items():
        for i,job in enumerate(jobs,1):
            dest=folder/key/str(i)
            dest.mkdir(parents=True)
            save(dest/'job.json',job)
            save(dest/'snapshot.json',snapshot)
            if track:
                (dest/'delivery').mkdir()
            save(dest/'usage.json',dict(revision=manifest['revision'],snapshot=study['snapshot'],
                                        reads=0,bytes=0,reviewers=1))
    return study


def collect(folder,study):
    def submission(path):
        return {name:read(path/(name+'.json')) for name in ('job','answer','usage')}
    return {key:[submission(folder/key/str(i)) for i in range(1,len(jobs)+1)]
            for key,jobs in study['assignments'].items()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    commands=parser.add_subparsers(dest='action',required=True)
    init=commands.add_parser('start')
    for option in ('manifest','map','window'):
        init.add_argument('--'+option,type=Path,required=True)
    init.add_argument('--repeats',type=int,default=2)
    for name in ('mix','second','score','html'):
        commands.add_parser(name)
    args=parser.parse_args()
    d=args.directory
    try:
        if args.action=='start':
            study=start(d,read(args.manifest),read(args.map),read(args.window/'snapshot.json'),args.repeats,
                        track=(args.window/'delivery').is_dir())
            print('Unresolved references:',study['inventory']['unresolved'])
            return
        study=read(d/'study.json')
        def write(name,data):
            with (d/(name+'.json')).open('x',encoding='utf8') as out:
                json.dump(data,out,ensure_ascii=False,indent=2)
        if args.action=='mix':
            runs=collect(d,study)
            q,key=mix(study,runs)
            write('runs',runs)
            write('private',key)
            write('first',q)
            write('one',blank(q))
            return
        inputs=[read(d/(name+'.json')) for name in ('study','runs','private','first','one')]
        if args.action=='second':
            check=second(*inputs)
            write('second',check)
            write('two',blank(check))
            return
        result=score(*inputs,read(d/'second.json'),read(d/'two.json'))
        if args.action=='html':
            from benchmark.view import repetitions
            print(repetitions(study,inputs[1],result))
        else:
            print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
