"""Загрузка доменов CreditBank и EShop в живой реестр BCC (поручение владельца 2026-12-12).

designId = uuid5(NS, '<Project>/<path>'); project = CreditBank / EShop; verification не подставляется;
исходные секции — в sourceFields.sourceText (правило «как есть», решение владельца 12-10).
"""
import json, re, sys, urllib.request, urllib.error, uuid
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
BANK = Path(r'C:\Users\About\Documents\Obsidian\DigiTFactory\Examples\CreditBank\ContextMap')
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

def sec_ru(text, n):
    m = re.search(r'^##\s*%d\.[^\n]*\n(.*?)(?=^##\s|\Z)' % n, text, re.S | re.M)
    return m.group(1).strip() if m else ''

def sec_en(text, name):
    m = re.search(r'^###\s*%s[^\n]*\n(.*?)(?=^###\s|^##\s|^#\s|\Z)' % re.escape(name), text, re.S | re.M)
    return m.group(1).strip() if m else ''

def rows(text):
    out = []
    for line in text.splitlines():
        if line.strip().startswith('|') and '---' not in line:
            cells = [re.sub(r'[*`]', '', c).strip() for c in line.strip().strip('|').split('|')]
            out.append(cells)
    return out[1:] if len(out) > 1 else []

def comm_pairs(text, who_key):
    """Таблица коммуникации → [{who/whom, what, format}]"""
    out = []
    for r in rows(text):
        if len(r) >= 3 and r[0] and r[0].lower() not in ('кто вызывает', 'кому отправляет', 'from', 'to', 'who'):
            out.append({who_key: r[0][:160], 'what': (r[1] or '—')[:240], 'format': (r[2] or '—')[:80]})
    return out

def terms(text):
    out = []
    for r in rows(text):
        if len(r) >= 2 and r[0] and r[0].lower() not in ('термин', 'term'):
            out.append({'term': r[0][:80], 'definition': (r[1] or '—')[:300]})
    if not out:
        for m in re.finditer(r'^\s*-\s*\*\*([^*]+)\*\*\s*(?:\([^)]*\))?\s*[—:–-]\s*(.+)$', text, re.M):
            out.append({'term': m.group(1).strip()[:80], 'definition': re.sub(r'[*`]', '', m.group(2)).strip()[:300]})
    return out

def texts(text, col=0):
    out = []
    for r in rows(text):
        if len(r) > col and r[col] and r[col].lower() not in ('решение', 'предположение', 'decision', 'assumption'):
            out.append({'text': r[col][:300]})
    if not out:
        for line in text.splitlines():
            s = re.sub(r'^\s*-\s*', '', line.strip())
            s = re.sub(r'[*`]', '', s).strip()
            if line.strip().startswith('-') and s:
                out.append({'text': s[:300]})
    return out

PATTERNS = [('customer-supplier', 'CustomerSupplier'), ('customersupplier', 'CustomerSupplier'),
            ('partnership', 'Partnership'), ('conformist', 'Conformist'),
            ('shared kernel', 'SharedKernel'), ('sharedkernel', 'SharedKernel'),
            ('anticorruption', 'AnticorruptionLayer'), ('acl', 'AnticorruptionLayer'),
            ('ohs', 'OpenHostService'), ('open host', 'OpenHostService'), ('openhostservice', 'OpenHostService'),
            ('publishedlanguage', 'PublishedLanguage'), ('pl', 'PublishedLanguage'),
            ('separate ways', 'SeparateWays'), ('separateway', 'SeparateWays')]
def map_pattern(raw):
    low = raw.lower()
    for k, v in PATTERNS:
        if k in low: return v
    return 'CustomerSupplier'

def rels(text):
    """Таблица '| Контекст | Тип интеграции | Направление |' — паттерн из второй колонки."""
    out = []
    for r in rows(text):
        if len(r) >= 2 and r[0] and r[0].lower() not in ('контекст', 'context', 'target'):
            pat = r[1] if len(r) > 1 else ''
            out.append({'targetContext': r[0][:120], 'pattern': map_pattern(pat)})
    return out

def classification_of(text, ru=True):
    m = re.search(r'\[x\]\s*(\w+)', text, re.I) if ru else None
    if m: return m.group(1)
    m = re.search(r'Domain:\*\*\s*(\w+)', text)
    if m: return m.group(1)
    m = re.search(r'\*\*(Core|Supporting|Generic)\*\*', text)
    return m.group(1) if m else 'Supporting'

