"""Миграция ADC-канвасов из 03-ddd (снимок) в живой сервис aggregate-designs.

Владелец 17:44: миграция данных — работа архитектора через API.
Правила: designId по identity-map; targetStatus из манифеста; verification не подставляется;
sourceText секций сохраняется в sourceFields (правило «свободный текст → source*», решение @EX 12-09).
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

def _norm_name(raw):
    """'**Addressee (VO)**' / '`Message` / 'Message (AR)' → 'Addressee'/'Message'; флаг root по (AR)."""
    s = re.sub(r"[*`]", "", raw).strip()
    root = bool(re.search(r"\((AR|Aggregate Root|корень)\)", raw, re.I))
    s = re.sub(r"\s*\((AR|VO|Aggregate Root|корень)\)\s*$", "", s, flags=re.I).strip()
    return s, root

def _norm_state(raw):
    """'`Sent`' / 'Read (по получателю)' / '— (создание)' / '—' → state или None."""
    s = re.sub(r"[`*]", "", raw).strip()
    if not s or s in ("—", "-"): return None
    if re.match(r"^—", raw.strip()) or "создани" in raw: return "New"
    s = re.split(r"[\s(]", s)[0]
    if not re.match(r"^[A-ZА-Я][A-Za-zА-Яа-я0-9_]*$", s): return None
    return s

def _tables(text):
    """Разбить текст на таблицы: список (header_cells, rows[]), rows — списки ячеек."""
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


def parse_invariants(text):
    """Таблица '| # | Инвариант | Проверка |' → [{'text'}]; заголовок/разделитель пропускаются,
    берётся колонка «Инвариант» (или единственная содержательная)."""
    out = []
    for header, rows in _tables(text):
        h = [c.lower() for c in header]
        try:
            col = next(i for i, c in enumerate(h) if 'инвариант' in c)
        except StopIteration:
            col = 0
        for r in rows:
            if col >= len(r): continue
            cell = re.sub(r"[*`]", "", r[col]).strip()
            if not cell or cell.lower() in ('#', 'инвариант'): continue
            out.append({'text': cell})
    if not out:
        for l in text.splitlines():
            s = re.sub(r'^[-*]\s*', '', l.strip())
            if l.strip().startswith(('-', '*')) and s: out.append({'text': s})
    return out[:10]

def parse_vos(desc, root_name):
    """Форма A: '| VO Name (AR|VO) | `attr` | type | card | oblig |' — по VO.
    Форма B: '| `attr` | type | card | oblig |' — все атрибуты корня.
    Прочие таблицы (operationId-маппинги, проекции) игнорируются."""
    vos, order = {}, []
    for header, rows in _tables(desc):
        h = ' '.join(header).lower()
        is_named = 'entity' in h or ('vo' in h and 'name' in h) or ('имя' in h and 'атрибут' in h)
        is_flat = 'атрибут' in h and ('тип' in h) and not is_named and 'operationid' not in h
        if not (is_named or is_flat): continue
        for r in rows:
            if is_named:
                if len(r) < 5: continue
                raw_name, attr, typ, card, oblig = r[0], r[1], r[2], r[3], r[4]
                nm, root = _norm_name(raw_name)
                if not nm or nm.lower() in ('entity/vo name', 'имя'): continue
            else:
                if len(r) < 4: continue
                raw_name, attr, typ, card, oblig = root_name, r[0], r[1], r[2], r[3]
                nm, root = root_name, True
            attr = re.sub(r"[*`]", "", attr).strip()
            typ = re.sub(r"[*`]", "", typ).strip()
            card = card.strip() or '1'
            if not attr or not typ or not re.match(r'^[\w\[\]{}<>,. ]+$', attr): continue
            if nm not in vos:
                vos[nm] = {"name": nm, "isRoot": root, "attributes": []}; order.append(nm)
            vos[nm]["isRoot"] = vos[nm]["isRoot"] or root
            vos[nm]["attributes"].append({"name": attr, "type": typ, "required": oblig.strip().startswith("да") or oblig.strip().startswith("**да"), "cardinality": card})
    if not vos:
        for m in re.finditer(r"^\s*-\s*\*\*([A-Z]\w+)\*\*\s*:?\s*(.*)$", desc, re.M):
            nm = m.group(1).strip(); root = nm == root_name
            props = re.sub(r"[*`]", "", m.group(2)).strip()
            vo = {"name": nm, "isRoot": root, "attributes": []}
            if props: vo["sourceProps"] = props
            vos[nm] = vo; order.append(nm)
    out = [vos[n] for n in order]
    if out and not any(v["isRoot"] for v in out): out[0]["isRoot"] = True
    return out or [{"name": root_name, "isRoot": True, "attributes": []}]


def parse_ends_when(name_sec):
    """§1 'Завершается когда:' → текст; '—', 'нет', 'не удаляется' → '' (вечный агрегат)."""
    m = re.search(r"Завершается когда:?\*\*\s*(.+)", name_sec)
    if not m: return ''
    txt = re.sub(r"[*`]", "", m.group(1)).strip().rstrip('.')
    low = txt.lower()
    if txt in ('—', '-', '') or 'не удаляется' in low or re.search(r"\bнет\b", low): return ''
    return txt[:200]

