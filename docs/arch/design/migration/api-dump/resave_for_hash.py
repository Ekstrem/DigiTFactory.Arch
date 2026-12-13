"""Пересохранение документов без изменения канона: заполняет sourceFieldsHash (ADR-005) и доказывает инвариант.

Для каждого контекста из identity-map (XDiary/Chat) и типа артефакта: Revise (если Published) →
SaveDraft с ТЕМ ЖЕ содержимым → Publish. Ожидание: modelEdition и revision НЕ меняются,
sourceFieldsHash появляется (если sourceFields непуст), contentHash не меняется.

Запуск: python resave_for_hash.py [--dry] [--types bcc,adc]
"""
import json, re, sys, time, urllib.request, urllib.error
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
BANK = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\CreditBank\ContextMap')
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
IDM = Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\identity-map.json')
READONLY = {'id', 'designId', 'aggregateKey', 'status', 'modelEdition', 'revision', 'contentHash', 'sourceFieldsHash',
            'updatedAt', 'verification', 'publication', 'boundedContextId', 'aggregateDesignId',
            'commandApiId', 'queryApiId', 'materializedViewId', 'revisionAt'}
DOCUMENTS = {
    'bcc': ('bounded-contexts', 'boundedContextId'),
    'adc': ('aggregate-designs', 'aggregateDesignId'),
}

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

def snap(d):
    return {k: d.get(k) for k in ('modelEdition', 'revision', 'sourceFieldsHash', 'contentHash', 'status')}

