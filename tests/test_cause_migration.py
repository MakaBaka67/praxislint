"""A legacy checksum helps read an archive but cannot identify a task on a new object."""
from copy import deepcopy
import unittest

import brief
from discovery import fingerprint
from program import legacy_cause_ref, program
from test_contract_path import action
from test_late_causes import PROJECT, late, pick, reviewed, waiting


class CauseMigration(unittest.TestCase):
    def test_reference_requires_matching_version_and_explicit_selection(self):
        current = program(waiting(action()), report=True)
        notes = pick(current)
        legacy = deepcopy(current)
        del legacy['causeRefVersion']
        with self.assertRaises(ValueError):
            brief.build(notes, legacy, PROJECT)
        row, = legacy['checks']
        record, = legacy['causeIndex'].values()
        record['ref'] = legacy_cause_ref(legacy, row, record)
        legacy['causeDigest'] = fingerprint(legacy['causeIndex'])
        old_notes = pick(legacy)
        with self.assertRaisesRegex(ValueError, 'Re-export'):
            brief.build(old_notes, legacy, PROJECT)
        with self.assertRaises(ValueError):
            brief.build(old_notes, current, PROJECT)
        data = brief.build(dict(old_notes, tasks=[]), legacy, PROJECT)
        self.assertEqual(data['causes'][0]['cause'], action()['cause'])
        self.assertIn('Re-export', brief.markdown(data))
        for value in (None, 2.0, True, '2', 5):
            with self.assertRaises(ValueError):
                brief.build(notes, dict(current, causeRefVersion=value), PROJECT)
        for field in ('causeIndex', 'causeDigest'):
            altered = dict(current)
            del altered[field]
            with self.assertRaises(ValueError):
                brief.build(notes, altered, PROJECT)

    def test_suspension_is_not_a_current_verdict(self):
        state = reviewed(waiting(action()))
        notes = pick(program(state, report=True))
        changed = late(state)
        data = brief.build(notes, changed, PROJECT)
        cause, = data['causes']
        self.assertEqual(cause['review'], 'suspended')
        self.assertEqual(cause['priorReview']['decision'], 'confirmed')
        for view in (brief.markdown(data), brief.html(data)):
            for detail in ('suspended', 'review.md:1', 'terms.md:8', 'confirmed'):
                self.assertIn(detail, view)
        for mutation in ('cause', 'omit', 'draft', 'status'):
            forged = deepcopy(changed)
            row, = forged['checks']
            index = forged['causeIndex']
            if mutation == 'cause':
                row['reportedAction']['cause'] = 'another cause'
            elif mutation == 'omit':
                index.clear()
            elif mutation == 'status':
                row['status'] = 'PASS'
            else:
                index[row['key']]['draft'] = dict(priority='P2', fix='fix', acceptance='test')
                row['decision'] = 'pending'
            forged['causeDigest'] = fingerprint(index)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                brief.build(dict(notes, tasks=[]), forged, PROJECT)
