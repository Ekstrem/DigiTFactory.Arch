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

def registry_totals():
    """total (все версии, включая Deprecated) и active по каждому реестру — чтобы «97» не читалось как «97 API»."""
    out = {}
    for artifact, _k, short in ARTIFACTS:
        try:
            page = get(f'/{artifact}?page=1&pageSize=100')
            items = page.get('items') or []
            total = page.get('total')
            active = sum(1 for i in items if i.get('status') != 'Deprecated')
            out[short] = {'total': total, 'active': active}
        except Exception as e:
            out[short] = {'total': None, 'active': None, 'error': type(e).__name__}
    return out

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
    totals = registry_totals()
    print('\nИТОГ по 14 контекстам:', json.dumps(summary, ensure_ascii=False))
    print('РЕЕСТРЫ (total=все версии включая Deprecated; active=не-Deprecated):', json.dumps(totals, ensure_ascii=False))
    if errors:
        print('\nНЕ СМОГ ПОСМОТРЕТЬ (exit 2):')
        for e in errors: print('  ', e)

    out = {'generatedAt': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(timespec='seconds'),
           'method': 'GET by-design по designId из identity-map; активный = max(version) среди не-Deprecated',
           'contexts': len(rows), 'summary': summary, 'registryTotals': totals, 'rows': rows, 'errors': errors,
           'note': 'total — все документы реестра, ВКЛЮЧАЯ Deprecated-версии: каждый revise/deprecate создаёт версию; active — только не-Deprecated. «total» не равно количеству контекстов.'}
    json_path = None
    if '--json' in sys.argv:
        json_path = Path(sys.argv[sys.argv.index('--json') + 1])
        json_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('JSON:', json_path)
    return 2 if errors else 0

if __name__ == '__main__':
    sys.exit(main())
