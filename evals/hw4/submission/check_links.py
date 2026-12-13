"""Check repository paths and Markdown anchors used in the HW4 submission, against the Git tree."""
from functools import cache
from pathlib import Path
import posixpath
import re
import subprocess
from unicodedata import category
from urllib.parse import unquote, urlsplit


DOCUMENTS = ('README.md', 'REPORT.md', 'hw4/REHEARSAL.md', 'hw4/DEPLOYMENT.md',
             'evals/hw4/SUBMISSION_CHECKLIST.md', 'evals/hw4/DEPLOYMENT_VERIFICATION.md',
             'evals/hw4/step9/HW2.md')


@cache
def prose(path):
    data = subprocess.check_output(['git', 'show', 'HEAD:' + path]).decode('utf-8-sig')
    return re.sub(r'(?ms)^[ \t]*\x60{3}[^\n]*\n.*?^[ \t]*\x60{3}[ \t]*\r?$', '', data)


@cache
def anchors(path):
    body = prose(path)
    found = set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', body))
    for title in re.findall(r'(?m)^#{1,6}\s+(.+?)\s*$', body):
        base = ''.join(c for c in title.lower() if c in '-_ ' or category(c)[0] in 'LMN').replace(' ', '-')
        value = base
        n = 0
        while value in found:
            n += 1
            value = f'{base}-{n}'
        found.add(value)
    return found


def main():
    tracked = {p.decode() for p in subprocess.check_output(['git','ls-tree','-r','-z','--name-only','HEAD']).split(b'\0') if p}
    dirs = {str(p) for f in tracked for p in Path(f).parents}
    dirs = {s.replace('\\', '/') for s in dirs}
    count = fragments = 0
    errors = []
    for source in DOCUMENTS:
        for raw in re.findall(r'\]\(([^)\n]+)\)', prose(source)):
            target = urlsplit(raw.strip('<>'))
            if target.scheme or target.netloc:
                continue
            name = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(target.path))) if target.path else source
            count += 1
            if name not in tracked and name not in dirs:
                errors.append(f'{source}: missing tracked path {name}')
            elif target.fragment and name.endswith('.md'):
                fragments += 1
                if unquote(target.fragment) not in anchors(name):
                    errors.append(f'{source}: missing anchor {name}#{target.fragment}')
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'{len(DOCUMENTS)} documents, {count} repository links, {fragments} Markdown fragments verified at HEAD.')


if __name__ == '__main__':
    main()
