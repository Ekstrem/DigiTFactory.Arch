"""Миграция Materialized Views домена CreditBank из Examples/CreditBank/ContextMap (Артефакт 5).

Источник: «## Обзор проекций» (таблица) + секции «## N. <table>» с блоками
«### Колонки», «### Проекционные правила», «### Индексы».
Правила: viewDefinition требует viewKey/tableName/type/queryApi/readModelClass/columns/projections/indexes;
индекс PK обязателен для Publish; queryContract.pagination 1..100; source = `Event.field` или `Formula: …`.
"""
import json, re, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
ROOT = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\CreditBank\ContextMap')
TYPES = {'основная': 'Основная', 'специализированная': 'Специализированная', 'append-only': 'Append-only',
         'агрегированная': 'Агрегированная', 'убывающая': 'Убывающая'}
ACTIONS = {'insert': 'INSERT', 'update': 'UPDATE', 'delete': 'DELETE', 'upsert': 'UPSERT'}

def call(method, path, body=None):
    last = None
    for attempt in range(4):
        req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', errors='replace')
            try: return e.code, json.loads(raw)
            except Exception: return e.code, {'raw': raw[:300]}
        except Exception as e:
            last = e
            time.sleep(2 + attempt * 2)
    raise last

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

DBTYPES = {'uuid': 'uuid', 'bigint': 'bigint', 'bigserial': 'bigserial', 'jsonb': 'jsonb',
           'text': 'text', 'timestamptz': 'timestamptz', 'timestamp': 'timestamptz',
           'int': 'bigint', 'integer': 'bigint', 'smallint': 'bigint', 'bool': 'text', 'boolean': 'text',
           'date': 'timestamptz', 'json': 'jsonb', 'decimal': 'text', 'numeric': 'text', 'money': 'text',
           'serial': 'bigserial', 'real': 'text', 'double': 'text', 'bytea': 'jsonb'}
def dbtype(value):
    """Правила MV допускает: uuid, bigint, bigserial, jsonb, text, timestamptz, varchar(N), char(N).
    Остальные типы источника отображаются в ближайший допустимый (decimal/date/bool → text/timestamptz);
    исходный тип остаётся в sourceText."""
    v = (value or '').strip().lower().split()[0]
    m = re.match(r'^(varchar|char)\((\d+)\)$', v)
    if m: return f'{m.group(1)}({m.group(2)})'
    return DBTYPES.get(v, 'text')

def tables(block):
    """Все markdown-таблицы блока: [(header_cells, rows)]; границы — по строкам-разделителям."""
    out, header, buf = [], None, []
    for line in block.splitlines():
        s = line.strip()
        if not s.startswith('|'):
            if header is not None and buf:
                out.append((header, buf)); header, buf = None, []
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if set(''.join(cells)) <= set('-: '):
            continue
        if header is None:
            header = cells
        else:
            buf.append(cells)
    if header is not None and buf:
        out.append((header, buf))
    return out

