"""Alternate routes are candidates. Only reviewers can establish a shared effect."""
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import bundle
from benchmark import delivery, read, window
from discovery import fingerprint
from locate import locate, matches


class Spread(unittest.TestCase):
    def test_one_matching_line_per_file_before_repeats(self):
        files={'z.sql':['', 'UPDATE café', 'Café'],
               'a.py':['café café','CAfÉ','caffeine'], 'b':['nothing']}
        self.assertEqual(list(matches(files,'café')),
                         [('a.py',1),('z.sql',2),('a.py',2),('z.sql',3)])
        self.assertEqual(list(matches({'q':['[a]','a']},'[a]')),[('q',1)])
        self.assertEqual(list(matches({'q':['Straße']},'STRASSE')),[('q',1)])
        for bad in ('',None, True, 42,[], ' x','te\trm','x','z'*129):
            with self.subTest(term=bad),self.assertRaises(ValueError):
                list(matches(files,bad))

    def test_all_matches_once_and_no_empty_rounds(self):
        rng=random.Random(102)
        for n in range(50):
            files={str(i):[rng.choice(('','xx','no','Xx xx')) for _ in range(rng.randrange(20))]
                   for i in reversed(range(n))}
            expected=[]
            for k,lines in files.items():
                rank=0
                for number,line in enumerate(lines,1):
                    if 'xx' in line.lower():
                        expected.append((rank,k,number))
                        rank+=1
            self.assertEqual(list(matches(files,'xx')),[(k,i) for _,k,i in sorted(expected)])

    def test_bounded_response_reaches_other_files(self):
        files={'a':['publish draft']*10000,'b':['publish final'],'c':['publish old']}
        first=[]
        window.serve(files,'find',['publish'],100,delivered=first)
        self.assertEqual({k for k,_ in first},{'a'})
        result=[]
        _,cut=window.serve(files,'spread',['publish'],100,delivered=result)
        self.assertTrue(cut)
        self.assertEqual(result[:3],[('a',1),('b',1),('c',1)])
        for args in ([],['one','two']):
            with self.assertRaises(ValueError):
                window.serve(files,'spread',args,100)

    def test_line_accounting_at_utf8_boundaries(self):
        files={'z.md':['Слово'], 'a.rs':['слово','разговор','СЛОВО']}
        expected='a.rs:1 слово\nz.md:1 Слово\na.rs:3 СЛОВО\n'
        for size in range(1,len(expected.encode())+2):
            seen=[]
            body,cut=window.serve(files,'spread',['слово'],size,delivered=seen)
            self.assertEqual(body,expected.encode()[:size].decode(errors='ignore'))
            self.assertEqual(cut,size<len(expected.encode()))
            self.assertEqual(seen,[('a.rs',1),('z.md',1),('a.rs',3)][:body.count('\n')])
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'delivery').mkdir()
            (folder/'usage.json').write_text(json.dumps(dict(bytes=0,reads=0,revision='a'*40,
                                                            snapshot=fingerprint(files))))
            (folder/'snapshot.json').write_text(json.dumps(dict(files=files,revision='a'*40)))
            with self.assertRaises(ValueError):
                window.request(folder,'spread',[''])
            self.assertEqual(read(folder/'usage.json')['reads'],0)
            for method in ('spread','find'):
                body,cut,usage=window.request(folder,method,['слово'])
            self.assertEqual(usage['bytes'],len(expected.encode())*2)
            self.assertEqual(delivery.counts(folder),Counter({('a.rs',1):2,('z.md',1):2,('a.rs',3):2}))
            path=folder/'delivery/2.json'
            receipt=read(path)
            self.assertEqual(read(folder/'delivery/1.json')['mode'],'spread')
            self.assertNotIn('z.md',path.read_text())
            self.assertNotIn('слово',json.dumps(receipt,ensure_ascii=False))


