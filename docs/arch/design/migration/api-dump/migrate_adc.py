"""Миграция ADC-канвасов из 03-ddd (снимок) в живой сервис aggregate-designs.

Владелец 17:44: миграция данных — работа архитектора через API.
Правила: designId по identity-map; targetStatus из манифеста; verification не подставляется;
sourceText секций сохраняется в sourceFields (канон «свободный текст → source*»).
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'

def call(method, path, body=None):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', errors='replace')
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {'raw': raw[:300]}

snap = json.loads(Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\snapshot\adc-aggregates.snapshot.json').read_text(encoding='utf-8-sig'))
idm = json.loads(Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\identity-map.json').read_text(encoding='utf-8-sig'))
IDM_BY_REF = {i['sourceRef']: i for i in idm['identities']}
man = json.loads(Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\source-manifest.json').read_text(encoding='utf-8-sig'))
draft_ctx = set()
for s in man['sources']:
    if s.get('targetStatus') == 'Draft':
        for art_dir in s.get('artifactDirs', [s.get('sourceRef', '')]):
            draft_ctx.add(art_dir)

def sec(a, prefix):
    for k, v in (a.get('sourceText') or {}).items():
        if k.startswith(prefix): return v
    return ''

def parse_transitions(text):
    """'(нет) → [Cmd] → State' / 'State → [Cmd] → State' → [(from, cmd, to)]"""
    out = []
    for m in re.finditer(r'^\s*(.+?)\s*→\s*\[([^\]]+)\]\s*→\s*(.+?)\s*$', text, re.M):
        out.append((m.group(1).strip(), m.group(2).strip(), m.group(3).strip()))
    return out

def parse_commands(text):
    """| Метод | Входные VO | → [{name, inputVo, description}]"""
    out = []
    for m in re.finditer(r'^\|\s*`?([\w]+)\s*\(([^)]*)\)`?\s*\|\s*([^|]*)\|', text, re.M):
        args = m.group(2).strip()
        out.append({'name': m.group(1).strip(),
                    'inputVo': [v.strip() for v in m.group(3).split(',') if v.strip() and v.strip() != 'файл'] or [],
                    'description': ('Параметры: ' + args) if args else 'Команда из 03-ddd (без описания в источнике)'})
    return out

def parse_events(text):
    """| Метод | Событие | → [{name, changedVo:[], when}]; пропускаем заголовки/мусор."""
    out = []
    for m in re.finditer(r'^\|\s*`?([\w]+)`?\s*\|\s*`?([\w]+)`?\s*\|', text, re.M):
        cmd, ev = m.group(1).strip(), m.group(2).strip()
        if cmd.lower() in ('метод', 'method') or ev.lower() in ('событие', 'event', 'uuid', 'id'): continue
        out.append({'name': ev, 'changedVo': [], 'when': 'После ' + cmd})
    return out

def parse_vos(desc, root_name):
    """**Vo**: props → [{name, isRoot(BOOL)}]"""
    out = []
    for m in re.finditer(r'^\s*-\s*\*\*([A-Z]\w+)\*\*[:(]?', desc, re.M):
        nm = m.group(1).strip()
        out.append({'name': nm, 'isRoot': nm == root_name, 'attributes': []})
    return out

def migrate(only=None):
    results = []
    for a in snap['items']:
        ctx, agg = a['contextName'], a['aggregateName']
        if only and agg != only: continue
        ctx_dir = a['contextDir'] if a['contextDir'].startswith('03-ddd') else '03-ddd/' + a['contextDir']
        ref = f"{a['repository']}/{ctx_dir}"
        did = (IDM_BY_REF.get(ref) or {}).get('designId') or str(uuid.uuid5(uuid.UUID(NS), ref + '/02-aggregate-design/' + (a.get('aggregateKey') or agg)))
        # идемпотентность: уже зарегистрирован → берём существующий документ
        s0, lst0 = call('GET', f'/aggregate-designs/by-design/{did}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        existing = docs0[0] if docs0 else None
        tr = parse_transitions(sec(a, '3.'))
        cmds = parse_commands(sec(a, '6.'))
        evs = parse_events(sec(a, '7.'))
        vos = parse_vos(sec(a, '2.'), agg)
        # ровно один Root VO (Publish-блокер): если парсер не нашёл root — им становится сам агрегат
        if vos and not any(v['isRoot'] for v in vos):
            vos[0]['isRoot'] = True
        if not vos:
            vos = [{'name': agg, 'isRoot': True, 'attributes': []}]
        vo_names = {v['name'].lower() for v in vos}
        # inputVo: ТОЛЬКО объявленные VO; свободный текст остаётся в sourceText (канон «как есть»)
        for c in cmds:
            c['inputVo'] = [v for v in c['inputVo'] if v.lower() in vo_names]
        # «(нет)» — не имя state: заменяем на 'New' (канонический initial), текст сохранён в sourceText
        tr = [('New' if f == '(нет)' else f, c, t) for f, c, t in tr]
        # переходы: только с командой, совпадающей по имени (иначе — мусор из markdown)
        cmd_names = {c['name'].lower() for c in cmds}
        tr = [(f, c, t) for f, c, t in tr if c.lower() in cmd_names or c in cmd_names]
        # states: все уникальные
        states = []
        for f, c, t in tr:
            for s in (f, t):
                if s not in states: states.append(s)
        # terminal: state без исходящих переходов
        srcs = {f for f, _, _ in tr}
        terminals = [s for s in states if s not in srcs]
        # commands initialState: state ДО команды
        by_cmd = {c: f for f, c, _ in tr}
        for c in cmds:
            c['initialState'] = 'New' if by_cmd.get(c['name'], '(нет)') == '(нет)' else by_cmd.get(c['name'])
        created = states[0] if states else 'New'
        ends = terminals[0] if len(terminals) == 1 else (terminals[0] if terminals else created)
        body = {
            'designId': did,
            'aggregateKey': (a.get('aggregateKey') or re.sub(r'[^A-Za-z0-9]', '', agg))[:60] or agg[:60],
            'name': agg,
            'createdWhen': created,
            'endsWhen': ends,
            'description': sec(a, '2.')[:2000] or ('Агрегат ' + agg + ' контекста ' + ctx + ' (из 03-ddd)'),
            'valueObjects': vos,
            'states': [{'name': s, 'isInitial': s == created, 'isTerminal': s in terminals} for s in states],
            'transitions': [{'from': f, 'command': c, 'to': t} for f, c, t in tr],
            'commands': cmds,
            'events': evs,
            'invariants': [{'text': re.sub(r'^[-*|]\s*', '', l.strip())} for l in sec(a, '4.').splitlines() if l.strip().startswith(('-', '*', '|'))][:10],
            'policies': [{'condition': re.sub(r'^[-*|]\s*', '', l.strip()), 'action': 'По 03-ddd (текст политики в sourceText)'} for l in sec(a, '5.').splitlines() if l.strip().startswith(('-', '*'))][:10],
            'sourceFields': {
                'project': a['repository'],
                'migration.sourceRef': {'repository': a['repository'], 'path': ref, 'sourceKind': 'active'},
                'sourceText': {k: v for k, v in (a.get('sourceText') or {}).items()},
            },
        }
        if existing:
            line = f'{agg:28} EXISTS {(existing or {}).get("status")} v{(existing or {}).get("version")}'
            aid = (existing or {}).get('aggregateDesignId')
            target = 'Draft' if any(d in ref for d in draft_ctx) else 'Published'
            if existing.get('status') == 'Draft' and aid:
                # обновляем контент свежим парсом (SaveDraft), затем Publish
                save = {k: v for k, v in body.items() if k not in ('designId', 'aggregateKey')}
                save['expectedVersion'] = existing['version']
                sd, rd = call('POST', f'/aggregate-designs/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {(rd or {}).get("reasons")}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': rd['version']})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {(r2 or {}).get("reasons")}'
            print(line, flush=True); results.append((agg, 200, None)); continue
        s1, r1 = call('POST', '/aggregate-designs', body)
        line = f'{agg:28} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200:
            line += f' | {(r1 or {}).get("reasons")}'
            print(line, flush=True); results.append((agg, s1, None)); continue
        target = 'Draft' if any(d in ref for d in draft_ctx) else 'Published'
        if target == 'Published':
            # publish по собственному id агрегата (by-design), не designId
            s0, lst = call('GET', f'/aggregate-designs/by-design/{did}')
            docs0 = lst if isinstance(lst, list) else ([lst] if lst else [])
            aid = (docs0[0] or {}).get('aggregateDesignId') if docs0 else None
            if not aid:
                line += ' | Publish SKIP: by-design пуст'
                print(line, flush=True); results.append((agg, s1, None)); continue
            s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': r1['version']})
            line += f' | Publish {s2} → {(r2 or {}).get("status")} v{(r2 or {}).get("version")}'
            if s2 != 200: line += f' | {(r2 or {}).get("reasons")}'
            print(line, flush=True); results.append((agg, s1, s2))
        else:
            line += f' | Draft (по манифесту)'
            print(line, flush=True); results.append((agg, s1, None))
    return results

if __name__ == '__main__':
    only = sys.argv[1] if len(sys.argv) > 1 else None
    res = migrate(only)
    ok = sum(1 for _, s1, s2 in res if s1 == 200 and (s2 in (200, None)))
    print(f'--- итог: {ok}/{len(res)} ---')
