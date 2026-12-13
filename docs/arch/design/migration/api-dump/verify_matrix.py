"""Матрица миграции по всем пяти артефактам для 14 DTF-контекстов.

Только чтение: GET by-design по designId из identity-map, активный (не Deprecated) документ
с максимальной версией. Печатает таблицу и JSON-артефакт; exit 0 всегда (это срез, не гейт),
exit 2 — если какой-то by-design недоступен (не смог посмотреть).

Запуск: python migrate/verify_matrix.py [--json PATH]
"""
import json, sys, urllib.request, urllib.error
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json'}
IDM = Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\identity-map.json')
ARTIFACTS = [('bounded-contexts', 'designId', 'bcc'),
             ('aggregate-designs', 'designId', 'adc'),
             ('command-apis', 'designId', 'cmd'),
             ('query-apis', 'designId', 'qry'),
             ('materialized-views', 'designId', 'mv')]

def get(path):
    with urllib.request.urlopen(urllib.request.Request(HOST + path, headers=HDR), timeout=25) as r:
        return json.loads(r.read().decode('utf-8'))

def active_doc(artifact, design_id):
    try:
        docs = get(f'/{artifact}/by-design/{design_id}')
    except urllib.error.HTTPError as e:
        if e.code == 404: return None, '404'
        return None, f'HTTP {e.code}'
    if isinstance(docs, dict): docs = [docs]
    live = [d for d in docs if d and d.get('status') != 'Deprecated']
    if not live: return None, 'deprecated-only' if docs else 'empty'
    return max(live, key=lambda d: d.get('version') or 0), None

def list_all(artifact):
    """Все документы реестра с пагинацией до total (pageSize<=100 — лимит сервиса)."""
    items, page, total = [], 1, None
    while True:
        data = get(f'/{artifact}?page={page}&pageSize=100')
        chunk = data.get('items') or []
        total = data.get('total') or total
        items.extend(chunk)
        if not chunk or (total is not None and len(items) >= total): break
        page += 1
    if total is not None and len(items) < total:
        raise RuntimeError(f'неполный список: получено {len(items)} из total={total} (пагинация не доехала)')
    return items, total

def registry_totals():
    """total (все версии, включая Deprecated) и active по каждому реестру — чтобы «97» не читалось как «97 API»."""
    out = {}
    for artifact, _k, short in ARTIFACTS:
        try:
            items, total = list_all(artifact)
            live = [i for i in items if i.get('status') != 'Deprecated']
            fixtures = 0
            for i in live:
                try:
                    doc = get(f'/{artifact}/by-design/{i.get("designId")}')
                    doc = (doc if isinstance(doc, list) else [doc])[0]
                    sf = doc.get('sourceFields') or {}
                    if any(str(k).startswith('probe.') for k in sf): fixtures += 1
                except Exception:
                    pass
            out[short] = {'total': total, 'active': len(live),
                          'activeProducts': len(live) - fixtures, 'activeFixtures': fixtures}
        except Exception as e:
            out[short] = {'total': None, 'active': None, 'error': type(e).__name__}
    return out

def showcase_groups():
    """Эталонная подпись витрины: группы по project из реестра BCC — {project: {total, active}}.
    Браузерный прибор (@FE/@TE) сверяет data-group-count/data-registry-total с этим срезом."""
    try:
        items, total = list_all('bounded-contexts')
    except Exception as e:
        return {'error': type(e).__name__}
    groups = {}
    for i in items:
        proj = i.get('project') or '—'
        g = groups.setdefault(proj, {'total': 0, 'active': 0, 'products': 0, 'fixtures': 0})
        g['total'] += 1
        if i.get('status') != 'Deprecated':
            g['active'] += 1
            try:
                doc = get(f'/bounded-contexts/by-design/{i.get("designId")}')
                doc = (doc if isinstance(doc, list) else [doc])[0]
                sf = doc.get('sourceFields') or {}
                if any(str(k).startswith('probe.') for k in sf): g['fixtures'] += 1
                else: g['products'] += 1
            except Exception:
                g['products'] += 1
    return {'groups': groups,
            'totals': {'total': total, 'active': sum(g['active'] for g in groups.values())},
            'note': 'подпись витрины = «N (активных M)»; группы считают ВСЕ документы, active — не-Deprecated'}

