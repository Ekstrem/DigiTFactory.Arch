# Materialized Views: MaterializedViewsCanvas

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [BCC Materialized Views](../bounded-context-canvas/5-materialized-views.md)

## 1. Обзор

| # | Таблица | Тип | Обслуживает | Read Model |
|---:|---|---|---|---|
| 1 | `materialized_views` | Текущее состояние | Detail, реестр, `by-design`, OpenAPI, Markdown | `MaterializedViewDocumentReadModel` |
| 2 | `materialized_view_history` | Append-only история | `GET /{id}/versions` | `MaterializedViewVersionReadModel` |

Обе таблицы производные и полностью пересоздаются из authoring-событий. OpenAPI и Markdown
генерируются из `materialized_views.document`, а не хранятся как независимые вторые источники.

## 2. `materialized_views`

**Схема:** `read_model`  
**Назначение:** один ряд на один `materializedViewId`

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `materialized_view_id` | uuid PK | MaterializedViewId | `materializedViewId` |
| `design_id` | uuid | BCC DesignId | `designId` |
| `context_name` | varchar(160) | Document.ContextName | `contextName` |
| `status` | varchar(20) | Draft/Published/Deprecated | `status` |
| `version` | bigint | resulting authoring event version | `version` |
| `document` | jsonb | Полный MaterializedViewDocument | `views[]`, filters и summary |
| `content_hash` | char(64) | Документы дизайнаический документ | Служебное/no-op |
| `updated_at` | timestamptz | Persisted event timestamp | `updatedAt` |

`document` включает все `views[]` с `viewKey`, `tableName`, `type`, `queryApi`,
`readModelClass`, `columns[]`, `projections[]`, `projectionExceptions[]`, `queryContract`,
`indexes[]` и `indexDefinitions[]`. Типы/источники колонок не заменяются defaults в проекции.
`projectionExceptions` фиксирует `event + reason` для события без Projection Rule.
`queryContract + indexDefinitions` являются машинным доказательством filter/sort/index
sufficiency; свободная строка `queryApi` остаётся только ссылкой.

### Ограничения и индексы

- PK: `materialized_view_id`;
- UNIQUE `(design_id, view_key)` для спецификаций View внутри дизайна;
- `(design_id, status, updated_at DESC, materialized_view_id)` для реестра;
- `(design_id, view_key)` для `by-design/{viewKey}`;
- `updated_at DESC, materialized_view_id` для стабильной pagination;
- trigram GIN по `context_name` и `tableName` для `q`.

### Проекционные правила

| Authoring-событие | Действие | Затронутые данные |
|---|---|---|
| `MaterializedViewStarted` | INSERT | Полный документ, status=Draft, version=1, hash, timestamp |
| `MaterializedViewDraftSaved` | UPDATE только если version новее | Полный документ, scalar-проекции, hash, version, updated_at |
| `MaterializedViewPublished` | UPDATE | status=Published, version, документ + Publication |
| `MaterializedViewRevised` | UPDATE | status=Draft, version, документ |
| `MaterializedViewDeprecated` | UPDATE | status=Deprecated, version, документ + Reason |

No-op не создаёт UPDATE. Duplicate/stale не меняет запись. Same-version другой payload —
конфликт, а не перезапись. Projection writer применяет документ и версию атомарно.

## 3. `materialized_view_history`

**Схема:** `read_model`  
**Назначение:** одна строка на каждое фактически сохранённое authoring-событие

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `id` | bigserial PK | Технический ключ | — |
| `materialized_view_id` | uuid | MaterializedViewId | — |
| `design_id` | uuid | BCC DesignId | — |
| `version` | bigint | resulting event version | `version` |
| `status` | varchar(20) | Состояние после события | `status` |
| `content_hash` | char(64) | Hash документа | `contentHash` |
| `event_name` | varchar(80) | Authoring event name | `eventName` |
| `reason` | text NULL | Deprecate.Reason | `reason`, если публикуется |
| `changed_at` | timestamptz | Persisted event timestamp | `changedAt` |

### Ограничения и индексы

- PK: `id`;
- UNIQUE `(materialized_view_id, version)`;
- `(materialized_view_id, version DESC)`;
- `(design_id, version DESC)` для истории дизайна;
- `(event_name, changed_at)` для диагностики.

Все пять authoring-событий выполняют INSERT. No-op не создаёт строку; exact duplicate не
создаёт вторую; same-version другой payload отклоняется. Created Events производимых
доменных агрегатов в `projections[]` не смешиваются с этой authoring-историей.

## 4. Durable, идемпотентность и timestamps

1. Durable Event Store завершается до projections; его ошибка не даёт успешный HTTP response.
2. Проекции используют одни чистые mapping functions для incremental и Rebuild.
3. `updated_at/changed_at` берутся только из event/persisted timestamp; `now()` запрещён.
4. resulting version не смешивается с acted-on ExpectedVersion; storage fence ловит гонки.
5. Duplicate/stale не меняют состояние; same-version conflict не перезаписывает документ.
6. Projection failure видна в алертах и восстанавливается Rebuild; exactly-once не декларируется.

## 5. Clean Rebuild

1. Зафиксировать incremental snapshots обеих таблиц и запретить live writes на maintenance.
2. Reset `materialized_views` и `materialized_view_history` отдельной application-owned операцией.
3. Replay authoring-событий по resulting version малыми batches через те же mapping functions.
4. Deep compare: документы, scalar, history, hash, timestamps и Reason.
5. Повторить Rebuild для доказательства идемпотентности; затем разрешить live writes.
6. После Rebuild повторно сравнить детерминированные OpenAPI и Markdown.

Library Rebuild не считается автоматически reset/координатором. Публичный rebuild endpoint
не добавляется без отдельного контракта и авторизации.

## 6. Корреляция Command API → MV → Query API

| Команда | Authoring-событие | `materialized_views` | `materialized_view_history` | Query |
|---|---|---|---|---|
| Start | Started | INSERT | INSERT | Detail, реестр, by-design |
| Save changed | DraftSaved | UPDATE | INSERT | Detail, OpenAPI, Markdown, versions |
| No-op Save | — | — | — | Прежняя версия/документ |
| Publish | Published | status/version/document | INSERT | Detail, production OpenAPI, versions |
| Revise | Revised | status=Draft/version/document | INSERT | Detail, versions |
| Deprecate | Deprecated | status=Deprecated/version/document | INSERT с Reason | Detail, versions |

Обязательная приёмка: `incremental == clean Rebuild` для обеих таблиц на потоке всех пяти
authoring-событий, нескольких `viewKey` одного `designId`, duplicate/stale/no-op и retry.
