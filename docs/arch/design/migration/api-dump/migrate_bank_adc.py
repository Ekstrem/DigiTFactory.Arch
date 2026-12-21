"""ADC-канвасы CreditBank из _artifacts.md в живой сервис aggregate-designs.

Парсеры переиспользованы из migrate_adc (таблицы/стрелки/буллеты по legacy-parse-rules).
"""
import json, re, sys, urllib.request, urllib.error, uuid, importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('madc', Path(__file__).with_name('migrate_adc.py'))
madc = importlib.util.module_from_spec(spec); spec.loader.exec_module(madc)

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
BANK = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\CreditBank\ContextMap')

def call(method, path, body=None):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', errors='replace')
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {'raw': raw[:300]}

def sec(text, n):
    m = re.search(r'^##\s*%d\.[^\n]*\n(.*?)(?=^##\s|\Z)' % n, text, re.S | re.M)
    return m.group(1).strip() if m else ''

def parse_commands_bank(text):
    """Банк §6: '| **Cmd** | VO1, VO2 | Описание | Инициатор |'."""
    out = []
    for m in re.finditer(r'^\|\s*\*\*([A-Za-z]\w*)\*\*\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|', text, re.M):
        nm, vos, desc = [g.strip() for g in m.groups()]
        out.append({'name': nm,
                    'inputVo': [re.sub(r'[*`]', '', v).strip() for v in vos.split(',') if v.strip() and v.strip() != '—'],
                    'description': re.sub(r'[*`]', '', desc) or 'Команда из 03-ddd'})
    return out

def parse_events_bank(text):
    """Банк §7: '| **Event** | VO | Когда порождается |' → {name, changedVo, when}.
    when: валидатор требует ровно одну команду — при «A / B» берётся первая (полный текст в sourceFields)."""
    out = []
    for m in re.finditer(r'^\|\s*\*\*([A-Za-z]\w*)\*\*\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|', text, re.M):
        ev, vos, when = [g.strip() for g in m.groups()]
        when = re.sub(r'[*`]', '', when).strip()
        core = re.sub(r'^(После|After)\s+', '', when)
        first = re.split(r'\s*/\s*', core)[0].strip()
        first = re.sub(r'\s*\([^)]*\)\s*$', '', first).strip()
        out.append({'name': ev, 'changedVo': [re.sub(r'[*`]', '', v).strip().split(' ')[0] for v in vos.split(',') if v.strip()],
                    'when': 'После ' + first})
    return out

def agg_name(text):
    m = re.search(r'Имя:\*\*\s*([A-Za-z]\w*)', text) or re.search(r'-\s*\*\*Имя:\*\*\s*([A-Za-z]\w*)', text)
    if m: return m.group(1)
    m = re.search(r'# Артефакт 2: Aggregate Design Canvas —\s*([A-Za-z]\w*)', text)
    return m.group(1) if m else None

