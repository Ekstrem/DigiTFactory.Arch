"""Registry MCP v1. Executable tool catalogue and release conformance model; no I/O to services."""
import hashlib
import json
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


def lock(environment, project, service, rows):
    """Offline reference for already schema-validated (ref,detail) pairs, not domain validation."""
    counts = Counter(r['kind'] for r, _ in rows)
    if set(counts) != set(ROUTES) or any(counts[k] != 1 for k in ROUTES if k != 'adc'):
        raise ValueError('incomplete')
    pins, seen = [], set()
    for r, d in rows:
        k, key = r['kind'], (r['kind'], r['documentId'])
        if key in seen or (k == 'bcc' and r['documentId'] != service):
            raise ValueError('ambiguous')
        seen.add(key)
        # BCC detail uses id; the two spellings must agree if both are present.
        id_fields = (ROUTES[k][1], 'id') if k == 'bcc' else (ROUTES[k][1],)
        ids = [d[field] for field in id_fields if field in d]
        if (not ids or any(value != r['documentId'] for value in ids) or d.get('designId') != r['designId'] or
                (k in ('cmd', 'qry') and d.get('apiVersion') != r.get('apiVersion'))):
            raise ValueError('identity')
        if d.get('status') != 'Published' or not d.get('contentHash') or not d.get('sourceFieldsHash'):
            raise ValueError('not_ready')
        if (d.get('sourceFields') or {}).get('project') != project or d.get('project', project) != project:
            raise ValueError('project')
        pins.append(dict(ref=r.copy(), **{a: d[a] for a in ('modelEdition','revision','contentHash','sourceFieldsHash')}))
    pins.sort(key=lambda i: (i['ref']['kind'], i['ref']['documentId']))
    value = dict(format=1, environment=environment, project=project, service=service, items=pins)
    return value, digest(value)


if __name__ == '__main__':
    print(json.dumps(catalogue('author'), ensure_ascii=False, indent=2))
