"""ADC-канвасы EShop v2 в живой сервис aggregate-designs.

Формат EShop: '### N. Section' на английском; переходы — ASCII-диаграмма 'From ──(Cmd)──▶ To'
с продолжениями '└──(Cmd)──▶ To' (from по колонке); команды/события — таблицы с backtick-именами.
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
ESHOP = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\EShop\v2')

def call(method, path, body=None):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', errors='replace')
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {'raw': raw[:300]}

def sec(text, name):
    m = re.search(r'^###\s*%s[^\n]*\n(.*?)(?=^###\s|^##\s|^#\s|\Z)' % re.escape(name), text, re.S | re.M)
    return m.group(1).strip() if m else ''

def parse_transitions_eshop(text):
    """ASCII-цепочки 'S1 ──(C1)──▶ S2 ──(C2)──▶ S3' (пересекающиеся состояния) +
    продолжения '└──(Cmd)──▶ Target' (from — ближайшее состояние левее └)."""
    out = []
    WORD = r'[A-Za-zА-Яа-я][\w]*'
    for line in text.splitlines():
        # обратные стрелки: 'Active ◀──(Activate)── Inactive' = Inactive → [Activate] → Active
        for m in re.finditer(rf'({WORD})\s*◀──\(([^)]+)\)──\s*({WORD})', line):
            out.append((m.group(3), m.group(2).strip(), m.group(1)))
        pairs = [(m.start(), m.group(1), m.group(2)) for m in re.finditer(rf'({WORD})\s*──\(([^)]+)\)', line)]
        if pairs:
            for i, (pos, st, cmd) in enumerate(pairs):
                if i + 1 < len(pairs):
                    out.append((st, cmd.strip(), pairs[i + 1][1]))
                else:
                    tail = line[pos:]
                    m = re.search(rf'──▶\s*({WORD})', tail)
                    if m: out.append((st, cmd.strip(), m.group(1)))
        # продолжения └/├──(Cmd)──▶ Target (несколько на строке)
        for m in re.finditer(rf'[└├]──\(([^)]+)\)──▶\s*({WORD})', line):
            idx = m.start()
            frm = None
            for pos, st, _cmd in pairs:
                if pos < idx: frm = st
            if frm is None and pairs: frm = pairs[0][1]
            if frm:
                out.append((frm, m.group(1).strip(), m.group(2)))
    return out

def parse_commands_eshop(text):
    """'| `Cmd` | предусловие |'."""
    out = []
    for m in re.finditer(r'^\|\s*`([A-Za-z]\w*)`\s*\|\s*([^|]+?)\s*\|', text, re.M):
        nm, pre = m.group(1), m.group(2).strip()
        out.append({'name': nm, 'inputVo': [], 'description': ('Предусловие: ' + pre) if pre and pre != '—' else 'Команда из EShop v2'})
    return out

def parse_events_eshop(text, cmd_names):
    """'| `Event` | trigger |'; trigger — команда или список с * — берём первую совпадающую с §6."""
    out = []
    for m in re.finditer(r'^\|\s*`([A-Za-z]\w*)`\s*\|\s*([^|]+?)\s*\|', text, re.M):
        ev, trig = m.group(1), re.sub(r'[*`]', '', m.group(2)).strip()
        cmd = None
        for cand in re.split(r'[,\s/]+', trig):
            c = cand.strip()
            if not c: continue
            for cn in cmd_names:
                if cn.lower() == c.lower() or cn.lower().startswith(c.lower()) or c.lower().startswith(cn.lower()):
                    cmd = cn; break
            if cmd: break
        if cmd:
            out.append({'name': ev, 'changedVo': [], 'when': 'После ' + cmd})
    return out

def parse_invariants_eshop(text):
    out = []
    for line in text.splitlines():
        s = re.sub(r'^\s*\d+\.\s*', '', line.strip())
        if re.match(r'^\d+\.', line.strip()) and s:
            out.append({'text': s[:300]})
        elif line.strip().startswith('-'):
            s2 = re.sub(r'[*`]', '', line.strip().lstrip('- ')).strip()
            if s2: out.append({'text': s2[:300]})
    return out[:10]

def migrate():
    for f in sorted(ESHOP.glob('0*.md')):
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        parts = re.split(r'^# Ограниченный контекст:\s*', text, flags=re.M)[1:]
        for part in parts:
            name = part.splitlines()[0].strip()
            adc = part.split('## Aggregate Design Canvas')[-1] if '## Aggregate Design Canvas' in part else part
            if '### 3. State transitions' not in adc and '### 6. Handled commands' not in adc:
                continue
            did = str(uuid.uuid5(uuid.UUID(NS), f'EShop/v2/{name}'))
            tr = parse_transitions_eshop(sec(adc, '3. State transitions'))
            cmds = parse_commands_eshop(sec(adc, '6. Handled commands'))
            evs = parse_events_eshop(sec(adc, '7. Created events'), {c['name'] for c in cmds})
            by_lname = {c['name'].lower(): c['name'] for c in cmds}
            norm_tr = []
            for f0, c0, t0 in tr:
                key = c0.lower().replace(' ', '')
                if key not in by_lname:
                    squashed = None
                    for cn in by_lname:
                        if cn == key: squashed = cn; break
                    if not squashed and len(key) >= 4:
                        cands = [cn for cn in by_lname if cn.startswith(key)]
                        if len(cands) == 1: squashed = cands[0]
                    if not squashed and len(key) >= 4:
                        cands = [cn for cn in by_lname if key.startswith(cn)]
                        if len(cands) == 1: squashed = cands[0]
                    if squashed:
                        c0 = by_lname[squashed]
                    else:
                        first = re.split(r'[\s(]', c0.strip())[0].lower()
                        if first in by_lname: c0 = by_lname[first]
                        else: continue
                else:
                    c0 = by_lname[key]
                norm_tr.append((f0, c0, t0))
            tr = norm_tr
            states = []
            for f0, c0, t0 in tr:
                for s in (f0, t0):
                    if s not in states: states.append(s)
            srcs = {f0 for f0, _, _ in tr}
            terminals = [s for s in states if s not in srcs]
            initial_state = states[0] if states else 'New'
            by_cmd = {c: f0 for f0, c, _ in tr}
            for c in cmds:
                c['initialState'] = by_cmd.get(c['name']) or initial_state
            body = {'designId': did,
                    'aggregateKey': re.sub(r'[^A-Za-z0-9]', '', name)[:60] or name[:60],
                    'name': name, 'createdWhen': initial_state, 'endsWhen': '',
                    'description': sec(adc, '2. Description')[:2000] or f'Агрегат {name} контекста EShop v2',
                    'valueObjects': [{'name': name, 'isRoot': True, 'attributes': []}],
                    'states': [{'name': s, 'isInitial': s == initial_state, 'isTerminal': s in terminals} for s in states],
                    'transitions': [{'from': f0, 'command': c0, 'to': t0} for f0, c0, t0 in tr],
                    'commands': cmds, 'events': evs,
                    'invariants': parse_invariants_eshop(sec(adc, '4. Enforced invariants')),
                    'policies': [],
                    'sourceFields': {'project': 'EShop', 'migration.sourceRef': {'repository': 'EShop', 'path': f'v2/{f.name}', 'sourceKind': 'example'},
                                     'sourceText': {k: sec(adc, k) for k in ['3. State transitions', '4. Enforced invariants', '6. Handled commands', '7. Created events']}}}
            s0, lst0 = call('GET', f'/aggregate-designs/by-design/{did}')
            docs0 = lst0 if isinstance(lst0, list) else ([lst0] if lst0 else [])
            existing = docs0[0] if docs0 else None
            if existing and existing.get('status') != 'Deprecated':
                line = f'{name:24} EXISTS {existing.get("status")} v{existing.get("version")}'
                aid = existing.get('aggregateDesignId')
                if existing.get('status') == 'Published' and aid:
                    s0r, r0 = call('POST', f'/aggregate-designs/{aid}/revise', {'expectedVersion': existing['version']})
                    line += f' | Revise {s0r}'
                    if s0r == 200: existing = {'status': 'Draft', 'version': r0.get('version', existing['version'])}
                if existing.get('status') == 'Draft' and aid:
                    save = {k: v for k, v in body.items() if k not in ('designId', 'aggregateKey')}
                    save['expectedVersion'] = existing['version']
                    sd, rd = call('POST', f'/aggregate-designs/{aid}/draft', save)
                    line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                    if sd != 200: line += f' | {str((rd or {}).get("reasons"))[:140]}'
                    if sd == 200:
                        s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': rd['version']})
                        line += f' | Publish {s2} → {(r2 or {}).get("status")}'
                        if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:140]}'
                print(line, flush=True); continue
            s1, r1 = call('POST', '/aggregate-designs', body)
            line = f'{name:24} Start {s1} → {(r1 or {}).get("status")} v{(r1 or {}).get("version")}'
            if s1 != 200:
                line += f' | {str((r1 or {}).get("reasons"))[:140]}'
                print(line, flush=True); continue
            aid = (r1 or {}).get('aggregateDesignId')
            s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedVersion': r1['version']}) if aid else (0, None)
            line += f' | Publish {s2} → {(r2 or {}).get("status")}'
            if s2 != 200: line += f' | {str((r2 or {}).get("reasons"))[:140]}'
            print(line, flush=True)

if __name__ == '__main__':
    migrate()