def parse_mv(text):
    mv = section(text, '# Артефакт 5:', [])
    views = []
    overview = {}
    ov = section(mv, '## Обзор проекций', ['## 1.', '## 2.'])
    for header, rs in tables(ov):
        if not any('Таблица' in h or 'Тип' in h for h in header): continue
        for r in rs:
            if len(r) < 4: continue
            table = ticks(r[1])
            if not re.match(r'^[a-z][a-z0-9_]*$', table): continue
            overview[table] = {'type': TYPES.get(ticks(r[2]).lower().split('+')[0].strip(), 'Основная'),
                               'queryApi': ticks(r[3]), 'readModel': ticks(r[4]) if len(r) > 4 else table}
    heads = [(m.start(), m.group(1), (m.group(2) or '').strip())
             for m in re.finditer(r'^##\s+\d+(?:[-–]\d+)?\.\s*([a-z][a-z0-9_]*)(?:\s*\(([^)]*)\))?\s*$', mv, re.M)]
    bounds = [h[0] for h in heads] + [len(mv)]
    for k, (pos, table, suffix) in enumerate(heads):
        body = mv[pos:bounds[k + 1]]
        meta = overview.get(table)
        if not meta:
            stype = TYPES.get(suffix.lower().split('+')[0].strip(), 'Основная') if suffix else 'Основная'
            meta = {'type': stype, 'queryApi': f'GET /api/v1/{table}', 'readModel': table}
        cols_rows, proj_rows = None, None
        for header, rs in tables(body):
            joined = ' '.join(header).lower()
            if cols_rows is None and ('колонка' in joined or 'поле' in joined):
                cols_rows = (header, rs)
            elif proj_rows is None and 'событие' in joined:
                proj_rows = (header, rs)
        columns = []
        if cols_rows:
            header, rs = cols_rows
            ci = next((i for i, h in enumerate(header) if 'колонка' in h.lower() or 'поле' in h.lower()), 0)
            ti = next((i for i, h in enumerate(header) if h.lower().startswith('тип')), 1)
            si = next((i for i, h in enumerate(header) if 'источник' in h.lower()), 2)
            di = next((i for i, h in enumerate(header) if 'dto' in h.lower()), None)
            for r in rs:
                if len(r) <= max(ci, ti, si): continue
                col = ticks(r[ci]).split()[0]
                if not re.match(r'^[a-z][a-z0-9_]*$', col): continue
                raw_type = ticks(r[ti]) or 'text'
                src = ticks(r[si])
                m_ev = re.search(r'([A-Z][A-Za-z0-9]+)\s*(?:→|->)\s*([\w.]+)', src)
                if m_ev:
                    source = f"{m_ev.group(1)}.{m_ev.group(2).split('.')[-1]}"
                elif src and re.match(r'^[\w.]+$', src):
                    # источник вида Root.Field без события — правила освобождает префикс Event
                    source = f"Event.{src.split('.')[-1]}"
                else:
                    source = f'Formula: {src[:60] or "из Артефакта 5"}'
                qdto = ticks(r[di]) if di is not None and len(r) > di else ''
                columns.append({'column': col, 'dbType': dbtype(raw_type), 'source': source,
                                'queryDto': qdto if qdto and qdto not in ('—', '-') else col})
        if not columns:
            continue
        colnames = {c['column'] for c in columns}
        projections = []
        if proj_rows:
            header, rs = proj_rows
            ei = next((i for i, h in enumerate(header) if 'событие' in h.lower()), 0)
            ai = next((i for i, h in enumerate(header) if 'действие' in h.lower()), 1)
            fi = next((i for i, h in enumerate(header) if 'затронут' in h.lower() or 'колонк' in h.lower()), 2)
            for r in rs:
                if len(r) <= max(ei, ai): continue
                ev = ticks(r[ei])
                if not re.match(r'^[A-Z]', ev): continue
                act = ACTIONS.get(ticks(r[ai]).lower())
                if not act: continue
                aff = [t for t in re.findall(r'[a-z][a-z0-9_]*', (r[fi] if len(r) > fi else '')) if t in colnames]
                projections.append({'event': ev, 'action': act, 'affected': (aff or [c['column'] for c in columns[:3]])[:8]})
        # события, на которые ссылаются колонки, но для которых в источнике нет проекционной строки:
        # правила требует явную причину отсутствия — объявляем её, а не придумываем правило
        covered = {x['event'] for x in projections}
        exceptions = []
        for c in columns:
            ev, _, _ = c['source'].partition('.')
            if ev and ev != 'Event' and ev not in covered and not c['source'].startswith('Formula:'):
                if ev not in {e['event'] for e in exceptions}:
                    exceptions.append({'event': ev,
                                       'reason': 'в источнике (Артефакт 5) нет проекционной строки для события; '
                                                 'колонка обновляется по описанию источника'})
        pk = next((c['column'] for c in columns if c['column'].endswith('_id') and 'uuid' in c['dbType'].lower()), columns[0]['column'])
        views.append({'viewKey': table, 'tableName': table, 'type': meta['type'],
                      'projectionExceptions': exceptions,
                      'queryApi': meta['queryApi'], 'readModelClass': meta['readModel'],
                      'columns': columns, 'projections': projections, 'indexes': ['PK:' + pk],
                      'queryContract': {'filters': [], 'sort': [], 'pagination': {'defaultPageSize': 20, 'maxPageSize': 100}}})
    m = re.search(r'# Артефакт 5:\s*Materialized Views\s*—\s*(.+?)\s*$', mv.splitlines()[0] if mv else '', re.M)
    return {'contextName': m.group(1).strip() if m else 'MV', 'views': views, 'sourceText': mv[:20000]}


def migrate(dry=False, only=None):
    for d in sorted([x for x in ROOT.iterdir() if x.is_dir() and x.name.startswith('BC-')]):
        if only and only not in d.name: continue
        f = next(iter(d.glob('*_artifacts.md')), None)
        if not f: continue
        p = parse_mv(f.read_text(encoding='utf-8-sig', errors='replace'))
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d.name}'))
        body = {'designId': did, 'contextName': p['contextName'], 'views': p['views'],
                'sourceFields': {'project': 'CreditBank',
                                 'migration.sourceRef': {'repository': 'CreditBank', 'path': d.name, 'sourceKind': 'example'}}}
        line = f"{d.name[:30]:30} views={len(p['views']):2} cols={sum(len(v['columns']) for v in p['views']):3} proj={sum(len(v['projections']) for v in p['views']):2}"
        if dry: print(line, flush=True); continue
        s, docs = call('GET', f'/materialized-views/by-design/{did}')
        docs = docs if isinstance(docs, list) else ([docs] if docs else [])
        ex = next((x for x in docs if x.get('status') != 'Deprecated'), None)
        if ex:
            aid = ex.get('materializedViewId') or ex.get('id')
            if ex.get('status') == 'Published':
                s0, r0 = call('POST', f'/materialized-views/{aid}/revise', {'expectedRevision': ex.get('revision')})
                line += f' | Revise {s0}'
                if s0 != 200: print(line, flush=True); continue
                ex['revision'] = r0.get('revision')
            save = {k: v for k, v in body.items() if k != 'designId'}
            save['expectedRevision'] = ex.get('revision')
            s1, r1 = call('POST', f'/materialized-views/{aid}/draft', save)
            line += f' | Save {s1}'
            if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:180]}', flush=True); continue
            s2, r2 = call('POST', f'/materialized-views/{aid}/publish', {'expectedRevision': r1.get('revision')})
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:180]}'
            print(line, flush=True); continue
        s1, r1 = call('POST', '/materialized-views', body)
        line += f' | Start {s1}'
        if s1 != 200: print(line, f'| {str((r1 or {}).get("reasons"))[:180]}', flush=True); continue
        s2, r2 = call('POST', f'/materialized-views/{r1["materializedViewId"]}/publish', {'expectedRevision': r1.get('revision')})
        line += f' | Publish {s2} → {(r2 or {}).get("status")}'
        if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:180]}'
        print(line, flush=True)

if __name__ == '__main__':
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    migrate(dry='--dry' in sys.argv, only=only)
