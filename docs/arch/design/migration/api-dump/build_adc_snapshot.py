"""Сборка снимка агрегатов ADC из живого реестра (read-only) — формат совместим с DMA snapshot.

Каждый элемент: repository, contextDir, contextName, aggregateName, profile, sectionNames, sourceText
+ НОВЫЕ поля `project` (обязательно для витрины) и `designId` (для live-связки).
sourceText собирается из структурированного ADC-документа (states/transitions/commands/events/invariants/policies)
в те же 10 секций, которые читает `agg-from-snapshot.js`.

Запуск: python build_adc_snapshot.py [--out <path>]
"""
import json, sys, time, urllib.request
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json'}
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
OUT = Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\snapshot\adc-aggregates.snapshot.json')

SECTIONS = ['1. Name (Имя)', '2. Description (Описание)', '3. State Transitions', '4. Enforced Invariants',
            '5. Corrective Policies', '6. Handled Commands', '7. Created Events', '8. Throughput', '9. Size',
            'Статус реализации']

def get(path):
    for a in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(HOST + path, headers=HDR), timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            time.sleep(2)
    raise RuntimeError(path)

def rows(art):
    items, page = [], 1
    while True:
        d = get(f'/{art}?page={page}&pageSize=100')
        chunk = d.get('items') or []
        items += chunk
        if len(items) >= (d.get('total') or 0) or not chunk:
            break
        page += 1
    return items

def render(doc):
    lines = []
    lines.append(f'## {SECTIONS[0]}\n{doc.get("name") or ""}')
    lines.append(f'## {SECTIONS[1]}\n{doc.get("description") or ""}')
    st = doc.get('states') or []
    tr = doc.get('transitions') or []
    lines.append(f'## {SECTIONS[2]}\n' + '\n'.join(
        f'- `{t.get("from")}` --{t.get("command")}--> `{t.get("to")}`' for t in tr))
    inv = doc.get('invariants') or []
    lines.append(f'## {SECTIONS[3]}\n' + '\n'.join(f'- {i.get("text")}' for i in inv))
    pol = doc.get('policies') or []
    lines.append(f'## {SECTIONS[4]}\n' + '\n'.join(
        f'- {p.get("condition")} -> {p.get("action")}' for p in pol) or '- (не заданы)')
    cmds = doc.get('commands') or []
    lines.append(f'## {SECTIONS[5]}\n' + '\n'.join(
        f'- `{c.get("name")}` (вход: {", ".join(c.get("inputVo") or []) or "—"}; из `{c.get("initialState") or "—"}`): {c.get("description") or ""}'
        for c in cmds))
    evs = doc.get('events') or []
    lines.append(f'## {SECTIONS[6]}\n' + '\n'.join(
        f'- `{e.get("name")}` (меняет: {", ".join(e.get("changedVo") or []) or "—"}): {e.get("when") or ""}' for e in evs))
    lines.append(f'## {SECTIONS[7]}\n{json.dumps(doc.get("tps"), ensure_ascii=False) if doc.get("tps") else "—"}')
    lines.append(f'## {SECTIONS[8]}\n' + json.dumps({k: doc.get(k) for k in ("eventsPerLife", "lifetime", "snapshots") if doc.get(k)}, ensure_ascii=False))
    lines.append(f'## {SECTIONS[9]}\n- статус документа: {doc.get("status")}\n- modelEdition: {doc.get("modelEdition")}, revision: {doc.get("revision")}')
    return '\n\n'.join(lines)

DTF_CONTEXT = {
    'bounded-context-canvas': 'BoundedContextCanvas',
    'aggregate-design-canvas': 'AggregateDesignCanvas',
    'command-api-canvas': 'CommandApiCanvas',
    'query-api-canvas': 'QueryApiCanvas',
    'materialized-views-canvas': 'MaterializedViewsCanvas',
}


def main(out=OUT):
    active = [i for i in rows('aggregate-designs') if i.get('status') != 'Deprecated']
    items = []
    for i in active:
        doc = get(f'/aggregate-designs/by-design/{i["designId"]}')
        doc = (doc if isinstance(doc, list) else [doc])[0]
        sf = doc.get('sourceFields') or {}
        project = sf.get('project')
        repo = (sf.get('sourceRef') or {}).get('repository') or project or 'unknown'
        path_hint = str((sf.get('sourceRef') or {}).get('path') or '')
        ctx_name = doc.get('contextName') or doc.get('name')
        if project == 'DTF':
            slug = path_hint.rsplit('/', 1)[-1]
            ctx_name = DTF_CONTEXT.get(slug, ctx_name)
        items.append({
            'repository': repo,
            'contextDir': path_hint,
            'contextName': ctx_name,
            'aggregateName': doc.get('name'),
            'profile': None,
            'sectionNames': SECTIONS,
            'sourceText': render(doc),
            'project': project,
            'designId': doc.get('designId'),
        })
    items.sort(key=lambda x: (str(x.get('project')), str(x.get('contextName'))))
    payload = {
        'artifact': 'adc-aggregates',
        'source': 'live registry /api/v1/aggregate-designs (read-only)',
        'fetchedAt': time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()),
        'note': 'Снимок агрегатов: 50 активных документов, включая 5 агрегатов-канвасов DTF; project в каждом элементе.',
        'count': len(items),
        'items': items,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    from collections import Counter
    print('items:', len(items), '| projects:', dict(Counter(x.get('project') or '—' for x in items)))
    dtf = [x['contextName'] for x in items if x.get('project') == 'DTF']
    print('DTF:', dtf)
    print('out:', out)

if __name__ == '__main__':
    main(Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else OUT)
