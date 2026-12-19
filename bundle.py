"""Create self-contained Codex skills from the canonical TSV files."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from praxislint import ROOT, CAT, LEVELS, load


def files():
    _, sources, rules, _ = load()
    for skill in ('praxislint-review', 'praxislint-init'):
        base = ROOT / 'skills' / skill
        for path in sorted(base.rglob('*')):
            if path.is_file() and path.name in {'SKILL.md', 'openai.yaml'}:
                yield path.relative_to(base.parent).as_posix(), path.read_bytes()
        ref = skill + '/references/'
        yield ref + 'facts.tsv', (CAT / 'facts.tsv').read_bytes()
        yield ref + 'profile.md', (ROOT / 'docs/profile.md').read_bytes()
        if skill.endswith('-init'):
            continue
        for name in ('report.md', 'routing.md'):
            yield ref + name, (ROOT / 'docs' / name).read_bytes()
        index = ['# Каталог · 0.1', 'Порядок условий — MUST, SHOULD, MAY. См. profile.md.']
        for area in dict.fromkeys(r['area'] for r in rules):
            subset = [r for r in rules if r['area'] == area]
            short = subset[0]['id'].split('-')[0]
            index.append(f'- [{short} · {area}]({short}.md)')
            text = ['# ' + area]
            for row in subset:
                text.append('## ' + row['id'])
                text.append(' · '.join(k.upper() + ' ' + row[k] for k in LEVELS if row[k] != '-'))
                text.extend([row['requirement'], row['check']])
                for key in row['sources'].split(','):
                    title, url = sources[key]
                    text.append(title if url == '-' else f'[{title}]({url})')
            yield ref + short + '.md', ('\n\n'.join(text)+'\n').encode()
        yield ref + 'index.md', ('\n'.join(index)+'\n').encode()


if __name__ == '__main__':
    with ZipFile('praxislint-skills.zip', 'w', ZIP_DEFLATED) as z:
        for path, data in files():
            z.writestr(path, data)
        for name in ('praxislint-init', 'praxislint-review'):
            z.write(ROOT / 'LICENSE', name + '/LICENSE')