def resave(kind, dry=False):
    art, idkey = DOCUMENTS[kind]
    idm = json.loads(IDM.read_text(encoding='utf-8-sig'))
    for ident in idm['identities']:
        ref = ident['sourceRef']
        if not ref.startswith(('XDiary/03-ddd', 'Chat/03-ddd')):
            continue
        docs = call('GET', f'/{art}/by-design/{ident["designId"]}')[1]
        docs = docs if isinstance(docs, list) else [docs]
        live = [d for d in docs if d.get('status') != 'Deprecated']
        if not live:
            continue
        d = max(live, key=lambda x: x.get('revision') or 0)
        aid = d.get(idkey) or d.get('id')
        before = snap(d)
        line = f'{kind} {ref.split("/")[-1][:24]:24} {before["status"]:9} me={before["modelEdition"]} rev={before["revision"]} hash={str(before["sourceFieldsHash"])[:8]}'
        if dry:
            print(line, flush=True); continue
        if d.get('status') == 'Published':
            s0, r0 = call('POST', f'/{art}/{aid}/revise', {'expectedRevision': d.get('revision')})
            line += f' | Revise {s0}'
            if s0 != 200:
                print(line, flush=True); continue
            ver = r0.get('revision')
        else:
            ver = d.get('revision')
        body = {k: v for k, v in d.items() if k not in READONLY}
        # Если sourceFieldsHash отсутствует, а аннотации есть — инициализируем ось ОДНИМ явным маркером
        # (иначе сервер видит идентичные аннотации как no-op и хеш не вычисляет).
        if not d.get('sourceFieldsHash') and isinstance(d.get('sourceFields'), dict) and d['sourceFields']:
            sf = dict(d['sourceFields'])
            sf['migration.hashInit'] = 'ADR-005 backfill 2026-12-13'
            body['sourceFields'] = sf
        body['expectedRevision'] = ver
        if d.get('sourceFieldsHash'):
            body['expectedSourceFieldsHash'] = d['sourceFieldsHash']
        s1, r1 = call('POST', f'/{art}/{aid}/draft', body)
        line += f' | Save {s1}'
        if s1 != 200:
            print(line, f'| {str((r1 or {}).get("reasons"))[:150]}', flush=True); continue
        if d.get('status') == 'Published':
            s2, r2 = call('POST', f'/{art}/{aid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2}'
            if s2 != 200:
                print(line, f'| {str((r2 or {}).get("reasons"))[:150]}', flush=True); continue
        after = snap(call('GET', f'/{art}/by-design/{ident["designId"]}')[1] if False else
                     (call('GET', f'/{art}/by-design/{ident["designId"]}')[1] if isinstance(call('GET', f'/{art}/by-design/{ident["designId"]}')[1], dict) else {}))
        # проще: перечитать список
        docs2 = call('GET', f'/{art}/by-design/{ident["designId"]}')[1]
        docs2 = docs2 if isinstance(docs2, list) else [docs2]
        live2 = [x for x in docs2 if x.get('status') != 'Deprecated']
        d2 = max(live2, key=lambda x: x.get('revision') or 0) if live2 else {}
        a = snap(d2)
        ok_axes = a['modelEdition'] == before['modelEdition'] and a['revision'] == before['revision']
        ok_hash = a['sourceFieldsHash'] is not None
        ok_content = a['contentHash'] == before['contentHash']
        line += f' → me={a["modelEdition"]} rev={a["revision"]} hash={str(a["sourceFieldsHash"])[:8]} | оси те же: {ok_axes}, хеш появился: {ok_hash}, contentHash тот же: {ok_content}'
        print(line, flush=True)

def resave_bank(kind, dry=False):
    import uuid
    art, idkey = DOCUMENTS[kind]
    for d0 in sorted([x for x in BANK.iterdir() if x.is_dir() and x.name.startswith('BC-')]):
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d0.name}'))
        docs = call('GET', f'/{art}/by-design/{did}')[1]
        docs = docs if isinstance(docs, list) else [docs]
        live = [d for d in docs if d.get('status') != 'Deprecated']
        if not live: continue
        d = max(live, key=lambda x: x.get('revision') or 0)
        if not (isinstance(d.get('sourceFields'), dict) and d['sourceFields'] and not d.get('sourceFieldsHash')):
            continue
        aid = d.get(idkey) or d.get('id'); before = snap(d)
        line = f'{kind} {d0.name[:24]:24} {before["status"]:9} me={before["modelEdition"]} rev={before["revision"]}'
        if dry: print(line, flush=True); continue
        ver = d.get('revision')
        if d.get('status') == 'Published':
            s0, r0 = call('POST', f'/{art}/{aid}/revise', {'expectedRevision': ver})
            line += f' | Revise {s0}'
            if s0 != 200: print(line, flush=True); continue
            ver = r0.get('revision')
        body = {k: v for k, v in d.items() if k not in READONLY}
        if not d.get('sourceFieldsHash'):
            sf = dict(d['sourceFields']); sf['migration.hashInit'] = 'ADR-005 backfill 2026-12-13'; body['sourceFields'] = sf
        body['expectedRevision'] = ver
        s1, r1 = call('POST', f'/{art}/{aid}/draft', body)
        line += f' | Save {s1}'
        if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:120]}', flush=True); continue
        if d.get('status') == 'Published':
            s2, r2 = call('POST', f'/{art}/{aid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2}'
            if s2 != 200: print(line, f'| {str((r2 or {}).get("reasons"))[:120]}', flush=True); continue
        d2 = max([x for x in (call('GET', f'/{art}/by-design/{did}')[1] if isinstance(call('GET', f'/{art}/by-design/{did}')[1], list) else [call('GET', f'/{art}/by-design/{did}')[1]]) if x.get('status') != 'Deprecated'], key=lambda x: x.get('revision') or 0)
        a = snap(d2)
        line += f' → me={a["modelEdition"]} rev={a["revision"]} hash={str(a["sourceFieldsHash"])[:8]} | оси те же: {a["modelEdition"]==before["modelEdition"] and a["revision"]==before["revision"]}, хеш: {a["sourceFieldsHash"] is not None}'
        print(line, flush=True)


if __name__ == '__main__':
    types = ['bcc', 'adc']
    if '--types' in sys.argv:
        types = sys.argv[sys.argv.index('--types') + 1].split(',')
    dry = '--dry' in sys.argv
    bank = '--bank' in sys.argv
    for t in types:
        (resave_bank if bank else resave)(t, dry=dry)
