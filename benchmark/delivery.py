"""Optional coordinate receipts for a trusted reading experiment.

The usage ledger commits a prefix of receipts. Never record queries, paths or
source text. Coordinates mean the window emitted the complete formatted line.
"""
from collections import Counter
import json
from pathlib import Path

from assessment import require
from benchmark import read
from discovery import fingerprint


def record(folder,usage,files,mode,locations):
    numbers={name:i for i,name in enumerate(sorted(files))}
    spans=[]
    for name,n in locations:
        index=numbers[name]
        if spans and spans[-1][0]==index and spans[-1][2]+1==n:
            spans[-1][2]=n
        else:
            spans.append([index,n,n])
    row=dict(number=usage['reads'],end=usage['bytes'],snapshot=usage['snapshot'],
             revision=usage['revision'],mode=mode,spans=spans)
    row['seal']=fingerprint(row)
    tmp=folder/'reading'/'receipt.json'
    tmp.write_text(json.dumps(row),encoding='utf8')
    tmp.replace(folder/'delivery'/f"{row['number']}.json")


def validate(row,n,usage,files,names,end,hits):
    require(isinstance(row,dict) and set(row)=={'number','revision','snapshot','mode','end','spans','seal'}
            and row['seal']==fingerprint({k:v for k,v in row.items() if k!='seal'}),
            'Changed reading receipt')
    require(type(row['number']) is int and row['number']==n
            and row['revision']==usage['revision'] and row['snapshot']==usage['snapshot']
            and row['mode'] in ('tree','find','show','spread','next') and type(row['end']) is int
            and end<=row['end']<=usage['bytes'] and isinstance(row['spans'],list),'Wrong receipt')
    remaining=row['end']-end
    previous=None
    for span in row['spans']:
        require(row['mode']!='tree' and isinstance(span,list) and len(span)==3
                and all(type(v) is int for v in span),'Wrong span')
        index,first,last=span
        require(0<=index<len(names) and 1<=first<=last<=len(files[names[index]]),'Wrong span')
        name=names[index]
        if row['mode']=='show' and index!=previous:
            remaining-=len((name+'\n').encode())
        previous=index
        for i in range(first,last+1):
            prefix=f'{name}:' if row['mode'] in ('find','spread','next') else ''
            remaining-=len(f'{prefix}{i} {files[name][i-1]}\n'.encode())
            require(remaining>=0,'Span exceeds response')
            hits[name,i]+=1
    return row['end']


def counts(directory, *, replay=None, committed=None):
    """Read only committed receipts. Missing tracking is not zero coverage."""
    folder=Path(directory)
    require((folder/'delivery').is_dir(),'Line tracking not enabled')
    usage,data=committed if committed is not None else (read(folder/'usage.json'),read(folder/'snapshot.json'))
    files=data['files']
    names=sorted(files)
    require(usage['revision']==data['revision'] and usage['snapshot']==fingerprint(files),'Changed snapshot')
    hits=Counter()
    end=0
    require(all(type(usage.get(key)) is int and usage[key]>=0 for key in ('reads','bytes')),
            'Invalid reading totals')
    for n in range(1,usage['reads']+1):
        row=read(folder/'delivery'/f'{n}.json')
        observed=Counter() if replay else hits
        after=validate(row,n,usage,files,names,end,observed)
        if replay:
            replay(row,hits,end,list(observed.elements()))
            hits.update(observed)
        end=after
    require(end==usage['bytes'],'Inconsistent reading totals')
    return hits
