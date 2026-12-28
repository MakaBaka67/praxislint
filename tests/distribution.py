"""Exercise the exact release ZIP in a clean home, optionally with the v0.9.0 skills ZIP."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def check(build, home, previous=None):
    for line in (build / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ')
        assert hashlib.sha256((build / name).read_bytes()).hexdigest() == digest
    with ZipFile(build / 'praxislint.zip') as archive:
        assert archive.testzip() is None
        archive.extractall(home)
    root = home / 'praxislint'
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONUTF8='1')
    dest = home / '.agents' / 'skills'
    dest.mkdir(parents=True)
    other = dest / 'unrelated'
    other.mkdir()
    notes = other / 'mine.txt'
    notes.write_bytes(b'mine')
    with ZipFile(build / 'praxislint-skills.zip') as skills:
        assert skills.testzip() is None
        for key in skills.namelist():
            assert (root / 'skills' / key).read_bytes() == skills.read(key)
    assert all('skill-templates' not in str(p) for p in root.rglob('SKILL.md'))

    def run(*args, data=b'', entry='praxislint.py', error=False):
        result = subprocess.run([sys.executable, '-B', entry, *args], cwd=root,
                                env=env, capture_output=True, input=data)
        if result.returncode != int(error):
            raise AssertionError((args, result.stdout, result.stderr))
        return result.stdout.decode().replace('\r\n', '\n')

    print(run('--version').strip(), (root / 'REVISION').read_text().strip())
    assert '181 rules' in run('check')
    run('install', '--agent', 'codex', '--dry-run')
    assert list(dest.iterdir()) == [other]
    run('install', '--agent', 'codex')
    print(run('doctor'))
    run('install')
    run('update')
    assert (dest / 'praxislint-init/references/index.md').is_file()
    runner = dest / 'praxislint-review/scripts/runner.py'
    assert 'ARC-001' in run('explain', 'ARC-001', entry=runner)
    for lang in ('en', 'ru'):
        example = root / 'examples' / 'orders'
        source = (example / f'notes.{lang}.json').read_bytes()
        for ext, flag in [('md', '--markdown'), ('html', '--html')]:
            rendered = run('brief', flag, data=source, entry=runner)
            assert rendered.rstrip('\n') == (example / f'report.{lang}.{ext}').read_text(encoding='utf8').rstrip('\n')
    demo = root / 'examples/orders'
    comparison = run('drift', '--project', demo / 'project.json', '--previous', demo / 'before.json',
                     data=(demo / 'after.json').read_bytes())
    assert json.loads(comparison) == json.loads((demo / 'drift.json').read_bytes())
    plan = run('program', '--mode', 'exhaustive', '--preview',
               data=(root / 'examples/exhaustive.json').read_bytes())
    assert json.loads(plan)
    run('uninstall')
    run('uninstall')
    assert list(dest.iterdir()) == [other] and notes.read_bytes() == b'mine'
    if previous:
        assert hashlib.sha256(previous.read_bytes()).hexdigest() == (
            '4282a3b3743fae6b5bfa1d15ddb92956a4e1128223a1ccd2890bb848db0e9b7e')
        with ZipFile(previous) as archive:
            archive.extractall(dest)
        guide = dest / 'praxislint-init/SKILL.md'
        original = guide.read_bytes()
        guide.write_bytes(b'personal notes')
        run('update', error=True)
        assert guide.read_bytes() == b'personal notes'
        guide.write_bytes(original)
        run('update', '--dry-run')
        assert guide.read_bytes() == original
        run('update')
        run('doctor')
        run('uninstall')
        assert notes.read_bytes() == b'mine'
    (root / 'skills/praxislint-init/references/index.md').unlink()
    run('install', error=True)
    assert list(dest.iterdir()) == [other]
    print('Clean install, reports, safeguards and uninstall OK')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='PraxisLint пример ') as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp).resolve(),
              Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None)
