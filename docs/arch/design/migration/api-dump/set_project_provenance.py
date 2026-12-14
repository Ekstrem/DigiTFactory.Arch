"""Провенанс проекта: проставляет sourceFields.project активным документам всех пяти артефактов.

Проект берётся из identity-map (sourceRef: `XDiary/...`, `Chat/...`, `CreditBank/...`, `EShop/...`)
или из имени/контекста для канвасов DTF. Запись — аннотационная (expectedRevision), канон не меняется:
modelEdition и revision остаются теми же, меняется только sourceFieldsHash.

Запуск: python set_project_provenance.py [--dry]
"""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
IDM = Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\identity-map.json')
READONLY = {'id', 'designId', 'aggregateKey', 'status', 'modelEdition', 'revision', 'contentHash',
            'sourceFieldsHash', 'updatedAt', 'verification', 'publication', 'boundedContextId',
            'aggregateDesignId', 'commandApiId', 'queryApiId', 'materializedViewId', 'revisionAt'}
ARTS = {'bcc': ('bounded-contexts', 'boundedContextId'), 'adc': ('aggregate-designs', 'aggregateDesignId'),
        'cmd': ('command-apis', 'commandApiId'), 'qry': ('query-apis', 'queryApiId'),
        'mv': ('materialized-views', 'materializedViewId')}
DTF_CANVASES = {'BoundedContextCanvas', 'AggregateDesignCanvas', 'CommandApiCanvas', 'QueryApiCanvas',
                'MaterializedViewsCanvas'}

def call(method, path, body=None):
    last = None
    for attempt in range(5):
        req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers=HDR, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', errors='replace')
            try: return e.code, json.loads(raw)
            except Exception: return e.code, {'raw': raw[:300]}
        except Exception as e:
            last = e; time.sleep(2 + attempt * 2)
    raise last

def list_all(art):
    items, page = [], 1
    while True:
        d = call('GET', f'/{art}?page={page}&pageSize=100')[1]
        chunk = d.get('items') or []
        items += chunk
        if len(items) >= (d.get('total') or 0) or not chunk: break
        page += 1
    return items

def project_map():
    idm = json.loads(IDM.read_text(encoding='utf-8-sig'))
    m = {}
    for ident in idm['identities']:
        ref = ident['sourceRef']
        proj = 'DTF' if ref.startswith('DTF') else ref.split('/')[0]
        if proj in ('XDiary', 'Chat', 'CreditBank', 'EShop', 'DTF'):
            m[ident['designId']] = proj
    return m

def main(dry=False):
    pm = project_map()
    total_fixed = 0
    for kind, (art, idkey) in ARTS.items():
        fixed = skipped = failed = 0
        for item in list_all(art):
            if item.get('status') == 'Deprecated': continue
            d = call('GET', f'/{art}/by-design/{item["designId"]}')[1]
            docs = d if isinstance(d, list) else [d]
            live = [x for x in docs if x.get('status') != 'Deprecated']
            if not live: continue
            doc = max(live, key=lambda x: x.get('revision') or 0)
            sf = dict(doc.get('sourceFields') or {})
            name = str(doc.get('contextName') or doc.get('name') or '')
            proj = pm.get(doc.get('designId')) or ('DTF' if name in DTF_CANVASES else None)
            if not proj or sf.get('project') == proj:
                skipped += 1; continue
            if dry:
                print(f'{kind} {name[:30]:30} -> project={proj}'); fixed += 1; continue
            sf['project'] = proj
            aid = doc.get(idkey) or doc.get('id')
            rev = doc.get('revision')
            was_published = doc.get('status') == 'Published'
            if was_published:
                sr, rr = call('POST', f'/{art}/{aid}/revise', {'expectedRevision': rev})
                if sr != 200:
                    print(f'{kind} {name[:30]:30} -> Revise {sr} {str((rr or {}).get("reasons"))[:90]}', flush=True)
                    failed += 1; continue
                rev = rr.get('revision')
            body = {k: v for k, v in doc.items() if k not in READONLY}
            body['sourceFields'] = sf
            body['expectedRevision'] = rev
            s, r = call('POST', f'/{art}/{aid}/draft', body)
            if s != 200:
                print(f'{kind} {name[:30]:30} -> {s} {str((r or {}).get("reasons"))[:100]}', flush=True); failed += 1; continue
            if was_published:
                sp, rp = call('POST', f'/{art}/{aid}/publish', {'expectedRevision': r.get('revision')})
                if sp != 200:
                    print(f'{kind} {name[:30]:30} -> Publish {sp} {str((rp or {}).get("reasons"))[:90]}', flush=True)
                    failed += 1; continue
            fixed += 1
        print(f'=== {kind}: провенанс проставлен {fixed}, уже был {skipped}, ошибок {failed}', flush=True)
        total_fixed += fixed
    print('ИТОГО проставлено:', total_fixed)

if __name__ == '__main__':
    main(dry='--dry' in sys.argv)
