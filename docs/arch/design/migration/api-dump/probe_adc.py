import json, urllib.request
from pathlib import Path
key = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
hdr = {'X-Gravitee-Api-Key': key, 'Accept': 'application/json'}
host = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
def get(p):
    with urllib.request.urlopen(urllib.request.Request(host + p, headers=hdr), timeout=15) as r: return json.loads(r.read().decode('utf-8'))
bids = {x['name']: x['designId'] for x in get('/bounded-contexts?page=1&pageSize=50')['items']}
for name, label in [('BoundedContextCanvas','BCC'),('AggregateDesignCanvas','ADC'),('CommandApiCanvas','Command'),('QueryApiCanvas','Query'),('MaterializedViewsCanvas','MV')]:
    did = bids.get(name)
    docs = get(f'/aggregate-designs/by-design/{did}')
    if isinstance(docs, dict): docs = [docs]
    print(f'  {label:10} BCC designId={did[:8]} -> ADC by-design docs={len(docs)}')
