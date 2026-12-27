"""Keep discovered locations and evidence tied to the original snapshot path."""
from collections import Counter
import unittest
from unittest.mock import patch

import depth
import discovery
import evidence
import flow_sources
import flows
import invariants
import program
import registrations
from test_flows import operation
from test_invariants import card
from test_waves import plan
from waves import index


class SourceIdentity(unittest.TestCase):
    def test_leading_space_is_part_of_a_path(self):
        bounds = {' spec.md': 1, 'spec.md': 2, 'unknown.md': 1}
        for value, expected in [(' spec.md:2', 'outside'), (' unknown.md:1', 'unindexed'),
                                ('spec.md:2', None)]:
            with self.subTest(value=value):
                point, = flow_sources.addresses(value, bounds)
                issue = flow_sources.coordinate_issue(point, bounds)
                self.assertEqual((issue or {}).get('reason'), expected)
        self.assertEqual(list(flow_sources.addresses(' spec.md:1, spec.md:2;  spec.md:1', bounds)),
                         [(' spec.md', 1, 1), ('spec.md', 2, 2), ('spec.md', 1, 1)])

    def test_linked_check_and_stage_use_their_own_limits(self):
        for field in ('stage/1', 'check/F1.1'):
            for limit, other in [(1, 2), (2, 1)]:
                with self.subTest(field=field, limit=limit):
                    flow = operation(source='a:1')
                    flow['stages'][0]['source'] = ' spec.md:2' if field == 'stage/1' else 'a:1'
                    checks = [dict(key='F1.1', source=' spec.md:2' if field == 'check/F1.1' else 'a:1')]
                    results = [dict(flow='ship', case='retry', source='a:1', refs=['F1.1'], status='FAIL')]
                    bounds = {'a': 1, 'job': 3, ' spec.md': limit, 'spec.md': other}
                    gaps = flow_sources.check_map(dict(flows=[flow]), bounds, results, checks)['open']
                    self.assertEqual([(g['field'], g['reason'], g['limit']) for g in gaps],
                                     [(field, 'outside', 1)] if limit == 1 else [])
                    flow_sources.annotate(results, gaps)
                    items = [dict(evidence=checks, readyForHandoff=True, handoffBlockers=[])]
                    flow_sources.hold_unverified(items, dict(results=results))
                    self.assertEqual(items[0]['readyForHandoff'], limit == 2)

    def test_invariant_source_uses_an_unambiguous_declaration(self):
        for raw, declared, expected in [
                ('main.py', 'main.py:7', 'main.py:7'),
                ('commands.json#/0', 'commands.json:3', 'commands.json:3'),
                ('app.py:3', 'app.py:9', 'app.py:3'),
                ('other.py', 'main.py:7', 'other.py'),
                (' main.py', 'main.py:7', ' main.py'),
                ('main.py', 'main.py:7, main.py:12', 'main.py'),
                ('main.py', 'main.py:0', 'main.py'),
                ('main.py#/0', 'main.py:7', 'main.py#/0'),
                ('commands.json#/x', 'commands.json:3', 'commands.json#/x')]:
            with self.subTest(raw=raw, declared=declared):
                paths = index(plan(1))
                paths['E1'].update(source=raw, context=dict(source=declared))
                source = invariants.operation(card(), paths, [])['stages'][0]['source']
                self.assertEqual(source, expected)

    def test_generated_list_cannot_hide_another_leading_space(self):
        paths = index(plan(2))
        paths['E1'].update(source=' a.py:1')
        paths['E2'].update(source=' b.py:2')
        flow = invariants.operation(card(paths=['E1', 'E2']), paths, [])
        flows.validate(flow, paths)
        bounds = {' a.py': 1, ' b.py': 1, 'b.py': 2, 'daemon.py': 1, 'routes.py': 2}
        issue, = flow_sources.check_map(dict(flows=[flow]), bounds)['open']
        self.assertEqual((issue['reason'], issue['limit']), ('outside', 1))
        bounds.update({' b.py': 2, 'b.py': 1})
        self.assertFalse(flow_sources.check_map(dict(flows=[flow]), bounds)['open'])

    def test_declaration_is_shared_even_if_the_card_mentions_only_one_entry(self):
        paths = index(plan(2))
        for n, path in enumerate(paths.values()):
            path.update(unit=1, source=f'commands.json#/{n}', context=dict(source='commands.json:3'))
        flow = invariants.operation(card(), paths, [])
        self.assertEqual(flow['stages'][0]['source'], 'commands.json#/0')
        issues = flow_sources.check_map(dict(flows=[flow]), {'daemon.py': 1, 'routes.py': 2,
                                                            'commands.json': 3})['open']
        self.assertEqual([i['field'] for i in issues], ['stage/1'])

    def test_declarations_in_compiled_and_automatic_flows_preserve_inventory(self):
        files = [('commands.json', '[\n{"method":"GET","name":"show"}\n]'), ('main.py', 'print(1)')]
        with patch.object(discovery, 'blobs', return_value=files):
            draft = discovery.discover('.', 'a'*40)
        for op, at in zip(draft['audit']['operations'], ['commands.json:2', 'main.py:1']):
            op.update(source=at, effect='read', risk='low', reason='local')
        cards = [card(paths=[key], at='main.py:1', evidence=[], risk='low') for key in ('E1', 'E2')]
        compiled = flows.from_cards(draft, cards)
        state = dict(discoverPromises=True, plan=draft, history=[dict(reply=dict(invariants=cards))],
                     critical=[])
        program.add_promises(state)
        self.assertEqual(compiled, state['flows'])
        self.assertEqual([e['source'] for e in compiled['entries']], ['commands.json#/0', 'main.py'])
        self.assertEqual(flow_sources.check_map(compiled, {'commands.json': 3, 'main.py': 1})['open'], [])
        gap, = flow_sources.check_map(compiled, {'commands.json': 1, 'main.py': 1})['open']
        self.assertEqual((gap['field'], gap['reason']), ('stage/1', 'outside'))

    def test_discovered_decorators_count_git_lines(self):
        for sep, line in [('\r', 1), ('\r\n', 2), ('\n', 2), ('\r\r\n\r\n\r', 3)]:
            with self.subTest(sep=sep):
                code = '# first' + sep + '@cli.command()\ndef status(): ...\n'
                self.assertEqual(list(registrations.python_sites(code, Counter())), [('command', 'status', line)])
        code = ("# start\rsubs.add_parser('list')\r\ndef add(name):\r    subs.add_parser(name)\n"
                "add('read')\rsubs.add_parser(dynamic)")
        self.assertEqual(list(registrations.sites('cli.py', code, Counter())),
                         [('command', 'list', 1), ('command', 'read', 3), ('unresolved', 'command', 3)])

    def test_unsupported_path_count_is_per_entry_and_does_not_expand_the_filter(self):
        for directory, supported in [('item', True), ('+item', True), ('[id]', False), ('@item', False)]:
            with self.subTest(directory=directory):
                path = f'src/app/{directory}/route.ts'
                body = 'r.get("/read", get)\nr.post("/write", post)'
                with patch.object(discovery, 'blobs', return_value=[(path, body)]):
                    inventory = discovery.discover('.', 'a'*40)['inventory']
                self.assertEqual(len(inventory['entries']), 2)
                self.assertEqual(inventory['stats'].get('unsupportedPathEntries', 0), 0 if supported else 2)
                self.assertEqual(bool(evidence.safe_path(path)), supported)
                at = inventory['entries'][0]['source']
                if supported:
                    depth.location(at)
                else:
                    with self.assertRaisesRegex(ValueError, 'manual') as err:
                        depth.location(at)
                    self.assertNotIn(path, str(err.exception))
