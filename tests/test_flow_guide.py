"""Check the documented snapshot workflow with real CLI arguments."""
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

import discovery
import test_depth


class FlowGuide(unittest.TestCase):
    setUp = test_depth.Depth.setUp

    def test_local_snapshot_commands(self):
        paths = []
        for guide in ('program', 'start'):
            text = Path('docs', guide+'.md').read_text(encoding='utf-8')
            paths.append(re.search(r'`--support ([^\s`]+)`', text).group(1))
        self.assertEqual(paths, ['manual/sample.ext'] * 2)
        blocked = ['examples/sample.ext', 'manual/key.md']
        for name in [paths[0], *blocked]:
            path = Path(self.root, name)
            path.parent.mkdir(exist_ok=True)
            path.write_text('sample\n')
        git = ['git', '-C', self.root]
        subprocess.run(git + ['add', 'manual', 'examples'], check=True)
        subprocess.run(git + ['-c', 'user.name=test', '-c', 'user.email=t@example.org',
                              'commit', '-qm', 'sample'], check=True)
        rev = subprocess.check_output(git + ['rev-parse', 'HEAD'], text=True).strip()
        plan = discovery.discover(self.root, rev)
        text = Path('docs/flows.md').read_text(encoding='utf-8')
        steps = re.findall(r'^python3 praxislint\.py (.+?) < "\$out/map\.json"(.*)$', text, re.M)[:5]
        expected = ['draft.json', 'flows.json', 'flows.html', None, 'start.json']
        self.assertEqual([suffix for _, suffix in steps],
                         [f' > "$out/{name}"' if name else '' for name in expected])
        with tempfile.TemporaryDirectory() as out:
            def run(step, *extra, ok=True, error=None):
                args = [v.replace('$repo', self.root).replace('$out', out)
                        for v in shlex.split(steps[step][0])]
                result = subprocess.run([sys.executable, 'praxislint.py', *args, *extra],
                                        input=json.dumps(plan), text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                if not ok:
                    self.assertIn(error or ('Invalid supporting file' if step==3 else 'not allowed with argument'),
                                  result.stderr)
                return result.stdout

            draft = json.loads(run(0))
            self.assertIn('activity', draft)
            example = json.loads(text.split('```json\n', 1)[1].split('```', 1)[0])
            # Use addresses from this snapshot rather than the fictional project.
            example[0]['source'] = 'routes.py:1'
            example[0]['stages'][0]['source'] = 'routes.py:3'
            example[0]['stages'][1]['source'] = 'daemon.py:2'
            Path(out, 'selected.json').write_text(json.dumps(example))
            compiled = run(1)
            self.assertEqual(json.loads(compiled)['mapDigest'], draft['mapDigest'])
            Path(out, 'flows.json').write_text(compiled)
            page = run(2)
            self.assertIn('<h1>', page)
            self.assertIn('batch-export', page)
            self.assertIn('--preview', shlex.split(steps[3][0]))
            self.assertIsNotNone(json.loads(run(3, '--support', paths[0]))['depth'])
            start = json.loads(run(4, '--support', paths[0]))
            self.assertEqual(start['depthPlan']['bounds'][paths[0]], 1)
            self.assertTrue(start['jobs'])
            self.assertGreater(start['flows']['scenarios'], 0)
            self.assertEqual(start['flows']['flows'][0]['id'], 'batch-export')
            for name in blocked:
                run(3, '--support', name, ok=False)
            run(1, '--repo', self.root, ok=False)

            op = next(row for row in plan['audit']['operations'] if row['component']=='routes.py')
            key = op['entries'][0]
            self.assertIn(key, json.loads(run(3))['unconfirmed'])
            op.update(source='routes.py:1', effect='call save and return 1', risk='unknown',
                      reason='save implementation absent')
            run(3, ok=False, error='Wrong map or stale business operation index')
            Path(out, 'flows.json').write_text(run(1))
            preview = json.loads(run(3))
            self.assertEqual(preview['unconfirmed'], ['E1'])
            self.assertNotIn(key, preview['unconfirmed'])
            self.assertTrue(json.loads(run(4))['jobs'])