class Locations(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.root=self.work/'example'
        self.root.mkdir()
        def git(*args):
            return subprocess.check_output(['git','-C',str(self.root),*args]).decode().strip()
        git('init','-q')
        for path,body in [('a.py','store(ID)\nstore(ID)\nnot_printed()\n'),
                          ('b.md','STORE(id)\n'),('other.sql','point\nstore(id)'),
                          ('foo.txt','store(id)\x00binary'),('secret.py','store(id)'),
                          ('long.rs','store(id)'*60000)]:
            (self.root/path).write_text(body)
        (self.root/'link.py').symlink_to('a.py')
        git('add','.')
        git('-c','user.name=Example','-c','user.email=test@example.org','commit','-qm','data')
        self.revision=git('rev-parse','HEAD')
        (self.root/'a.py').write_text('local edits only')
        self.term='store(id)'

    def find(self,**options):
        return locate(str(self.root),self.revision,dict({'term':self.term},**options))

    def test_frozen_snapshot_paginated_without_source_text(self):
        first=self.find(limit=2)
        self.assertEqual(first['revision'],self.revision)
        self.assertEqual(first['total'],4)
        self.assertEqual(first['candidates'],[dict(path='a.py',line=1),dict(path='b.md',line=1)])
        self.assertEqual(first['stats']['binary'],1)
        self.assertEqual(first['stats']['overLimit'],1)
        self.assertEqual(first['stats']['nonRegular'],1)
        self.assertNotIn('store',json.dumps(first).casefold())
        self.assertNotIn('secret.py',json.dumps(first))
        more=self.find(cursor=first['next'])
        self.assertEqual(more['candidates'],[dict(path='other.sql',line=2),dict(path='a.py',line=2)])
        self.assertIsNone(more['next'])
        self.assertEqual(first['candidates']+more['candidates'],self.find()['candidates'])
        self.assertEqual(self.find(term='local edits')['total'],0)
        self.assertEqual((self.root/'a.py').read_text(),'local edits only')

    def test_scope_and_cursor(self):
        query=dict(paths=['a.py','b.md','no.txt'],limit=1)
        result=self.find(**query)
        self.assertEqual(result['missing'],['no.txt'])
        self.assertEqual(result['total'],3)
        cursor=result['next']
        for change in (dict(term='other',cursor=cursor),dict(paths=['b.md'],cursor=cursor),
                       dict(paths=[]),dict(paths=['a.py','a.py']),dict(paths=['secret.py']),
                       dict(paths=['../outside']),dict(paths=['./b.md']),dict(limit=0),
                       dict(limit=True),dict(limit=501),dict(cursor=None),dict(other='x'),
                       dict(cursor=dict(cursor,offset=2)),dict(cursor=dict(cursor,offset=True))):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.find(**dict(query,**change))
        with self.assertRaises(ValueError):
            locate(str(self.root),'HEAD',dict(term=self.term))

    def test_exact_paths_keep_spaces(self):
        path=' example.py'
        (self.root/path).write_text(self.term)
        subprocess.check_call(['git','-C',str(self.root),'add','--',path])
        subprocess.check_call(['git','-C',str(self.root),'-c','user.name=Example',
                               '-c','user.email=test@example.org','commit','-qm','spaced path'])
        self.revision=subprocess.check_output(['git','-C',str(self.root),'rev-parse','HEAD']).decode().strip()
        self.assertIn(dict(path=path,line=1),self.find()['candidates'])
        self.assertEqual(self.find(paths=[path])['candidates'],[dict(path=path,line=1)])
        for bad in (path,[path,path],[42],[{}],None,['']):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.find(paths=bad)

    def test_reject_40_character_abbreviation_in_64_character_repository(self):
        root=self.work/'long'
        subprocess.check_call(['git','init','--object-format=sha256','-q',str(root)])
        (root/'test.py').write_text(self.term)
        subprocess.check_call(['git','-C',str(root),'add','.'])
        subprocess.check_call(['git','-C',str(root),'-c','user.name=Example',
                               '-c','user.email=test@example.org','commit','-qm','source'])
        sha=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD']).decode().strip()
        self.assertEqual(len(sha),64)
        self.assertEqual(locate(str(root),sha,dict(term=self.term))['total'],1)
        with self.assertRaisesRegex(ValueError,'full commit ID'):
            locate(str(root),sha[:40],dict(term=self.term))

    def test_explicit_sources_do_not_displace_trace_inputs(self):
        wanted=['device.C','app.swift','client.dart','state.tf','runtime.zig']
        (self.root/'secrets').mkdir()
        for name in wanted+['secrets/test.c','unknown.raw']:
            (self.root/name).write_text(self.term)
        subprocess.check_call(['git','-C',str(self.root),'add','.'])
        subprocess.check_call(['git','-C',str(self.root),'-c','user.name=Example',
                               '-c','user.email=test@example.org','commit','-qm','sources'])
        self.revision=subprocess.check_output(['git','-C',str(self.root),'rev-parse','HEAD']).decode().strip()
        self.assertFalse({r['path'] for r in self.find()['candidates']}&set(wanted))
        scoped=self.find(paths=wanted+['unknown.raw'])
        self.assertEqual(scoped['missing'],['unknown.raw'])
        self.assertEqual([r['path'] for r in scoped['candidates']],sorted(wanted))
        with self.assertRaises(ValueError):
            self.find(paths=['secrets/test.c'])

    def test_pages_match_window_order_across_line_boundaries(self):
        from unittest.mock import patch
        samples={'x.py':'\n'*250000+'Straße\nss','a.py':'SS\r\n\n\nss\rss',
                 'note.md':'ss ß\u2028\u2028SS','skip.rs':'\n'*524288}
        # Git addresses count LF. Neither a bare CR nor U+2028 starts a second hit line.
        expected=[('a.py',1),('note.md',1),('x.py',250001),('a.py',4),('x.py',250002)]
        hits=[]
        options=dict(term='ss',limit=2)
        with patch('discovery.blobs',return_value=samples.items()):
            for _ in range(len(expected)):
                page=self.find(**options)
                self.assertEqual(page['total'],len(expected))
                hits.extend((r['path'],r['line']) for r in page['candidates'])
                if not page['next']:
                    break
                options.update(cursor=page['next'],limit=3)
        self.assertIsNone(page['next'])
        self.assertEqual(expected,hits)

    def test_isolated_skill_and_cli_match(self):
        bundle.build(self.work/'kit.zip')
        with ZipFile(self.work/'kit.zip') as zipfile:
            zipfile.extractall(self.work/'kit')
        skill=self.work/'kit/praxislint-review/scripts/runner.py'
        source=Path(__file__).resolve().parents[1]/'praxislint.py'
        for cmd in [[sys.executable,str(source)],[sys.executable,'-I',str(skill)]]:
            result=subprocess.check_output(cmd+['locate','--repo',str(self.root),'--revision',self.revision],
                       input=json.dumps(dict(term=self.term,limit=1)).encode(),cwd=self.work)
            self.assertEqual(json.loads(result),self.find(limit=1))
