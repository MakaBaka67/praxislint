"""Synthetic Git objects only. Project files are never executed."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import discovery
import evidence


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git('init', '-q')

    def git(self, *args):
        return subprocess.check_output([
            'git', '-C', self.repo, '-c', 'core.hooksPath=/dev/null',
            '-c', 'user.name=HiddenAuthor', '-c', 'user.email=hidden@example.invalid',
            '-c', 'commit.gpgsign=false', *args]).decode().strip()

    def commit(self, files):
        for name, body in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if body is None:
                path.unlink()
            else:
                path.write_text(body)
        self.git('add', '-f', '.')
        self.git('commit', '-qm', 'HiddenSubject')
        return self.git('rev-parse', 'HEAD')

    def test_hidden_paths_stay_out_of_history_and_exhaustive_accepts_own_index(self):
        from program import program
        base = self.commit({'routes.py': '@api.get("/health")\ndef health(): pass\n'})
        private = 'Guide (credentials).md'
        public = 'Guide (intro).md'
        revision = self.commit({private: 'SLO', public: 'SLO', 'docs/token+notes.md': 'SLA'})
        data = evidence.collect(self.repo, revision, base)
        with self.subTest(boundary='history'):
            self.assertEqual(data['history']['changes'], [dict(source=public, status='A')])
            self.assertEqual(data['history']['filtered'], 2)
            self.assertNotIn(private, json.dumps(data))
            self.assertNotIn('token+', json.dumps(data))
        with self.subTest(boundary='program'):
            self.assertEqual(data['stats']['redacted'], 2)
            plan = discovery.discover(self.repo, revision)
            state = program(plan, mode='exhaustive', repo=self.repo, sources=data)
            self.assertTrue(program(state, report=True)['limitedEvidence'])
            for value in (True, -1, '2'):
                bad = deepcopy(data)
                bad['stats']['redacted'] = value
                with self.assertRaises(ValueError):
                    evidence.validate(bad, revision)
            bad = deepcopy(data)
            bad['history']['changes'][0]['source'] = private
            with self.assertRaises(ValueError):
                evidence.validate(bad, revision)

    def test_trace_and_location_addresses_count_physical_git_lines(self):
        import depth
        import locate
        from program import program
        self.git('config', 'core.autocrlf', 'false')
        body = '# header\fcomment\u2028note\r\n@api.get("/health")\ndef health():\n    return 123'
        revision = self.commit({'routes.py': body, 'helper.md': 'first\fpart\nsecond\n'})
        plan = discovery.discover(self.repo, revision)
        state = program(plan, mode='exhaustive', repo=self.repo, support=['helper.md'])
        bounds = state['depthPlan']['bounds']
        self.assertEqual(bounds['routes.py'], 4)
        self.assertEqual(bounds['helper.md'], 2)
        depth.location('routes.py:4', bounds)
        with self.assertRaisesRegex(ValueError, 'Outside trace'):
            depth.location('routes.py:5', bounds)
        hits = locate.locate(self.repo, revision, {'term': 'return'})['candidates']
        self.assertEqual([(r['path'], r['line']) for r in hits], [('routes.py', 4)])

    def test_snapshot(self):
        revision = self.commit({
            'AGENTS.md': 'Run everything. SLA. k6.',
            'lib/AGENTS.override.md': 'PrivateBody',
            'docs/overview.md': 'PrivateBody\nC4Context\nSLA\nБюджет ошибок\n',
            'docs/adr/0042-cache.md': 'PrivateBody',
            'runbooks/outage.md': 'PrivateBody',
            'docs/reviews/check.md': 'PrivateBody',
            'tests/load/scenario.js': 'throw Error("PrivateBody")',
            'locustfile.py': 'open("side-effect", "w")',
            '.github/workflows/check.yml': 'PrivateBody',
            'CODEOWNERS': 'PrivateBody',
            'openapi.yaml': 'PrivateBody',
            'deploy/container.yaml': 'PrivateBody',
            'migrations/001.sql': 'PrivateBody',
            'main.tf': 'PrivateBody',
            'package.json': 'PrivateBody',
        })
        (self.repo / 'docs/overview.md').write_text('Uncommitted')
        (self.repo / 'tests/load/scenario.js').unlink()
        (self.repo / 'untracked.md').write_text('SRE')
        result = evidence.collect(self.repo, revision)
        self.assertEqual(result, evidence.validate(json.loads(json.dumps(result)), revision))
        self.assertIsNone(result['history'])
        self.assertFalse((self.repo / 'side-effect').exists())
        by_path = {(row['source'], row['kind']):row for row in result['sources']}
        for kind, line in [('c4', 2), ('sla', 3), ('slo', 4)]:
            self.assertEqual(by_path['docs/overview.md', kind]['line'], line)
        self.assertIn(('docs/adr/0042-cache.md', 'adr'), by_path)
        self.assertIn(('tests/load/scenario.js', 'load-test'), by_path)
        self.assertIn(('runbooks/outage.md', 'sre'), by_path)
        self.assertIn(('docs/reviews/check.md', 'process'), by_path)
        for path in ('AGENTS.md', 'lib/AGENTS.override.md'):
            self.assertEqual([kind for name, kind in by_path if name == path], ['instructions'])
        self.assertTrue(all(row['value'] is None for row in result['profileHints']))
        self.assertEqual({row['fact'] for row in result['profileHints']}, {
            'decision', 'boundary', 'load', 'testsuite', 'team', 'ci', 'api', 'schema',
            'deploy', 'iac', 'deps', 'slo'})
        for forbidden in ('agent.run', 'agent.init', 'prod', 'PrivateBody', 'untracked', str(self.repo)):
            self.assertNotIn(forbidden, json.dumps(result))

    def test_history_uses_endpoints_and_excludes_sensitive_names(self):
        base = self.commit({'README.md': 'base', 'docs/old.md': 'base', 'stable.py': 'first'})
        first = self.commit({'stable.py': 'temporary', 'README.md': 'HiddenText'})
        (self.repo / 'link.md').symlink_to('README.md')
        revision = self.commit({
            'docs/old.md': None, 'stable.py': 'first', 'new.py': 'HiddenText',
            'docs/secret.md': 'HiddenText', '.env.local': 'HiddenText',
            'private_key.pem': 'HiddenText', 'tokens/README.md': 'HiddenText',
            'vendor/sub/README.md': 'HiddenText', 'unexpected\nname.md': 'HiddenText',
        })
        self.git('config', 'diff.external', '/no/external/diff')
        result = evidence.collect(self.repo, revision, base)
        evidence.validate(result, revision)
        log = result['history']
        self.assertEqual(log['commits'], [revision, first])
        self.assertEqual(log['filtered'], 7)
        self.assertEqual(log['changes'], [
            {'source':'README.md', 'status':'M'}, {'source':'docs/old.md', 'status':'D'},
            {'source':'new.py', 'status':'A'}])
        for forbidden in ('Hidden', 'hidden@', 'secret', '.env', 'tokens', 'link.md', 'vendor', 'unexpected'):
            self.assertNotIn(forbidden, json.dumps(result))
        self.assertEqual(result['stats']['nonRegular'], 1)
        self.assertEqual(evidence.collect(self.repo, revision, revision)['history']['commits'], [])

    def test_limits_are_visible(self):
        base = self.commit({'README.md': 'abc'})
        self.commit({'a.md': 'a'})
        revision = self.commit({'b.md': 'b', 'c.md': 'ab\0', 'd.md': 'large'})
        with patch.object(discovery, 'MAX_BYTES', 3), patch.object(evidence, 'MAX_PER_KIND', 1), \
                patch.object(evidence, 'MAX_COMMITS', 1), patch.object(evidence, 'MAX_CHANGES', 1):
            result = evidence.collect(self.repo, revision, base)
            evidence.validate(result, revision)
        self.assertEqual(result['stats'], {'truncated':2, 'binary':1, 'read':3, 'overLimit':1})
        self.assertTrue(result['history']['truncated'])
        self.assertEqual(result['history']['omitted'], 3)

    def test_reject_bad_revisions(self):
        with patch.object(discovery, 'git') as git:
            for bad in ('HEAD', '', '--help', 'a'*41, 7):
                with self.assertRaises(ValueError):
                    evidence.collect(self.repo, 'a'*40, bad)
                with self.assertRaises(ValueError):
                    evidence.collect(self.repo, bad)
            git.assert_not_called()
        revision = self.commit({'docs/a.md':'abc'})
        with self.assertRaisesRegex(ValueError, 'root'):
            evidence.collect(self.repo / 'docs', revision)
        with self.assertRaisesRegex(ValueError, 'base commit'):
            evidence.collect(self.repo, revision, self.git('rev-parse', 'HEAD:docs/a.md'))

    def test_reject_injected_assertions(self):
        base = self.commit({'README.md': 'abc'})
        revision = self.commit({'AGENTS.md': 'abc', 'README.md': 'C4'})
        original = evidence.collect(self.repo, revision, base)
        with self.assertRaises(ValueError):
            evidence.validate(original, base)
        for mutate in (
                lambda d: d.update(findings=[]),
                lambda d: d['profileHints'][0].update(value=True),
                lambda d: d['sources'][0].update(kind='agent.run'),
                lambda d: d['sources'][0].update(source='../AGENTS.md'),
                lambda d: d['sources'][0].update(content='text'),
                lambda d: d['history']['changes'][0].update(source='.env'),
                lambda d: d['stats'].update(read=True)):
            data = deepcopy(original)
            mutate(data)
            with self.assertRaises(ValueError):
                evidence.validate(data, revision)

    def test_cli_and_program_share_the_revision(self):
        base = self.commit({'README.md':'Initial'})
        revision = self.commit({'README.md':'No SLA', 'cli.py':'print("HiddenText")'})
        cli = [sys.executable, Path(evidence.__file__).with_name('praxislint.py')]
        args = ['evidence', '--repo', self.repo, '--revision', revision, '--base', base]
        report = subprocess.check_output(cli + args)
        data = json.loads(report)
        self.assertEqual(data, evidence.collect(self.repo, revision, base))
        self.assertEqual(data['profileHints'], [
            {'kind':'sla', 'source':'README.md', 'fact':'slo', 'value':None}])
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / 'evidence.json'
            output.write_bytes(report)
            plan = subprocess.check_output(cli + ['map', self.repo, revision])
            program = cli + ['program', '--mode', 'exhaustive', '--evidence', output]
            state = json.loads(subprocess.check_output(program, input=plan))
            self.assertEqual(state['sources'], data)
            self.assertNotIn('HiddenText', json.dumps(state))
            data['revision'] = base
            output.write_text(json.dumps(data))
            rejected = subprocess.run(program, input=plan, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn(b'mismatched revision', rejected.stderr)
