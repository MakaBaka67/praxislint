"""Compare discovery and task quality on the same reference cases across runs."""
from collections import Counter, defaultdict

from assessment import array, fields, require, strings, text


def outcomes(reference, runs, criteria):
    """One project and one frozen revision. One observation can support at most one case.

    Each match is the primary judge's decision. An optional recheck must be
    explicit even for a negative decision (None). Quality is per observation,
    never the union of favourable assessments of different submissions.
    """
    cases = strings(reference)
    names = strings(criteria)
    require(cases == reference and names == criteria and names, 'Use canonical IDs and quality criteria')
    require(isinstance(runs, dict) and len(runs) >= 2, 'Compare at least two runs')
    known, required = set(cases), set(names)
    results = {}
    for run, items in runs.items():
        require(text(run) == run, 'Expected a run identifier')
        seen = set()
        detected = defaultdict(list)
        accepted = defaultdict(list)
        disagreements = {}
        rejected = defaultdict(dict)
        frequency = Counter()
        for item in array(items):
            fields(item, 'id supported match quality', 'recheck')
            key = text(item['id'])
            require(key == item['id'] and key not in seen, 'Duplicate or invalid observation ID')
            seen.add(key)
            require(type(item['supported']) is bool, 'Expected a factual verdict')
            quality = item['quality']
            require(isinstance(quality, dict) and quality.keys() == required
                    and all(type(v) is bool for v in quality.values()), 'Missing or invalid quality decision')
            case = item['match']
            other = item.get('recheck', case)
            require(all(k is None or (isinstance(k, str) and k in known) for k in (case, other)), 'Unknown reference')
            require(case is None or case != other or item['supported'], 'An unsupported observation cannot match')
            if case != other:
                disagreements[key] = dict(primary=case, secondary=other)
            if not item['supported']:
                continue
            failed = [name for name in names if not quality[name]]
            frequency.update(failed)
            if case is None or case != other:
                continue
            detected[case].append(key)
            if failed:
                rejected[case][key] = failed
            else:
                accepted[case].append(key)
        results[run] = dict(observations=len(seen), supported=sum(i['supported'] for i in items),
                            qualityFailures=dict(frequency), disagreements=disagreements,
                            detected=dict(detected), accepted=dict(accepted),
                            missed=sorted(known - detected.keys()),
                            lost={k:rejected[k] for k in sorted(detected.keys() - accepted.keys())})

    def stage(field):
        sets = [set(r[field]) for r in results.values()]
        common = set.intersection(*sets)
        return dict(every=sorted(common), any=sorted(set.union(*sets)),
                    stableRecall=len(common)/len(cases) if cases else None,
                    counts={k:len(r[field]) for k,r in results.items()})

    return dict(referenceCount=len(cases), runs=results, detected=stage('detected'), accepted=stage('accepted'))
