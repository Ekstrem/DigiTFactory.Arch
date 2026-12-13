# Materialized Views: AggregateDesignCanvas

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [BCC Materialized Views](../bounded-context-canvas/5-materialized-views.md)

## 1. Обзор

| # | Таблица | Тип | Обслуживает | Read Model |
|---:|---|---|---|---|
| 1 | `aggregate_designs` | Текущее состояние | Detail, реестр, `by-design`, Markdown | `AggregateDesignReadModel` |
| 2 | `aggregate_design_history` | Append-only история | `GET /{id}/versions` | `AggregateDesignVersionReadModel` |

Обе таблицы производные и полностью пересоздаются из authoring-событий. Query Side
использует только их; Domain и Event Store в Query path отсутствуют.

## 2. `aggregate_designs`

**Схема:** `read_model`  
**Назначение:** один ряд на один документ `aggregateDesignId`

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `aggregate_design_id` | uuid PK | AggregateDesignId | `aggregateDesignId` |
| `design_id` | uuid | BCC DesignId | `designId` |
| `aggregate_key` | varchar(120) | Устойчивый ключ моделируемого агрегата | `aggregateKey` |
| `name` | varchar(160) | Document.Name | `name` |
| `description` | text | Document.Description | `description` |
| `status` | varchar(20) | Draft/Published/Deprecated | `status` |
| `version` | bigint | resulting authoring event version | `version` |
| `document` | jsonb | Полный AggregateDesignDocument | Все поля `initAgg()` |
| `content_hash` | char(64) | Документы дизайнаический документ | Служебное/no-op |
| `updated_at` | timestamptz | Persisted event timestamp | `updatedAt` |

`document` — единственный JSONB-документ, включая VO, transitions, invariants, policies,
commands, events, throughput и size. Типы `props` не заменяются defaults в проекции.

### Ограничения и индексы

- PK: `aggregate_design_id`;
- UNIQUE `(design_id, aggregate_key)` — read-side инвариант, не замена command-side registration;
- `(design_id, status, updated_at DESC, aggregate_design_id)` для реестра;
- `(design_id, aggregate_key)` для `by-design/{aggregateKey}`;
- `updated_at DESC, aggregate_design_id` для стабильной pagination;
- trigram GIN по `name` и `description` для `q`.

### Проекционные правила

| Authoring-событие | Действие | Затронутые данные |
|---|---|---|
| `AggregateDesignStarted` | INSERT | Полный документ, status=Draft, version=1, hash, timestamp |
| `AggregateDesignDraftSaved` | UPDATE только если version новее | Полный документ, scalar-проекции, hash, version, updated_at |
| `AggregateDesignPublished` | UPDATE | status=Published, version, документ + Publication |
| `AggregateDesignRevised` | UPDATE | status=Draft, version, документ |
| `AggregateDesignDeprecated` | UPDATE | status=Deprecated, version, документ + Reason |

No-op не создаёт UPDATE. Duplicate/stale не меняет запись. Same-version другой payload —
конфликт, а не перезапись. Projection writer применяет документ и версию атомарно.

## 3. `aggregate_design_history`

**Схема:** `read_model`  
**Назначение:** одна строка на каждое фактически сохранённое authoring-событие

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `id` | bigserial PK | Технический ключ | — |
| `aggregate_design_id` | uuid | AggregateDesignId | — |
| `design_id` | uuid | BCC DesignId | — |
| `version` | bigint | resulting event version | `version` |
| `status` | varchar(20) | Состояние после события | `status` |
| `content_hash` | char(64) | Hash документа | `contentHash` |
| `event_name` | varchar(80) | Authoring event name | `eventName` |
| `reason` | text NULL | Deprecate.Reason | `reason`, если публикуется |
| `changed_at` | timestamptz | Persisted event timestamp | `changedAt` |

### Ограничения и индексы

- PK: `id`;
- UNIQUE `(aggregate_design_id, version)`;
- `(aggregate_design_id, version DESC)`;
- `(design_id, version DESC)` для истории дизайна;
- `(event_name, changed_at)` для диагностики.

Все пять authoring-событий выполняют INSERT. No-op не создаёт строку; exact duplicate не
создаёт вторую; same-version другой payload отклоняется. Created Events моделируемого
агрегата (`events[]` в документе) не смешиваются с этой authoring-историей.

## 4. Durable, идемпотентность и timestamps

1. Durable Event Store завершается до projections; его ошибка не даёт успешный HTTP response.
2. Проекции используют одни чистые mapping functions для incremental и Rebuild.
3. `updated_at/changed_at` берутся только из event/persisted timestamp; `now()` запрещён.
4. resulting version не смешивается с acted-on ExpectedVersion; storage fence ловит гонки.
5. Duplicate/stale не меняют состояние; same-version conflict не перезаписывает документ.
6. Projection failure видна в алертах и восстанавливается Rebuild; exactly-once не декларируется.

## 5. Clean Rebuild

1. Зафиксировать incremental snapshots обеих таблиц и запретить live writes на maintenance.
2. Reset `aggregate_designs` и `aggregate_design_history` отдельной application-owned операцией.
3. Replay authoring-событий по resulting version малыми batches через те же mapping functions.
4. Deep compare: документы, scalar, history, hash, timestamps и Reason.
5. Повторить Rebuild для доказательства идемпотентности; затем разрешить live writes.

Library Rebuild не считается автоматически reset/координатором. Публичный rebuild endpoint
не добавляется без отдельного контракта и авторизации.

## 6. Корреляция Command API → MV → Query API

| Команда | Authoring-событие | `aggregate_designs` | `aggregate_design_history` | Query |
|---|---|---|---|---|
| Start | Started | INSERT | INSERT | Detail, реестр, by-design |
| Save changed | DraftSaved | UPDATE | INSERT | Detail, Markdown, versions |
| No-op Save | — | — | — | Прежняя версия/документ |
| Publish | Published | status/version/document | INSERT | Detail, versions |
| Revise | Revised | status=Draft/version/document | INSERT | Detail, versions |
| Deprecate | Deprecated | status=Deprecated/version/document | INSERT с Reason | Detail, versions |

Обязательная приёмка: `incremental == clean Rebuild` для обеих таблиц на потоке всех пяти
authoring-событий, нескольких `aggregateKey` одного `designId`, duplicate/stale/no-op и retry.
