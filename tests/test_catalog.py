import itertools
import re
import unittest
from pathlib import PurePosixPath
from bundle import files
from praxislint import load, evaluate, select, render, ROOT, LEVELS


class Catalog(unittest.TestCase):
    def setUp(self):
        self.facts, _, self.rules, self.examples = load()

    def profile(self, name):
        keys = self.examples[name]
        return {k: k in keys for k in self.facts}

    def active(self, profile):
        return {r['id']: r['level'] for r in select(profile) if r['level'] != 'na'}

    def test_script(self):
        result = {r['id'] for r in select(self.profile('Локальный скрипт'), kind='product') if r['level']=='must'}
        self.assertEqual(set(result), {'TST-001', 'SEC-001', 'DEV-001'})

    def test_short_dangerous_tool(self):
        result = self.active(self.profile('Очистка данных'))
        for key in ('DAT-001', 'DAT-002', 'DAT-007'):
            self.assertEqual(result[key], 'must')
        self.assertNotIn('OPS-001', result)

    def test_deployment_independent_of_brand(self):
        ci = self.active(self.profile('API · CI / werf'))
        pull = self.active(self.profile('API · GitOps'))
        self.assertNotIn('DEL-005', ci)
        self.assertEqual(pull, {**ci, 'DEL-005': 'must'})

    def test_uncertainty(self):
        row = select({'boundary': True}, 'ARC')[0]
        self.assertEqual((row['level'], row['ceiling'], row['unknown']),
                         ('should', 'must', ['critical']))
        self.assertEqual(select({}, 'ARC')[0]['level'], 'unknown')
        self.assertEqual(select({'boundary': False}, 'ARC')[0]['level'], 'na')

    def test_inputs(self):
        for profile in ({'typo': True}, {'team': 0}, {'job': 'false'}, []):
            with self.assertRaises(ValueError):
                select(profile)

    def test_all_reachable_and_sound(self):
        # Enumerate completions of every local partial assignment.
        order = ['na', 'may', 'should', 'must']
        for r in self.rules:
            keys = sorted(set(re.findall('[a-z0-9]+', ' '.join(r[l] for l in LEVELS))))
            reached = set()
            for values in itertools.product([True, False, None], repeat=len(keys)):
                p = dict(zip(keys, values))
                missing = [k for k in keys if p[k] is None]
                complete = [dict(p, **dict(zip(missing, v))) for v in
                            itertools.product([True, False], repeat=len(missing))]
                def expected(q):
                    for level in LEVELS:
                        for expr in r[level].split(','):
                            if expr == '*' or all(q.get(k, False) for k in expr.split('+')):
                                return order.index(level)
                    return 0
                outcomes = [expected(q) for q in complete]
                got = evaluate(r, p)
                floor = 'unknown' if min(outcomes) == 0 < max(outcomes) else order[min(outcomes)]
                self.assertEqual((got['level'], got['ceiling']), (floor, order[max(outcomes)]), r['id'])
                # A question matters if changing only that bit changes some completion.
                possible = dict(zip(itertools.product([True,False],repeat=len(missing)),outcomes))
                relevant = {key for i,key in enumerate(missing) for bits,n in possible.items()
                            if bits[i] and possible[bits[:i]+(False,)+bits[i+1:]]!=n}
                self.assertEqual(got['unknown'],sorted(relevant),(r['id'],p))
                reached.add(got['level'])
            for level in LEVELS:
                if r[level] != '-':
                    self.assertIn(level, reached, r['id'])

    def test_bundle(self):
        all_files = dict(files())
        for name, data in all_files.items():
            if not name.endswith(".md"):
                continue
            for link in re.findall(r'\]\(([^)]+)\)', data.decode()):
                if not link.startswith('https://'):
                    self.assertIn(str(PurePosixPath(name).parent / link), all_files)
        all_text = b'\n'.join(all_files.values()).decode()
        for r in self.rules:
            self.assertEqual(all_text.count('## '+r['id']+'\n'), 1)

    def test_html(self):
        self.assertEqual((ROOT / 'catalog.html').read_text(encoding='utf8'), render())
