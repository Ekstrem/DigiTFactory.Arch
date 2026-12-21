"""Описание пяти канвасов DTF как агрегатов (ADC) — на основе реального интерфейса сервисов.

Создаёт/обновляет пять Aggregate Design Canvas документов проекта DTF: BoundedContextCanvas,
AggregateDesignCanvas, CommandApiCanvas, QueryApiCanvas, MaterializedViewsCanvas.
Жизненный цикл взят из фактического контракта сервисов: Start → SaveDraft → Publish → Revise → Deprecate.

Запуск: python dtf_adc.py [--dry]
"""
import json, sys, time, uuid, urllib.request, urllib.error
from pathlib import Path

KEY = Path(r'C:\Users\About\Documents\DTF\secrets\bcc-preview-apikey.txt').read_text(encoding='utf-8').strip()
HOST = 'https://xdiary-vps1.taile0b6ee.ts.net/api/v1'
HDR = {'X-Gravitee-Api-Key': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
NS = 'd1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90'
READONLY = {'designId', 'aggregateDesignId', 'aggregateKey', 'status', 'modelEdition', 'revision', 'contentHash',
            'sourceFieldsHash', 'updatedAt', 'verification', 'publication', 'project'}

def call(method, path, body=None):
    for attempt in range(5):
        req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers=HDR, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', errors='replace')
            try: return e.code, json.loads(raw)
            except Exception: return e.code, {'raw': raw[:300]}
        except Exception:
            time.sleep(2 + attempt * 2)
    return 0, {}

CANVASES = [
    ('BoundedContextCanvas', 'Канвас ограниченного контекста', 'bounded-context-canvas',
     ['name', 'purpose', 'classification', 'role', 'inbound', 'outbound', 'language']),
    ('AggregateDesignCanvas', 'Канвас агрегата', 'aggregate-design-canvas',
     ['aggregateKey', 'states', 'transitions', 'commands', 'events', 'invariants']),
    ('CommandApiCanvas', 'Канвас командного API', 'command-api-canvas',
     ['uriName', 'endpoints', 'requestDtos', 'responseDto', 'busEvents']),
    ('QueryApiCanvas', 'Канвас запросов', 'query-api-canvas',
     ['uriName', 'endpoints', 'responseDtos', 'consumers', 'mvSource']),
    ('MaterializedViewsCanvas', 'Канвас материализованных представлений', 'materialized-views-canvas',
     ['views', 'columns', 'projections', 'indexes', 'queryContract']),
]

def payload(key, title, slug, fields):
    return {
        'designId': str(uuid.uuid5(uuid.UUID(NS), f'DTF/services/{slug}')),
        'aggregateKey': key,
        'name': f'{title} ({key})',
        'description': f'Агрегат «{key}» сервиса {slug}: документ канваса как агрегат с жизненным циклом '
                       f'Черновик → Опубликован → Устарел и ревизией из опубликованного. Описание построено по '
                       f'реальному интерфейсу сервиса (маршруты draft/publish/revise/deprecate, ADR-005).',
        'createdWhen': 'Draft',
        'states': [
            {'name': 'Draft', 'isInitial': True, 'isTerminal': False},
            {'name': 'Published', 'isInitial': False, 'isTerminal': False},
            {'name': 'Deprecated', 'isInitial': False, 'isTerminal': True},
        ],
        'valueObjects': [
            {'name': 'Document', 'isRoot': True,
             'attributes': [{'name': a, 'type': 'string', 'required': False, 'cardinality': '0..1'} for a in fields]},
            {'name': 'Identity', 'isRoot': False,
             'attributes': [{'name': 'designId', 'type': 'Guid', 'required': True, 'cardinality': '1'},
                            {'name': 'apiVersion', 'type': 'string', 'required': False, 'cardinality': '0..1'}]},
            {'name': 'SourceFields', 'isRoot': False,
             'attributes': [{'name': 'project', 'type': 'string', 'required': False, 'cardinality': '0..1'},
                            {'name': 'sourceRef', 'type': 'object', 'required': False, 'cardinality': '0..1'}]},
            {'name': 'Publication', 'isRoot': False,
             'attributes': [{'name': 'version', 'type': 'long', 'required': False, 'cardinality': '0..1'},
                            {'name': 'publishedAt', 'type': 'DateTimeOffset', 'required': True, 'cardinality': '1'},
                            {'name': 'contentHash', 'type': 'string', 'required': True, 'cardinality': '1'}]},
        ],
        'endsWhen': 'Deprecated',
        'transitions': [
            {'from': 'Draft', 'command': 'StartCanvas', 'to': 'Draft'},
            {'from': 'Draft', 'command': 'SaveCanvasDraft', 'to': 'Draft'},
            {'from': 'Draft', 'command': 'PublishCanvas', 'to': 'Published'},
            {'from': 'Published', 'command': 'ReviseCanvas', 'to': 'Draft'},
            {'from': 'Draft', 'command': 'DeprecateCanvas', 'to': 'Deprecated'},
            {'from': 'Published', 'command': 'DeprecateCanvas', 'to': 'Deprecated'},
        ],
        'commands': [
            {'name': 'StartCanvas', 'inputVo': ['Identity', 'Document'], 'description': 'Создать черновик документа',
             'initialState': 'Draft'},
            {'name': 'SaveCanvasDraft', 'inputVo': ['Document', 'SourceFields'],
             'description': 'Сохранить правку черновика; каноническая правка поднимает modelEdition (MINOR) и revision, '
                            'аннотационная (sourceFields) — только sourceFieldsHash', 'initialState': 'Draft'},
            {'name': 'PublishCanvas', 'inputVo': ['Document'],
             'description': 'Опубликовать при полноте модели; создаёт publication и contentHash', 'initialState': 'Draft'},
            {'name': 'ReviseCanvas', 'inputVo': ['Document'],
             'description': 'Начать новую ревизию из опубликованного (Published → Draft)', 'initialState': 'Published'},
            {'name': 'DeprecateCanvas', 'inputVo': ['Document'],
             'description': 'Вывести документ из обращения; терминальное состояние', 'initialState': 'Published'},
        ],
        'events': [
            {'name': 'CanvasStarted', 'changedVo': ['Identity', 'Document'], 'when': 'StartCanvas'},
            {'name': 'CanvasDraftSaved', 'changedVo': ['Document', 'SourceFields'], 'when': 'SaveCanvasDraft'},
            {'name': 'CanvasPublished', 'changedVo': ['Document', 'Publication'], 'when': 'PublishCanvas'},
            {'name': 'CanvasRevised', 'changedVo': ['Document'], 'when': 'ReviseCanvas'},
            {'name': 'CanvasDeprecated', 'changedVo': ['Document'], 'when': 'DeprecateCanvas'},
        ],
        'invariants': [
            {'text': 'Пара designId+apiVersion регистрируется один раз'},
            {'text': 'Из Deprecated переходов нет (терминальное состояние)'},
            {'text': 'Правка sourceFields не меняет modelEdition и revision (ADR-005 §3)'},
            {'text': 'Publish требует полноты модели: пустота объявляется причиной, а не молчанием'},
        ],
        'sourceFields': {
            'project': 'DTF',
            'sourceRef': {'repository': 'DTF', 'path': f'services/{slug}', 'sourceKind': 'service-contract',
                          'note': 'описание по фактическому интерфейсу сервиса: маршруты draft/publish/revise/deprecate'},
        },
    }

def main(dry=False):
    ok = failed = 0
    for key, title, slug, fields in CANVASES:
        body = payload(key, title, slug, fields)
        did = body['designId']
        docs = call('GET', f'/aggregate-designs/by-design/{did}')[1]
        docs = docs if isinstance(docs, list) else [docs]
        live = [d for d in docs if d.get('status') != 'Deprecated']
        if dry:
            print(f'{key:26} -> {"exists "+live[0]["status"] if live else "create"}'); continue
        if not live:
            s, r = call('POST', '/aggregate-designs', body)
            if s != 200:
                print(f'{key:26} Start {s} {str((r or {}).get("reasons"))[:160]}', flush=True); failed += 1; continue
            aid = r.get('aggregateDesignId') or r.get('id')
            rev = r.get('revision')
            print(f'{key:26} created {r.get("status")}', flush=True)
        else:
            d = max(live, key=lambda x: x.get('revision') or 0)
            aid = d.get('aggregateDesignId') or d.get('id')
            rev = d.get('revision')
            if d.get('status') == 'Published':
                s, r = call('POST', f'/aggregate-designs/{aid}/revise', {'expectedRevision': rev})
                if s != 200:
                    print(f'{key:26} Revise {s} {str((r or {}).get("reasons"))[:120]}', flush=True); failed += 1; continue
                rev = r.get('revision')
            print(f'{key:26} exists {d.get("status")}', flush=True)
        save = {k: v for k, v in body.items() if k not in READONLY}
        save['expectedRevision'] = rev
        s, r = call('POST', f'/aggregate-designs/{aid}/draft', save)
        if s != 200:
            print(f'{key:26} Save {s} {str((r or {}).get("reasons"))[:200]}', flush=True); failed += 1; continue
        s, r = call('POST', f'/aggregate-designs/{aid}/publish', {'expectedRevision': r.get('revision')})
        if s != 200:
            print(f'{key:26} Publish {s} {str((r or {}).get("reasons"))[:200]}', flush=True); failed += 1; continue
        print(f'{key:26} PUBLISHED me={r.get("modelEdition")} rev={r.get("revision")}', flush=True)
        ok += 1
    print(f'ИТОГО: published {ok}, ошибок {failed}')

if __name__ == '__main__':
    main(dry='--dry' in sys.argv)
