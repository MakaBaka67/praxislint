"""Regressions for scope, evidence quality and reproducibility of a review."""
from configparser import ConfigParser
import json
import unittest
from unittest.mock import patch

from assessment import run
import bundle
import praxislint as pl


def sample():
    return json.loads((pl.ROOT / 'examples/report.json').read_text(encoding='utf8'))


class ReviewQuality(unittest.TestCase):
    def test_print_fixture_scope_and_grouping(self):
        fixture = pl.ROOT / 'tests/fixtures/dispatch'
        routes = ConfigParser()
        routes.read(fixture / 'routes.ini', encoding='utf8')
        delta = (fixture / 'change.diff').read_text().splitlines()[4:]
        self.assertEqual([line[1:] for line in delta if not line.startswith('-')],
                         (fixture / 'routes.ini').read_text().splitlines())
        self.assertEqual([line[1:] for line in delta if not line.startswith('+')],
                         ['[POST /passes]', 'attempts = 1', '[GET /health]', 'attempts = 1'])
        data = dict(mode='diff', onlyNew=True, revision='field-2', base='field-1',
                    window='field-1..field-2', operations=[])
        for route in routes.sections():
            printing = route == 'POST /passes'
            data['operations'].append(dict(
                component='proxy', operation=route, paths=['timeout'],
                events=['retry.changed'], complete=True, eventSource='change.diff',
                facts=[dict(key='effect', value=printing, source='README.md'),
                       dict(key='retry', value=routes.getint(route, 'attempts') > 1,
                            source='routes.ini')]))
        post, get = data['operations']
        post['observations'] = [dict(
            id=key, path='timeout', status='FAIL', source='change.diff + README.md',
            cause='repeat print on timeout', consequence='two passes',
            fix='one attempt for POST', priority='P1',
            acceptance='lost reply leaves one pass, new request prints again',
            comparison=dict(novelty='new', before='single attempt',
                            change='attempts = 2', after='second print on timeout'))
            for key in ('DAT-001', 'REL-009')]
        get['observations'] = [dict(id='REL-009', path='timeout', status='PASS',
                                    source='README.md permits repeated status reads')]
        result = run(data, True)
        self.assertEqual(len(result['tasks']), 1)
        self.assertEqual(set(result['tasks'][0]['ids']), {'DAT-001', 'REL-009'})
        self.assertIn('DAT-001', result['operations'][1]['excluded'])
        self.assertEqual(result['operations'][1]['coverage']['PASS'], ['REL-009'])

    def test_resilience_change_in_infrastructure(self):
        data = sample()
        op = data['operations'][0]
        op.pop('observations')
        op['facts'].append(dict(key='retry', value=True, source='proxy policy'))
        op['events'] = ['deploy.changed', 'iac.changed']
        control = run(data)['operations'][0]
        self.assertIn('DAT-001', control['excluded'])
        op['events'].append('retry.changed')
        result = run(data)['operations'][0]
        for key in ['REL-002','REL-009','DAT-001']:
            self.assertEqual(result['selected'][key]['level'], 'must')
            self.assertIn('retry.changed', result['selected'][key]['matched'])

    def test_partial_and_missing_evidence_are_not_fixes(self):
        data = sample()
        op = data['operations'][0]
        op['facts'].append(dict(key='service',value=True,source='service contract'))
        op['events'].append('deploy.changed')
        op['observations'] = [
            dict(id='OBS-001',path='web',status='UNKNOWN',source='Platform inaccessible',
                 nextCheck='Check dashboard ownership'),
            dict(id='OBS-001',path='worker',status='PARTIAL',source='Completed first assessment',
                 nextCheck='Assess remaining components')]
        report = run(data, True)
        self.assertEqual(report['tasks'], [])
        self.assertEqual([r['path'] for r in report['followUps']], ['web','worker'])
        op['observations'].append(dict(id='OBS-001',path='import',status='FAIL',source='Complete inventory',
            priority='P2',cause='One required signal missing',consequence='No indication of overload',
            fix='Collect pool saturation',acceptance='Visible saturation when pool is full'))
        report = run(data, True)
        self.assertEqual(len(report['tasks']),1)
        self.assertEqual(len(report['tasks'][0]['evidence']),1)
        self.assertEqual(report['operations'][0]['selected']['OBS-001']['status'],'FAIL')

    def test_legacy_partial_rows_do_not_escalate_or_hide_failures(self):
        data = sample()
        rows = data['operations'][0]['observations']
        partial = dict(rows[1], status='PARTIAL', priority='P0', subgroup='legacy')
        partial.pop('comparison')
        rows.append(partial)
        result = run(data,True)
        self.assertEqual(len(result['tasks']),1)
        self.assertEqual(result['tasks'][0]['priority'],'P1')
        self.assertIn(partial,[row['observation'] for row in result['followUps']])
        rows.append(dict(partial))
        with self.assertRaises(ValueError):
            run(data, True)

    def test_new_scope_filters_before_grouping(self):
        data = sample()
        data['onlyNew'] = True
        rows = data['operations'][0]['observations']
        rows[2].pop('comparison',None)
        self.assertEqual(run(data, True)['tasks'][0]['ids'], ['DAT-001'])
        rows[1]['comparison']['novelty'] = 'existing'
        report = run(data,True)
        self.assertEqual(report['tasks'], [])
        self.assertIn('DAT-001',report['operations'][0]['coverage']['FAIL'])
        self.assertEqual(len(report['omitted']),2)
        data['onlyNew'] = False
        self.assertEqual(len(run(data,True)['tasks'][0]['ids']),2)

    def test_invalid_comparison(self):
        for invalid in [dict(novelty='new'),dict(novelty='new',before=' ',change='delta',after='effect'),
                        dict(novelty='bogus',before='a',change='b',after='c')]:
            data = sample()
            data['operations'][0]['observations'][1]['comparison'] = invalid
            with self.assertRaises(ValueError):
                run(data, True)
        data=sample()
        data.update(mode='audit',onlyNew=True)
        with self.assertRaises(ValueError):
            run(data, True)

    def test_controls_survive_grouping(self):
        task=run(sample(),True)['tasks'][0]
        criteria = ' '.join(task['acceptance'])
        self.assertIn('новое намерение',criteria)
        self.assertIn('другой суммой',criteria)
        self.assertEqual(len(task['evidence']),2)

    def test_omitted_preserves_different_causes_on_the_same_path(self):
        data = sample()
        row = data['operations'][0]['observations'][1]
        row.pop('comparison')
        data['onlyNew'] = True
        data['operations'][0]['observations'] = [row,dict(row,cause='another cause')]
        result = run(data,True)
        self.assertEqual(result['tasks'],[])
        self.assertEqual({r['cause'] for r in result['omitted']}, {row['cause'],'another cause'})

    def test_conflicting_archive_paths_are_rejected_before_hashing(self):
        items = list(bundle._files())
        with patch.object(bundle,'_files',return_value=items + [items[0]]):
            with self.assertRaisesRegex(ValueError,'Duplicate archive entry'):
                list(bundle.files())

    def test_skill_changes_can_be_detected_without_catalog_change(self):
        items = dict(bundle.files())
        before = bundle.skill_digest(bundle.REVIEW,items)
        items['praxislint-review/SKILL.md'] += b'\nExtra instruction\n'
        self.assertNotEqual(before,bundle.skill_digest(bundle.REVIEW,items))
        with self.assertRaises(ValueError):
            bundle.validate(items)