def migrate():
    for d in sorted(BANK.iterdir()):
        if not d.is_dir() or not d.name.startswith('BC-'): continue
        art = list(d.glob('*_artifacts.md'))
        if not art: continue
        text = art[0].read_text(encoding='utf-8-sig', errors='replace')
        am = re.search(r'# Артефакт 2: Aggregate Design Canvas.*?(?=# Артефакт 3|\Z)', text, re.S)
        if not am:
            print(f'{d.name:32} SKIP: нет артефакта 2', flush=True); continue
        adc = am.group(0)
        agg = agg_name(adc) or d.name.split('-')[1].split(' ')[0]
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d.name}'))
        tr = madc.parse_transitions(sec(adc, 3))
        cmds = parse_commands_bank(sec(adc, 6))
        evs = parse_events_bank(sec(adc, 7))
        vos = madc.parse_vos(sec(adc, 2), agg)
        vo_names = {v['name'].lower() for v in vos}
        for c in cmds:
            c['inputVo'] = [v for v in c['inputVo'] if v.lower() in vo_names]
        for e in evs:
            e['changedVo'] = [v for v in e['changedVo'] if v.lower() in vo_names]
        by_lname = {c['name'].lower(): c['name'] for c in cmds}
        norm_tr = []
        for f0, c0, t0 in tr:
            variants = [c0] + [v.strip() for v in c0.split('/') if v.strip() and v.strip() != c0]
            for cand in variants:
                key = cand.lower()
                if key not in by_lname:
                    first = re.split(r'[\s(]', cand.strip())[0].lower()
                    if first in by_lname: cand = by_lname[first]
                    else: continue
                else:
                    cand = by_lname[key]
                norm_tr.append((f0, cand, t0))
        tr = norm_tr
        states = []
        for f0, c0, t0 in tr:
            for s in (f0, t0):
                if s not in states: states.append(s)
        srcs = {f0 for f0, _, _ in tr}
        terminals = [s for s in states if s not in srcs]
        initial_state = 'New' if 'New' in states else (states[0] if states else 'New')
        by_cmd = {c: f0 for f0, c, _ in tr}
        for c in cmds:
            c['initialState'] = by_cmd.get(c['name']) or initial_state
        ends = madc.parse_ends_when(sec(adc, 1))
        body = {'designId': did,
                'aggregateKey': re.sub(r'[^A-Za-z0-9]', '', agg)[:60] or agg[:60],
                'name': agg, 'createdWhen': initial_state, 'endsWhen': ends,
                'description': sec(adc, 2)[:2000] or f'Агрегат {agg} контекста {d.name}',
                'valueObjects': vos,
                'states': [{'name': s, 'isInitial': s == initial_state, 'isTerminal': s in terminals} for s in states],
                'transitions': [{'from': f0, 'command': c0, 'to': t0} for f0, c0, t0 in tr],
                'commands': cmds, 'events': evs,
                'invariants': madc.parse_invariants(sec(adc, 4)),
                'policies': [{'condition': re.sub(r'^[-*|]\s*', '', l.strip()), 'action': 'По 03-ddd (текст в sourceText)'}
                             for l in sec(adc, 5).splitlines() if l.strip().startswith(('-', '*'))][:10],
                'sourceFields': {'project': 'CreditBank', 'migration.sourceRef': {'repository': 'CreditBank', 'path': f'ContextMap/{d.name}/{art[0].name}', 'sourceKind': 'example'},
                                 'sourceText': {k: sec(adc, n) for k, n in [('2', 2), ('3', 3), ('4', 4), ('5', 5), ('6', 6), ('7', 7)]}}}
        s0, lst0 = call('GET', f'/aggregate-designs/by-design/{did}')
        docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
        existing = docs0[0] if docs0 else None
        if existing and existing.get('status') != 'Deprecated':
            line = f'{d.name:32} EXISTS {existing.get("status")} v{existing.get("version")}'
            aid = existing.get('aggregateDesignId')
            if existing.get('status') == 'Published' and aid:
                s0, r0 = call('POST', f'/aggregate-designs/{aid}/revise', {'expectedVersion': existing['version']})
                line += f' | Revise {s0}'
                if s0 == 200: existing = {'status': 'Draft', 'version': r0.get('version', existing['version'])}
            if existing.get('status') == 'Draft' and aid:
                save = {k: v for k, v in body.items() if k not in ('designId', 'aggregateKey')}
                save['expectedVersion'] = existing['version']
                sd, rd = call('POST', f'/aggregate-designs/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {str((rd or {}).get("reasons"))[:150]}'
                if sd == 200:
                    s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': rd['version']})
                    line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                    if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
            print(line, flush=True); continue
        s1, r1 = call('POST', '/aggregate-designs', body)
        line = f'{d.name:32} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
        if s1 != 200:
            line += f' | {str((r1 or {}).get("reasons"))[:150]}'
            print(line, flush=True); continue
        aid = (r1 or {}).get('aggregateDesignId')
        s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': r1['version']}) if aid else (0, None)
        line += f' | Publish {s2} → {(r2 or {}).get("status")}'
        if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:150]}'
        print(line, flush=True)

if __name__ == '__main__':
    migrate()
