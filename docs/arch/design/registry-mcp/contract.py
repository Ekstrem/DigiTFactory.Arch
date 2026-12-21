"""Registry MCP v1. Executable tool catalogue and release conformance model; no I/O to services."""
import hashlib
import json
import re
from collections import Counter

ROUTES = {
    'bcc': ('bounded-contexts', 'boundedContextId'),
    'adc': ('aggregate-designs', 'aggregateDesignId'),
    'cmd': ('command-apis', 'commandApiId'),
    'mv': ('materialized-views', 'materializedViewId'),
    'qry': ('query-apis', 'queryApiId'),
}


def obj(optional=(), **props):
    return dict(type='object', properties=props, additionalProperties=False,
                required=[p for p in props if p not in optional])


def enum(*values):
    return dict(type='string', enum=list(values))


text = dict(type='string', minLength=1)
uuid = dict(type='string', pattern='^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$')
sha = dict(type='string', pattern='^[0-9a-f]{64}$')
kind = enum(*ROUTES)
revision = dict(type='integer', minimum=0)
identity = dict(designId=uuid, documentId=uuid)
ref = dict(oneOf=[obj(kind=enum('bcc', 'adc', 'mv'), **identity),
                  obj(kind=enum('cmd', 'qry'), apiVersion=text, **identity)])
pin = obj(ref=ref, modelEdition=dict(type='string', pattern=r'^[0-9]+\.[0-9]+$'),
          revision=revision, contentHash=sha, sourceFieldsHash=sha)
release = obj(format=dict(type='integer', const=1), environment=text, project=text, service=uuid,
              items=dict(type='array', minItems=5, items=pin))
body = dict(type='object', minProperties=1, description='Validate against dtf_schema(kind,operation) before dispatch')
cas = dict(ref=ref, expectedRevision=revision, correlationToken=uuid)
reader = {'list', 'schema', 'get', 'pull'}


def catalogue(profile):
    if profile not in ('author', 'reader'):
        raise PermissionError(profile)
    tools = []

    def add(name, description, schema, read=True):
        if profile == 'reader' and name not in reader:
            return
        tools.append(dict(name='dtf_' + name, description=description, inputSchema=schema,
                          annotations=dict(readOnlyHint=read)))

    add('list', 'List a project page. Follow nextPage even for an empty filtered page.',
        obj(kind=kind, project=text, page=dict(type='integer', minimum=1),
            pageSize=dict(type='integer', minimum=1, maximum=100)))
    add('schema', 'Get exact service DTO schema and digest.', obj(kind=kind, operation=enum('get','start','save')))
    add('get', 'Read an exact document. Never starts or revises it.', obj(ref=ref))
    add('validate', 'Validate a command body locally, no publication guarantee.',
        obj(kind=kind, operation=enum('start','save'), document=body))
    add('start', 'Create one Draft. Never overwrite.', obj(kind=kind, document=body, correlationToken=uuid), False)
    add('revise', 'Explicitly reopen one published document as Draft.', obj(**cas), False)
    add('save', 'Replace writable Draft fields with both concurrency checks.',
        obj(**cas, expectedSourceFieldsHash=dict(anyOf=[sha, dict(type='null')]), document=body), False)
    add('publish', 'Publish one Draft after explicit approval.', obj(**cas), False)
    add('pin', 'Verify selected published documents and compute handoff without storing a copy.',
        obj(project=text, service=uuid, refs=dict(type='array', items=ref, minItems=5, uniqueItems=True)))
    add('pull', 'Verify entire release, optionally return one selected document.',
        obj(optional=('select',), release=release, releaseId=sha, select=obj(kind=kind, documentId=uuid)))
    return {'tools': tools}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def _matches(value, schema):
    return isinstance(value, str) and re.fullmatch(schema['pattern'], value) is not None


def _check_ref(r):
    k = r.get('kind') if isinstance(r, dict) else None
    if not isinstance(k, str) or k not in ROUTES:
        raise ValueError('incomplete: unknown kind')
    versioned = k in ('cmd', 'qry')
    fields = {'kind', 'designId', 'documentId'}
    if versioned:
        fields.add('apiVersion')
    if (r.keys() != fields or not _matches(r['designId'], uuid) or not _matches(r['documentId'], uuid)
            or (versioned and not (isinstance(r['apiVersion'], str) and r['apiVersion']))):
        raise ValueError('identity: invalid ref')
    return k


