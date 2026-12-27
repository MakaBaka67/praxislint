"""Packaging names are discovery hints. No project import or installation."""
from collections import Counter
from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import discovery
import manifest_commands as manifests
from program import program


class Commands(unittest.TestCase):
    def names(self,name,body):
        stats = Counter()
        found = list(manifests.commands(name, body, stats))
        return found, stats

    def test_structured_declarations_only(self):
        self.assertFalse(manifests.local_path('tools/start+(credentials).js'))
        self.assertTrue(manifests.local_path('tools/start+(public).js'))
        self.assertFalse(self.names('package.json','{"bin":{"tool+token":"app.js"}}')[0])
        text = json.dumps(dict(name='@sample/read', bin='./tools/start.js',
                               scripts={'deploy':'ignored'}, engines={'vscode':'^1.70.0'},
                               contributes=dict(commands=[dict(command='local.run', title='Ignored')]),
                               dependencies=dict(bin='bad')))
        found, stats = self.names('ui/package.json', text)
        self.assertEqual(found, [('command','read'),('action','local.run')])
        self.assertFalse(stats)
        self.assertEqual(self.names('package.json','{"bin":{"hello":"app.js","alias":"app.js"}}')[0],
                         [('command','hello'),('command','alias')])
        self.assertEqual(self.names('composer.json','{"bin":["bin/a","tool/b"]}')[0],
                         [('command','a'),('command','b')])
        for name in ('package.json','composer.json'):
            self.assertFalse(self.names(name,'{"scripts":{"run":"x"},"nested":{"bin":"x"}}')[0])

    def test_toml_and_missing_parser(self):
        body = ('[project.scripts]\nshow = "tool:main"\n# skip = "demo:start"\n'
                '[project.gui-scripts]\n"app open" = "bad"\n"app.open" = "tool:app.start"\n')
        if manifests.tomllib is not None:
            found, stats = self.names('tools/pyproject.toml',body)
            self.assertEqual(found,[('command','show'),('action','app.open')])
            self.assertTrue(stats['registrationSyntax'])
            self.assertFalse(self.names('pyproject.toml','[tool.scripts]\nother="x:y"')[0])
        with patch.object(manifests, 'tomllib', None):
            found, stats = self.names('pyproject.toml',body)
            self.assertFalse(found)
            self.assertTrue(stats['registrationLimit'])

    def test_bad_declarations(self):
        for body in ('{"bin":"a","bin":"b"}', '{"bin":{"hello":"../file"}}',
                     '{"bin":{"bad name":"x"}}','{"bin":{"hello":"https://site.invalid/x"}}',
                     '{"bin":{"hello":true}}', '[]', 'null', '{', '{"bin":NaN}',
                     '{"bin":{"secret":"app.js"}}'):
            found, stats = self.names('package.json', body)
            self.assertFalse(found)
            self.assertTrue(stats['registrationSyntax'],body)
        with patch.object(manifests,'LIMIT',8):
            self.assertTrue(self.names('composer.json','{"bin":["run"]}')[1]['registrationLimit'])

    def test_candidates_append_within_both_caps(self):
        with TemporaryDirectory() as root:
            def git(*args):
                return subprocess.check_output(['git','-C',root,*args],text=True).strip()
            git('init','-q')
            base=Path(root)
            (base/'a.html').write_text('<a download href="/ok">go</a>')
            (base/'z.py').write_text('p.add_parser("local")\n')
            (base/'package.json').write_text('{"bin":{"public":"not-checked.js"}}')
            (base/'vendor').mkdir()
            (base/'vendor/composer.json').write_text('{"bin":["other"]}')
            git('add','.')
            git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','signals')
            rev=git('rev-parse','HEAD')
            (base/'package.json').write_text('{}')
            regular=discovery.discover(root,rev)['inventory']
            full=discovery.discover(root,rev,registrations=True)
            entries=full['inventory']['entries']
            self.assertEqual([e['label'] for e in entries],['local','download /ok','public'])
            self.assertEqual(entries[:1],regular['entries'])
            self.assertEqual(entries[-1]['source'],'package.json')
            preview=program(full,mode='exhaustive',repo=root,estimate=True)
            self.assertIn(entries[-1]['id'],preview['unconfirmed'])
            self.assertFalse(preview['inventoryCheck']['missing'])
            for cap,field in [('MAX_FILES','overLimit'),('MAX_ENTRIES','truncated')]:
                with patch.object(discovery,cap,2):
                    limited=discovery.discover(root,rev,registrations=True)['inventory']
                    self.assertEqual(limited['entries'],entries[:2])
                    self.assertTrue(limited['stats'][field])

    def test_built_targets_and_conflicting_fields(self):
        pkg = dict(bin={'show':'./dist/cli.js', 'save':'build/out.js'},
                   engines={'vscode':'^1.80.0'},
                   contributes={'commands':[dict(command='no.title'), dict(command='bad', title=False),
                                             dict(command='valid', title='%localized%')]})
        rows, stats = self.names('package.json', json.dumps(pkg))
        self.assertEqual(rows,[('command','show'),('command','save'),('action','valid')])
        self.assertEqual(stats['registrationSyntax'], 2)
        rows, stats = self.names('package.json',json.dumps(dict(pkg, directories=dict(bin='tools'))))
        self.assertEqual(rows,[('action','valid')])
        self.assertTrue(stats['registrationLimit'])
        if manifests.tomllib is not None:
            body = ('[project]\ndynamic=["scripts"]\n[project.scripts]\ncli="tool:start"\n'
                    '[project.gui-scripts]\ngui="tool:show"')
            rows, stats = self.names('pyproject.toml',body)
            self.assertEqual(rows,[('action','gui')])
            self.assertTrue(stats['registrationLimit'])
            rows, stats = self.names('pyproject.toml',body + '\n[project.entry-points.gui_scripts]')
            self.assertFalse(rows)
            self.assertTrue(stats['registrationSyntax'])

    def test_name_is_not_a_directory_and_size_uses_bytes(self):
        rows, stats = self.names('composer.json','{"bin":["bin/build","bin/secret"]}')
        self.assertEqual(rows,[('command','build')])
        self.assertEqual(stats['registrationSyntax'],1)
        value = '{"bin":{"hello":"вывод.js"}}'
        with patch.object(manifests,'LIMIT',len(value)):
            rows, stats = self.names('package.json',value)
            self.assertFalse(rows)
            self.assertTrue(stats['registrationLimit'])

    def test_unsupported_shapes_and_filtered_declarations(self):
        for body in ('{"contributes":[{"commands":[]}]}', '{"directories":42}'):
            self.assertTrue(self.names('package.json',body)[1]['registrationSyntax'])
        if manifests.tomllib is not None:
            self.assertTrue(self.names('pyproject.toml','[project]\ndynamic=[42]')[1]['registrationSyntax'])
        with TemporaryDirectory() as root:
            def git(*args):
                return subprocess.check_output(['git','-C',root,*args],text=True).strip()
            git('init','-q')
            for folder in (' app', 'app', '@scope', 'private-key', 'vendor'):
                d = Path(root)/folder
                d.mkdir()
                (d/'package.json').write_text('{"bin":{"show":"app.js"}}')
            git('add','.')
            git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','paths')
            m = discovery.discover(root,git('rev-parse','HEAD'),registrations=True)
            self.assertEqual([e['source'] for e in m['inventory']['entries']],['app/package.json'])
            self.assertEqual(m['inventory']['stats']['registrationLimit'],3)
            self.assertNotIn('private-key',str(m))
            state = program(m,mode='full',repo=root)
            self.assertTrue(program(state,report=True)['limitedEvidence'])
