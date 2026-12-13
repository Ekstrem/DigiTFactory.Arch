"""Миграция Command API канвасов из 03-ddd в живой сервис command-apis.

Владелец 17:44/17:12: миграция данных — работа архитектора через API.
Правила: designId (commandApiId) по identity-map; targetStatus из манифеста;
verification не подставляется; исходный markdown секций — в sourceFields (правило «как есть», решение владельца 12-10).
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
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

def parse_cmd_table(text):
    """| Команда | Эндпоинт | Метод | Событие | → endpoints + busEvents."""
    endpoints, bus = [], []
    for m in re.finditer(r'^\|\s*`?([A-Za-z]\w*)`?\s*\|\s*`?(POST\s+[^\s`|]+)`?\s*\|\s*`?([A-Za-z]\w*)\s*\(([^)]*)\)`?\s*\|\s*`?([A-Za-z]\w*)`?\s*\|', text, re.M):
        cmd, uri, method, args, event = [g.strip() for g in m.groups()]
        endpoints.append({'method': 'POST', 'uri': re.sub(r'^POST\s+', '', uri), 'command': cmd,
                          'requestDto': cmd + 'Request', 'state': 'New'})
        bus.append({'event': event, 'command': cmd, 'source': '03-ddd'})
    return endpoints, bus

def request_dtos_for(endpoints):
    dtos = []
    for ep in endpoints:
        dtos.append({'name': ep['requestDto'],
                     'fields': [{'name': 'clientId', 'type': 'Guid', 'required': True, 'source': 'auth.sub', 'voCorrelation': 'Root.ClientId'}]})
    return dtos

def migrate():
    results = []
    for ref, ident in by_ref.items():
        repo, rest = ref.split('/', 1)
        if repo not in REPOS: continue
        f = REPOS[repo] / rest / '03-command-api.md'
        if not f.exists():
            print(f'{ref:42} SKIP: нет 03-command-api.md', flush=True); continue
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        endpoints, bus = parse_cmd_table(text)
        no_reason = None
        if not endpoints:
            if re.search(r'команд записи нет|read-only', text, re.I):
                no_reason = 'Read-only контекст: команд записи нет (03-ddd)'
            else:
                no_reason = '03-ddd описывает команды через operationId/методы агрегата без HTTP-роутов; таблицы — в sourceFields'
        ctx_name = re.search(r'^#\s*Command API:\s*(.+?)\s*$', text, re.M)
        ctx_name = ctx_name.group(1).strip() if ctx_name else rest.split('/')[-1]
        cid = ident['commandApiId']
        # идемпотентность
        s0, lst0 = call('GET', f'/command-apis/by-design/{ident["designId"]}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        live = [d for d in docs0 if d.get('status') != 'Deprecated']
        existing = max(live, key=lambda d: d.get('revision') or 0) if live else None
        # uriName: slug из первого сегмента реального URI 03-ddd (если ≠ contextName)
        uri_name = None
        if endpoints:
            seg = re.sub(r'^/api/v\d+/', '', endpoints[0]['uri']).split('/')[0]
            if seg and seg.lower() != ctx_name.lower().replace(' ', ''):
                uri_name = seg
        body = {
            'designId': ident['designId'], 'contextName': ctx_name, 'apiVersion': '1.0.0',
            'endpoints': endpoints, 'requestDtos': request_dtos_for(endpoints), 'busEvents': bus,
            'responseDto': {'aggregateId': 'Guid', 'version': 'long', 'result': 'Success', 'reasons': 'string[]', 'isSuccess': True},
            'sourceFields': {'project': repo, 'migration.sourceRef': {'repository': repo, 'path': rest, 'sourceKind': 'active'}, 'sourceText': text[:20000]},
        }
        if no_reason:
            body['noEndpointsReason'] = no_reason
        if uri_name:
            body['uriName'] = uri_name
        target = 'Draft' if ref in draft_refs else 'Published'
        if existing:
            line = f'{ctx_name[:34]:34} EXISTS {existing.get("status")} v{existing.get("version")}'
            aid = existing.get('commandApiId') or existing.get('id')
            if existing.get('status') == 'Published' and aid:
                s0, r0 = call('POST', f'/command-apis/{aid}/revise', {'expectedRevision': existing.get('revision')})
                line += f' | Revise {s0}'
                if s0 == 200: existing = {'status': 'Draft', 'version': r0.get('version', existing.get('revision'))}
            if existing.get('status') == 'Draft' and aid:
                save = {k: v for k, v in body.items() if k not in ('designId',)}
                save['expectedRevision'] = existing.get('revision')
                sd, rd = call('POST', f'/command-apis/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {(rd or {}).get("reasons")}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/command-apis/{aid}/publish', {'expectedRevision': rd.get('revision')})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {(r2 or {}).get("reasons")}'
            print(line, flush=True); results.append((ctx_name, 200)); continue
        s1, r1 = call('POST', '/command-apis', body)
        line = f'{ctx_name[:34]:34} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200:
            line += f' | {(r1 or {}).get("reasons")}'
            print(line, flush=True); results.append((ctx_name, s1)); continue
        if target == 'Published':
            s2, r2 = call('POST', f'/command-apis/{cid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2} → {(r2 or {}).get("status")} v{(r2 or {}).get("version")}'
            if s2 != 200: line += f' | {(r2 or {}).get("reasons")}'
        print(line, flush=True); results.append((ctx_name, s1))
    print(f'--- итог: {sum(1 for _, s in results if s == 200)}/{len(results)} ---')

if __name__ == '__main__':
    migrate()
