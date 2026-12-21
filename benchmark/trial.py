"""A blind repository trial. Prepare trusted examples, then grade evidence offline."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess

from assessment import array, fields, require, text
from benchmark import ROOT, read
from discovery import fingerprint
from praxislint import load

AREAS = 'ARC DOC AGT DEV TST SEC PRV API UX DAT REL PERF OBS DEL SUP OPS AI'.split()
LIMITS = dict(reads=60, bytes=180000, reviewers=1, items=8)
CRITERIA = ('specific', 'minimal', 'testable', 'priority', 'rule')


def prepare(name, destination):
    """Materialise a fresh local repository with no oracle or host Git settings."""
    require(name in ('parcel','folio','harbor'), 'Unknown sample')
    oracle=read(ROOT/'harbor.json') if name=='harbor' else {'reference':read(ROOT/'oracle.json')[name]}
    dest=Path(destination)
    dest.mkdir()
    repo=dest/'project'
    source=ROOT/'repos'/name
    for file in sorted(source.rglob('*')):
        path=file.relative_to(source)
        if file.is_symlink() or not file.is_file() or '__pycache__' in path.parts:
            continue
        if file.suffix not in ('.py','.md','.sql','.json') or any(p.startswith('.') for p in path.parts):
            continue
        target=repo/path
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(file,target)
        target.chmod(0o644)
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_DATE='2001-01-01T12:00:00Z',GIT_COMMITTER_DATE='2001-01-01T12:00:00Z')

    def git(*args):
        return subprocess.check_output(['git','-C',str(repo),'-c','core.hooksPath='+os.devnull,
            '-c','user.name=Example','-c','user.email=example@example.invalid',*args],env=env).decode().strip()
    git('init','--quiet','--template=','-b','main')
    git('add','--','.')
    git('commit','--quiet','-m','Initial version')
    revision=git('rev-parse','HEAD')
    manifest=dict(project=name,revision=revision,limits=LIMITS,**oracle)
    (dest/'judge.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    return dict(project=name,revision=revision,limits=LIMITS)


def validate_manifest(manifest):
    fields(manifest,'project revision reference limits','controls')
    controls=manifest.get('controls',{})
    require(isinstance(controls,dict),'Expected control cases')
    for key,description in controls.items():
        require(text(key)==key,'Use canonical control IDs')
        text(description)
    text(manifest['project'])
    ref=manifest['reference']
    require(isinstance(ref,dict) and ref,'Supply the fixed reference cases')
    require(not set(controls).intersection(ref),'Overlapping controls and reference cases')
    for k,v in ref.items():
        require(text(k)==k,'Use canonical reference IDs')
        text(v)


def validate(manifest, answer, usage):
    validate_manifest(manifest)
    validate_answer(manifest['revision'],manifest['limits'],answer,usage)
    return fingerprint([manifest,answer,usage])


def validate_answer(revision,limits,answer,usage):
    fields(answer,'revision operations areas items unknowns')
    require(text(revision)==answer['revision'],'Wrong revision')
    fields(usage,'reads bytes reviewers','snapshot revision')
    if 'snapshot' in usage:
        text(usage['snapshot'])
    if 'revision' in usage:
        require(usage['revision']==answer['revision'],'Wrong source revision')
    fields(limits,'reads bytes reviewers items')
    items=array(answer['items'])
    for k in ('reads','bytes','reviewers','items'):
        n=len(items) if k=='items' else usage[k]
        cap=limits[k]
        if k=='items' and cap is None:
            continue
        require(type(cap) is int and type(n) is int and 0<=n<=cap,'Exceeded or invalid budget: '+k)
        require(k=='items' or n>0,'Missing usage')
    fields(answer['areas'],' '.join(AREAS))
    for note in answer['areas'].values():
        text(note)
    for operation in array(answer['operations']):
        fields(operation,'name source effect recovery')
        for value in operation.values():
            text(value)
    for question in array(answer['unknowns']):
        text(question)
    ids={r['id'] for r in load()[2]} | {'OTHER'}
    for item in items:
        fields(item,'id priority kind title source cause effect fix acceptance')
        for value in item.values():
            text(value)
        require(item['id'] in ids and item['priority'] in ('P1','P2','P3')
                and item['kind'] in ('defect','risk','recommendation'),'Invalid task classification')


def form(manifest,answer,usage):
    digest=validate(manifest,answer,usage)
    return dict(digest=digest,grades=[dict(number=i,family="",verdict=None,match=None,duplicateOf=None,
        note='',**dict.fromkeys(CRITERIA)) for i in range(1,len(answer['items'])+1)])


def score(manifest,answer,usage,grading):
    digest=validate(manifest,answer,usage)
    fields(grading,'digest grades')
    require(grading['digest']==digest,'Different reference, submission or budget')
    grades=array(grading['grades'])
    require(len(grades)==len(answer['items']),'Grade every submitted item')
    seen=set()
    families={}
    identical={}
    ready=[]
    matched=set()
    complete=set()
    duplicates=[]
    counts=Counter()
    issues={k:[] for k in CRITERIA}
    for i,g in enumerate(grades,1):
        fields(g,'number family verdict match duplicateOf note '+' '.join(CRITERIA))
        text(g['note'])
        require(type(g['number']) is int and g['number']==i,'Expected original task order')
        require(all(type(g[k]) is bool for k in CRITERIA),'Grade each quality dimension')
        verdict=g['verdict']
        require(verdict in ('supported','rejected','uncertain'),'Choose an evidence verdict')
        ref=g['match']
        if ref is not None:
            require(verdict=='supported' and text(ref)==ref and ref in manifest['reference'],
                    'Only supported exact matches count')
        counts[verdict]+=1
        other=g['duplicateOf']
        family=' '.join(text(g['family']).casefold().split())
        decision=(family,verdict,ref,*[g[k] for k in CRITERIA])
        key=fingerprint(answer['items'][i-1])
        require(identical.setdefault(key,decision)==decision,'Inconsistent grading of identical tasks')
        require(other==families.get(family),'Link repeated causes to their first occurrence')
        families.setdefault(family,i)
        if other is not None:
            require(type(other) is int and 0<other<i and other in seen
                    and grades[other-1]['match']==ref and grades[other-1]['verdict']==verdict,
                    'Link directly to a previous original with the same verdict and match')
            duplicates.append(i)
            continue
        seen.add(i)
        if ref is not None:
            matched.add(ref)
        if verdict=='supported':
            for k in CRITERIA:
                if not g[k]:
                    issues[k].append(i)
            if all(g[k] for k in CRITERIA):
                ready.append(i)
                if ref is not None:
                    complete.add(ref)
    return dict(project=manifest['project'],revision=manifest['revision'],protocol=fingerprint([manifest,usage.get('snapshot')]),
                usage=usage,limits=manifest['limits'],items=len(grades),verdicts=dict(counts),
                uniqueSupported=sum(grades[i-1]['verdict']=='supported' for i in seen),
                duplicates=duplicates,ready=ready,weak=issues,matched=sorted(matched),
                readyMatches=sorted(complete),missed=sorted(manifest['reference'].keys()-matched))


def compare(left,right):
    require(left['protocol']==right['protocol'],'Different projects, reference, revision, snapshots or limits')
    a,b=set(left['matched']),set(right['matched'])
    return dict(left=left,right=right,onlyLeft=sorted(a-b),onlyRight=sorted(b-a),both=sorted(a&b))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='mode',required=True)
    prepare_cmd=commands.add_parser('prepare')
    prepare_cmd.add_argument('sample',choices=['parcel','folio','harbor'])
    prepare_cmd.add_argument('destination')
    for name in ('form','score','compare'):
        command=commands.add_parser(name)
        command.add_argument('manifest')
        command.add_argument('answer')
        command.add_argument('usage')
        if name!='form':
            command.add_argument('grading')
        if name=='compare':
            for k in ('other_answer','other_usage','other_grading'):
                command.add_argument(k)
    args=parser.parse_args()
    try:
        if args.mode=='prepare':
            result=prepare(args.sample,args.destination)
        else:
            manifest=read(args.manifest)
            data=[manifest,read(args.answer),read(args.usage)]
            if args.mode=='form':
                result=form(*data)
            else:
                result=score(*data,read(args.grading))
                if args.mode=='compare':
                    other=score(manifest,read(args.other_answer),read(args.other_usage),read(args.other_grading))
                    result=compare(result,other)
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
