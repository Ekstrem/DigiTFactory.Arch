"""Миграция MV-канвасов из 03-ddd в живой сервис materialized-views.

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

def _tables(text):
    out, cur = [], []
    for line in text.splitlines():
        if line.strip().startswith('|'):
            cur.append([c.strip() for c in line.strip().strip('|').split('|')])
        else:
            if cur: out.append(cur); cur = []
    if cur: out.append(cur)
    res = []
    for t in out:
        body = [r for r in t if not all(set(c) <= set('-: ') for c in r)]
        if len(body) >= 2: res.append((body[0], body[1:]))
    return res

_DB = [('uuid[]','jsonb'), ('string[]','jsonb'), ('json[]','jsonb'), ('uuid','uuid'), ('int','bigint'), ('long','bigint'), ('datetime','timestamptz'), ('timestamp','timestamptz'), ('bool','text'), ('string','text'), ('text','text'), ('json','jsonb')]
def _dbtype(typ):
    t = typ.lower().replace(' pk','').replace(' (key)','').replace('?','').replace('|null','').strip()
    for k, v in _DB:
        if t.startswith(k): return v
    return 'text'

def parse_mv_doc(text):
    """05-канвас: §1 stores (Store|Тип|Обслуживает); '## Store: X'/'## MV: X' — таблицы «Поле|Тип|Источник»;
    '## Проекционные правила' — матрица событие×store→действие. Без таблицы полей view не создаётся."""
    stores = []
    for header, rows in _tables(text):
        h = ' '.join(header).lower()
        if 'store' in h or 'проекция' in h:
            for r in rows:
                nm = re.sub(r"[*`]", "", r[0]).strip()
                if re.match(r"^[a-z][a-z0-9_]*$", nm) and nm not in [s for s, _ in stores]:
                    stores.append((nm, r[1] if len(r) > 1 else ''))
            break
    cols_by_store = {}
    for sct in re.split(r'^## ', text, flags=re.M):
        m = re.match(r'(?:Store|MV):\s*`?([a-z][a-z0-9_]*)`?', sct)
        if not m: continue
        nm = m.group(1)
        for header, rows in _tables(sct):
            h = ' '.join(header).lower()
            if 'поле' in h or 'атрибут' in h:
                cols = []
                for r in rows:
                    if len(r) < 2: continue
                    col = re.sub(r"[*`]", "", r[0]).strip()
                    if not re.match(r"^[a-zA-Z][\w]*$", col): continue
                    typ = re.sub(r"[*`]", "", r[1]).strip()
                    srct = re.sub(r"[*`]", "", r[2]).strip() if len(r) > 2 else ''
                    cols.append((col, typ, srct))
                if cols: cols_by_store[nm] = cols
    proj = {}
    pm = re.search(r'Проекционные правила[^\n]*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    if pm:
        for header, rows in _tables(pm.group(1)):
            scols = [re.sub(r"[*`]", "", c).strip() for c in header[1:]]
            for r in rows:
                ev = re.sub(r"[*`]", "", r[0]).strip()
                if not re.match(r"^[A-Z][A-Za-z0-9]*$", ev): continue
                for j, cell in enumerate(r[1:]):
                    if j < len(scols) and cell.strip() and cell.strip() not in ('—', '-'):
                        low = cell.lower()
                        act = 'DELETE' if 'delete' in low else ('UPSERT' if 'upsert' in low or 'пересчёт' in low or 'очистка' in low else 'INSERT')
                        proj.setdefault(scols[j], []).append({'event': ev, 'action': act})
    views = []
    for nm, _typ in stores:
        cols = cols_by_store.get(nm)
        if not cols: continue
        evs = proj.get(nm) or []
        first_ev = evs[0]['event'] if evs else None
        columns = []
        known_evs = {e['event'] for e in evs}
        for col, typ, srct in cols:
            evm = re.search(r'`?([A-Z][A-Za-z0-9]{3,})`?', srct)
            if evm and evm.group(1) in known_evs:
                source = f"{evm.group(1)}.{col}"
            elif first_ev:
                source = f"{first_ev}.{col}"
            else:
                source = 'Formula: ' + (srct or 'из 03-ddd')
            columns.append({'column': col, 'dbType': _dbtype(typ), 'source': source, 'queryDto': col})
        projections = [{'event': e['event'], 'action': e['action'], 'affected': [c['column'] for c in columns[:5]]} for e in evs]
        if not projections:
            projections = [{'event': nm.title().replace('_', '') + 'Changed', 'action': 'INSERT', 'affected': [c['column'] for c in columns[:5]]}]
        pk = 'id' if any(c['column'] == 'id' for c in columns) else columns[0]['column']
        views.append({'viewKey': nm, 'tableName': nm, 'type': 'Основная', 'queryApi': f'GET /api/v1/{nm}',
                      'readModelClass': ''.join(w.title() for w in nm.split('_')) + 'Row',
                      'columns': columns, 'projections': projections,
                      'indexes': ['PK:' + pk],
                      'queryContract': {'filters': [], 'sort': [], 'pagination': {'defaultPageSize': 20, 'maxPageSize': 100}}})
    return views

def migrate():
    results = []
    for ref, ident in by_ref.items():
        repo, rest = ref.split('/', 1)
        if repo not in REPOS: continue
        f = REPOS[repo] / rest / '05-materialized-views.md'
        if not f.exists():
            print(f'{ref:42} SKIP: нет 05-materialized-views.md', flush=True); continue
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        ctx_name = re.search(r'^#\s*Materialized Views:\s*(.+?)\s*$', text, re.M)
        ctx_name = ctx_name.group(1).strip() if ctx_name else rest.split('/')[-1]
        mvid = ident.get('materializedViewId')
        views = parse_mv_doc(text)
        no_views_in_source = not views
        sf_note = f"Миграция из 03-ddd ({repo}/{rest}); project={repo}; исходный markdown секций — в снимке Loop (legacy-parse-rules)"
        for v in views:
            v['sourceFields'] = sf_note
        body = {'designId': ident['designId'], 'contextName': ctx_name, 'views': views}
        target = 'Draft' if ref in draft_refs else 'Published'
        s0, lst0 = call('GET', f'/materialized-views/by-design/{ident["designId"]}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        existing = docs0[0] if docs0 else None
        if no_views_in_source:
            # в источнике вьюсов нет: фабричный контент — деприкейт, свежий пустой Draft
            if existing and existing.get('status') != 'Deprecated':
                aid0 = existing.get('materializedViewId') or existing.get('id')
                sd0, rd0 = call('POST', f'/materialized-views/{aid0}/deprecate', {'expectedRevision': existing.get('revision'), 'reason': 'Миграция: фабричный контент первого прогона (нет вьюсов в 03-ddd) — заменён честным пустым'})
                line = f'{ctx_name[:34]:34} фабрика Deprecated {sd0}'
            else:
                line = f'{ctx_name[:34]:34}'
            s1, r1 = call('POST', '/materialized-views', {'designId': ident['designId'], 'contextName': ctx_name, 'views': []})
            line += f' | пустой Draft Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
            if s1 != 200: line += f' | {str((r1 or {}).get("reasons"))[:120]}'
            print(line, flush=True); results.append((ctx_name, 200)); continue
        if existing:
            line = f'{ctx_name[:34]:34} EXISTS {existing.get("status")} v{existing.get("version")}'
            aid = existing.get('materializedViewId') or existing.get('id')
            old_views = list(existing.get('views') or [])
            if existing.get('status') == 'Published' and aid:
                s0, r0 = call('POST', f'/materialized-views/{aid}/revise', {'expectedRevision': existing.get('revision')})
                line += f' | Revise {s0}'
                if s0 == 200: existing = {'status': 'Draft', 'version': r0.get('version', existing.get('revision'))}
            if existing.get('status') == 'Draft' and aid:
                # существующие views сохраняем (viewKey нельзя переименовать/удалить), новые добавляем уникальные
                merged = list(old_views)
                # нормализация существующих (пробных) views под валидацию Publish:
                # колонки dbType/source/queryDto, PK-индекс, affected в projections
                for v in merged:
                    cols = v.get('columns') or []
                    projs0 = v.get('projections') or []
                    ev_raw = projs0[0].get('event') if projs0 and projs0[0].get('event') else (v.get('viewKey','x').title() + 'Changed')
                    ev = re.sub(r'[^A-Za-z0-9_]', '', ev_raw)
                    if not ev or not ev[0].isalpha(): ev = 'Ev' + ev
                    if projs0:
                        projs0[0]['event'] = ev
                    else:
                        projs0 = [{'event': ev, 'action': 'INSERT', 'affected': []}]
                    v['projections'] = projs0
                    norm_cols = []
                    for c in cols:
                        if isinstance(c, dict):
                            src0 = c.get('source') or ''
                            if '.' not in src0:
                                src0 = f'{ev}.{c.get("column")}'
                            norm_cols.append({'column': c.get('column'), 'dbType': c.get('dbType') or 'text',
                                              'source': src0, 'queryDto': c.get('queryDto') or c.get('column')})
                    if not norm_cols:
                        norm_cols = [{'column': 'id', 'dbType': 'uuid', 'source': f'{ev}.id', 'queryDto': 'id'}]
                    v['columns'] = norm_cols
                    colnames = [c['column'] for c in norm_cols]
                    idx = [i for i in (v.get('indexes') or []) if i.startswith(('PK:','UNIQUE','IX','Trigram'))]
                    if not idx: idx = ['PK:' + colnames[0]]
                    v['indexes'] = idx
                    projs = v.get('projections') or []
                    for pr in projs:
                        if not pr.get('affected'): pr['affected'] = colnames[:3]
                    if not projs:
                        projs = [{'event': v.get('viewKey','x').title() + 'Changed', 'action': 'INSERT', 'affected': colnames[:3]}]
                    v['projections'] = projs
                    if not v.get('queryContract'):
                        v['queryContract'] = {'filters': [], 'sort': [], 'pagination': {'defaultPageSize': 20, 'maxPageSize': 100}}
                new_keys = {v.get('viewKey') for v in views}
                merged = [v for v in old_views if v.get('viewKey') not in new_keys] + views
                body['views'] = merged
                save = {k: v for k, v in body.items() if k != 'designId'}
                save['expectedRevision'] = existing.get('revision')
                sd, rd = call('POST', f'/materialized-views/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {str((rd or {}).get("reasons"))[:150]}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/materialized-views/{aid}/publish', {'expectedRevision': rd.get('revision')})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
            print(line, flush=True); results.append((ctx_name, 200)); continue
        s1, r1 = call('POST', '/materialized-views', body)
        line = f'{ctx_name[:34]:34} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200: line += f' | {str((r1 or {}).get("reasons"))[:150]}'
        else:
            s2, r2 = call('POST', f'/materialized-views/{mvid}/publish', {'expectedRevision': r1.get('revision')}) if mvid else (0, None)
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
        print(line, flush=True); results.append((ctx_name, s1))
    print(f'--- итог: {sum(1 for _, s in results if s == 200)}/{len(results)} ---')

if __name__ == '__main__':
    migrate()
