"""A selected address and an author's example never attest to a review."""
import json
import unittest

import brief
from program import program
from test_clarification import custom, verify
from test_contract_path import action
from test_program import answer
from test_waves import plan


class BriefBinding(unittest.TestCase):
    project = {'id': 'local-reader'}

    def setUp(self):
        self.notes = json.loads((brief.pl.ROOT / 'examples/brief.json').read_text(encoding='utf8'))

    def pending(self, *groups):
        mapping = plan(len(groups))
        for i, operation in enumerate(mapping['audit']['operations']):
            operation.update(component=f'reader{i}', operation='run')
        state = program(mapping, width=8, project=self.project, limit=5)
        replies = []
        for job in state['jobs']:
            reply = answer(job)
            if job['intent'] == 'trace':
                subject, = reply['subjects']
                reply['subjects'] = [dict(subject, paths=[path], checks=checks)
                                     for path, checks in zip(subject['paths'], groups)]
            replies.append(reply)
        return program(state, replies)

    def reviewed(self, state, verdict='confirmed'):
        job, = state['jobs']
        reply = verify(job, verdict)
        for item in reply['verdicts']:
            item.pop('rootCause', None)
        return program(state, [reply])

    def select(self, state, *addresses):
        report = program(state, report=True)
        self.assertEqual(len(report['causeIndex']), len(addresses))
        tasks = [dict(key=f'T{i}', ref=record['ref'], at=at, reason='Protect the input order',
                      counterexample=f'Author control {i} <ordinary>')
                 for i, (record, at) in enumerate(zip(report['causeIndex'].values(), addresses), 1)]
        return dict(self.notes, revision=report['revision'], tasks=tasks), report

    def test_exact_address_or_one_line_in_a_cited_range(self):
        cases = [
            ('data+worker.py:4', ['data+worker.py:4'], ['worker.py:4', 'data+worker.py:40']),
            ('src/old worker.py:40', ['src/old worker.py:40'],
             ['worker.py:40', 'old worker.py:40', 'src/old worker.py:4']),
            ('src/Notes (v1).md:4-7, other.py:16 · read inputs',
             ['src/Notes (v1).md:4', 'src/Notes (v1).md:6', 'other.py:16'],
             ['src/Notes (v1).md:8', 'other.py:6', 'src/Notes (v1).md:16']),
            ('a.py:2–4 и b c.py:8–12; a.py:21',
             ['a.py:4', 'b c.py:9', 'b c.py:12', 'a.py:21'],
             ['c.py:8', 'a.py:5', 'a.py:10', 'b c.py:13']),
            ('a.py:4 and sub/b+name.py:2', ['sub/b+name.py:2'], ['name.py:2']),
            ('a.py:4 · src/тест (1).py:5', ['src/тест (1).py:5'], ['тест (1).py:5']),
        ]
        for source, valid, invalid in cases:
            state = self.pending([custom(source=source)])
            notes, report = self.select(state, valid[0])
            for at in valid + invalid:
                with self.subTest(source=source, at=at):
                    notes['tasks'][0]['at'] = at
                    if at in valid:
                        data = brief.build(notes, report, self.project)
                        self.assertEqual(data['tasks'][0]['source'], at)
                        self.assertEqual(data['causes'][0]['source'], source)
                        self.assertFalse(data['tasks'][0]['readyForHandoff'])
                    else:
                        with self.assertRaisesRegex(ValueError, 'Address absent'):
                            brief.build(notes, report, self.project)

    def test_malformed_or_ambiguous_coordinates_do_not_bind(self):
        for source in ('reader.py:4-2', 'reader.py:4–', 'reader.py:4.2', 'reader.py:4:6',
                       'reader.py:4a', 'reader.py:4 - 9', '../reader.py:4', 'other/reader.py:4',
                       ' reader.py:4', 'reader.py:4 – 7 read', 'reader.py:4 — 7', 'prefix:bad reader.py:4'):
            with self.subTest(source=source):
                state = self.pending([custom(source=source)])
                notes, report = self.select(state, 'reader.py:4')
                with self.assertRaisesRegex(ValueError, 'Address absent'):
                    brief.build(notes, report, self.project)

    def test_two_components_with_the_same_target_cause_and_effect(self):
        state = self.pending([dict(action(), source='left.py:1')],
                             [dict(action(), source='right.py:2', fix='propagate failure')])
        notes, report = self.select(state, 'left.py:1', 'right.py:2')
        pending = brief.build(notes, report, self.project)
        self.assertEqual([item['paths'] for item in pending['causes']], [['E1'], ['E2']])
        self.assertEqual([item['readyForHandoff'] for item in pending['tasks']], [False, False])
        checked = brief.build(notes, program(self.reviewed(state), report=True), self.project)
        self.assertEqual(len({item['backlogKey'] for item in checked['causes']}), 2)
        self.assertEqual([item['state'] for item in checked['causes']], ['ready', 'ready'])

    def test_same_source_on_different_entry_paths(self):
        state = self.pending([action()], [action()])
        notes, report = self.select(state, 'client:4', 'client:4')
        pending = brief.build(notes, report, self.project)
        self.assertEqual([item['paths'] for item in pending['causes']], [['E1'], ['E2']])
        self.assertEqual([item['readyForHandoff'] for item in pending['tasks']], [False, False])

    def test_distinct_implementations_on_the_same_path(self):
        other = dict(action(), id=custom()['id'], basis=custom()['basis'],
                     source='worker:4', fix='raise a separate error')
        state = self.pending([action(), other])
        notes, report = self.select(state, 'client:4', 'worker:4')
        data = brief.build(notes, report, self.project)
        self.assertEqual([row['source'] for row in data['tasks']], ['client:4', 'worker:4'])
        self.assertFalse(any(task['readyForHandoff'] for task in data['tasks']))

    def test_equivalent_sets_of_lines_in_draft_proposals(self):
        first = dict(action(), source='client:4–6')
        for other, same in [('client:4, client:5-6', True), ('client:4, client:6', False)]:
            second = dict(first, id=custom()['id'], basis=custom()['basis'], source=other)
            notes, report = self.select(self.pending([first, second]), 'client:4', 'client:6')
            if same:
                with self.assertRaisesRegex(ValueError, 'Duplicate proposal'):
                    brief.build(notes, report, self.project)
            else:
                self.assertEqual(len(brief.build(notes, report, self.project)['tasks']), 2)

    def test_choosing_different_lines_is_not_a_second_proposal(self):
        first = dict(action(), source='client:4–6, guide:2 · seen once')
        duplicate = dict(first, id=custom()['id'], basis=custom()['basis'],
                         source='guide:2, client:4-6 · another rule')
        state = self.pending([first, duplicate])
        notes, report = self.select(state, 'client:4', 'guide:2')
        with self.assertRaisesRegex(ValueError, 'Duplicate proposal'):
            brief.build(notes, report, self.project)

    def test_same_repair_and_effect_under_distinct_ids_still_needs_one_proposal(self):
        duplicate = dict(action(), id=custom()['id'], basis=custom()['basis'])
        state = self.pending([action(), duplicate])
        notes, report = self.select(state, 'client:4', 'client:4')
        with self.assertRaisesRegex(ValueError, 'Duplicate proposal'):
            brief.build(notes, report, self.project)
        data = brief.build(dict(notes, tasks=notes['tasks'][:1]), report, self.project)
        self.assertEqual(len(data['tasks']), 1)
        self.assertEqual(len(data['causes']), 2)

    def test_author_and_reviewer_controls_are_kept_separate(self):
        state = self.pending([custom()])
        notes, report = self.select(state, 'routes.py:4')
        for decision in ('pending', 'disputed', 'confirmed'):
            with self.subTest(decision=decision):
                export = report if decision == 'pending' else program(self.reviewed(state, decision), report=True)
                data = brief.build(notes, export, self.project)
                cause, = data['causes']
                self.assertEqual(cause.get('authorCounterexample'), notes['tasks'][0]['counterexample'])
                self.assertEqual(data['program'], export)
                self.assertIn('Контрпример автора', brief.markdown(data))
                self.assertIn('Author control 1 &lt;ordinary&gt;', brief.html(data))
                if decision == 'confirmed':
                    item, = data['backlog']['items']
                    self.assertEqual(item['evidence'][0]['counterexample'], 'no alternate reader')
                    self.assertNotIn('Author control', json.dumps(item))
                else:
                    self.assertFalse(data['backlog']['items'])

    def test_sample_is_explicitly_unlinked_in_every_view(self):
        for lang in ('ru', 'en'):
            with self.subTest(lang=lang):
                notes = dict(self.notes, lang=lang)
                data = brief.build(notes)
                self.assertEqual(data['completion'], 'SAMPLE')
                self.assertFalse(data['tasks'][0]['readyForHandoff'])
                self.assertIn('--program', data.get('sampleWarning', ''))
                for view in (brief.markdown(data), brief.html(data)):
                    self.assertIn(data['sampleWarning'], view)
                report = program(program(plan(1), limit=0), report=True)
                linked = brief.build(dict(notes, revision=report['revision']), report)
                self.assertNotIn('sampleWarning', linked)
                self.assertNotIn(data['sampleWarning'], brief.html(linked))

    def test_linked_task_cannot_silently_fall_back_to_a_sample(self):
        notes, _ = self.select(self.pending([custom()]), 'routes.py:4')
        with self.assertRaisesRegex(ValueError, '--program'):
            brief.build(notes)

    def test_task_binding_does_not_restart_in_prose(self):
        import handoff
        import flow_sources
        for delimiter in (', ', '; ', ',\u00a0', ',\n ', ';\u2009'):
            for trailing in ('', delimiter+'also late', delimiter+'tests.py:3'):
                source = 'reader.py:4 failed at 09:15'+delimiter+'11:45 UTC'+trailing
                expected = tuple(sorted(a for a in flow_sources.addresses(source,{}) if a))
                with self.subTest(source=source):
                    self.assertNotIn(('11',45,45), expected)
                    self.assertEqual(handoff.cited_addresses(source),expected)
                    self.assertEqual(handoff.cited_addresses(source,binding=True),expected)
                    state = self.pending([custom(source=source)])
                    notes, report = self.select(state, '11:45')
                    with self.assertRaisesRegex(ValueError, 'Address absent'):
                        brief.build(notes,report,self.project)

    def test_neither_a_label_nor_an_isolated_time_is_a_task_location(self):
        import handoff
        from itertools import product
        for join, separator, example in product((' · ', ' — ', ' ', '\n', '; '),
                                                 (', ', ',\u00a0', '; ', ' · ', '\n'),
                                                 ('error at 10:15', 'status unknown', 'в 09:15')):
            source='src/r.py:4'+join+example+separator+'11:45 UTC, cases.py:9'
            with self.subTest(source=source):
                for binding in (True, False):
                    self.assertEqual(handoff.cited_addresses(source, binding=binding),
                                     (('cases.py',9,9),('src/r.py',4,4)))
