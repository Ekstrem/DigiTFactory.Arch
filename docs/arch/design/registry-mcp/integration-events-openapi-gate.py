"""Check the specific OpenAPI regressions blocking the IntegrationEventsCanvas release.

Usage: --selftest (synthetic fixtures) or <command-openapi.json> <query-openapi.json>.
Read-only; never synthesizes a Registry release, deploys or edits an OpenAPI document.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path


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


def parameter(doc, path, op, name, location):
    matches = [p for p in doc['paths'][path].get('parameters',[]) + op.get('parameters',[])
               if p['name']==name and p['in']==location]
    require(len(matches)==1, f'{path}: expected one {location} parameter {name}')
    return matches[0]


def check_uuid_param(doc,path,op,name,location):
    param = parameter(doc,path,op,name,location)
    schema = resolved(doc,param['schema'])
    require(param.get('required') is True and schema.get('type')=='string' and schema.get('format')=='uuid',
            f'{path}: {name} must be a required UUID in {location}')


def fields(doc, raw, label, *, closed=True):
    schema=resolved(doc,raw)
    types=schema.get('type')
    require((types=='object' or types==['object','null']) and bool(schema.get('properties')),
            f'{label} must have named structured fields, not string or an unconstrained object')
    if closed:
        require(schema.get('additionalProperties') is False, f'{label} is not closed')
    return schema['properties'], set(schema.get('required',[]))


def check_command(doc):
    require({p for p,methods in doc['paths'].items() if 'post' in methods} ==
            {CMD+'/'+suffix for suffix in COMMANDS},
            'wrong Command path set')
    for suffix,command in COMMANDS.items():
        path=CMD+'/'+suffix
        op=operation(doc,'post',path)
        require(op.get('operationId') == command, f'{path}: expected operationId {command}')
        responses=op.get('responses', {})
        require(isinstance(responses,dict), f'{path}: expected responses object')
        for code in ('200','400','403','404','409','500' if '500' in responses else '5XX'):
            require(code in responses, f'{path}: missing responses.{code}')
            description=resolved(doc,responses[code],'responses').get('description')
            require(isinstance(description,str) and description.strip(), f'{path}: invalid {code} response')
        props,required=fields(doc,op['requestBody']['content']['application/json']['schema'],path)
        require(op['requestBody'].get('required') is True and 'correlationToken' in required,
                f'{path}: body and correlationToken required')
        if suffix=='start':
            schema=resolved(doc,props['reactionId'])
            require({'reactionId','producerDesignRef'} <= required and schema.get('type')=='string' and schema.get('format')=='uuid',
                    'Start requires body reactionId UUID and producerDesignRef')
            fields(doc,props['producerDesignRef'],'producerDesignRef')
        else:
            check_uuid_param(doc,path,op,'reactionId','path')
            require('reactionId' not in props and 'expectedRevision' in required,
                    f'{path}: reactionId belongs only in path; expectedRevision missing')
        if suffix.endswith('/draft'):
            require('draft' in required, 'SaveReactionDraft requires draft')
            draft,_=fields(doc,props['draft'],'draft')
            require(STRUCTURED <= draft.keys(), 'draft missing VO slots')
            for field in STRUCTURED-{'selectionSpecification'}:
                fields(doc,draft[field],f'draft.{field}')
        if suffix.endswith('/deprecate'):
            require('reason' in required,'DeprecateReaction requires reason')


def read_schema(op):
    return op['responses']['200']['content']['application/json']['schema']


def check_query(doc):
    require({p for p,methods in doc['paths'].items() if 'get' in methods and p not in PROBES} ==
            {QRY,QRY+'/{reactionId}',QRY+'/{reactionId}/revisions/{revision}'},'wrong Query path set')
    listing=operation(doc,'get',QRY)
    check_uuid_param(doc,QRY,listing,'producerDesignId','query')
    status=parameter(doc,QRY,listing,'status','query')
    require(not status.get('required',False) and set(resolved(doc,status['schema']).get('enum',[]))==
            {'Draft','Published','Deprecated'},'status must be an optional typed filter')
    for name in ('page','pageSize'):
        schema=resolved(doc,parameter(doc,QRY,listing,name,'query')['schema'])
        require(schema.get('type')=='integer' and schema.get('minimum')==1,'pagination must be 1-based')
    listing_fields,required=fields(doc,read_schema(listing),'ReactionPage',closed=False)
    require({'items','total','page','pageSize'}<=required,'page wrapper incomplete')
    summaries,_=fields(doc,resolved(doc,listing_fields['items'])['items'],'ReactionSummary',closed=False)
    items=resolved(doc,resolved(doc,summaries['deliveryKinds'])['items'])
    require(set(items.get('enum',[]))=={'REST','SSE'},'deliveryKinds must have an item enum')
    for suffix in ('/{reactionId}','/{reactionId}/revisions/{revision}'):
        path=QRY+suffix
        op=operation(doc,'get',path)
        check_uuid_param(doc,path,op,'reactionId','path')
        if 'revision' in suffix:
            rev=parameter(doc,path,op,'revision','path')
            schema=resolved(doc,rev['schema'])
            require(rev.get('required') is True and schema.get('type')=='integer' and
                    schema.get('format')=='int64' and schema.get('minimum')==1,'revision must be positive int64')
        detail,_=fields(doc,read_schema(op),path,closed=False)
        for field in STRUCTURED-{'selectionSpecification'}:
            fields(doc,detail[field],f'{path}:{field}')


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
        if action=='draft': props['draft']=obj(vo)
        if action=='deprecate': props['reason']=string
        cmd['paths'][CMD+'/{reactionId}/'+action]=make_op('post',obj(props),[param('reactionId','path',uid)])
    for suffix,command in COMMANDS.items():
        op=cmd['paths'][CMD+'/'+suffix]['post']
        op['operationId']=command
        op['responses']={code:{'description':'fixture'} for code in ('200','400','403','404','409','500')}
    cmd['components']={'responses':{'Denied':{'description':'Forbidden'}}}
    cmd['paths'][CMD+'/start']['post']['responses']['403']={'$ref':'#/components/responses/Denied'}
    page=obj({'items':{'type':'array','items':obj({'deliveryKinds':{'type':'array','items':{'type':'string','enum':['REST','SSE']}}})},
              'page':integer,'pageSize':integer,'total':{'type':'integer'}})
    status={'type':'string','enum':['Draft','Published','Deprecated']}
    query={'paths':{QRY:make_op('get',page,[param('producerDesignId','query',uid),param('status','query',status,False),
                                           param('page','query',integer,False),param('pageSize','query',integer,False)]),
                    QRY+'/{reactionId}':make_op('get',obj(vo),[param('reactionId','path',uid)]),
                    QRY+'/{reactionId}/revisions/{revision}':make_op('get',obj(vo),[
                        param('reactionId','path',uid),param('revision','path',integer)])}}
    check_command(cmd); check_query(query)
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
