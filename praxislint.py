"""Select engineering practices. Only reads the bundled catalog and supplied facts."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
CAT = ROOT / 'catalog'
LEVELS = ('must', 'should', 'may')


def mapping(name):
    values = {}
    for row in (CAT / name).read_text(encoding='utf8').splitlines():
        key, text, extra = row.split('\t')
        if key in values or not text or not extra:
            raise ValueError(f'{name}: {key}')
        values[key] = [text, extra]
    return values


def load():
    facts = mapping('facts.tsv')
    sources = mapping('sources.tsv')
    examples = json.loads((CAT / 'examples.json').read_text(encoding='utf8'))
    for name, keys in examples.items():
        if len(keys) != len(set(keys)) or set(keys) - facts.keys():
            raise ValueError(name)
    with (CAT / 'rules.tsv').open(encoding='utf8', newline='') as f:
        rules = list(csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE))
    ids = set()
    for r in rules:
        key = r['id']
        if key in ids or not re.fullmatch(r'[A-Z]+-\d{3}', key):
            raise ValueError(key)
        ids.add(key)
        if None in r or not all(r.values()) or not set(r['sources'].split(',')) <= sources.keys():
            raise ValueError(key)
        active = False
        for level in LEVELS:
            condition = r[level]
            if condition == '-':
                continue
            active = True
            if condition != '*' and set(re.split('[+,]', condition)) - facts.keys():
                raise ValueError(f'{key}: {condition}')
        if not active:
            raise ValueError(key)
    return facts, sources, rules, examples


def evaluate(rule, profile):
    """Return the guaranteed floor, strongest possible level and unresolved facts."""
    possible = None
    questions = set()
    for level in LEVELS:
        if rule[level] == '-':
            continue
        pending = set()
        for term in rule[level].split(','):
            keys = [] if term == '*' else term.split('+')
            if any(profile.get(k) is False for k in keys):
                continue
            missing = {k for k in keys if profile.get(k) is None}
            if not missing:
                return dict(level=level, ceiling=possible or level, unknown=sorted(questions))
            pending.update(missing)
        if pending:
            possible = possible or level
            questions.update(pending)
    return dict(level='unknown' if possible else 'na', ceiling=possible or 'na',
                unknown=sorted(questions))


def select(profile, area=None):
    facts, _, rules, _ = load()
    if not isinstance(profile, dict) or set(profile) - facts.keys():
        raise ValueError('Expected a JSON object with known fact names')
    if any(v is not None and type(v) is not bool for v in profile.values()):
        raise ValueError('Fact values must be true, false or null')
    if area and area not in {r['id'].split('-')[0] for r in rules}:
        raise ValueError('Unknown area')
    return [dict(id=r['id'], **evaluate(r, profile), requirement=r['requirement'],
                 check=r['check']) for r in rules if not area or r['id'].startswith(area+'-')]


def render():
    facts, sources, rules, examples = load()
    payload = json.dumps([facts, sources, rules, examples], ensure_ascii=False)
    page = (ROOT / 'docs/template.html').read_text(encoding='utf8')
    return page.replace('/*CATALOG*/', payload.replace('<', r'\u003c'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['select', 'build', 'check'])
    p.add_argument('--area', help='single area code, e.g. ARC')
    args = p.parse_args()
    try:
        if args.action == 'select':
            print(json.dumps(select(json.load(sys.stdin), args.area), ensure_ascii=False, indent=2))
        elif args.action == 'build':
            (ROOT / 'catalog.html').write_text(render(), encoding='utf8')
        else:
            if (ROOT / 'catalog.html').read_text(encoding='utf8') != render():
                p.error('Rebuild catalog.html')
            print('OK:', len(load()[2]), 'rules')
    except (ValueError, KeyError, OSError) as err:
        p.error(str(err))


if __name__ == '__main__':
    main()