def import_bcc(design_id, name, purpose, classification, role, inbound, outbound, language, decisions, assumptions, relationships, sf):
    body = {'designId': design_id, 'name': name[:120], 'purpose': purpose[:400] or name,
            'classification': classification, 'role': role,
            'inbound': inbound, 'outbound': outbound, 'language': language,
            'decisions': decisions or [{'text': 'Контекст загружен из примеров DigiTFactory'}],
            'assumptions': assumptions or [{'text': 'Пример-домен для стенда DTF'}],
            'relationships': relationships,
            'sourceFields': sf}
    s1, r1 = call('POST', '/bounded-contexts', body)
    if s1 == 409:
        s0, d0 = call('GET', f'/bounded-contexts/by-design/{design_id}')
        d = (d0 if isinstance(d0, list) else [d0])[0]
        if d.get('status') == 'Draft':
            # обновляем контент (SaveDraft), затем Publish
            save = {k: v for k, v in body.items() if k != 'designId'}
            save['expectedVersion'] = d['version']
            sd, rd = call('POST', f'/bounded-contexts/{design_id}/draft', save)
            if sd != 200:
                return ('EXISTS-DRAFT-SAVE-FAIL', sd, None, (rd or {}).get('reasons'))
            s2, r2 = call('POST', f'/bounded-contexts/{design_id}/publish', {'expectedVersion': rd['version']})
            if s2 == 200:
                return ('Published', 'Published', r2.get('version'), None)
            return ('Draft', 'Draft', rd['version'], (r2 or {}).get('reasons'))
        return ('EXISTS', d.get('status'), d.get('version'), None)
    if s1 != 200:
        return ('FAIL-START', s1, None, (r1 or {}).get('reasons'))
    s2, r2 = call('POST', f'/bounded-contexts/{design_id}/publish', {'expectedVersion': r1['version']})
    if s2 == 200:
        return ('Published', 'Published', r2.get('version'), None)
    return ('Draft', 'Draft', r1['version'], (r2 or {}).get('reasons'))

def migrate_bank():
    for d in sorted(BANK.iterdir()):
        if not d.is_dir() or not d.name.startswith('BC-'): continue
        md = [f for f in d.glob('BC-*.md') if 'artifacts' not in f.name]
        if not md: continue
        text = md[0].read_text(encoding='utf-8-sig', errors='replace')
        name = re.sub(r'^#\s*Bounded Context Canvas:\s*', '', text.splitlines()[0]).strip() or d.name
        did = str(uuid.uuid5(uuid.UUID(NS), f'CreditBank/ContextMap/{d.name}'))
        sf = {'project': 'CreditBank', 'migration.sourceRef': {'repository': 'CreditBank', 'path': f'ContextMap/{d.name}/{md[0].name}', 'sourceKind': 'example'},
              'sourceText': {k: sec_ru(text, n) for k, n in [('inbound', 5), ('outbound', 6), ('language', 7), ('decisions', 8), ('assumptions', 9), ('relationships', 10)]}}
        res = import_bcc(did, name, sec_ru(text, 2).split('\n')[0], classification_of(sec_ru(text, 3)), 'Execution',
                         comm_pairs(sec_ru(text, 5), 'who'), comm_pairs(sec_ru(text, 6), 'whom'),
                         terms(sec_ru(text, 7)), texts(sec_ru(text, 8)), texts(sec_ru(text, 9)), rels(sec_ru(text, 10)), sf)
        print(f'BANK {d.name:32} {res[0]} {res[1]} v{res[2]}', (res[3] or '')[:120], flush=True)

def migrate_eshop():
    for f in sorted(ESHOP.glob('0*.md')):
        text = f.read_text(encoding='utf-8-sig', errors='replace')
        parts = re.split(r'^# Ограниченный контекст:\s*', text, flags=re.M)[1:]
        for part in parts:
            name = part.splitlines()[0].strip()
            did = str(uuid.uuid5(uuid.UUID(NS), f'EShop/v2/{name}'))
            bcc = part.split('## Aggregate Design Canvas')[0]
            purpose = sec_en(bcc, 'Description').split('\n')[0]
            cls = classification_of(bcc, ru=False)
            role = 'Gateway' if re.search(r'интеграц|gateway|шлюз', purpose, re.I) else 'Execution'
            sf = {'project': 'EShop', 'migration.sourceRef': {'repository': 'EShop', 'path': f'v2/{f.name}', 'sourceKind': 'example'},
                  'sourceText': {'language': sec_en(bcc, 'Ubiquitous Language'), 'inbound': sec_en(bcc, 'Inbound Communication'), 'outbound': sec_en(bcc, 'Outbound Communication')}}
            res = import_bcc(did, name, purpose, cls, role,
                             comm_pairs(sec_en(bcc, 'Inbound Communication'), 'who'),
                             comm_pairs(sec_en(bcc, 'Outbound Communication'), 'whom'),
                             terms(sec_en(bcc, 'Ubiquitous Language')),
                             texts(sec_en(bcc, 'Business Decisions')) or [{'text': 'Контекст загружен из примеров DigiTFactory (EShop v2)'}],
                             texts(sec_en(bcc, 'Assumptions')) or [{'text': 'Пример-домен для стенда DTF'}],
                             rels(sec_en(bcc, 'Relationships')) or [{'targetContext': 'EShop', 'pattern': 'CustomerSupplier'}],
                             sf)
            print(f'ESHOP {name:30} {res[0]} {res[1]} v{res[2]}', (res[3] or '')[:120], flush=True)

if __name__ == '__main__':
    migrate_bank()
    migrate_eshop()
