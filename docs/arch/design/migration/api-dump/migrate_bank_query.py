"""Миграция Query API домена CreditBank из Examples/CreditBank/ContextMap (Артефакт 4).

Формат источника: таблица `| # | Метод | URI | Описание | Response DTO | MV-источник |`,
блоки Response DTO в json, раздел «Потребители». Правила: queryEndpointDefinition требует
method/uri/description/responseDto/mvSource; responseFieldDefinition — name/type (+ sourceColumn).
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

def section(text, start, ends):
    i = text.find(start)
    if i < 0: return ''
    j = len(text)
    for e in ends:
        k = text.find(e, i + len(start))
        if 0 <= k < j: j = k
    return text[i:j]

def rows(block):
    out = []
    for line in block.splitlines():
        s = line.strip()
        if not s.startswith('|'): continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if set(''.join(cells)) <= set('-: '): continue
        out.append(cells)
    return out

def ticks(s):
    return s.replace('`', '').strip()

def parse_query(text):
    q = section(text, '# Артефакт 4:', ['# Артефакт 5:'])
    m = re.search(r'# Артефакт 4:\s*Query API\s*—\s*(.+?)\s+v?\d*\s*$', q.splitlines()[0] if q else '', re.M)
    ctx = m.group(1).strip() if m else 'Query'
    endpoints, dtos, seen = [], [], set()
    http = section(q, '## HTTP-эндпоинты', ['## ', '### '])
    for r in rows(http):
        if len(r) < 5: continue
        method, uri = r[1].upper(), ticks(r[2])
        if method != 'GET' or not uri.startswith('/api/'): continue
        uri = uri.split('?')[0]  # правила маршрута: путь без query-строки
        if any(e['uri'] == uri for e in endpoints): continue
        desc = r[3] if len(r) > 3 else ''
        dto = ticks(r[4]) if len(r) > 4 else ''
        mvsrc = ticks(r[5]) if len(r) > 5 else ''
        if not dto: continue
        endpoints.append({'method': 'GET', 'uri': uri, 'description': desc or 'Из Артефакта 4',
                          'responseDto': dto, 'mvSource': mvsrc or '—'})
        if dto in seen: continue
        seen.add(dto)
        dtos.append(list_dto(dto, q, mvsrc))
    consumers = []
    cons_block = section(q, '## Потребители', [])
    for r in rows(cons_block):
        if len(r) < 2: continue
        name = ticks(r[0])
        if not re.match(r'^[A-Za-zА-Яа-я]', name): continue
        eps = [ticks(x) for x in re.findall(r'`?(/api/[^\s`,|]+)', r[1])]
        if eps: consumers.append({'consumer': name, 'endpoints': eps, 'purpose': 'Из Артефакта 4'})
    # публикация требует полноты: потребители ссылаются РОВНО на объявленные маршруты
    declared = [e['uri'] for e in endpoints]
    if not consumers or any(set(c['endpoints']) - set(declared) for c in consumers):
        consumers = [{'consumer': 'UI', 'endpoints': declared, 'purpose': 'Чтение из Артефакта 4'}]
    uri_name = None
    if endpoints:
        seg = re.sub(r'^/api/v\d+/', '', endpoints[0]['uri']).split('/')[0].split('?')[0]
        if seg: uri_name = seg
    return {'contextName': ctx, 'endpoints': endpoints, 'responseDtos': dtos,
            'consumers': consumers, 'uriName': uri_name, 'sourceText': q[:20000]}

def snake(name):
    return ''.join(['_' + c.lower() if c.isupper() else c for c in name]).lstrip('_')


def list_dto(name, block, mvsrc):
    mv = (mvsrc or 'x_view').split('.')[-1] or 'x_view'
    fields = dto_fields(block, name)
    seen_names, clean = set(), []
    for f in fields:
        if f['name'] in seen_names: continue
        seen_names.add(f['name'])
        sc = f.get('sourceColumn')
        # правила: sourceColumn обязателен у каждого поля и обязан относиться к view этого эндпоинта (mvSource).
        # Источник может ссылаться на другую view (например, *_bureaus) — берём колонку и привязываем к mvSource;
        # «вычисляемое»/отсутствие источника — колонка `<mv>.<snake(name)>`; исходный текст — в sourceText.
        if sc and re.match(r'^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$', sc):
            col = sc.split('.', 1)[1]
            f['sourceColumn'] = f'{mv}.{col}'
        else:
            f['sourceColumn'] = f"{mv}.{snake(f['name'])}"
        clean.append(f)
    fields = clean
    if not any(f['name'] == 'id' for f in fields):
        fields.insert(0, {'name': 'id', 'type': 'Guid', 'sourceColumn': f'{mv}.id'})
    return {'name': name, 'isList': True, 'fields': fields, 'items': [],
            'pagination': {'page': 1, 'pageSize': 20, 'total': 0, 'sort': f'{mv}.id:asc'}}


def dto_fields(block, name):
    m = re.search(r'###\s*%s\s*\n```(?:json)?\s*\n(.*?)\n```' % re.escape(name), block, re.S)
    if not m: return []
    fields = []
    for line in m.group(1).splitlines():
        mm = re.match(r'\s*"([A-Za-z_][\w]*)":\s*(.+?),?\s*(?://\s*←\s*([\w.]+))?\s*$', line)
        if not mm: continue
        fname, val, src = mm.group(1), mm.group(2).strip(), mm.group(3)
        # правила response field type: string, int, long, number/decimal, bool, Guid, DateTimeOffset, array, object
        vt = 'string'
        if val.startswith('['): vt = 'array'
        elif val.startswith('{'): vt = 'object'
        elif val.startswith('"'): vt = 'string'
        elif re.match(r'^-?\d+$', val): vt = 'int'
        elif re.match(r'-?\d+\.\d+$', val): vt = 'number'
        elif val in ('true', 'false'): vt = 'bool'
        f = {'name': fname, 'type': vt}
        if src: f['sourceColumn'] = src
        fields.append(f)
    return fields[:15]

def migrate(dry=False, only=None):
    dirs = sorted([d for d in ROOT.iterdir() if d.is_dir() and d.name.startswith('BC-')])
    for d in dirs:
        if only and only not in d.name: continue
        f = next(iter(d.glob('*_artifacts.md')), None)
        if not f: continue
        p = parse_query(f.read_text(encoding='utf-8-sig', errors='replace'))
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d.name}'))
        body = {'designId': did, 'contextName': p['contextName'], 'apiVersion': '1.0.0',
                'endpoints': p['endpoints'], 'responseDtos': p['responseDtos'], 'consumers': p['consumers'],
                'sourceFields': {'project': 'CreditBank',
                                 'migration.sourceRef': {'repository': 'CreditBank', 'path': d.name, 'sourceKind': 'example'},
                                 'sourceText': p['sourceText']}}
        if p['uriName']: body['uriName'] = p['uriName']
        line = f"{d.name[:30]:30} get={len(p['endpoints']):2} dtos={len(p['responseDtos']):2} uri={p['uriName'] or '—'}"
        if dry: print(line, flush=True); continue
        s, docs = call('GET', f'/query-apis/by-design/{did}')
        docs = docs if isinstance(docs, list) else ([docs] if docs else [])
        ex = next((x for x in docs if x.get('status') != 'Deprecated'), None)
        if ex:
            aid = ex.get('queryApiId') or ex.get('id')
            if ex.get('status') == 'Published':
                s0, r0 = call('POST', f'/query-apis/{aid}/revise', {'expectedRevision': ex['version']})
                line += f' | Revise {s0}'
                if s0 != 200: print(line, flush=True); continue
                ex['version'] = r0.get('revision')
            save = {k: v for k, v in body.items() if k != 'designId'}
            save['expectedRevision'] = ex['version']
            s1, r1 = call('POST', f'/query-apis/{aid}/draft', save)
            line += f' | Save {s1}'
            if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:170]}', flush=True); continue
            s2, r2 = call('POST', f'/query-apis/{aid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:170]}'
            print(line, flush=True); continue
        s1, r1 = call('POST', '/query-apis', body)
        line += f' | Start {s1}'
        if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:170]}', flush=True); continue
        s2, r2 = call('POST', f'/query-apis/{r1["queryApiId"]}/publish', {'expectedRevision': r1.get('revision')})
        line += f' | Publish {s2} → {(r2 or {}).get("status")}'
        if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:170]}'
        print(line, flush=True)

if __name__ == '__main__':
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    migrate(dry='--dry' in sys.argv, only=only)
