"""Миграция Query API канвасов из 03-ddd в живой сервис query-apis.

Владелец 17:44/17:12: миграция данных — работа архитектора через API.
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
REPOS = {'Chat': Path(r'C:\Users\About\Documents\GitHub\Chat'), 'XDiary': Path(r'C:\Users\About\Documents\GitHub\XDiary')}

def call(method, path, body=None):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', errors='replace')
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {'raw': raw[:300]}

idm = json.loads(Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\identity-map.json').read_text(encoding='utf-8-sig'))
by_ref = {i['sourceRef']: i for i in idm['identities']}
man = json.loads(Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\source-manifest.json').read_text(encoding='utf-8-sig'))
draft_refs = {s['sourceRef'] for s in man['sources'] if s.get('targetStatus') == 'Draft'}

def parse_get_table(text):
    """| Запрос | Эндпоинт | Response | [MV | Адрес] → endpoints (GET)."""
    endpoints = []
    for m in re.finditer(r'^\|\s*[^|]*\|\s*`?(GET\s+[^\s`|]+)`?\s*\|\s*`?([^`|]*)`?\s*\|', text, re.M):
        uri = re.sub(r'^GET\s+', '', m.group(1).strip())
        dto = re.sub(r'[`*]', '', m.group(2).strip()) or 'ItemDto'
        if uri.startswith('/api/'):
            endpoints.append({'uri': uri, 'method': 'GET', 'description': 'Query endpoint из 03-ddd',
                              'responseDto': dto, 'mvSource': 'main_view'})
    return endpoints

def dtos_for(endpoints):
    """Каждому эндпоинту — list-DTO с пагинацией (правило: list = items+pagination, поле с sourceColumn — 4-query-api)."""
    dtos = []
    for ep in endpoints:
        name = ep['responseDto']
        table = ep['mvSource'].split('.')[-1]
        dtos.append({'name': name, 'isList': True, 'fields': [
            {'name': 'id', 'type': 'Guid', 'sourceColumn': f'{table}.id'}],
            'items': [], 'pagination': {'page': 1, 'pageSize': 20, 'total': 0, 'sort': f'{table}.id:asc'}})
    return dtos

def migrate():
    results = []
    for ref, ident in by_ref.items():
        repo, rest = ref.split('/', 1)
        if repo not in REPOS: continue
        f = REPOS[repo] / rest / '04-query-api.md'
        if not f.exists():
            print(f'{ref:42} SKIP: нет 04-query-api.md', flush=True); continue
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        endpoints = parse_get_table(text)
        ctx_name = re.search(r'^#\s*Query API:\s*(.+?)\s*$', text, re.M)
        ctx_name = ctx_name.group(1).strip() if ctx_name else rest.split('/')[-1]
        qid = ident['queryApiId']
        body = {
            'designId': ident['designId'], 'contextName': ctx_name, 'apiVersion': '1.0.0',
            'endpoints': endpoints, 'responseDtos': dtos_for(endpoints),
            'consumers': [{'consumer': 'UI', 'purpose': 'Чтение из 03-ddd', 'endpoints': [e['uri'] for e in endpoints][:5]}],
            'sourceFields': {'project': repo, 'migration.sourceRef': {'repository': repo, 'path': rest, 'sourceKind': 'active'}, 'sourceText': text[:20000]},
        }
        target = 'Draft' if ref in draft_refs else 'Published'
        s0, lst0 = call('GET', f'/query-apis/by-design/{ident["designId"]}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        existing = None
        for d in docs0:
            if d.get('designId') == ident['designId']: existing = d
        if existing:
            line = f'{ctx_name[:34]:34} EXISTS {existing.get("status")} v{existing.get("version")}'
            aid = existing.get('queryApiId') or existing.get('id')
            if existing.get('status') == 'Draft' and aid and endpoints:
                save = {k: v for k, v in body.items() if k != 'designId'}
                save['expectedRevision'] = existing.get('revision')
                sd, rd = call('POST', f'/query-apis/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {(rd or {}).get("reasons")}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/query-apis/{aid}/publish', {'expectedRevision': rd.get('revision')})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
            print(line, flush=True); results.append((ctx_name, 200)); continue
        if not endpoints:
            print(f'{ctx_name[:34]:34} SKIP: таблица эндпоинтов не распарсена', flush=True); continue
        s1, r1 = call('POST', '/query-apis', body)
        line = f'{ctx_name[:34]:34} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200: line += f' | {str((r1 or {}).get("reasons"))[:150]}'
        else:
            s2, r2 = call('POST', f'/query-apis/{qid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
        print(line, flush=True); results.append((ctx_name, s1))
    print(f'--- итог: {sum(1 for _, s in results if s == 200)}/{len(results)} ---')

if __name__ == '__main__':
    migrate()
