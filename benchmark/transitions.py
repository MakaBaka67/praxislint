"""Optional reading order experiment. Coordinates never imply evidence or a verdict."""
import argparse
import json
from pathlib import Path

import depth
import flows
from assessment import array, fields, require, text
from benchmark import delivery, read, window
from discovery import fingerprint

FORMAT = 'praxislint-transitions-1'
RISKS = ('high', 'medium', 'low')


def point(address, files, bounds):
    depth.location(address, bounds)
    name, n = address.rsplit(':', 1)
    require(files[name][int(n)-1].strip(), 'Expected a nonblank source line')
    return name, int(n)


def plan(mapping, document, links, data, limits, policy):
    """Only a reviewer can establish a transition and its condition."""
    require(policy in ('free', 'guided'), 'Expected free or guided reading')
    rebuilt = flows.compile_map(mapping, document['flows'])
    require(fingerprint(rebuilt) == fingerprint(document) and data['revision'] == rebuilt['revision'],
            'Map, flows or revision changed')
    files = data['files']
    bounds = {k:len(v) for k,v in files.items()}
    index = {f['id']:f for f in rebuilt['flows']}
    seen = set()
    ordered = []
    for link in array(links):
        fields(link, 'operation after at condition')
        key, pos = text(link['operation']), link['after']
        require(key == link['operation'] and key in index, 'Unknown operation')
        stages = index[key]['stages']
        require(type(pos) is int and 1 <= pos < len(stages) and (key,pos) not in seen,
                'Expected a unique adjacent stage pair')
        seen.add((key,pos))
        start, end = [s['source'] for s in stages[pos-1:pos+1]]
        require(start != end, 'A transition needs two different locations')
        for address in (start, end, link['at'], index[key]['source']):
            point(address, files, bounds)
        text(link['condition'])
        ordered.append(dict(link, risk=index[key]['risk'], start=start, end=end))
    ordered.sort(key=lambda t:(RISKS.index(t['risk']), t['operation'], t['after']))
    require(limits['bytes'] >= 8 and limits['reads'] >= 2, 'Window too small for two phases')
    return dict(format=FORMAT, policy=policy, revision=data['revision'], snapshot=fingerprint(files),
                flowDigest=fingerprint(rebuilt), job=fingerprint(limits), links=ordered)


def configure(directory, mapping, document, links, policy):
    """Commit policy and counters together before the first read."""
    d = Path(directory)
    lock = d/'reading'
    lock.mkdir()
    tmp = lock/'usage.json'
    try:
        delivery.counts(d)
        usage = read(d/'usage.json')
        require(usage['reads'] == 0 and 'routing' not in usage, 'Use a fresh tracked window')
        config = plan(mapping, document, links, read(d/'snapshot.json'), window.bounds(d), policy)
        usage.update(routing=config, routingDigest=fingerprint(config))
        tmp.write_text(json.dumps(usage, ensure_ascii=False), encoding='utf8')
        # Retain a policy pin outside the mutable ledger. A retry after a
        # failed ledger replacement must finish with the same policy.
        pin = d/'routing.json'
        if pin.exists():
            require(read(pin) == usage['routingDigest'], 'Different reading policy')
        else:
            marker = lock/'routing.json'
            marker.write_text(json.dumps(usage['routingDigest']), encoding='utf8')
            marker.replace(pin)
        tmp.replace(d/'usage.json')
        return usage['routingDigest']
    finally:
        (lock/'routing.json').unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
        lock.rmdir()


def coordinates(link):
    for field in ('start','end'):
        name, n = link[field].rsplit(':', 1)
        yield name, int(n)


def pending(links, hits):
    """One observed endpoint. Deduplicate destinations, including reverse edges."""
    queued = set()
    for link in links:
        start, end = coordinates(link)
        if (start in hits) == (end in hits):
            continue
        address = end if start in hits else start
        if address not in queued:
            queued.add(address)
            yield address


