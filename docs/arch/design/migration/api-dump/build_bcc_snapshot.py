"""Сборка снимка реестра BCC из живого реестра (read-only) — ADR-005-форма.

Элемент: id, designId, name, purpose, classification, role, status, modelEdition, revision,
inbound, outbound, language, decisions, assumptions, relationships, sourceFields, updatedAt,
project, subdomain, verification.
Поля `version` больше нет (ADR-005: оси документа — modelEdition/revision); именно из-за этого
DMA-валидатор отклонял свежий снимок, держа 21 запись от 10.12.

Запуск: python build_bcc_snapshot.py [--out <path>]
"""
import json, sys, time, urllib.request
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json'}
OUT = Path(r'C:\Users\About\Documents\DTF\Loop-ar\docs\arch\design\migration\snapshot\bcc-registry.snapshot.json')
FIELDS = ['id', 'designId', 'name', 'purpose', 'classification', 'role', 'status', 'modelEdition', 'revision',
          'inbound', 'outbound', 'language', 'decisions', 'assumptions', 'relationships', 'sourceFields',
          'updatedAt', 'project', 'subdomain', 'verification']

def get(path):
    for a in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(HOST + path, headers=HDR), timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            time.sleep(2)
    raise RuntimeError(path)

def main(out=OUT):
    items, page = [], 1
    while True:
        d = get(f'/bounded-contexts?page={page}&pageSize=100')
        chunk = d.get('items') or []
        items += chunk
        if len(items) >= (d.get('total') or 0) or not chunk:
            break
        page += 1
    active = [i for i in items if i.get('status') != 'Deprecated']
    rows = []
    for i in active:
        det = get(f'/bounded-contexts/by-design/{i["designId"]}')
        det = (det if isinstance(det, list) else [det])[0]
        row = {k: det.get(k) for k in FIELDS if k in det}
        row['project'] = det.get('project') or (det.get('sourceFields') or {}).get('project')
        rows.append(row)
    rows.sort(key=lambda x: (str(x.get('project')), str(x.get('name'))))
    payload = {
        'source': 'live registry /api/v1/bounded-contexts (read-only)',
        'fetchedAt': time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()),
        'count': len(rows),
        'liveTotal': len(items),
        'excludedProbeDocuments': 0,
        'fetchErrors': 0,
        'note': 'ADR-005-форма: осей version нет, есть modelEdition/revision; project заполнен у всех.',
        'items': rows,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    from collections import Counter
    print('items:', len(rows), '| projects:', dict(Counter(x.get('project') or '—' for x in rows)))
    print('с project:', sum(1 for x in rows if x.get('project')), '| без version:', all('version' not in x for x in rows))
    print('out:', out)

if __name__ == '__main__':
    main(Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else OUT)
