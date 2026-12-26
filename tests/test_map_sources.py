"""Reviewer declarations are separate from discovery and business flows."""
from pathlib import Path
import unittest
from unittest.mock import patch

import audit_view
import discovery
from program import program
import test_depth


class MapSources(unittest.TestCase):
    setUp = test_depth.Depth.setUp

    def scoped(self, entry='routes.py:1', excluded='daemon.py:1'):
        m = self.map
        ops = m['audit']['operations']
        op = next(row for row in ops if row['component']=='routes.py')
        if entry is not None:
            op.update(source=entry, risk='unknown', reason='storage not shown', effect='call save')
        m['excluded'] = [dict(entries=row['entries'], source=excluded, reason='HTTP review')
                         for row in ops if row != op]
        m['audit']['operations'] = [op]
        return m

    def test_all_modes_and_snapshot_only_replay(self):
        m = self.scoped('routes.py:6-7', 'missing.md:2')
        for mode in ('deep','full','exhaustive'):
            with self.subTest(mode=mode):
                preview = program(m, mode=mode, repo=self.root, estimate=True)
                self.assertFalse(preview['unconfirmed'])
                refs = preview['inventoryCheck']['mapSources']
                self.assertEqual(refs, dict(total=2, open=[
                    dict(key='operation/1/source/1', reason='outside', end=7, limit=6),
                    dict(key='exclusion/1/source/1', reason='unindexed')]))
                state = program(m, mode=mode, repo=self.root)
                with patch.object(discovery, 'git', side_effect=AssertionError):
                    report = program(state, report=True)
                    self.assertEqual(report['inventoryCheck']['mapSources'], refs)
                    self.assertTrue(report['limitedEvidence'])
                    page = audit_view.render(report)
                    for row in refs['open']:
                        self.assertIn(row['key'], page)
                    self.assertNotIn('missing.md', str(refs))

    def test_valid_end_and_unconfirmed(self):
        m = self.scoped(None, 'daemon.py:2')
        result = program(m, mode='deep', repo=self.root, estimate=True)
        self.assertEqual(result['unconfirmed'], m['audit']['operations'][0]['paths'])
        self.assertEqual(result['inventoryCheck']['mapSources'], dict(total=1, open=[]))
        m['audit']['operations'][0].update(source='routes.py:1–6', risk='low',
            reason='local example', effect='call save')
        result = program(m, mode='deep', repo=self.root, estimate=True)
        self.assertEqual(result['inventoryCheck']['mapSources'], dict(total=2, open=[]))

    def test_no_snapshot_and_exclusion_only(self):
        m = self.scoped('routes.py:7', 'unsafe/../file:1')
        self.assertIsNone(program(m, mode='deep', estimate=True)['inventoryCheck'])
        self.assertNotIn('inventoryCheck', program(program(m, mode='full'), report=True))
        m['audit']['operations'] = []
        m['excluded'][0]['entries'] = [row['id'] for row in m['inventory']['entries']]
        result = program(m, mode='exhaustive', repo=self.root, estimate=True)
        self.assertTrue(result['mapReview']['empty'])
        self.assertEqual(result['inventoryCheck']['mapSources'], dict(total=1,
            open=[dict(key='exclusion/1/source/1', reason='format')]))

    def test_explicit_file_does_not_inject_contract(self):
        import subprocess
        root = Path(self.root)
        path = root/'extra file.ext'
        path.write_text('one\ntwo')
        cmd = ['git','-C',self.root]
        subprocess.run(cmd+['add',path.name],check=True)
        subprocess.run(cmd+['-c','user.name=test','-c','user.email=t@example.org',
                            'commit','-qm','extra'],check=True)
        rev = subprocess.check_output(cmd+['rev-parse','HEAD'],text=True).strip()
        self.map = discovery.discover(self.root, rev)
        m = self.scoped(excluded='extra file.ext:2, extra file.ext:3')
        info = program(m, mode='full', repo=self.root, estimate=True)['inventoryCheck']
        self.assertNotIn(path.name, [row['file'] for row in info['files']])
        self.assertEqual(info['mapSources'], dict(total=3, open=[
            dict(key='exclusion/1/source/2', reason='outside', limit=2, end=3)]))

    def test_questions_survive_planning_and_invalid_keys_are_rejected(self):
        import backlog
        from test_backlog import project
        state = program(self.scoped('routes.py:9', 'missing.md:1'), mode='full', repo=self.root)
        report = program(state, report=True)
        output = backlog.build(report, project())
        self.assertFalse(output['items'])
        import evidence_requests
        batch = evidence_requests.build(output)
        self.assertIn('операций и исключений', evidence_requests.brief(batch))
        requests = batch['requests']
        self.assertEqual(len(requests), 2)
        for row in requests:
            self.assertEqual((row['recipient'], row['sourceType']), ('agent', 'repository'))
        questions = [r for r in output['questions'] if r['id']=='map-source']
        self.assertEqual(len(questions), 2)
        for q in questions:
            self.assertIn(q['target'], backlog.markdown(output))
            self.assertIn(q['target'], backlog.html(output))
        report['inventoryCheck']['mapSources']['open'][0]['key'] = 'unexpected'
        with self.assertRaises(ValueError):
            backlog.build(report, project())

    def test_unambiguous_declarations_and_physical_lines(self):
        import flow_sources
        import survey
        self.assertEqual([survey.source_lines(s) for s in ('', 'x', 'x\n', 'x\n\n',
                         'x\fy\n', 'x\u2028y', 'a\r\nb')], [0,1,1,2,1,1,2])
        m = self.scoped('routes.py:3–5 actual handler', 'daemon.py:2')
        for wrong in [' - 123 more', ' — 99', ' .. 99', ' – 8 (end)', ' and 123:9',
                      ' ... 99', ' -- 2', ' - L3', ' ‑ 3', ' – .', ' .. 3 end', ' to 999', '\nREADME', ' one\ttwo']:
            m['excluded'][0]['source'] = 'daemon.py:1' + wrong
            refs = flow_sources.check_declarations(m, {'routes.py':6, 'daemon.py':2, '123':1})
            self.assertEqual(refs['open'],[dict(key='exclusion/1/source/1', reason='format')])
        m['excluded'][0]['source'] = ' special.ext:2'
        bounds = {'routes.py':6, ' special.ext':2, 'special.ext':1}
        self.assertFalse(flow_sources.check_declarations(m, bounds)['open'])
        bounds.update({' special.ext':1, 'special.ext':2})
        self.assertEqual(flow_sources.check_declarations(m, bounds)['open'][0]['reason'], 'outside')
        m['excluded'][0]['source'] = 'daemon.py:2'
        preview = program(m, mode='deep', repo=self.root, estimate=True)
        self.assertEqual(preview['inventoryCheck']['unresolved'], 0)
        self.assertFalse(preview['inventoryCheck']['mapSources']['open'])