def main():
    idm = json.loads(IDM.read_text(encoding='utf-8-sig'))
    refs = [i for i in idm['identities'] if i['sourceRef'].startswith(('XDiary/', 'Chat/'))]
    rows, errors = [], []
    for ident in refs:
        row = {'context': ident['sourceRef'].split('/')[-1], 'designId': ident['designId']}
        for artifact, _k, short in ARTIFACTS:
            doc, err = active_doc(artifact, ident['designId'])
            if err and err not in ('404', 'empty', 'deprecated-only'):
                errors.append(f"{ident['sourceRef']} / {artifact}: {err}")
            row[short] = {'status': doc.get('status') if doc else None,
                          'version': doc.get('version') if doc else None}
            if artifact == 'command-apis' and doc:
                row[short].update({'uriName': doc.get('uriName'),
                                   'noEndpointsReason': bool(doc.get('noEndpointsReason')),
                                   'endpoints': len(doc.get('endpoints') or [])})
        rows.append(row)

    print(f"{'контекст':24} {'BCC':10} {'ADC':10} {'CMD':10} {'QRY':10} {'MV':10}  uri/eps")
    for r in rows:
        cells = [f"{(r[s]['status'] or '—')[:9]:9}" for _a, _k, s in ARTIFACTS]
        c = r['cmd']
        extra = f"uri={c.get('uriName') or '—'} eps={c.get('endpoints', 0)} reason={'да' if c.get('noEndpointsReason') else '—'}"
        print(f"{r['context'][:24]:24} {' '.join(cells)}  {extra}")

    def count(short, status):
        return sum(1 for r in rows if r[short]['status'] == status)
    summary = {s: {'Published': count(s, 'Published'), 'Draft': count(s, 'Draft')} for _a, _k, s in ARTIFACTS}
    try:
        totals = registry_totals()
    except RuntimeError as e:
        print('НЕ МОГУ ПОСМОТРЕТЬ (exit 2):', e)
        return 2
    showcase = showcase_groups()
    print('\nИТОГ по 14 контекстам:', json.dumps(summary, ensure_ascii=False))
    print('РЕЕСТРЫ (total=все версии включая Deprecated; active=не-Deprecated):', json.dumps(totals, ensure_ascii=False))
    if 'groups' in showcase:
        print('ВИТРИНА (формат @LM: total (активных A: P продуктов + K фикстур)):',
              ' | '.join(f"{k} {v['total']} (активных {v['active']}: {v['products']} продуктов + {v['fixtures']} фикстур)"
                         for k, v in sorted(showcase['groups'].items())))
    if errors:
        print('\nНЕ СМОГ ПОСМОТРЕТЬ (exit 2):')
        for e in errors: print('  ', e)

    out = {'generatedAt': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(timespec='seconds'),
           'method': 'GET by-design по designId из identity-map; активный = max(version) среди не-Deprecated',
           'contexts': len(rows), 'summary': summary, 'registryTotals': totals, 'showcase': showcase, 'rows': rows, 'errors': errors,
           'note': 'total — все документы реестра, ВКЛЮЧАЯ Deprecated-версии: каждый revise/deprecate создаёт версию; active — только не-Deprecated. «total» не равно количеству контекстов.'}
    json_path = None
    if '--json' in sys.argv:
        json_path = Path(sys.argv[sys.argv.index('--json') + 1])
        json_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('JSON:', json_path)
    return 2 if errors else 0

if __name__ == '__main__':
    sys.exit(main())
