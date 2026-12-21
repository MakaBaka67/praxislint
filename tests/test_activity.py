"""Only synthetic Git objects. The checkout must never supply evidence."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import activity
import audit
import discovery


class Activity(unittest.TestCase):
    def snapshot(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        def git(*args):
            return subprocess.check_output([
                'git', '-C', self.root, '-c', 'core.hooksPath=/dev/null',
                '-c', 'user.name=Tester', '-c', 'user.email=test@example.invalid',
                '-c', 'commit.gpgsign=false', *args]).decode().strip()

        git('init', '-q')
        for path, body in files.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
        (self.root / 'link.py').symlink_to('secret.py')
        git('add', '-f', '.')
        git('commit', '-qm', 'Snapshot')
        self.revision = git('rev-parse', 'HEAD')

    def collect(self, paths=None):
        return activity.collect(self.root, self.revision, paths or {})

    def test_snapshot_and_exact_registration(self):
        self.snapshot({
            'cmd/main.go': 'func main() {\nUse: "backfill",\ngo runWorker(ctx)\n'
                           'tick := time.NewTicker(interval)\nsignal.Notify(ch, os.Interrupt)\n}',
            'app.py': 'sub.add_parser("one")\nsub.add_parser("two")\n@app.task\n'
                      'def audit_job():\n    raise Exception("HiddenBody")',
            'secret.py': 'def hidden_task(): pass',
            'tests/app.py': 'def hidden_job(): pass',
            'app_test.go': 'go runWorker()',
            'vendor/app.ts': 'new Worker()',
            'data.py': 'def hidden_task():\x00',
            'docs.md': 'kind: CronJob',
        })
        paths = audit.mapped_paths(discovery.discover(self.root, self.revision))
        (self.root / 'app.py').write_text('setInterval(foo, 1)')
        (self.root / 'untracked.service').write_text('Restart=always')
        index = self.collect(paths)
        self.assertEqual(index['revision'], self.revision)
        self.assertEqual(index['stats']['nonRegular'], 1)
        self.assertEqual(index['stats']['binary'], 1)
        found = {(r['kind'], r['source']): r['paths'] for r in index['candidates']}
        self.assertEqual(found, {
            ('cli', 'cmd/main.go:1'): [], ('cli', 'cmd/main.go:2'): ['E5'],
            ('maintenance', 'cmd/main.go:2'): ['E5'], ('worker', 'cmd/main.go:3'): [],
            ('schedule', 'cmd/main.go:4'): [], ('shutdown', 'cmd/main.go:5'): [],
            ('cli', 'app.py:1'): ['E2'], ('cli', 'app.py:2'): ['E3'],
            ('worker', 'app.py:3'): [], ('worker', 'app.py:4'): ['E1'],
        })
        self.assertNotIn('HiddenBody', json.dumps(index))
        with self.assertRaises(ValueError):
            activity.collect(self.root, 'HEAD', paths)

    def test_cross_file_literal_only(self):
        self.snapshot({
            'export.go': 'os.WriteFile("HiddenA", data, mode)\nos.Create("unused")',
            'import.py': 'Path("HiddenA").read_bytes()\nopen("HiddenB", "wb")',
            'consumer.ts': 'fs.readFileSync("HiddenB")',
            'local.py': 'open("local", "w")\nopen("local")\nopen("unused" + suffix)',
            'noise.go': '// time.NewTicker(d)\nfunc restored() {}\n// os.Open("unused")',
        })
        index = self.collect()
        self.assertEqual([(r['kind'], r['source']) for r in index['candidates']], [
            ('artifact-write', 'export.go:1'), ('artifact-write', 'import.py:2'),
            ('artifact-read', 'consumer.ts:1'), ('artifact-read', 'import.py:1')])
        self.assertNotIn('Hidden', json.dumps(index) + activity.section(index))
        with patch.object(activity, 'MAX_REFERENCES', 1):
            cut = self.collect()
        self.assertGreater(cut['stats']['overReferenceLimit'], 0)
        self.assertFalse(cut['candidates'])

    def test_deployment_and_schedulers(self):
        self.snapshot({
            'etc/cron.d/app': '* * * * * run\n# @daily ignored',
            'app.service': 'Restart=on-failure\nExecStop=/bin/stop',
            'deploy/job.yaml': 'kind: CronJob\n  preStop:',
            '.github/workflows/build.yml': '- cron: "0 1 * * *"\n- uses: actions/upload-artifact@v4\n'
                                           '- uses: actions/download-artifact@v4',
            '.gitlab-ci.yml': '- if: $CI_PIPELINE_SOURCE == "schedule"',
            'app.java': '@Scheduled(fixedRate = 1)',
            'app.ts': "process.on('SIGTERM', stop)",
            'app.rs': 'tokio::spawn(worker());',
            'app.py': 'def cleanup_records():\n    asyncio.create_task(run())',
        })
        self.assertEqual({r['source']: r['kind'] for r in self.collect()['candidates']}, {
            'etc/cron.d/app:1': 'schedule', 'app.service:1': 'restart', 'app.service:2': 'shutdown',
            'deploy/job.yaml:1': 'schedule', 'deploy/job.yaml:2': 'shutdown',
            '.github/workflows/build.yml:1': 'schedule', '.github/workflows/build.yml:2': 'artifact-write',
            '.github/workflows/build.yml:3': 'artifact-read', '.gitlab-ci.yml:1': 'schedule',
            'app.java:1': 'schedule', 'app.ts:1': 'shutdown', 'app.rs:1': 'worker',
            'app.py:1': 'maintenance', 'app.py:2': 'worker',
        })

    def test_limits_and_html(self):
        self.snapshot({'cli.py': 'app.add_parser("x")\n' * 3 + 'x' * 2049})
        with patch.object(activity, 'MAX_PER_KIND', 1):
            index = self.collect()
        self.assertEqual(index['stats']['truncated'], 2)
        self.assertEqual(index['stats']['longLines'], 1)
        self.assertIn('Достигнут лимит', activity.section(index))
        index['candidates'][0] = dict(kind='<script>', source='<script>', paths=['<script>'])
        html = activity.section(index)
        self.assertNotIn('<script>', html)
        self.assertEqual(html.count('&lt;script&gt;'), 3)

    def test_cli_draft_uses_map_commit(self):
        import sys
        self.snapshot({'jobs.py':'@app.task\ndef cleanup_job(): pass'})
        command=[sys.executable,str(Path(__file__).resolve().parents[1]/'praxislint.py')]
        data=subprocess.check_output(command+['map',str(self.root),self.revision])
        (self.root/'jobs.py').write_text('other contents')
        args=command+['flows','--repo',str(self.root)]
        draft=json.loads(subprocess.check_output(args,input=data))
        self.assertEqual(draft['activity']['revision'],self.revision)
        self.assertIn('worker',[i['kind'] for i in draft['activity']['candidates']])
        self.assertIn('jobs.py:1',subprocess.check_output(args+['--html'],input=data).decode())
        self.assertFalse(draft['flows'])
