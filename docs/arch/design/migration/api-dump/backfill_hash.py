"""Универсальный бэкфилл sourceFieldsHash: для активных документов, где есть аннотации, а хеша нет.

ADR-005: sourceFieldsHash обязан быть не-null ровно тогда, когда sourceFields непуст. Хеш считается
на записи, поэтому документы, сохранённые до выкатки ADR-005, имеют null. Здесь они пересохраняются
с одним явным маркером `migration.hashInit` (аннотационная запись): канон не меняется, modelEdition
и revision остаются теми же, contentHash тот же.

Запуск: python backfill_hash.py [--dry] [--art bcc,adc,cmd,qry,mv]
"""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
READONLY = {'id', 'designId', 'aggregateKey', 'status', 'modelEdition', 'revision', 'contentHash',
            'sourceFieldsHash', 'updatedAt', 'verification', 'publication', 'boundedContextId',
            'aggregateDesignId', 'commandApiId', 'queryApiId', 'materializedViewId', 'revisionAt'}
ARTS = {'bcc': ('bounded-contexts', 'boundedContextId'), 'adc': ('aggregate-designs', 'aggregateDesignId'),
        'cmd': ('command-apis', 'commandApiId'), 'qry': ('query-apis', 'queryApiId'),
        'mv': ('materialized-views', 'materializedViewId')}
MARK = 'ADR-005 backfill 2026-12-13'

def call(method, path, body=None):
    last = None
    for attempt in range(5):
        req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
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

def snap(d):
    return {k: d.get(k) for k in ('modelEdition', 'revision', 'sourceFieldsHash', 'contentHash', 'status')}

def run(kind, dry=False):
    art, idkey = ARTS[kind]
    fixed = failed = skipped = 0
    for item in list_all(art):
        if item.get('status') == 'Deprecated': continue
        docs = call('GET', f'/{art}/by-design/{item["designId"]}')[1]
        docs = docs if isinstance(docs, list) else [docs]
        live = [d for d in docs if d.get('status') != 'Deprecated']
        if not live: continue
        d = max(live, key=lambda x: x.get('revision') or 0)
        sf = d.get('sourceFields')
        if not (isinstance(sf, dict) and sf and not d.get('sourceFieldsHash')):
            skipped += 1; continue
        before = snap(d); aid = d.get(idkey) or d.get('id')
        line = f'{kind} {str(d.get("contextName"))[:26]:26} {before["status"]:9} me={before["modelEdition"]} rev={before["revision"]}'
        if dry: print(line + ' | dry', flush=True); continue
        ver = d.get('revision')
        if d.get('status') == 'Published':
            s0, r0 = call('POST', f'/{art}/{aid}/revise', {'expectedRevision': ver})
            if s0 != 200: print(line + f' | Revise {s0}', flush=True); failed += 1; continue
            ver = r0.get('revision')
        body = {k: v for k, v in d.items() if k not in READONLY}
        nsf = dict(sf); nsf['migration.hashInit'] = MARK; body['sourceFields'] = nsf
        body['expectedRevision'] = ver
        s1, r1 = call('POST', f'/{art}/{aid}/draft', body)
        if s1 != 200: print(line + f' | Save {s1} {str((r1 or {}).get("reasons"))[:110]}', flush=True); failed += 1; continue
        if d.get('status') == 'Published':
            s2, r2 = call('POST', f'/{art}/{aid}/publish', {'expectedRevision': r1.get('revision')})
            if s2 != 200: print(line + f' | Publish {s2} {str((r2 or {}).get("reasons"))[:110]}', flush=True); failed += 1; continue
        docs2 = call('GET', f'/{art}/by-design/{item["designId"]}')[1]
        docs2 = docs2 if isinstance(docs2, list) else [docs2]
        d2 = max([x for x in docs2 if x.get('status') != 'Deprecated'], key=lambda x: x.get('revision') or 0)
        a = snap(d2)
        ok = (a['modelEdition'] == before['modelEdition'] and a['revision'] == before['revision']
              and a['sourceFieldsHash'] is not None and a['contentHash'] == before['contentHash'])
        fixed += 1 if ok else 0
        failed += 0 if ok else 1
        print(line + f' → me={a["modelEdition"]} rev={a["revision"]} hash={str(a["sourceFieldsHash"])[:8]} | {ok}', flush=True)
    print(f'=== {kind}: исправлено {fixed}, ошибок {failed}, пропущено (уже с хешем/без аннотаций) {skipped}', flush=True)

if __name__ == '__main__':
    kinds = sys.argv[sys.argv.index('--art') + 1].split(',') if '--art' in sys.argv else list(ARTS)
    dry = '--dry' in sys.argv
    for k in kinds: run(k, dry=dry)
