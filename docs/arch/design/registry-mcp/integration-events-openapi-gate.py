"""Check the specific OpenAPI regressions blocking the IntegrationEventsCanvas release.

Usage: --selftest (synthetic fixtures) or <command-openapi.json> <query-openapi.json>.
Read-only; never synthesizes a Registry release, deploys or edits an OpenAPI document.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re


CMD = '/api/command/integration-reactions'
QRY = '/api/query/integration-reactions'
COMMANDS = {
    'start': 'StartReaction',
    '{reactionId}/draft': 'SaveReactionDraft',
    '{reactionId}/publish': 'PublishReaction',
    '{reactionId}/revise': 'ReviseReaction',
    '{reactionId}/deprecate': 'DeprecateReaction',
}
STRUCTURED = {'sourceTrigger', 'selectionSpecification', 'integrationEventContract', 'deliveryPlan'}
SUMMARY = {'reactionId','producerDesignId','name','sourceMethod','wireType','contractVersion',
           'deliveryKinds','status','revision','modelEdition','version'}
SNAPSHOT = STRUCTURED | {'contentHash','sourceFieldsHash'}
CURRENT = SUMMARY | SNAPSHOT | {'publishedRevision'}
PUBLICATION = SNAPSHOT | {'reactionId','producerDesignId','name','revision','modelEdition','version','publishedAt'}
PROBES = {'/health', '/ready', '/metrics', '/openapi.json'}


def require(ok, label):
    if not ok:
        raise ValueError(label)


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


def check_mv(doc, op, props, required, table, needed):
    require(op.get('x-mv-source') == table, f'expected x-mv-source={table}')
    require(props.keys() == needed == required, f'{table}: wrong mapped fields or required list')
    for name, raw in props.items():
        column = re.sub(r'([A-Z])', r'_\1', name).lower()
        require(raw.get('x-mv-column') == f'{table}.{column}', f'{table}.{name}: wrong x-mv-column')
        # A local schema reference must not erase the field's own mapping.
        value=mapped_schema(doc, raw)
        if name=='deliveryKinds':
            require(value.get('type')=='array' and not value.get('nullable'), 'deliveryKinds must be an array')
            element=resolved(doc,value.get('items'))
            require(element.get('type')=='string' and set(element.get('enum',[]))=={'REST','SSE'}
                    and not element.get('nullable'), 'deliveryKinds must have an item enum')


def check_command(doc):
    require({p for p,methods in doc['paths'].items() if 'post' in methods} ==
            {CMD+'/'+suffix for suffix in COMMANDS},
            'wrong Command path set')
    for suffix,command in COMMANDS.items():
        path=CMD+'/'+suffix
        op=operation(doc,'post',path)
        params=parameters(doc,path,op)
        require(op.get('operationId') == command, f'{path}: expected operationId {command}')
        responses=op.get('responses', {})
        require(isinstance(responses,dict), f'{path}: expected responses object')
        for code in ('200','400','403','404','409','500' if '500' in responses else '5XX'):
            require(code in responses, f'{path}: missing responses.{code}')
            description=resolved(doc,responses[code],'responses').get('description')
            require(isinstance(description,str) and description.strip(), f'{path}: invalid {code} response')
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
            fields(doc,props['producerDesignRef'],'producerDesignRef')
        else:
            check_uuid_param(doc,path,params['path','reactionId'])
            revision=resolved(doc,props['expectedRevision'])
            require(revision.get('type')=='integer' and revision.get('format')=='int64'
                    and not revision.get('nullable'), f'{path}: expectedRevision must be int64')
        if suffix.endswith('/draft'):
            draft,_=fields(doc,props['draft'],'draft')
            require(draft.keys()==STRUCTURED | {'name'}, 'wrong draft snapshot fields')
            for field in STRUCTURED:
                fields(doc,draft[field],f'draft.{field}',allow_null=True)
        if suffix.endswith('/deprecate'):
            require(resolved(doc,props['reason']).get('type')=='string','DeprecateReaction requires reason')


def read_schema(op):
    return op['responses']['200']['content']['application/json']['schema']


def check_query(doc):
    require(doc.get('openapi','').startswith(('3.0.', '3.1.')), 'expected Query OpenAPI 3.0 or 3.1')
    require({p for p,methods in doc['paths'].items() if 'get' in methods and p not in PROBES} ==
            {QRY,QRY+'/{reactionId}',QRY+'/{reactionId}/revisions/{revision}'},'wrong Query path set')
    listing=operation(doc,'get',QRY)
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
    listing_fields,required=fields(doc,read_schema(listing),'ReactionPage',closed=False)
    require({'items','total','page','pageSize'}<=required,'page wrapper incomplete')
    rows=resolved(doc,listing_fields['items'])
    require(rows.get('type')=='array','ReactionPage.items must be an array')
    summaries,required=fields(doc,rows['items'],'ReactionSummary',closed=False)
    check_mv(doc,listing,summaries,required,'reaction_current',SUMMARY)
    for suffix in ('/{reactionId}','/{reactionId}/revisions/{revision}'):
        path=QRY+suffix
        op=operation(doc,'get',path)
        params=parameters(doc,path,op)
        check_uuid_param(doc,path,params['path','reactionId'])
        published='revision' in suffix
        if published:
            rev=params['path','revision']
            schema=resolved(doc,rev['schema'])
            require(rev.get('required') is True and schema.get('type')=='integer' and
                    schema.get('format')=='int64' and schema.get('minimum')==1 and not schema.get('nullable'),
                    'revision must be positive int64')
        detail,required=fields(doc,read_schema(op),path,closed=False)
        check_mv(doc,op,detail,required,'reaction_publication' if published else 'reaction_current',
                 PUBLICATION if published else CURRENT)
        for field in STRUCTURED:
            schema=mapped_schema(doc,detail[field])
            fields(doc,schema,f'{path}:{field}',allow_null=True)
            if doc['openapi'].startswith('3.0.'):
                require(schema['type']=='object', 'OpenAPI 3.0 requires a single type')
                nullable = schema.get('nullable') is True
            else:
                require('nullable' not in schema, 'OpenAPI 3.1 requires a null union, not nullable')
                nullable = schema['type'] in (['object','null'], ['null','object'])
            require(nullable == (not published or field=='selectionSpecification'), f'{path}:{field}: incorrect nullability')


def selftest():
    uid={'type':'string','format':'uuid'}
    integer={'type':'integer','format':'int64','minimum':1}
    string={'type':'string'}
    def obj(props):
        return {'type':'object','additionalProperties':False,'properties':props,'required':list(props)}
    def wrap(s):
        return {'content':{'application/json':{'schema':s}}}
    def param(n,loc,s,required=True):
        return {'name':n,'in':loc,'schema':s,'required':required}
    def make_op(method,s,params):
        return {method:{'parameters':params, **({'requestBody':{'required':True,**wrap(s)}} if method=='post'
                       else {'responses':{'200':wrap(s)}})}}
    token={'correlationToken':uid}
    vo={s:obj({'fixtureValue':string}) for s in STRUCTURED}
    cmd={'paths':{CMD+'/start':make_op('post',obj(dict(token,reactionId=uid,producerDesignRef=obj({'fixtureDesignId':uid}))),[])}}
    for action in ('draft','publish','revise','deprecate'):
        props=dict(token,expectedRevision=integer)
        if action=='draft': props['draft']=obj(dict(vo,name=string))
        if action=='deprecate': props['reason']=string
        cmd['paths'][CMD+'/{reactionId}/'+action]=make_op('post',obj(props),[param('reactionId','path',uid)])
    for suffix,command in COMMANDS.items():
        op=cmd['paths'][CMD+'/'+suffix]['post']
        op['operationId']=command
        op['responses']={code:{'description':'fixture'} for code in ('200','400','403','404','409','500')}
    cmd['components']={'responses':{'Denied':{'description':'Forbidden'}}}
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
                schema={'$ref':'#/components/schemas/'+('OptionalVO' if optional else 'VO')}
            elif name in ('reactionId','producerDesignId'): schema=uid
            elif name in ('version','revision','publishedRevision'): schema=integer
            elif name=='deliveryKinds': schema=delivery
            else: schema=string
            column=''.join('_'+c.lower() if c.isupper() else c for c in name)
            result[name]={**schema,'x-mv-column':f'{table}.{column}'}
        return obj(result)
    page=obj({'items':{'type':'array','items':mapped('reaction_current',SUMMARY)},
              'page':integer,'pageSize':integer,'total':{'type':'integer'}})
    item=obj({'fixtureValue':string})
    query={'openapi':'3.1.0','components':{'schemas':{'VO':item,'OptionalVO':dict(item,type=['object','null'])}},
           'paths':{QRY:make_op('get',page,[param('producerDesignId','query',uid),param('status','query',status,False),
                                           param('page','query',dict(integer,default=1),False),
                                           param('pageSize','query',dict(integer,default=20,maximum=100),False)]),
                     current:make_op('get',mapped('reaction_current',CURRENT),[param('reactionId','path',uid)]),
                     published:make_op('get',mapped('reaction_publication',PUBLICATION),[
                         param('reactionId','path',uid),param('revision','path',integer)])}}
    for path in (QRY,current,published):
        query['paths'][path]['get']['x-mv-source']='reaction_publication' if path==published else 'reaction_current'
    check_command(cmd); check_query(query)
    query30=deepcopy(query)
    query30['openapi']='3.0.3'
    query30['components']['schemas']['OptionalVO']=dict(item,nullable=True)
    for path in (current,published):
        for field in STRUCTURED:
            raw=read_schema(query30['paths'][path]['get'])['properties'][field]
            raw['allOf']=[{'$ref':raw.pop('$ref')}]
    check_query(query30)
    negatives=[]
    draft_path=CMD+'/{reactionId}/draft'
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
    wrong=deepcopy(query); read_schema(wrong['paths'][published]['get'])['properties']['sourceTrigger']['$ref']='#/components/schemas/OptionalVO'
    negatives.append((check_query,wrong,'nullable published source'))
    wrong=deepcopy(query); read_schema(wrong['paths'][current]['get'])['properties']['sourceTrigger']['$ref']='#/components/schemas/VO'
    negatives.append((check_query,wrong,'non-nullable draft source'))
    wrong=deepcopy(query); wrong['components']['schemas']['OptionalVO']=dict(item,nullable=True)
    negatives.append((check_query,wrong,'ignored nullable keyword in 3.1'))
    wrong=deepcopy(query); wrong['openapi']='3.0.3'; wrong['components']['schemas']['OptionalVO']=dict(item,nullable=True)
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
        cmd,qry=(json.loads(f.read_text(encoding='utf-8-sig')) for f in args.files)
        try:
            check_command(cmd); check_query(qry)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            p.exit(1,f'OpenAPI diagnostic FAIL: {error}\n')
        print('Command/Query OpenAPI local diagnostic PASS (not an MCP release or live runtime proof)')
    else:
        p.error('supply --selftest or the two OpenAPI files')


if __name__=='__main__':
    main()
