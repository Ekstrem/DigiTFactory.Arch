"""AR-010: reproduce the evidence inventory, not an approval or a CI gate.

Run inside the Loop repository. A positional argument is an immutable starting
commit; further arguments are role tips. No arguments: current local branches.
Only divergent changes are added: an old copy of main is not a new task.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import PurePosixPath
import posixpath
import re
import subprocess


def git(*args, data=None):
    return subprocess.run(['git', *args], input=data, stdout=subprocess.PIPE,
                          check=True).stdout.decode('utf-8')


def blobs(ids):
    ids = sorted(set(ids))
    if not ids:
        return {}
    raw = subprocess.run(['git', 'cat-file', '--batch'], check=True,
                         input=('\n'.join(ids)+'\n').encode(), stdout=subprocess.PIPE).stdout
    result, start = {}, 0
    for oid in ids:
        header = raw.index(b'\n', start)
        sha, kind, n = raw[start:header].decode().split()
        if sha != oid or kind != 'blob':
            raise ValueError(oid)
        start = header + 1
        result[oid] = raw[start:start+int(n)].decode('utf-8-sig')
        start += int(n)+1
    if start != len(raw):
        raise ValueError('incomplete read')
    return result


@lru_cache(None)
def tree(ref):
    rows = git('ls-tree', '-rz', ref, '--', '5-backlog', 'docs/arch').split('\0')
    return {path: meta.split()[2] for row in rows if row
            for meta, path in [row.split('\t', 1)] if path.endswith('.md')}


def links(path, text):
    for match in re.finditer(r'\]\(([^ )#]+)', text):
        link = match.group(1)
        if ':' not in link:
            yield posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
    # Role cards also pin a file as SHA:docs/arch/... instead of a link.
    yield from re.findall(r'(?<![./\w])docs/arch/[\w./-]+\.md\b', text)


signals = {
    'D9': r'\bD[- ]?9\b|auth-contract|MRD-012|OIDC|PKCE|Keycloak|JWKS|\bIdP\b|\bJWT\b|actorSub|dtf\.(?:read|write)|\bclaims?\b|издател\w* токен',
    'rights': r'авторизац|аутентификац|[Aa]ccess[Cc]ontrol|делегирован|identity|провер\w+ `?sub\b',
    'edge': r'gravitee-bcc|service-registry|dma-live|§\s*5a',
    'old': r'expectedVersion|\bversion\s*\+\s*1|новая версия|увелич\w+ верси',
    'static': r'dma-pages-v1|integration-events-pages-view|подпис\w+ (?:сним|витрин)|публикац\w+ снимк',
    'proposal': r'ADL/proposed|проект (?:ADR|контракт)|не согласован|на согласован|ожида\w+ (?:ADR|решени)|до принятия|предложени[ея] [@A-Z]',
}
card = re.compile(r'^5-backlog/[^/]+/[A-Z]{2,3}-\d{2,4}\.md$')
adr = re.compile(r'\bADR[-‑– ]?(\d+)\b', re.I)
terms = {key: re.compile(value, re.I) for key, value in signals.items()}
status = re.compile(r'(?im)^[-* ]*Статус\s*:?[* :]*([^\n*]+)')
result_heading = re.compile(r'(?im)^## +Результат\b.*$')


def tags(text):
    return sorted(set(adr.findall(text))) + [k for k, pattern in terms.items() if pattern.search(text)]


def run(refs, details=False):
    if not refs:
        base = git('rev-parse', 'main').strip()
        refs = [base, *git('branch', '--no-merged', base, '--format=%(objectname)').splitlines()]
    refs = list(dict.fromkeys(git('rev-parse', '--verify', '--end-of-options', f'{r}^{{commit}}').strip() for r in refs))
    base = refs[0]
    sets = defaultdict(dict)
    docs = defaultdict(set)
    for tip in refs:
        baseline = {} if tip == base else tree(git('merge-base', base, tip).strip())
        for path, oid in tree(tip).items():
            if baseline.get(path) == oid:
                continue
            if path.startswith('docs/arch/'):
                docs[path].add(oid)
            elif card.fullmatch(path):
                sets[path].setdefault(oid, tip)
        for path in baseline.keys() - tree(tip).keys():
            if card.fullmatch(path):
                print('DELETED?', tip[:7], path)
    contents = blobs(oid for mapping in (docs, sets) for candidates in mapping.values() for oid in candidates)
    print('commits', ' '.join(r[:7] for r in refs))
    print('base', sum(bool(card.fullmatch(p)) for p in tree(base)), 'unique', len(sets),
          'versions', sum(map(len, sets.values())), 'by role', dict(Counter(p.split('/')[1] for p in sets)))
    draft = {p for p, versions in docs.items() for oid in versions if '/proposed/' in p or re.search(
        r'(?im)^[-*> ]*(?:Статус|Ревизия).*?(?:\bпроект\b|в проектировании|проектный контракт|предложено|черновик|отложено|отклонено)',
        '\n'.join(contents[oid].splitlines()[:10]))}
    indirect, missing = defaultdict(set), defaultdict(set)
    for path, candidates in sorted(sets.items()):
        name = PurePosixPath(path).stem
        for oid, tip in candidates.items():
            text = contents[oid]
            head, *rest = result_heading.split(text, maxsplit=1)
            evidence = rest[0] if rest else ''
            found = status.search(head)
            state = found.group(1).strip() if found else '?'
            label = f'{name}@{tip[:7]}' if tip != base or len(candidates) > 1 else name
            print(label, state, ','.join(tags(head)) or '-', '|', ','.join(tags(evidence)) or '-')
            for link in links(path, head):
                if link.startswith('docs/arch/') and link.endswith('.md') and link not in docs:
                    missing[link].add(name)
                if link in draft:
                    indirect[link].add(name)
                for source in docs.get(link, ()):
                    for child in links(link, contents[source]):
                        if child in draft:
                            indirect[child].add(name+'*')
            if details:
                for n, line in enumerate(text.splitlines(), 1):
                    flags = tags(line)
                    if flags:
                        print(f'  {label}:{n}', ','.join(flags))
    for title, index in [('DRAFT', indirect), ('MISSING', missing)]:
        for link, names in sorted(index.items()):
            print(title, link, ','.join(sorted(names)))
    mentioned = set()
    for path, versions in docs.items():
        if path.startswith('docs/arch/ADL/accepted/'):
            for oid in versions:
                mentioned.update(re.findall(r'\b(?:AR|DO|FE|LM|MRD|PRD|TE)-\d{3}\b', contents[oid]))
    print('ADR references without card', *sorted(mentioned - {PurePosixPath(p).stem for p in sets}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('refs', nargs='*')
    parser.add_argument('--details', action='store_true')
    options = parser.parse_args()
    run(options.refs, options.details)
