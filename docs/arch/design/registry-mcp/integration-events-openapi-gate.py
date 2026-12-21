"""Check the specific OpenAPI regressions blocking the IntegrationEventsCanvas release.

Usage: --selftest (synthetic fixtures) or <command-openapi.json> <query-openapi.json>.
Read-only; never synthesizes a Registry release, deploys or edits an OpenAPI document.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re


CMD = '/api/v1/commands/integration-reactions'
QRY = '/api/v1/queries/integration-reactions'
API_VERSION = '1.0.0'  # Full contract version of the pilot, not its model edition.
COMMANDS = {
    'start': ('StartReaction', 'Uncreated', 'ReactionStarted'),
    '{reactionId}/draft': ('SaveReactionDraft', 'Draft', 'ReactionDraftSaved'),
    '{reactionId}/publish': ('PublishReaction', 'Draft', 'ReactionPublished'),
    '{reactionId}/revise': ('ReviseReaction', 'Published', 'ReactionRevised'),
    '{reactionId}/deprecate': ('DeprecateReaction', 'Published', 'ReactionDeprecated'),
}
QUERIES = {
    QRY: 'ListReactions',
    QRY+'/{reactionId}': 'GetReaction',
    QRY+'/{reactionId}/revisions/{revision}': 'GetPublishedReactionRevision',
}
STRUCTURED = {'sourceTrigger', 'selectionSpecification', 'integrationEventContract', 'deliveryPlan'}
SUMMARY = {'reactionId','producerDesignId','name','sourceMethod','wireType','contractVersion',
           'deliveryKinds','status','revision','modelEdition','version'}
SNAPSHOT = STRUCTURED | {'contentHash','sourceFieldsHash'}
CURRENT = SUMMARY | SNAPSHOT | {'publishedRevision'}
PUBLICATION = SNAPSHOT | {'reactionId','producerDesignId','name','revision','modelEdition','version','publishedAt'}
CURRENT_NULLABLE = STRUCTURED | {'name','sourceMethod','wireType','contractVersion','contentHash',
                                'sourceFieldsHash','publishedRevision'}
PUBLICATION_NULLABLE = {'selectionSpecification','sourceFieldsHash'}
PROBES = {'/health', '/ready', '/metrics', '/openapi.json'}
HTTP_METHODS = {'get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace'}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def unique_object(pairs):
    # json.loads otherwise silently replaces the first path/operation with the last.
    obj = {}
    for key, value in pairs:
        require(key not in obj, f'duplicate JSON key: {key}')
        obj[key] = value
    return obj


def resolved(doc, raw, section='schemas'):
    seen = set()
    prefix=f'#/components/{section}/'
    require(isinstance(raw,dict), f'{section}: expected an object')
    while '$ref' in raw:
        ref = raw['$ref']
        require(isinstance(ref,str) and ref.startswith(prefix) and ref not in seen,
                f'{section}: reference must be local and acyclic at the resolution boundary')
        seen.add(ref)
        name = ref.removeprefix(prefix).replace('~1','/').replace('~0','~')
        raw = doc.get('components',{}).get(section,{}).get(name)
        require(isinstance(raw,dict), f'{section}: missing or invalid component {name}')
    return raw


def check_routes(doc, expected):
    # Compare method and path together. A POST in a Query document must not
    # disappear from the inventory just because it is not a GET.
    actual = set()
    for path, item in doc['paths'].items():
        require(isinstance(item, dict) and '$ref' not in item, f'{path}: expected an inline path item')
        for method in HTTP_METHODS.intersection(item):
            if method == 'get' and path in PROBES:
                continue
            actual.add((method, path))
    require(actual == expected, f'unexpected or missing operations: {sorted(actual ^ expected)}')


def operation(doc, method, path):
    require(path in doc['paths'] and method in doc['paths'][path], f'missing exact {method.upper()} {path}')
    return doc['paths'][path][method]


def parameters(doc, path, op, filters=()):
    expected = {('path', n) for n in re.findall(r'\{(\w+)\}', path)}
    expected.update(('query', n) for n in filters)
    found = {}
    for raw in doc['paths'][path].get('parameters', []) + op.get('parameters', []):
        p = resolved(doc, raw, 'parameters')
        key = (p['in'], p['name'])
        if p['in'] == 'header':
            continue  # Transport metadata is not a business input.
        require(key in expected and key not in found, f'{path}: unexpected or repeated {key}')
        found[key] = p
    require(found.keys() == expected, f'{path}: incomplete path/query bindings')
    return found


def check_uuid_param(doc,path,param):
    schema = resolved(doc,param['schema'])
    require(param.get('required') is True and schema.get('type')=='string' and schema.get('format')=='uuid'
            and not schema.get('nullable'), f"{path}: {param['name']} must be a required UUID")


def fields(doc, raw, label, *, closed=True, allow_null=False):
    schema=resolved(doc,raw)
    types=schema.get('type')
    require((types=='object' or types in (['object','null'], ['null','object'])) and bool(schema.get('properties')),
            f'{label} must have named structured fields, not string or an unconstrained object')
    require(allow_null or (types=='object' and not schema.get('nullable')), f'{label} cannot be null')
    if closed:
        require(schema.get('additionalProperties') is False, f'{label} is not closed')
    required = schema.get('required', [])
    require(isinstance(required, list) and len(set(required)) == len(required)
            and set(required) <= schema['properties'].keys(), f'{label}: invalid required list')
    return schema['properties'], set(required)


def mapped_schema(doc, raw):
    # In 3.0 a Reference Object cannot carry the mapping alongside $ref.
    if 'allOf' in raw:
        require(set(raw) <= {'allOf','x-mv-column','description','title'} and len(raw['allOf']) == 1,
                'expected one mapped schema, not a composed value')
        return resolved(doc, raw['allOf'][0])
    if '$ref' in raw:
        require(doc['openapi'].startswith('3.1.') and set(raw) <= {'$ref','x-mv-column','description','title'},
                'ambiguous schema reference with siblings')
    return resolved(doc, raw)


def check_type(doc, schema, label, base, nullable, fmt=None):
    actual = schema.get('type')
    if doc['openapi'].startswith('3.0.'):
        require(actual == base and schema.get('nullable', False) is nullable,
                f'{label}: expected {base}, nullable={nullable} in 3.0')
    else:
        require('nullable' not in schema, f'{label}: 3.1 requires a null union, not nullable')
        matches = actual in ([base, 'null'], ['null', base]) if nullable else actual == base
        require(matches, f'{label}: expected {base}, nullable={nullable} in 3.1')
    if fmt:
        require(schema.get('format') == fmt, f'{label}: expected {fmt}')


def required_member(doc, obj, key, label):
    props, required = obj
    require(key in required, f'{label}.{key}: missing required projection input')
    return resolved(doc, props[key])


def check_vo(doc, name, raw, label, nullable):
    """A VO may be null; when present it must supply every projected member."""
    schema = resolved(doc, raw)
    check_type(doc, schema, label, 'object', nullable)
    obj = fields(doc, schema, label, allow_null=nullable)
    if name == 'sourceTrigger':
        method = required_member(doc, obj, 'businessMethod', label)
        child = label + '.businessMethod'
        value = required_member(doc, fields(doc, method, child), 'name', child)
        check_type(doc, value, child + '.name', 'string', False)
    elif name == 'integrationEventContract':
        for key in ('wireType', 'version'):
            check_type(doc, required_member(doc, obj, key, label), label + '.' + key, 'string', False)
    elif name == 'deliveryPlan':
        channels = required_member(doc, obj, 'channels', label)
        child = label + '.channels'
        check_type(doc, channels, child, 'array', False)
        require(type(channels.get('minItems')) is int and channels['minItems'] == 1,
                f'{child}: DeliveryBinding has cardinality 1..*')
        item = resolved(doc, channels.get('items'))
        alternatives = item.get('oneOf', [item])
        require(isinstance(alternatives, list) and alternatives, f'{child}: missing item schema')
        kinds = []
        for variant in alternatives:
            binding = fields(doc, variant, child + '[]')
            kind = required_member(doc, binding, 'kind', child + '[]')
            check_type(doc, kind, child + '[].kind', 'string', False)
            values = kind.get('enum')
            if 'const' in kind:
                require(doc['openapi'].startswith('3.1.') and values is None, f'{child}: unsupported kind const')
                values = [kind['const']]
            require(isinstance(values, list) and values and all(isinstance(v, str) for v in values),
                    f'{child}: expected explicit channel kinds')
            kinds.extend(values)
        require(sorted(kinds) == ['REST', 'SSE'], f'{child}: expected exactly REST and SSE')


def check_mv(doc, op, props, required, table, needed):
    require(op.get('x-mv-source') == table, f'expected x-mv-source={table}')
    require(props.keys() == needed == required, f'{table}: wrong mapped fields or required list')
    nullable = PUBLICATION_NULLABLE if table == 'reaction_publication' else CURRENT_NULLABLE
    for name, raw in props.items():
        label = f'{table}.{name}'
        column = re.sub(r'([A-Z])', r'_\1', name).lower()
        require(raw.get('x-mv-column') == f'{table}.{column}', f'{label}: wrong x-mv-column')
        # A local schema reference must not erase the field's own mapping.
        value=mapped_schema(doc, raw)
        if name in STRUCTURED:
            check_vo(doc, name, value, label, name in nullable)
        elif name in ('reactionId', 'producerDesignId'):
            check_type(doc, value, label, 'string', False, 'uuid')
        elif name in ('version', 'revision', 'publishedRevision'):
            check_type(doc, value, label, 'integer', name in nullable, 'int64')
        elif name == 'publishedAt':
            check_type(doc, value, label, 'string', False, 'date-time')
        elif name == 'deliveryKinds':
            check_type(doc, value, label, 'array', False)
            element=resolved(doc,value.get('items'))
            require(element.get('type')=='string' and set(element.get('enum',[]))=={'REST','SSE'}
                    and not element.get('nullable'), 'deliveryKinds must have an item enum')
        else:
            check_type(doc, value, label, 'string', name in nullable)


def check_version(doc):
    require(doc.get('openapi','').startswith(('3.0.', '3.1.')), 'expected OpenAPI 3.0 or 3.1')
    require(doc.get('info', {}).get('version') == API_VERSION, f'expected info.version={API_VERSION}')


def check_responses(doc, op, path, *extra):
    responses = op.get('responses')
    require(isinstance(responses, dict), f'{path}: expected responses object')
    for code in ('200', '400', '403', '500', *extra):
        require(code in responses, f'{path}: missing responses.{code}')
        response = resolved(doc, responses[code], 'responses')
        description = response.get('description')
        require(isinstance(description, str) and description.strip(), f'{path}: invalid {code} response')
    return resolved(doc, responses['200'], 'responses')


def check_receipt(doc, response, path):
    label = path + ': OperationResponse'
    schema = response.get('content', {}).get('application/json', {}).get('schema')
    props, required = fields(doc, schema, label)
    require(props.keys() == required == {'aggregateId', 'version', 'result', 'reasons', 'isSuccess'},
            f'{label}: incomplete or unexpected fields')
    for name, base, fmt in (('aggregateId', 'string', 'uuid'), ('version', 'integer', 'int64'),
                            ('result', 'string', None), ('reasons', 'array', None), ('isSuccess', 'boolean', None)):
        check_type(doc, resolved(doc, props[name]), label+'.'+name, base, False, fmt)
    results = resolved(doc, props['result']).get('enum')
    require(isinstance(results, list) and sorted(results) == ['Exception', 'Success', 'WithWarnings'],
            f'{label}: unexpected result enum')
    reasons = resolved(doc, props['reasons'])
    check_type(doc, resolved(doc, reasons.get('items')), label+'.reasons[]', 'string', False)
    headers = [v for k, v in response.get('headers', {}).items() if k.lower() == 'x-correlation-id']
    require(len(headers) == 1, f'{label}: missing or duplicate X-Correlation-Id')
    header = resolved(doc, headers[0], 'headers')
    check_type(doc, resolved(doc, header.get('schema')), label+'.X-Correlation-Id', 'string', False, 'uuid')


def check_command(doc):
    check_version(doc)
    check_routes(doc, {('post', CMD+'/'+suffix) for suffix in COMMANDS})
    for suffix, (command, state, event) in COMMANDS.items():
        path=CMD+'/'+suffix
        op=operation(doc,'post',path)
        params=parameters(doc,path,op)
        require(op.get('operationId') == command, f'{path}: expected operationId {command}')
        require(op.get('x-aggregate') == 'IntegrationReaction' and op.get('x-initial-state') == state
                and op.get('x-created-events') == [event], f'{command}: wrong aggregate, state or event')
        check_receipt(doc, check_responses(doc, op, path, '404', '409'), path)
        props,required=fields(doc,op['requestBody']['content']['application/json']['schema'],path)
        token=resolved(doc,props.get('correlationToken'))
        require(op['requestBody'].get('required') is True and 'correlationToken' in required
                and token.get('type')=='string' and token.get('format')=='uuid' and not token.get('nullable'),
                f'{path}: body and UUID correlationToken required')
        expected={'correlationToken'} | ({'reactionId','producerDesignRef'} if suffix=='start' else {'expectedRevision'})
        if suffix.endswith('/draft'): expected.add('draft')
        if suffix.endswith('/deprecate'): expected.add('reason')
        require(props.keys()==expected==required, f'{path}: unexpected or missing Command body fields')
        if suffix=='start':
            schema=resolved(doc,props['reactionId'])
            require(schema.get('type')=='string' and schema.get('format')=='uuid' and not schema.get('nullable'),
                    'Start requires body reactionId UUID and producerDesignRef')
            producer=fields(doc,props['producerDesignRef'],'producerDesignRef')
            design=required_member(doc,producer,'designId','producerDesignRef')
            check_type(doc,design,'producerDesignRef.designId','string',False,'uuid')
        else:
            check_uuid_param(doc,path,params['path','reactionId'])
            revision=resolved(doc,props['expectedRevision'])
            require(revision.get('type')=='integer' and revision.get('format')=='int64'
                    and not revision.get('nullable'), f'{path}: expectedRevision must be int64')
        if suffix.endswith('/draft'):
            draft,keys=fields(doc,props['draft'],'draft')
            require(draft.keys()==keys==STRUCTURED | {'name'}, 'expected all five draft keys, even when null')
            check_type(doc, resolved(doc, draft['name']), 'draft.name', 'string', True)
            for field in STRUCTURED:
                check_vo(doc, field, draft[field], f'draft.{field}', True)
        if suffix.endswith('/deprecate'):
            check_type(doc, resolved(doc, props['reason']), 'DeprecateReaction.reason', 'string', False)


def check_read(doc, path):
    op = operation(doc, 'get', path)
    query = QUERIES[path]
    require(op.get('operationId') == query, f'{path}: expected operationId {query}')
    forbidden = {'requestBody', 'x-aggregate', 'x-initial-state', 'x-created-events', 'x-command'}
    require(not forbidden.intersection(op), f'{query}: GET must not declare a body or command metadata')
    codes = () if path == QRY else ('404',)
    response = check_responses(doc, op, path, *codes)
    schema = response.get('content', {}).get('application/json', {}).get('schema')
    return op, fields(doc, schema, query, closed=False)


def check_query(doc):
    check_version(doc)
    # These three reads need no complex filter. ADR-008's POST search is an
    # illustration of a different contract, not another pilot operation.
    check_routes(doc, {('get', path) for path in QUERIES})
    listing, (listing_fields, required) = check_read(doc, QRY)
    params=parameters(doc,QRY,listing,('producerDesignId','status','page','pageSize'))
    check_uuid_param(doc,QRY,params['query','producerDesignId'])
    status=params['query','status']
    status_type=resolved(doc,status['schema'])
    require(not status.get('required',False) and status_type.get('type')=='string' and set(status_type.get('enum',[]))==
            {'Draft','Published','Deprecated'},'status must be an optional typed filter')
    for name in ('page','pageSize'):
        p=params['query',name]
        schema=resolved(doc,p['schema'])
        require(not p.get('required',False) and schema.get('type')=='integer' and schema.get('minimum')==1
                and schema.get('default')==(1 if name=='page' else 20),'wrong pagination bounds or default')
        if name=='pageSize': require(schema.get('maximum')==100,'pageSize maximum must be 100')
    require(listing_fields.keys()==required=={'items','total','page','pageSize'},'wrong page wrapper')
    for name in ('page','pageSize','total'):
        value = resolved(doc, listing_fields[name])
        check_type(doc, value, 'ReactionPage.'+name, 'integer', False, 'int64' if name=='total' else None)
        require(value.get('minimum') == (0 if name=='total' else 1), f'{name}: wrong lower bound')
        if name=='pageSize': require(value.get('maximum')==100,'wrong pageSize response maximum')
    rows=resolved(doc,listing_fields['items'])
    check_type(doc,rows,'ReactionPage.items','array',False)
    require(rows.get('minItems',0)==0, 'a page must allow an empty list')
    summaries,required=fields(doc,rows['items'],'ReactionSummary',closed=False)
    check_mv(doc,listing,summaries,required,'reaction_current',SUMMARY)
    for suffix in ('/{reactionId}','/{reactionId}/revisions/{revision}'):
        path=QRY+suffix
        op, (detail, required) = check_read(doc, path)
        params=parameters(doc,path,op)
        check_uuid_param(doc,path,params['path','reactionId'])
        published='revision' in suffix
        if published:
            rev=params['path','revision']
            schema=resolved(doc,rev['schema'])
            require(rev.get('required') is True and schema.get('type')=='integer' and
                    schema.get('format')=='int64' and schema.get('minimum')==1 and not schema.get('nullable'),
                    'revision must be positive int64')
        check_mv(doc,op,detail,required,'reaction_publication' if published else 'reaction_current',
                 PUBLICATION if published else CURRENT)


def selftest():
    uid={'type':'string','format':'uuid'}
    integer={'type':'integer','format':'int64','minimum':1}
    string={'type':'string'}
    def obj(props):
        return {'type':'object','additionalProperties':False,'properties':props,'required':list(props)}
    def wrap(s):
        return {'content':{'application/json':{'schema':s}}}
    def read_schema(op):
        return op['responses']['200']['content']['application/json']['schema']
    def param(n,loc,s,required=True):
        return {'name':n,'in':loc,'schema':s,'required':required}
    def make_op(method,s,params):
        return {method:{'parameters':params, **({'requestBody':{'required':True,**wrap(s)}} if method=='post'
                       else {'responses':{'200':wrap(s)}})}}
    token={'correlationToken':uid}
    binding={'oneOf':[obj({'kind':dict(string,enum=[k])}) for k in ('REST','SSE')]}
    shapes={
        'sourceTrigger':obj({'businessMethod':obj({'name':string})}),
        'selectionSpecification':obj({'predicate':obj({'fixtureValue':string})}),
        'integrationEventContract':obj({'wireType':string,'version':string}),
        'deliveryPlan':obj({'channels':{'type':'array','minItems':1,'items':binding}}),
    }
    vo={name:dict(deepcopy(shape),type=['object','null']) for name,shape in shapes.items()}
    cmd={'openapi':'3.1.0','paths':{CMD+'/start':make_op('post',obj(dict(token,reactionId=uid,producerDesignRef=obj({'designId':uid}))),[])}}
    for action in ('draft','publish','revise','deprecate'):
        props=dict(token,expectedRevision=integer)
        if action=='draft': props['draft']=obj(dict(vo,name={'type':['string','null']}))
        if action=='deprecate': props['reason']=string
        cmd['paths'][CMD+'/{reactionId}/'+action]=make_op('post',obj(props),[param('reactionId','path',uid)])
    cmd['info']={'title':'Synthetic Command', 'version':'1.0.0'}
    receipt=obj({'aggregateId':uid,'version':integer,'isSuccess':{'type':'boolean'},
                 'result':dict(string,enum=['Success','WithWarnings','Exception']),
                 'reasons':{'type':'array','items':string}})
    for suffix, (command, state, event) in COMMANDS.items():
        op=cmd['paths'][CMD+'/'+suffix]['post']
        op.update({'operationId':command, 'x-initial-state':state, 'x-aggregate':'IntegrationReaction',
                   'x-created-events':[event]})
        op['responses']={code:{'description':'fixture'} for code in ('200','400','403','404','409','500')}
        op['responses']['200'].update(wrap({'$ref':'#/components/schemas/OperationResponse'}),
                                      headers={'X-Correlation-Id':{'schema':uid}})
    cmd['components']={'responses':{'Denied':{'description':'Forbidden'}},'schemas':{'OperationResponse':receipt}}
    cmd['paths'][CMD+'/start']['post']['responses']['403']={'$ref':'#/components/responses/Denied'}
    delivery={'type':'array','items':{'type':'string','enum':['REST','SSE']}}
    status={'type':'string','enum':['Draft','Published','Deprecated']}
    current=QRY+'/{reactionId}'
    published=current+'/revisions/{revision}'
    def mapped(table,names):
        result={}
        for name in sorted(names):
            if name in STRUCTURED:
                optional=table=='reaction_current' or name=='selectionSpecification'
                schema={'$ref':'#/components/schemas/'+('optional_' if optional else '')+name}
            elif name in ('reactionId','producerDesignId'): schema=uid
            elif name in ('version','revision','publishedRevision'): schema=integer
            elif name=='publishedAt': schema={'type':'string','format':'date-time'}
            elif name=='deliveryKinds': schema=delivery
            else: schema=string
            if name=='sourceFieldsHash' or (table=='reaction_current' and name in
                    ('name','sourceMethod','wireType','contractVersion','publishedRevision','contentHash')):
                schema=dict(schema,type=[schema['type'],'null'])
            column=''.join('_'+c.lower() if c.isupper() else c for c in name)
            result[name]={**schema,'x-mv-column':f'{table}.{column}'}
        return obj(result)
    page=obj({'items':{'type':'array','items':mapped('reaction_current',SUMMARY)},
              'page':integer,'pageSize':dict(integer,maximum=100),'total':dict(integer,minimum=0)})
    schemas={**shapes, **{'optional_'+name:deepcopy(shape) for name,shape in vo.items()}}
    query={'openapi':'3.1.0','components':{'schemas':schemas},
           'paths':{QRY:make_op('get',page,[param('producerDesignId','query',uid),param('status','query',status,False),
                                           param('page','query',dict(integer,default=1),False),
                                           param('pageSize','query',dict(integer,default=20,maximum=100),False)]),
                     current:make_op('get',mapped('reaction_current',CURRENT),[param('reactionId','path',uid)]),
                     published:make_op('get',mapped('reaction_publication',PUBLICATION),[
                         param('reactionId','path',uid),param('revision','path',integer)])}}
    query['info']={'title':'Synthetic Query', 'version':'1.0.0'}
    for path in (QRY,current,published):
        op=query['paths'][path]['get']
        op['operationId']=QUERIES[path]
        op['x-mv-source']='reaction_publication' if path==published else 'reaction_current'
        op['responses']['200']['description']='fixture'
        for code in ('400','403','500') if path==QRY else ('400','403','404','500'):
            op['responses'][code]={'description':'fixture'}
    check_command(cmd); check_query(query)

    def as_30(value):
        if isinstance(value, dict):
            if isinstance(value.get('type'), list) and 'null' in value['type']:
                base, = [t for t in value['type'] if t != 'null']
                value.update(type=base, nullable=True)
            for child in value.values():
                as_30(child)
        elif isinstance(value, list):
            for child in value:
                as_30(child)

    cmd30,query30=deepcopy(cmd),deepcopy(query)
    for doc in (cmd30,query30):
        doc['openapi']='3.0.3'
        as_30(doc)
    for path in (current,published):
        for field in STRUCTURED:
            raw=read_schema(query30['paths'][path]['get'])['properties'][field]
            raw['allOf']=[{'$ref':raw.pop('$ref')}]
    check_command(cmd30); check_query(query30)
    negatives=[]
    draft_path=CMD+'/{reactionId}/draft'
    for doc, check in ((cmd,check_command),(query,check_query)):
        for version in ('1.1.0','2.0.0'):
            wrong=deepcopy(doc); wrong['info']['version']=version
            negatives.append((check,wrong,'wrong full version: '+version))
    for version in (cmd,cmd30):
        wrong=deepcopy(version)
        publish_op=wrong['paths'][CMD+'/{reactionId}/publish']['post']
        revise_op=wrong['paths'][CMD+'/{reactionId}/revise']['post']
        publish_op['x-created-events'],revise_op['x-created-events']=revise_op['x-created-events'],publish_op['x-created-events']
        negatives.append((check_command,wrong,'right event inventory but swapped Publish and Revise'))
        for key, value in (('x-aggregate',''),('x-initial-state','Draft'),('x-created-events',[])):
            wrong=deepcopy(version); wrong['paths'][CMD+'/start']['post'][key]=value
            negatives.append((check_command,wrong,'wrong Start binding: '+key))
        for key in ('content','headers'):
            wrong=deepcopy(version); del wrong['paths'][draft_path]['post']['responses']['200'][key]
            negatives.append((check_command,wrong,'lost receipt '+key))
        for key, schema in (('aggregateId',string),('version',string),('reasons',{'type':'array','items':{}}),
                            ('result',dict(string,enum=['Success'])),('isSuccess',integer)):
            wrong=deepcopy(version); wrong['components']['schemas']['OperationResponse']['properties'][key]=schema
            negatives.append((check_command,wrong,'wrong receipt field: '+key))
    for version in (query,query30):
        for key, value in (('operationId','query_001'),('operationId','GetReaction'),('requestBody',{}),
                           ('x-created-events',['ReactionPublished']),('x-aggregate','IntegrationReaction')):
            wrong=deepcopy(version); wrong['paths'][published]['get'][key]=value
            negatives.append((check_query,wrong,'wrong GET metadata: '+key))
        for path, code in ((QRY,'403'),(current,'404'),(published,'404')):
            wrong=deepcopy(version); del wrong['paths'][path]['get']['responses'][code]
            negatives.append((check_query,wrong,'missing GET response: '+code))
        for key, change in (('total',{'minimum':1}),('page',{'type':'string'}),
                            ('pageSize',{'maximum':500}),('items',{'minItems':1})):
            wrong=deepcopy(version); read_schema(wrong['paths'][QRY]['get'])['properties'][key].update(change)
            negatives.append((check_query,wrong,'wrong response pagination: '+key))
    negatives.append((lambda s: json.loads(s, object_pairs_hook=unique_object),
                      '{"paths":{"/same":{"post":{}},"/same":{"get":{}}}}','duplicate path key'))
    # Same method, different purpose. Check the sample inventory separately
    # from the exact contents of the pilot. This cannot prove handler behavior.
    search_path=QRY+'/search'
    search=deepcopy(query['paths'][QRY]['get'])
    search['parameters']=[]
    filters=obj({'statuses':{'type':'array','items':status},'deliveryKinds':delivery})
    search['requestBody']={'required':True,**wrap(obj({'filter':filters,'page':integer,'pageSize':integer}))}
    example={'paths':{search_path:{'post':search},draft_path:cmd['paths'][draft_path]}}
    check_routes(example,{('post',search_path),('post',draft_path)})
    for data,check,path,other in (
            (cmd,check_command,draft_path,'/api/command/integration-reactions/{reactionId}/draft'),
            (query,check_query,QRY,'/api/query/integration-reactions'),
            (cmd,check_command,draft_path,draft_path.replace('/v1/', '/v2/')),
            (query,check_query,QRY,QRY.replace('/queries/', '/events/'))):
        wrong=deepcopy(data); wrong['paths'][other]=wrong['paths'].pop(path)
        negatives.append((check,wrong,'wrong version or tree: '+other))
    wrong=deepcopy(query); wrong['paths'][QRY]['post']=deepcopy(cmd['paths'][draft_path]['post'])
    negatives.append((check_query,wrong,'unlisted command alongside Query GET'))
    wrong=deepcopy(query); wrong['paths'][search_path]={'post':search}
    negatives.append((check_query,wrong,'illustration is not a pilot operation'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['get']=query['paths'][current]['get']
    negatives.append((check_command,wrong,'extra read alongside command'))
    wrong=deepcopy(query); wrong['paths']['/health']={'post':search}
    negatives.append((check_query,wrong,'only probe GETs are exempt'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['draft']=string
    negatives.append((check_command,wrong,'string draft'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['reactionId']=uid
    negatives.append((check_command,wrong,'identity also in body'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['post']['parameters']=[]
    negatives.append((check_command,wrong,'missing path parameter'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['post']['operationId']='PublishReaction'
    negatives.append((check_command,wrong,'right route, wrong command'))
    wrong=deepcopy(cmd); op=wrong['paths'][draft_path]['post']; del op['responses']['403']
    op['description']='403 Forbidden'
    negatives.append((check_command,wrong,'403 only mentioned in prose'))
    wrong=deepcopy(cmd); wrong['components']['responses'].clear()
    negatives.append((check_command,wrong,'dangling 403 response reference'))
    wrong=deepcopy(query); wrong['paths'][QRY]['get']['parameters'][0]['required']=False
    negatives.append((check_query,wrong,'optional producer filter'))
    wrong=deepcopy(query); wrong['paths'][QRY+'/{reactionId}/revisions/{revision}']['get']['parameters'][1]['schema']=string
    negatives.append((check_query,wrong,'string revision'))
    wrong=deepcopy(query); read_schema(wrong['paths'][QRY]['get'])['properties']['items']['items']['properties']['deliveryKinds']['items']={}
    negatives.append((check_query,wrong,'untyped delivery item'))
    for field in ('correlationToken','expectedRevision'):
        wrong=deepcopy(cmd)
        wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties'][field]={'type':'object'}
        negatives.append((check_command,wrong,'wrong body type: '+field))
    wrong=deepcopy(cmd)
    wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['draft']['properties']['selectionSpecification']=string
    negatives.append((check_command,wrong,'untyped selection in draft'))
    wrong=deepcopy(query); wrong['paths'][current]['get']['parameters'].append(param('other','path',uid))
    negatives.append((check_query,wrong,'extra path parameter'))
    wrong=deepcopy(query); wrong['paths'][QRY]['get']['parameters'][3]['schema']['maximum']=1000
    negatives.append((check_query,wrong,'incorrect pageSize upper bound'))
    wrong=deepcopy(query); del wrong['paths'][current]['get']['x-mv-source']
    negatives.append((check_query,wrong,'missing MV reference'))
    wrong=deepcopy(query); del read_schema(wrong['paths'][current]['get'])['properties']['deliveryPlan']['x-mv-column']
    negatives.append((check_query,wrong,'lost column beside schema reference'))
    wrong=deepcopy(query); read_schema(wrong['paths'][published]['get'])['properties']['deliveryPlan']['x-mv-column']='reaction_current.delivery_plan'
    negatives.append((check_query,wrong,'current column in immutable revision'))
    wrong=deepcopy(query); read_schema(wrong['paths'][current]['get'])['properties']['selectionSpecification']={'type':'string','x-mv-column':'reaction_current.selection_specification'}
    negatives.append((check_query,wrong,'string selection in detail'))
    wrong=deepcopy(query); read_schema(wrong['paths'][current]['get'])['required'].remove('selectionSpecification')
    negatives.append((check_query,wrong,'missing rather than nullable selection'))
    wrong=deepcopy(query); read_schema(wrong['paths'][published]['get'])['properties']['sourceTrigger']['$ref']='#/components/schemas/optional_sourceTrigger'
    negatives.append((check_query,wrong,'nullable published source'))
    wrong=deepcopy(query); read_schema(wrong['paths'][current]['get'])['properties']['sourceTrigger']['$ref']='#/components/schemas/sourceTrigger'
    negatives.append((check_query,wrong,'non-nullable draft source'))
    wrong=deepcopy(query); wrong['components']['schemas']['optional_sourceTrigger']=dict(shapes['sourceTrigger'],nullable=True)
    negatives.append((check_query,wrong,'ignored nullable keyword in 3.1'))
    wrong=deepcopy(query30); raw=read_schema(wrong['paths'][current]['get'])['properties']['selectionSpecification']
    raw.update(raw.pop('allOf')[0])
    negatives.append((check_query,wrong,'ignored mapping next to bare 3.0 reference'))
    wrong=deepcopy(query); row=read_schema(wrong['paths'][published]['get'])
    del row['properties']['publishedAt']; row['required'].remove('publishedAt')
    negatives.append((check_query,wrong,'missing publication timestamp and column'))
    wrong=deepcopy(cmd); draft=wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['draft']
    del draft['properties']['name']; draft['required'].remove('name')
    negatives.append((check_command,wrong,'no name slot in draft snapshot'))
    wrong=deepcopy(cmd); wrong['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['draft']['nullable']=True
    negatives.append((check_command,wrong,'null instead of a draft snapshot'))
    wrong=deepcopy(query); read_schema(wrong['paths'][current]['get'])['properties']['deliveryKinds']['items']={}
    negatives.append((check_query,wrong,'loss of enum only on current detail'))
    wrong=deepcopy(query); wrong['paths'][published]['get']['parameters'][1]['required']=False
    negatives.append((check_query,wrong,'optional published revision in path'))
    def draft_schema(doc):
        return doc['paths'][draft_path]['post']['requestBody']['content']['application/json']['schema']['properties']['draft']
    for version in (cmd, cmd30):
        wrong=deepcopy(version)
        start=wrong['paths'][CMD+'/start']['post']['requestBody']['content']['application/json']['schema']
        start['properties']['producerDesignRef']=obj({'fixtureDesignId':uid})
        negatives.append((check_command,wrong,'wrong producer identity field'))
        wrong=deepcopy(version)
        draft_schema(wrong)['properties']['sourceTrigger']['properties']['businessMethod']=obj({'label':string})
        negatives.append((check_command,wrong,'no method name for sourceMethod'))
        wrong=deepcopy(version)
        draft_schema(wrong)['properties']['integrationEventContract']['required'].remove('version')
        negatives.append((check_command,wrong,'optional contract version'))
        wrong=deepcopy(version)
        draft_schema(wrong)['properties']['deliveryPlan']['properties']['channels']['minItems']=0
        negatives.append((check_command,wrong,'empty channel array'))
    for version in (query, query30):
        wrong=deepcopy(version)
        wrong['components']['schemas']['sourceTrigger']['required'].remove('businessMethod')
        negatives.append((check_query,wrong,'published source without business method'))
        wrong=deepcopy(version)
        wrong['components']['schemas']['optional_integrationEventContract']['properties']['wireType']=integer
        negatives.append((check_query,wrong,'non-text wireType on current reaction'))
        wrong=deepcopy(version)
        wrong['components']['schemas']['deliveryPlan']['properties']['channels']['items']['oneOf'][1]=obj({'channel':string})
        negatives.append((check_query,wrong,'one published delivery variant missing kind'))
        wrong=deepcopy(version)
        wrong['components']['schemas']['optional_deliveryPlan']['properties']['channels']['items']=obj({'kind':dict(string,enum=['REST','other'])})
        negatives.append((check_query,wrong,'unknown channel kind in current reaction'))
    wrong=deepcopy(cmd); draft_schema(wrong)['required'].remove('selectionSpecification')
    negatives.append((check_command,wrong,'omitted selection versus explicit clear'))
    wrong=deepcopy(cmd30); draft_schema(wrong)['properties']['selectionSpecification'].pop('nullable')
    negatives.append((check_command,wrong,'cannot clear selection in 3.0'))
    wrong=deepcopy(cmd); draft_schema(wrong)['properties']['name']={'type':['integer','null']}
    negatives.append((check_command,wrong,'numeric draft name'))
    for path,field,change in (
            (published,'publishedAt',{'format':'int64','type':'integer'}),
            (published,'publishedAt',{'format':'date'}),
            (published,'name',{'type':['string','null']}),
            (published,'contentHash',{'type':['string','null']}),
            (published,'version',{'type':['integer','null']}),
            (current,'version',{'type':'string'}),
            (current,'reactionId',{'format':'date-time'}),
            (current,'publishedRevision',{'type':'integer'})):
        wrong=deepcopy(query); read_schema(wrong['paths'][path]['get'])['properties'][field].update(change)
        negatives.append((check_query,wrong,f'wrong {path} {field}: {change}'))
    wrong=deepcopy(query30); read_schema(wrong['paths'][QRY]['get'])['properties']['items']['items']['properties']['name'].pop('nullable')
    negatives.append((check_query,wrong,'non-nullable name in a list containing new drafts'))
    for check,wrong,label in negatives:
        try: check(wrong)
        except ValueError: continue
        raise AssertionError(f'negative accepted: {label}')
    print(f'Synthetic OpenAPI diagnostic: positive and {len(negatives)} negative controls PASS; no network')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    p.add_argument('files',nargs='*',type=Path)
    args=p.parse_args()
    if args.selftest and not args.files:
        selftest()
    elif not args.selftest and len(args.files)==2:
        try:
            cmd,qry=(json.loads(f.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_object) for f in args.files)
            check_command(cmd); check_query(qry)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            p.exit(1,f'OpenAPI diagnostic FAIL: {error}\n')
        print('Command/Query OpenAPI local diagnostic PASS (not an MCP release or live runtime proof)')
    else:
        p.error('supply --selftest or the two OpenAPI files')


if __name__=='__main__':
    main()
