"""Compare the pilot's writable and projected VO types in memory, after DTO validation.

Inputs are three selected documents, not a way to discover or verify a release.
No document I/O, export, domain validation or generic cmd == qry requirement.
"""
from contract import digest


def _require(condition, label):
    if not condition:
        raise ValueError('Reaction type mismatch: ' + label)


def _index(rows, key='name'):
    result = {row[key]: row for row in rows}
    _require(len(result) == len(rows), 'duplicate ' + key)
    return result


def _catalog(document):
    # Names are local to one canvas. Compare the reachable shapes, not two
    # complete catalogs or two strings that happen to name the same root.
    _require(document['routeProfile'] == 'versioned-split-v1', 'profile')
    nodes = _index(document['schemaCatalog'])
    active, done = set(), {}

    def shape(name):
        if name in done:
            return done[name]
        _require(name in nodes and name not in active, 'missing or cyclic reference')
        active.add(name)
        value = nodes[name].copy()
        del value['name']
        if value['type'] == 'object':
            fields = _index(value['fields'])
            value['fields'] = {key: dict(field, schemaRef=shape(field['schemaRef']))
                               for key, field in fields.items()}
        elif value['type'] == 'array':
            value['itemsRef'] = shape(value['itemsRef'])
        elif value['type'] == 'oneOf':
            value['variants'] = sorted(shape(v) for v in value['variants'])
        elif 'enum' in value:
            value['enum'] = sorted(digest(v) for v in value['enum'])
        active.remove(name)
        done[name] = digest(value)  # Internal comparison only, not a Registry hash.
        return done[name]

    return nodes, shape


def _fields(document, operation, direction):
    endpoint = _index(document['endpoints'], 'operationId')[operation]
    dto = direction + 'Dto'
    return _index(_index(document[dto + 's'])[endpoint[dto]]['fields'])


def _check(aggregate, command, query):
    write, write_shape = _catalog(command)
    _, read_shape = _catalog(query)
    objects = _index(aggregate['valueObjects'])
    root = objects['IntegrationReaction']
    _require(root['isRoot'] is True, 'aggregate root')
    attrs = _index(root['attributes'])
    save = _fields(command, 'SaveReactionDraft', 'request')['draft']
    _require(save['source'] == 'body' and save['type'] == 'object' and save['required'] is True
             and save.get('nullable', False) is False, 'SaveReactionDraft.draft')
    wrapper = write[save['schemaRef']]
    _require(wrapper['type'] == 'object', 'draft wrapper')
    draft = _index(wrapper['fields'])
    current = _fields(query, 'GetReaction', 'response')
    published = _fields(query, 'GetPublishedReactionRevision', 'response')
    members = {'sourceTrigger', 'selectionSpecification', 'integrationEventContract', 'deliveryPlan'}
    _require(draft.keys() == members | {'name'}, 'full replacement')
    _require(draft['name']['required'] is True and draft['name']['nullable'] is True
             and write[draft['name']['schemaRef']]['type'] == 'string', 'draft.name')
    for key in sorted(members):
        attr = attrs[key]
        _require(attr['cardinality'] == '0..1' and attr['required'] is False, 'root.' + key)
        field = draft[key]
        _require(field['required'] is True and field['nullable'] is True, 'draft.' + key)
        ref = field['schemaRef']
        expected = write_shape(ref)
        vo = objects[attr['type']]
        _require(write[ref]['type'] == 'object', 'type.' + key)
        child = _index(write[ref]['fields'])
        declared = _index(vo['attributes'])
        _require(child.keys() == declared.keys(), 'attributes.' + key)
        for name, spec in declared.items():
            member = child[name]
            target = write[member['schemaRef']]
            path = key + '.' + name
            _require(spec['required'] is True and member['required'] is True and member['nullable'] is False, path)
            if spec['cardinality'] == '1..*':
                _require(target['type'] == 'array' and target['minItems'] == 1, path)
                target = write[target['itemsRef']]
            else:
                _require(spec['cardinality'] == '1', path)
            # The pilot uses string-valued contract versions. Its other direct
            # VO members are structured, even when both APIs agree on a string.
            if spec['type'] in ('string', 'ContractVersion'):
                _require(target['type'] == 'string', path)
            else:
                _require(target['type'] in ('object', 'oneOf'), path)
        for label, fields, nullable in [('current', current, True),
                                       ('published', published, key == 'selectionSpecification')]:
            actual = fields[key]
            _require(actual['required'] is True and actual['type'] == ('object | null' if nullable else 'object')
                     and read_shape(actual['schemaRef']) == expected, label + '.' + key)


def check_reaction_types(aggregate, command, query):
    """Fail closed on a missing link; never include received bodies in diagnostics."""
    try:
        _check(aggregate, command, query)
    except (AttributeError, KeyError, TypeError, RecursionError):
        raise ValueError('Reaction type mismatch: missing or malformed link') from None