def parse_transitions(text):
    """Таблица '| `Cmd` | Из | В |' + стрелки 'From → [Cmd] → To'."""
    out = []
    for m in re.finditer(r"^\|\s*`?([A-Za-z]\w*)`?\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", text, re.M):
        cmd, frm, to = [g.strip() for g in m.groups()]
        if cmd.lower() in ("переход", "метод", "команда"): continue
        f = _norm_state(frm); t = _norm_state(to)
        if t is None: continue
        out.append((f or "New", cmd, t))
    for m in re.finditer(r"^\s*(.+?)\s*→\s*\[([^\]]+)\]\s*→\s*(.+?)\s*$", text, re.M):
        f = _norm_state(m.group(1)) or "New"; t = _norm_state(m.group(3))
        if t: out.append((f, m.group(2).strip(), t))
    return out

def parse_commands(text):
    """Таблица '| `Cmd(args)` | назначение |'."""
    out = []
    for m in re.finditer(r"^\|\s*`?([A-Za-z]\w*)\s*\(([^)]*)\)`?\s*\|\s*([^|]+?)\s*\|", text, re.M):
        nm, args, desc = [g.strip() for g in m.groups()]
        if nm.lower() in ("метод", "команда"): continue
        out.append({"name": nm, "inputVo": [], "description": re.sub(r"[*`]", "", desc) or ("Параметры: " + args if args else "Команда из 03-ddd")})
    return out

def parse_events(text):
    """| Метод | Событие | → [{name, changedVo:[], when}]; пропускаем заголовки/мусор."""
    out = []
    for m in re.finditer(r'^\|\s*`?([\w]+)`?\s*\|\s*`?([\w]+)`?\s*\|', text, re.M):
        cmd, ev = m.group(1).strip(), m.group(2).strip()
        if cmd.lower() in ('метод', 'method') or ev.lower() in ('событие', 'event', 'uuid', 'id'): continue
        out.append({'name': ev, 'changedVo': [], 'when': 'После ' + cmd})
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
        # inputVo: ТОЛЬКО объявленные VO; свободный текст остаётся в sourceText (правило «как есть», решение владельца 12-10)
        for c in cmds:
            c['inputVo'] = [v for v in c['inputVo'] if v.lower() in vo_names]
        # «(нет)» — не имя state: заменяем на 'New' (канонический initial), текст сохранён в sourceText
        tr = [('New' if f == '(нет)' else f, c, t) for f, c, t in tr]
        # переходы: только с командой из §6; нормализация имени: strip args/(суффикс)
        by_lname = {c['name'].lower(): c['name'] for c in cmds}
        norm_tr = []
        for f, c, t in tr:
            # 'Rename / UpdateProfile' — по одному переходу на каждую команду
            variants = [c] + [v.strip() for v in c.split('/') if v.strip() and v.strip() != c]
            for cand in variants:
                key = cand.lower()
                if key not in by_lname:
                    first = re.split(r"[\s(]", cand.strip())[0].lower()
                    if first in by_lname: cand = by_lname[first]
                    else: continue
                else:
                    cand = by_lname[key]
                norm_tr.append((f, cand, t))
        # slash-варианты: добавляем ВСЕ совпавшие, не только первую
        tr = []
        for f, c, t in norm_tr:
            tr.append((f, c, t))
        # второй проход: для slash-строк добавить остальные совпадения
        extra = []
        for f, c, t in norm_tr:
            pass
        tr = norm_tr
        # states: все уникальные
        states = []
        for f, c, t in tr:
            for s in (f, t):
                if s not in states: states.append(s)
        # terminal: state без исходящих переходов
        srcs = {f for f, _, _ in tr}
        terminals = [s for s in states if s not in srcs]
        # commands initialState: state ДО команды; fallback — initial state документа
        initial_state = 'New' if 'New' in states else (states[0] if states else 'New')
        by_cmd = {c: f for f, c, _ in tr}
        for c in cmds:
            c['initialState'] = by_cmd.get(c['name']) or initial_state
        created = states[0] if states else 'New'
        ends = parse_ends_when(sec(a, '1.'))
        body = {
            'designId': did,
            'aggregateKey': (a.get('aggregateKey') or re.sub(r'[^A-Za-z0-9]', '', agg))[:60] or agg[:60],
            'name': agg,
            'createdWhen': created,
            'endsWhen': ends,
            'description': sec(a, '2.')[:2000] or ('Агрегат ' + agg + ' контекста ' + ctx + ' (из 03-ddd)'),
            'valueObjects': vos,
            'states': [{'name': s, 'isInitial': s == initial_state, 'isTerminal': s in terminals} for s in states],
            'transitions': [{'from': f, 'command': c, 'to': t} for f, c, t in tr],
            'commands': cmds,
            'events': evs,
            'invariants': parse_invariants(sec(a, '4.')),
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
            if existing.get('status') == 'Published' and aid:
                s0, r0 = call('POST', f'/aggregate-designs/{aid}/revise', {'expectedRevision': existing.get('revision')})
                line += f' | Revise {s0}'
                if s0 == 200: existing = {'status': 'Draft', 'version': r0.get('version', existing.get('revision'))}
            if existing.get('status') == 'Draft' and aid:
                # обновляем контент свежим парсом (SaveDraft), затем Publish
                save = {k: v for k, v in body.items() if k not in ('designId', 'aggregateKey')}
                save['expectedRevision'] = existing.get('revision')
                sd, rd = call('POST', f'/aggregate-designs/{aid}/draft', save)
                line += f' | SaveDraft {sd} → v{(rd or {}).get("version")}'
                if sd != 200: line += f' | {(rd or {}).get("reasons")}'
                if target == 'Published' and sd == 200:
                    s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedRevision': rd.get('revision')})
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
            s2, r2 = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedRevision': r1.get('revision')})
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
