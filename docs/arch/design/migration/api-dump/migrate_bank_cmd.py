"""Миграция Command API домена CreditBank из Examples/CreditBank/ContextMap (Артефакт 3).

Источник: `<BC-*>/<BC-*>_artifacts.md`, раздел «Артефакт 3: Command API — <Name> v1».
Правила: designId = uuid5(NS, 'CreditBank/ContextMap/<dir>'); sourceText — в sourceFields;
verification не подставляется; uriName выводится из первого сегмента реального URI.

Запуск: python migrate_bank_cmd.py [--dry] [--only BC-APP]
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
ROOT = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\CreditBank\ContextMap')

def call(method, path, body=None):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', errors='replace')
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {'raw': raw[:300]}

def section(text, start_marker, end_markers):
    i = text.find(start_marker)
    if i < 0: return ''
    j = len(text)
    for m in end_markers:
        k = text.find(m, i + len(start_marker))
        if 0 <= k < j: j = k
    return text[i:j]

def rows(block):
    out = []
    for line in block.splitlines():
        s = line.strip()
        if not s.startswith('|'): continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if not cells or set(''.join(cells)) <= set('-: '): continue
        out.append(cells)
    return out

def strip_ticks(s):
    return s.replace('`', '').strip()

# Правила допускает только: string, Guid, long, int, bool, string[], DateTimeOffset.
# decimal/json/массивы объектов не представимы — отображаются в string/string[] (потеря точности
# фиксируется тем, что исходный текст Артефакта 3 сохраняется целиком в sourceFields.sourceText).
ALLOWED = {'string', 'Guid', 'long', 'int', 'bool', 'string[]', 'DateTimeOffset'}

def dto_fields(block, dto_name):
    """Поля Request DTO из json-блока; тип — по префиксу значения."""
    m = re.search(r'###\s*%s\s*\n```(?:json)?\s*\n(.*?)\n```' % re.escape(dto_name), block, re.S)
    if not m: return []
    fields = []
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*"([A-Za-z_][\w]*)":\s*(.+?),?\s*(?://.*)?$', line)
        if not mm: continue
        name, val = mm.group(1), mm.group(2).strip()
        vt = 'string'
        low = val.lower()
        if val.startswith('['): vt = 'string[]'
        elif val.startswith('{'): vt = 'string'
        elif val.startswith('"'): vt = 'string'
        elif re.match(r'^-?\d+$', val): vt = 'int'
        elif re.match(r'^-?\d+\.\d+$', val): vt = 'string'
        elif val in ('true', 'false'): vt = 'bool'
        elif 'datetime' in low or 'timestamp' in low: vt = 'DateTimeOffset'
        elif 'guid' in low or 'uuid' in low: vt = 'Guid'
        fields.append({'name': name, 'type': vt, 'required': True, 'source': 'body',
                       'voCorrelation': 'Root.' + name[0].upper() + name[1:]})
    return fields[:12]

def parse_command(text, ctx_dir):
    cmd_block = section(text, '# Артефакт 3:', ['# Артефакт 4:', '# Артефакт 5:'])
    title = re.search(r'# Артефакт 3:\s*Command API\s*—\s*(.+?)\s+v?\d*\s*$', cmd_block.splitlines()[0] if cmd_block else '', re.M)
    ctx_name = title.group(1).strip() if title else ctx_dir
    endpoints, bus = [], []
    # HTTP-эндпоинты
    http_block = section(cmd_block, '## HTTP-эндпоинты', ['## ', '### '])
    for r in rows(http_block):
        if len(r) < 6: continue
        idx, method, uri, command, dto, state = r[:6]
        if not method.upper() in ('POST', 'PUT', 'PATCH', 'DELETE'): continue
        uri = strip_ticks(uri)
        if not uri.startswith('/api/'): continue
        dto_name = strip_ticks(dto)
        if (not dto_name) or dto_name.startswith(('—', '-', '(')) or not re.match(r'^[A-Za-z]', dto_name):
            dto_name = strip_ticks(command) + 'Request'
        endpoints.append({'method': method.upper(), 'uri': uri, 'command': strip_ticks(command),
                          'requestDto': dto_name, 'state': strip_ticks(state) or 'New'})
    # события из шины
    bus_block = section(cmd_block, '## Входящие события из шины', ['## ', '### '])
    for r in rows(bus_block):
        if len(r) < 4: continue
        cmd_name = strip_ticks(re.sub(r'\s*\(.*\)', '', r[2]))
        if not re.match(r'^[A-Za-z]', cmd_name or ''): continue
        bus.append({'event': strip_ticks(r[1]), 'command': cmd_name, 'source': strip_ticks(r[3])})
    dtos = []
    seen = set()
    for ep in endpoints:
        if ep['requestDto'] in seen: continue
        seen.add(ep['requestDto'])
        fl = dto_fields(cmd_block, ep['requestDto'])
        dtos.append({'name': ep['requestDto'], 'fields': fl or [
            {'name': 'clientId', 'type': 'Guid', 'required': True, 'source': 'auth.sub', 'voCorrelation': 'Root.ClientId'}]})
    uri_name = None
    if endpoints:
        seg = re.sub(r'^/api/v\d+/', '', endpoints[0]['uri']).split('/')[0]
        if seg: uri_name = seg
    return {'contextName': ctx_name, 'endpoints': endpoints, 'busEvents': bus,
            'requestDtos': dtos, 'uriName': uri_name, 'sourceText': cmd_block[:20000]}

def migrate(dry=False, only=None):
    dirs = sorted([d for d in ROOT.iterdir() if d.is_dir() and d.name.startswith('BC-')])
    for d in dirs:
        if only and only not in d.name: continue
        f = next(iter(d.glob('*_artifacts.md')), None)
        if not f: print(f'{d.name:34} нет *_artifacts.md', flush=True); continue
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        p = parse_command(text, d.name)
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d.name}'))
        body = {'designId': did, 'contextName': p['contextName'], 'apiVersion': '1.0.0',
                'endpoints': p['endpoints'],
                'requestDtos': p['requestDtos'],
                'responseDto': {'aggregateId': 'Guid', 'version': 'long', 'result': 'Success',
                                'reasons': 'string[]', 'isSuccess': True},
                'busEvents': p['busEvents'],
                'sourceFields': {'project': 'CreditBank',
                                 'migration.sourceRef': {'repository': 'CreditBank', 'path': d.name, 'sourceKind': 'example'},
                                 'sourceText': p['sourceText']}}
        if p['uriName']: body['uriName'] = p['uriName']
        if not p['endpoints']: body['noEndpointsReason'] = 'В источнике (Артефакт 3) нет HTTP-эндпоинтов: только внутренние команды агрегата'
        line = f"{d.name[:30]:30} eps={len(p['endpoints']):2} bus={len(p['busEvents']):2} uri={p['uriName'] or '—'}"
        if dry:
            print(line, flush=True); continue
        s, docs = call('GET', f'/command-apis/by-design/{did}')
        docs = docs if isinstance(docs, list) else ([docs] if docs else [])
        existing = next((x for x in docs if x.get('status') != 'Deprecated'), None)
        if existing:
            aid = existing.get('commandApiId') or existing.get('id')
            save = {k: v for k, v in body.items() if k != 'designId'}
            if existing.get('status') == 'Published':
                s0, r0 = call('POST', f'/command-apis/{aid}/revise', {'expectedRevision': existing.get('revision')})
                line += f' | Revise {s0}'
                if s0 != 200: print(line, flush=True); continue
                existing.get('revision') = r0.get('revision')
            save['expectedRevision'] = existing.get('revision')
            s1, r1 = call('POST', f'/command-apis/{aid}/draft', save)
            line += f' | Save {s1}'
            if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:160]}', flush=True); continue
            s2, r2 = call('POST', f'/command-apis/{aid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:160]}'
            print(line, flush=True); continue
        s1, r1 = call('POST', '/command-apis', body)
        line += f' | Start {s1}'
        if s1 != 200:
            print(line, f'| {str((r1 or {}).get("reasons"))[:160]}', flush=True); continue
        aid = (r1 or {}).get('commandApiId')
        s2, r2 = call('POST', f'/command-apis/{aid}/publish', {'expectedRevision': r1.get('revision')})
        line += f' | Publish {s2} → {(r2 or {}).get("status")}'
        if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:160]}'
        print(line, flush=True)

if __name__ == '__main__':
    only = None
    if '--only' in sys.argv: only = sys.argv[sys.argv.index('--only') + 1]
    migrate(dry='--dry' in sys.argv, only=only)
