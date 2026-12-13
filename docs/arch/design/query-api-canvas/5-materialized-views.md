# Materialized Views: QueryApiCanvas

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [BCC Materialized Views](../bounded-context-canvas/5-materialized-views.md)

## 1. Обзор

| # | Таблица | Тип | Обслуживает | Read Model |
|---:|---|---|---|---|
| 1 | `query_apis` | Текущее состояние | Detail, реестр, `by-design`, OpenAPI, Markdown | `QueryApiReadModel` |
| 2 | `query_api_history` | Append-only история | `GET /{id}/versions` | `QueryApiVersionReadModel` |

Обе таблицы производные и полностью пересоздаются из authoring-событий. OpenAPI и Markdown
генерируются из `query_apis.document`, а не хранятся как независимые вторые источники.

## 2. `query_apis`

**Схема:** `read_model`  
**Назначение:** один ряд на один `queryApiId`

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `query_api_id` | uuid PK | QueryApiId | `queryApiId` |
| `design_id` | uuid | BCC DesignId | `designId` |
| `context_name` | varchar(160) | Document.ContextName | `contextName` |
| `api_version` | varchar(32) | Document.ApiVersion | `apiVersion` |
| `status` | varchar(20) | Draft/Published/Deprecated | `status` |
| `version` | bigint | resulting authoring event version | `version` |
| `document` | jsonb | Полный QueryApiDocument | Все поля `initQuery()` |
| `content_hash` | char(64) | Документы дизайнаический документ | Служебное/no-op |
| `updated_at` | timestamptz | Persisted event timestamp | `updatedAt` |

`document` включает `endpoints[]`, `responseDtos[]` и `consumers[]`. `sourceFields`
хранится отдельно от подтверждённых `fields[]`, чтобы не выдавать аннотированный legacy
текст за подтверждённые MV Sources.

### Ограничения и индексы

- PK: `query_api_id`;
- UNIQUE `(design_id, api_version)` — read-side инвариант версии;
- `(design_id, status, updated_at DESC, query_api_id)` для реестра;
- `(design_id, api_version)` для `by-design/{apiVersion}`;
- `updated_at DESC, query_api_id` для стабильной pagination;
- trigram GIN по `context_name` для `q`.

### Проекционные правила

| Authoring-событие | Действие | Затронутые данные |
|---|---|---|
| `QueryApiStarted` | INSERT | Полный документ, status=Draft, version=1, hash, timestamp |
| `QueryApiDraftSaved` | UPDATE только если version новее | Полный документ, scalar-проекции, hash, version, updated_at |
| `QueryApiPublished` | UPDATE | status=Published, version, документ + Publication |
| `QueryApiRevised` | UPDATE | status=Draft, version, документ |
| `QueryApiDeprecated` | UPDATE | status=Deprecated, version, документ + Reason |

No-op не создаёт UPDATE. Duplicate/stale не меняет запись. Same-version другой payload —
конфликт, а не перезапись. Projection writer применяет документ и версию атомарно.

## 3. `query_api_history`

**Схема:** `read_model`  
**Назначение:** одна строка на каждое фактически сохранённое authoring-событие

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `id` | bigserial PK | Технический ключ | — |
| `query_api_id` | uuid | QueryApiId | — |
| `design_id` | uuid | BCC DesignId | — |
| `version` | bigint | resulting event version | `version` |
| `status` | varchar(20) | Состояние после события | `status` |
| `content_hash` | char(64) | Hash документа | `contentHash` |
| `event_name` | varchar(80) | Authoring event name | `eventName` |
| `reason` | text NULL | Deprecate.Reason | `reason`, если публикуется |
| `changed_at` | timestamptz | Persisted event timestamp | `changedAt` |

### Ограничения и индексы

- PK: `id`;
- UNIQUE `(query_api_id, version)`;
- `(query_api_id, version DESC)`;
- `(design_id, api_version, version DESC)` для истории конкретной версии;
- `(event_name, changed_at)` для диагностики.

Все пять authoring-событий выполняют INSERT. No-op не создаёт строку; exact duplicate не
создаёт вторую; same-version другой payload отклоняется. События Materialized Views
производимого домена не смешиваются с этой authoring-историей.

## 4. Durable, идемпотентность и timestamps

1. Durable Event Store завершается до projections; его ошибка не даёт успешный HTTP response.
2. Проекции используют одни чистые mapping functions для incremental и Rebuild.
3. `updated_at/changed_at` берутся только из event/persisted timestamp; `now()` запрещён.
4. resulting version не смешивается с acted-on ExpectedVersion; storage fence ловит гонки.
5. Duplicate/stale не меняют состояние; same-version conflict не перезаписывает документ.
6. Projection failure видна в алертах и восстанавливается Rebuild; exactly-once не декларируется.

## 5. Clean Rebuild

1. Зафиксировать incremental snapshots обеих таблиц и запретить live writes на maintenance.
2. Reset `query_apis` и `query_api_history` отдельной application-owned операцией.
3. Replay authoring-событий по resulting version малыми batches через те же mapping functions.
4. Deep compare: документы, scalar, history, hash, timestamps и Reason.
5. Повторить Rebuild для доказательства идемпотентности; затем разрешить live writes.
6. После Rebuild повторно сравнить детерминированные OpenAPI и Markdown.

Library Rebuild не считается автоматически reset/координатором. Публичный rebuild endpoint
не добавляется без отдельного контракта и авторизации.

## 6. Корреляция Command API → MV → Query API

| Команда | Authoring-событие | `query_apis` | `query_api_history` | Query |
|---|---|---|---|---|
| Start | Started | INSERT | INSERT | Detail, реестр, by-design |
| Save changed | DraftSaved | UPDATE | INSERT | Detail, OpenAPI, Markdown, versions |
| No-op Save | — | — | — | Прежняя версия/документ |
| Publish | Published | status/version/document | INSERT | Detail, production OpenAPI, versions |
| Revise | Revised | status=Draft/version/document | INSERT | Detail, versions |
| Deprecate | Deprecated | status=Deprecated/version/document | INSERT с Reason | Detail, versions |

Обязательная приёмка: `incremental == clean Rebuild` для обеих таблиц на потоке всех пяти
authoring-событий, нескольких `apiVersion` одного `designId`, duplicate/stale/no-op и retry.
