"""Optional map enrichment. No execution of the input."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import bundle
from deep_audit import coverage
import discovery
import flows
import registrations as reg


class RegistrationTests(unittest.TestCase):
    def rows(self, source, ext):
        stats = Counter()
        result = list(reg.sites('demo.' + ext, source, stats))
        self.assertFalse(stats)
        return result

    def test_python_wrappers(self):
        source = '''
def setup(root):
    subs = root.add_subparsers()
    def register(callback, title=None):
        return subs.add_parser(title or callback.__name__)
    register(copy)
    register(cut, title="move")
    register(callback=read, title=external)
    subs.add_parser(external)
'''
        self.assertEqual(self.rows(source, 'py'), [
            ('command','copy',6), ('command','move',7),
            ('unresolved','command',8), ('unresolved','command',9)])

    def test_python_namespaces_and_decorators(self):
        source = '''
@tool.command()
def print_card(): ...
@tool.command(name='stow')
def save(): ...
def unrelated():
    register(silent)
    "subs.add_parser('fake')"
'''
        self.assertEqual(self.rows(source,'py'), [('command','print-card',2),('command','stow',4)])

    def test_go_pattern_method_and_dynamic(self):
        source = '''
// mux.HandleFunc("GET /fake", work)
var note = `m.Handle("PUT /draft", change)`
http.HandleFunc(
    "GET /free/{day}", calendar)
mux.Handle("POST /reserve", h)
mux.HandleFunc("/"+family, f)
r.Method("DELETE", "/pending", drop)
'''
        self.assertEqual(self.rows(source,'go'), [
            ('http','GET /free/{day}',4), ('http','POST /reserve',6),
            ('unresolved','http',7), ('http','DELETE /pending',8)])

    def test_js_dispatch_requires_lookup(self):
        pairs='''const dispatch = new Map<string, Handler>([
     ["POST /queue", accept],
     ["DELETE /queue", e => cancel(e)],
     [external, inspect],
]);
'''
        self.assertEqual(self.rows(pairs,'ts'), [])
        self.assertEqual(self.rows(pairs+'dispatch.get(key)?.(input)','ts'), [
            ('http','POST /queue',2),('http','DELETE /queue',3),('unresolved','http',4)])

    def test_ui(self):
        source = '''
/* action.addEventListener("change", never); */
input.addEventListener("input", () => update())
document.querySelector("#book").addEventListener('click', submit)
root.onclick = run
item.addEventListener(kind, apply)
window.addEventListener("load", start)
'''
        self.assertEqual(self.rows(source,'js'), [
            ('event','input input',3), ('event','click #book',4),
            ('event','click root',5), ('unresolved','event',6), ('event','load window',7)])

    def test_html(self):
        self.assertEqual(self.rows('''<a href="/docs">help</a>
<!-- <a href="/draft" download>never</a> -->
<a download href="/summary">CSV</a>
<script>const s = '<a href="/test" download>'</script>
''','html'), [('event','download /summary',3)])

    def test_empty_and_incomplete(self):
        self.assertEqual(self.rows('fetch("/items")\nconst s="POST /items";','js'), [])
        self.assertEqual(self.rows('client.Do(req)','go'), [])
        stats=Counter()
        for src in ('def f(:','+'*40000+'1'):
            self.assertEqual(list(reg.sites('tool.py',src,stats)),[])
        self.assertEqual(sum(stats.values()),2)

    def test_real_map_and_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git','-C',tmp,*args], text=True).strip()
            git('init','-q')
            (root/'a.html').write_text('<a download href="/s">report</a>')
            (root/'z.py').write_text("raise RuntimeError()\np.add_parser('move')\n")
            (root/'q.go').write_text('r.HandleFunc("GET /open", search)\nr.Handle(pattern, cb)')
            (root/'test_only.html').write_text('<a download href="/ignored">link</a>')
            git('add','.')
            git('-c','user.name=Demo','-c','user.email=demo@example.org','-c','commit.gpgsign=false',
                '-c','core.hooksPath=/dev/null','commit','-qm','routes')
            rev = git('rev-parse','HEAD')
            original = discovery.discover(tmp,rev)
            (root/'q.go').write_text('workspace')
            result = discovery.discover(tmp,rev,registrations=True)
            entries = result['inventory']['entries']
            self.assertEqual(entries[:1],original['inventory']['entries'])
            self.assertEqual([r['label'] for r in entries], ['move','GET /open','http','download /s'])
            self.assertEqual(coverage(result)['states'],{'candidate':4})
            self.assertEqual(len(flows.compile_map(result,[])['unassigned']),4)
            self.assertNotEqual(result['inventoryDigest'],original['inventoryDigest'])
            with patch.object(discovery,'MAX_FILES',2):
                limited=discovery.discover(tmp,rev,registrations=True)['inventory']
                self.assertEqual(limited['entries'],entries[:3])
                self.assertEqual(limited['stats']['overLimit'],1)
            with patch.object(discovery,'MAX_ENTRIES',1):
                limited=discovery.discover(tmp,rev,registrations=True)['inventory']
                self.assertEqual(limited['entries'],entries[:1])
                self.assertTrue(limited['stats']['truncated'])
            bundle.build(root/'pack.zip')
            with ZipFile(root/'pack.zip') as z:
                z.extractall(root)
            script=root/'praxislint-review/scripts/praxislint.py'
            argv=[sys.executable,str(script),'map',tmp,rev]
            self.assertEqual(json.loads(subprocess.check_output(argv)),original)
            self.assertEqual(json.loads(subprocess.check_output(argv+['--registrations'])),result)
            for cmd in (['discovery.py'], ['runner.py','map']):
                isolated = [sys.executable,'-I',str(script.parent/cmd[0]),*cmd[1:],tmp,rev,'--registrations']
                self.assertEqual(json.loads(subprocess.check_output(isolated)),result)

    def test_diagnostics_cannot_silently_disappear(self):
        from program import program
        from test_waves import plan
        for field in ('registrationLimit','registrationSyntax'):
            p=plan(1)
            p['inventory']['stats'][field]=1
            p['inventoryDigest']=discovery.fingerprint(p['inventory'])
            report=program(program(p,mode='quick'),report=True)
            self.assertTrue(report['limitedEvidence'],field)

    def test_ambiguous_command(self):
        for prefix,definition,call in [
            ('','n = n.lower(); p.add_parser(n)','reg("UP")'),
            ('','p.add_parser(n)','reg = other; reg("no")'),
            ('','p.add_parser(n)','reg("valid", unwanted=True)'),
            ('','p.add_parser(n)','reg("valid", n="duplicate")'),
            ('from tasks import run as start','p.add_parser(n.__name__)','reg(start)'),
        ]:
            rows=self.rows(f'{prefix}\ndef reg(n): {definition}\n{call}','py')
            self.assertEqual(rows,[('unresolved','command',3)])

    def test_js_examples_and_unrelated_maps(self):
        src="""const pattern = /['"]/;
button.onclick = void 0;
button.addEventListener('click', null);
function dead() { const r = new Map([["POST /skip", inspect]]); }
other = (r) => r.get('example')
button.onclick = submit;"""
        self.assertEqual(self.rows(src,'js'),[('event','click button',6)])
        src="""const m = new Map([["GET /", index], other["GET /fake", 0]]);
m.get(k)?.(req);"""
        self.assertEqual(self.rows(src,'ts'),[('http','GET /',1)])

    def test_uncertain_targets(self):
        stats=Counter()
        nested='const s = `a ${ok ? `node.onclick = run` : ""}`;'
        self.assertEqual(list(reg.sites('x.js',nested,stats)),[])
        self.assertTrue(stats['registrationSyntax'])
        self.assertEqual(self.rows('<a download href="/files/{{item}}">save</a>', 'html'),
                         [('unresolved','event',1)])

    def test_duplicates_do_not_use_up_cap(self):
        files = [('z.js','a.onclick=f;'*20), ('page.htm','<a download href="/print">')]
        with patch.object(discovery,'MAX_ENTRIES',2), patch('discovery.blobs',return_value=files):
            data = discovery.discover('.', 'a'*40,registrations=True)['inventory']
        self.assertEqual([r['label'] for r in data['entries']],['click a','download /print'])
        self.assertNotIn('truncated',data['stats'])
        self.assertEqual(data['stats']['registrationRepeated'],19)

    def test_uncertainty_does_not_change_literal_or_legacy_ids(self):
        src = '''from helpers import push as upload
parser = root.add_subparsers()
def register(subs, fn, name=None):
    subs.add_parser(name or fn.__name__)
register(parser, upload, name='push-file')
parser.add_parser("x.y")
'''
        with patch('discovery.blobs',return_value=[('work.py',src)]):
            data = discovery.discover('.', 'a'*40,registrations=True)['inventory']
        self.assertEqual([r['label'] for r in data['entries']],['x','push-file','x.y'])
        self.assertEqual(data['stats']['registrationConflict'],1)

    def test_lookup_and_callback_context(self):
        src='const r = new Map<string, () => Promise<Response>>([["GET /", cb]],);\n'
        self.assertEqual(self.rows(src+'function other(r) { return r.get(k) }','ts'),[])
        self.assertEqual(self.rows(src+'function use() { return r.get(k) }','ts'),[('http','GET /',1)])
        self.assertEqual(self.rows("""
const demo = ok && /a.onclick = submit/.test(s)
a.onclick = null ?? submit
b.addEventListener("change", true ? submit : noop)
""",'js'),[('event','click a',3),('event','change b',4)])
