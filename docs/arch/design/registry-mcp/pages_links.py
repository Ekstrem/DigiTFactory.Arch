"""Author-side cross-check for the pilot, after dma-pages-v1 schema validation.

No export or network I/O. Trusted inputs have the same meaning as in check_pages_sources.
This compares links, not the generated OpenAPI types, release eligibility or browser DOM.
"""
import re

from contract import check_pages_sources

_VARIABLE = re.compile(r'\{([a-zA-Z_][a-zA-Z0-9_]*)\}')


def _require(ok, label):
    if not ok:
        raise ValueError('Pages mismatch: ' + label)


def _index(rows, key):
    _require(isinstance(rows, list) and rows, key)
    index = {r[key]: r for r in rows}
    _require(len(index) == len(rows), key)
    return index


def _pairs(rows, a, b):
    _require(isinstance(rows, list) and rows, a)
    pairs = {(r[a], r[b]) for r in rows}
    _require(len(pairs) == len(rows), a)
    return pairs


def _parameters(row, kind):
    keys = [(p['in'], p['name']) for p in row['parameters']]
    variables = _VARIABLE.findall(row['path'])
    _require(len(keys) == len(set(keys)) and
             sorted(name for loc, name in keys if loc == 'path') == sorted(variables), 'path parameters')
    if kind == 'cmd':
        body = _index(row['body'], 'name')
        _require(all(loc == 'path' for loc, _ in keys) and not body.keys() & set(variables), 'body/path')


def _routes(rows, kind, major, *, source):
    routes = {}
    fields = ('command', 'requestDto') if kind == 'cmd' else ('mvSource', 'responseDto')
    group = 'commands' if kind == 'cmd' else 'queries'
    for row in rows:
        method = row['method']
        path = row['uri'] if source else row['path']
        if source and kind == 'qry':
            path = path.partition('?')[0]
        # Compare exact paths, but disallow aliases that only rename a parameter.
        normalized = _VARIABLE.sub('{}', path)
        _require(not re.search(r'[{}]', _VARIABLE.sub('', path)), 'malformed path')
        if not source:
            _parameters(row, kind)
        identity = method, normalized
        _require(identity not in routes and path.startswith(f'/api/v{major}/{group}/'), kind + ' route')
        routes[identity] = (path, row[fields[0]], row[fields[1]])
    _require(routes, kind + ' endpoints')
    return routes


def check_pages_links(*, pulls, pages, **anchors):
    """Reject the entire projection on drift; never return a partial set of tabs."""
    pulls = list(pulls)
    check_pages_sources(pulls=pulls, pages=pages, **anchors)
    docs = {select['kind']: result['document'] for select, result in pulls}
    tabs = pages['tabs']
    bcc, aggregate = docs['bcc'], docs['adc']
    try:
        for kind in ('adc', 'mv'):
            _require(docs[kind]['sourceFields']['producerServiceDesignId'] == bcc['designId'], 'owner')
        for kind in ('bcc', 'adc'):
            _require(docs[kind]['name'] == tabs[kind]['name'], kind + ' name')
        _require(_pairs(bcc['relationships'], 'targetContext', 'pattern') ==
                 _pairs(tabs['bcc']['relationships'], 'targetContext', 'pattern'), 'relationships')

        # This pilot has one transition and one resulting event per command.
        commands = _index(aggregate['commands'], 'name')
        transitions = _index(aggregate['transitions'], 'command')
        events = _index(aggregate['events'], 'when')
        names = _index(aggregate['events'], 'name')
        shown = _index(tabs['adc']['transitions'], 'command')
        _require(commands.keys() == transitions.keys() == events.keys() == shown.keys(), 'commands')
        for command, transition in transitions.items():
            row = shown[command]
            _require((row['from'], row['to'], row['event']) ==
                     (transition['from'], transition['to'], events[command]['name']), 'transition')

        views = _index(docs['mv']['views'], 'tableName')
        displayed = _index(tabs['mv']['views'], 'tableName')
        _require(views.keys() == displayed.keys(), 'tables')
        for table, view in views.items():
            keys = [i['columns'] for i in view['indexDefinitions'] if i['kind'] == 'PrimaryKey']
            _require(keys == [displayed[table]['primaryKey']], 'ordered primary key')
            rules = _pairs(view['projections'], 'event', 'action')
            _require(all(event in names for event, _ in rules) and
                     rules == _pairs(displayed[table]['projections'], 'event', 'action'), 'projections')

        for kind, targets in (('cmd', commands), ('qry', views)):
            major = docs[kind]['apiVersion'].split('.')[0]
            expected = _routes(docs[kind]['endpoints'], kind, major, source=True)
            actual = _routes(tabs[kind]['endpoints'], kind, major, source=False)
            _require(expected == actual and all(target in targets for _, target, _ in actual.values()),
                     kind + ' bindings')
    except (KeyError, TypeError, AttributeError) as err:
        raise ValueError('Pages mismatch: missing or malformed link') from err
