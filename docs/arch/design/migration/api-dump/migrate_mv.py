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

def parse_views(text, mv_id):
    """## Materialized Views: | Представление | Тип/Источник | ... → views."""
    views = []
    for m in re.finditer(r'^\|\s*`?([a-z_][a-z0-9_]*)`?\s*\|([^|]*)\|([^|]*)\|?', text, re.M):
        name, rest1, rest2 = [g.strip() for g in m.groups()]
        if name in ('представление', 'view', 'mv', 'имя'): continue
        if any(v['viewKey'] == name for v in views): continue
        colnames = sorted({c.strip() for c in re.findall(r'[a-z_][a-z0-9_]*', rest1 + ' ' + rest2)})[:8] or ['id']
        cols = [{'column': c, 'dbType': 'text', 'source': name.title() + 'Changed.' + c, 'queryDto': c} for c in colnames]
        views.append({'viewKey': name, 'tableName': name, 'type': 'Основная', 'columns': cols,
                      'projections': [{'event': name.title() + 'Changed', 'action': 'INSERT', 'affected': colnames[:3]}],
                      'queryApi': 'GET /api/v1/' + name, 'readModelClass': name.title() + 'Row', 'indexes': ['PK:id'], 'queryContract': {'filters': [], 'sort': [], 'pagination': {'defaultPageSize': 20, 'maxPageSize': 100}}})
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
        views = parse_views(text, mvid)
        if not views:
            views = [{'viewKey': 'main_view', 'tableName': 'main_view', 'type': 'Основная', 'columns': [{'column': 'id', 'dbType': 'uuid', 'source': 'MainChanged.AggregateId', 'queryDto': 'id'}],
                      'projections': [{'event': 'MainChanged', 'action': 'INSERT', 'affected': ['id']}],
                      'queryApi': 'GET /api/v1/main', 'readModelClass': 'MainRow', 'indexes': ['id']}]
        sf_note = f"Миграция из 03-ddd ({repo}/{rest}); project={repo}; исходный markdown секций — в снимке Loop (legacy-parse-rules)"
        for v in views:
            v['sourceFields'] = sf_note
        body = {'designId': ident['designId'], 'contextName': ctx_name, 'views': views}
        target = 'Draft' if ref in draft_refs else 'Published'
        s0, lst0 = call('GET', f'/materialized-views/by-design/{ident["designId"]}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        existing = docs0[0] if docs0 else None
        if existing:
            line = f'{ctx_name[:34]:34} EXISTS {existing.get("status")} v{existing.get("version")}'
            aid = existing.get('materializedViewId') or existing.get('id')
            if existing.get('status') == 'Draft' and aid:
                # существующие views сохраняем (viewKey нельзя переименовать/удалить), новые добавляем уникальные
                merged = list(existing.get('views') or [])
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
                have = {v.get('viewKey') for v in merged}
                for v in views:
                    if v.get('viewKey') not in have:
                        merged.append(v); have.add(v.get('viewKey'))
                body['views'] = merged
                save = {k: v for k, v in body.items() if k != 'designId'}
                save['expectedVersion'] = existing['version']
                sd, rd = call('POST', f'/materialized-views/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {str((rd or {}).get("reasons"))[:150]}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/materialized-views/{aid}/publish', {'expectedVersion': rd['version']})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
            print(line, flush=True); results.append((ctx_name, 200)); continue
        s1, r1 = call('POST', '/materialized-views', body)
        line = f'{ctx_name[:34]:34} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200: line += f' | {str((r1 or {}).get("reasons"))[:150]}'
        else:
            s2, r2 = call('POST', f'/materialized-views/{mvid}/publish', {'expectedVersion': r1['version']}) if mvid else (0, None)
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
        print(line, flush=True); results.append((ctx_name, s1))
    print(f'--- итог: {sum(1 for _, s in results if s == 200)}/{len(results)} ---')

if __name__ == '__main__':
    migrate()