def batch(files, links, hits, remaining):
    """Prefer complete endpoints, then nearby lines. Never clip or reissue a line."""
    room = min(remaining, window.MAX_REPLY)
    queued = list(pending(links, hits))
    chosen = {}
    for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4):
        for name, n in queued:
            if offset and (name,n) not in chosen:
                continue
            i = n + offset
            if not 1 <= i <= len(files[name]) or (name,i) in hits or (name,i) in chosen:
                continue
            line = f'{name}:{i} {files[name][i-1]}\n'
            cost = len(line.encode())
            if cost <= room:
                chosen[name,i] = line
                room -= cost
    keys = sorted(chosen)
    return ''.join(chosen[k] for k in keys), keys


def checkpoint(folder, usage, data, limits):
    config = usage.get('routing')
    pin = folder/'routing.json'
    require(pin.is_file() and read(pin) == usage.get('routingDigest') and
            isinstance(config, dict) and config.get('format') == FORMAT and
            usage.get('routingDigest') == fingerprint(config) and
            config['revision'] == usage['revision'] == data['revision'] and
            config['snapshot'] == usage['snapshot'] and config['job'] == fingerprint(limits),
            'Reading policy, snapshot or assignment changed')
    total = limits['bytes']
    threshold = total - total//4
    edges = config['links']
    guided = config['policy'] == 'guided'
    log = []

    def decide(hits, used):
        left = total-used
        if used < threshold:
            return threshold-used, '', []
        if guided and left:
            body, locations = batch(data['files'], edges, hits, min(left,total//4))
            if locations:
                return left, body, locations
        return left, '', []

    def replay(row, hits, end, locations):
        limit, body, expected = decide(hits, end)
        require(row['end']-end <= min(limit,window.MAX_REPLY) and
                bool(expected) == (row['mode']=='next'), 'Wrong phase or receipt size')
        if expected:
            require(row['end']-end == len(body.encode()) and expected == locations,
                    'Changed transition delivery')
            issued = set(expected)
            log.append(dict(read=row['number'], bytes=row['end']-end,
                            targets=[f'{p}:{n}' for p,n in pending(edges,hits) if (p,n) in issued]))

    require(usage['reads'] <= limits['reads'] and usage['bytes'] <= total, 'Excess usage')
    hits = delivery.counts(folder, replay=replay, committed=(usage, data))
    limit, body, expected = decide(hits, usage['bytes'])
    return limit, body, expected, hits, log


def report(directory):
    d = Path(directory)
    usage = read(d/'usage.json')
    limits = window.bounds(d)
    _, _, expected, hits, log = checkpoint(d, usage, read(d/'snapshot.json'), limits)
    config = usage['routing']
    exhausted = usage['reads'] >= limits['reads'] or usage['bytes'] >= limits['bytes']
    rows = []
    for link in config['links']:
        start, end = coordinates(link)
        rows.append(dict(link, startIssued=start in hits, endIssued=end in hits))
    return dict(format=FORMAT, revision=usage['revision'], policy=config['policy'],
                routingDigest=usage['routingDigest'], reads=usage['reads'], bytes=usage['bytes'],
                next='stop' if exhausted else 'next' if expected else 'free',
                guided=log, links=rows, both=sum(r['startIssued'] and r['endIssued'] for r in rows),
                pending=sum(r['startIssued'] != r['endIssued'] for r in rows),
                neither=sum(not r['startIssued'] and not r['endIssued'] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    commands = parser.add_subparsers(dest='mode', required=True)
    start = commands.add_parser('configure')
    for arg in ('map', 'flows', 'links'):
        start.add_argument('--'+arg, type=Path, required=True)
    start.add_argument('--policy', choices=['free','guided'], required=True)
    commands.add_parser('report')
    args = parser.parse_args()
    try:
        if args.mode == 'configure':
            print(configure(args.directory, read(args.map), read(args.flows), read(args.links), args.policy))
        else:
            print(json.dumps(report(args.directory), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