def lock(environment, project, service, rows):
    """Check release metadata only. No replacement for live pull, linkage or DTO validation."""
    if not all(isinstance(s, str) and s for s in (environment, project)) or not _matches(service, uuid):
        raise ValueError('invalid_argument')
    rows = list(rows)
    if not 5 <= len(rows) <= 100:
        raise ValueError('incomplete: release size')
    counts = Counter(_check_ref(r) for r, _ in rows)
    if set(counts) != set(ROUTES) or any(counts[k] != 1 for k in ROUTES if k != 'adc'):
        raise ValueError('incomplete')
    pins, seen = [], set()
    for r, d in rows:
        k, key = r['kind'], (r['kind'], r['documentId'])
        if key in seen or (k == 'bcc' and r['documentId'] != service):
            raise ValueError('ambiguous')
        seen.add(key)
        if not isinstance(d, dict):
            raise ValueError('identity: missing document')
        # BCC detail uses id; the two spellings must agree if both are present.
        id_fields = (ROUTES[k][1], 'id') if k == 'bcc' else (ROUTES[k][1],)
        ids = [d[field] for field in id_fields if field in d]
        if (not ids or any(value != r['documentId'] for value in ids) or d.get('designId') != r['designId'] or
                (k in ('cmd', 'qry') and d.get('apiVersion') != r.get('apiVersion'))):
            raise ValueError('identity')
        if (d.get('status') != 'Published' or not _matches(d.get('modelEdition'), pin['properties']['modelEdition'])
                or type(d.get('revision')) is not int or not 0 <= d['revision'] < 2**64
                or not all(_matches(d.get(f), sha) for f in ('contentHash', 'sourceFieldsHash'))):
            raise ValueError('not_ready')
        if (not isinstance(d.get('sourceFields'), dict) or d['sourceFields'].get('project') != project
                or d.get('project', project) != project):
            raise ValueError('project')
        pins.append(dict(ref=r.copy(), **{a: d[a] for a in ('modelEdition','revision','contentHash','sourceFieldsHash')}))
    pins.sort(key=lambda i: (i['ref']['kind'], i['ref']['documentId']))
    value = dict(format=1, environment=environment, project=project, service=service, items=pins)
    return value, digest(value)


def check_pages_sources(*, environment, refs, release_id, pinned, pulls, pages):
    """Compare provenance in memory, not content or export eligibility. No partial result.

    environment, refs and release_id are independent trusted inputs. pulls contains
    (select, structuredContent) pairs. pages is already validated against dma-pages-v1.
    """
    if environment not in ('dtf-test', 'production') or not _matches(release_id, sha):
        raise ValueError('scope')
    if len(refs) != 5 or {_check_ref(r) for r in refs} != set(ROUTES):
        raise ValueError('incomplete: expected one author ref per tab')
    by_kind = {r['kind']: r for r in refs}
    ordered = [by_kind[k] for k in sorted(by_kind)]
    service = by_kind['bcc']['documentId']
    if (not isinstance(pinned, dict) or pinned.keys() != {'releaseId', 'release'}
            or pinned['releaseId'] != release_id or digest(pinned['release']) != release_id):
        raise ValueError('untrusted release')

    rows = []
    remaining = set(ROUTES)
    for select, result in pulls:
        k = select.get('kind') if isinstance(select, dict) else None
        if (not isinstance(k, str) or k not in remaining
                or select != {'kind': k, 'documentId': by_kind[k]['documentId']}):
            raise ValueError('unexpected selection')
        if (not isinstance(result, dict) or result.keys() != {'releaseId', 'refs', 'document'}
                or result['releaseId'] != release_id or result['refs'] != ordered):
            raise ValueError('wrong pull response: ' + k)
        rows.append((by_kind[k], result['document']))
        remaining.remove(k)
    if remaining:
        raise ValueError('missing selection')
    # Rebuild from the selected documents, not from metadata in the projection.
    actual, actual_id = lock(environment, 'DTF', service, rows)
    if actual_id != release_id or actual != pinned['release']:
        raise ValueError('stale release')

    if (not isinstance(pages, dict) or pages.get('format') != 'dma-pages-v1'
            or pages.get('releaseId') != release_id or pages.get('project') != 'DTF'
            or pages.get('service') != service or not isinstance(pages.get('tabs'), dict)
            or pages['tabs'].keys() != ROUTES.keys()):
        raise ValueError('wrong Pages identity')
    for item in actual['items']:
        source = item['ref'].copy()
        k = source.pop('kind')
        source.update(revision=item['revision'], modelEdition=item['modelEdition'])
        tab = pages['tabs'][k]
        # Python considers True == 1 and 1.0 == 1. Neither is an integer wire revision.
        if (not isinstance(tab, dict) or tab.get('source') != source
                or type(tab['source']['revision']) is not int or item['revision'] >= 2**53):
            raise ValueError('wrong Pages source: ' + k)


if __name__ == '__main__':
    print(json.dumps(catalogue('author'), ensure_ascii=False, indent=2))
