"""Partial profiles. Specify only what is known for this operation."""
import unittest

from assessment import run
from praxislint import select


class Calibration(unittest.TestCase):
    def check_profile(self, yes, no, expected):
        facts = {k: value for value, keys in [(True,yes), (False,no)] for k in keys.split()}
        self.assertFalse(set(yes.split()) & set(no.split()))
        rows = {r['id']: r for r in select(facts,kind='product')}
        for key, level in expected.items():
            with self.subTest(rule=key, yes=yes, no=no):
                self.assertIn(key, rows)
                self.assertEqual(rows[key]['level'], level)
        return rows

    def test_preview_is_a_contract(self):
        self.check_profile('cli preview machineout','remote effect ui uncertain',
                           {'DEV-011':'must','DEV-007':'should','DAT-001':'na','UX-008':'na'})
        self.check_profile('cli machineout','preview uncertain ui',
                           {'DEV-011':'na','UX-008':'na'})
        self.check_profile('cli','',{'DEV-011':'unknown'})

    def test_lost_acknowledgement(self):
        for surface in ('cli','ui'):
            self.check_profile(surface+' uncertain effect','preview retry',
                               {'UX-008':'must','DAT-001':'must','REL-009':'na','DEV-011':'na'})
            self.check_profile(surface,'uncertain',{'UX-008':'na'})
        self.check_profile('cli effect','ui',{'UX-008':'unknown'})

    def test_maintenance_is_not_the_same_as_a_single_run(self):
        self.check_profile('k8s prod process','worker service continuous job',
                           {'OPS-003':'na','OBS-002':'na'})
        self.check_profile('k8s prod','worker service',{'OPS-003':'unknown'})
        self.check_profile('k8s prod worker queue','job',{'OPS-003':'should','OBS-002':'na'})
        self.check_profile('k8s critical service','',{'OPS-003':'must'})
        self.check_profile('k8s continuous','worker service',{'OPS-003':'must'})

    def test_route_change_after_output(self):
        for remote, negative, level in [('remote','','must'),('','remote','should')]:
            self.check_profile('ai stream reroute '+remote,negative,{'AI-013':level})
        self.check_profile('ai stream remote','reroute',{'AI-013':'na','API-006':'must'})
        rows = self.check_profile('ai stream remote','',{'AI-013':'unknown'})
        self.assertEqual(rows['AI-013']['unknown'], ['reroute'])
        self.check_profile('ai remote reroute','stream',{'AI-013':'na','API-006':'na'})

    def test_partial_inputs_never_create_work_by_themselves(self):
        op = dict(component='tool', operation='apply', paths=['direct'],
                  facts=[dict(key=k, value=True, source='contract') for k in ('cli','uncertain','effect')])
        request = dict(mode='audit', revision='sample', window='snapshot', operations=[op])
        report = run(request, True)
        self.assertEqual(report['tasks'], [])
        self.assertEqual(report['operations'][0]['selected']['UX-008']['status'], 'SKIPPED')
        op['observations'] = [dict(id='UX-008',path='direct',status='UNKNOWN',
                                   source='Need transcript for lost reply')]
        result = run(request, True)
        self.assertEqual(result['tasks'], [])
        self.assertEqual(result['operations'][0]['selected']['UX-008']['status'], 'UNKNOWN')
