# Materialized Views: BoundedContextCanvas

> **Ревизия:** 0.3, в проектировании (AR-002)  
> **Источник:** [Discovery 0.1](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/5-materialized-views.md)  
> **Назначение:** основная проекция + append-only history; обе пересоздаются из Event Store

## 1. Обзор

| # | Таблица | Тип | Обслуживает | Read Model |
|---:|---|---|---|---|
| 1 | `bc_canvases` | Текущее состояние | `GET /{id}`, реестр, `by-design`, Markdown | `BoundedContextCanvasReadModel` |
| 2 | `bc_canvas_history` | Append-only история | `GET /{id}/versions` | `CanvasVersionReadModel` |

Обе таблицы производные: их можно удалить и перестроить из событий. Ручная запись в них
не является источником истины. Query Side обращается только к ним через Read Repository.

## 2. `bc_canvases`

**Схема:** `read_model`  
**Назначение:** один ряд на один BCC (`designId = aggregateId`)

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `id` | uuid PK | `designId` / AggregateId | `id` |
| `design_id` | uuid **UNIQUE** | `designId` | `designId` |
| `name` | varchar(120) | Document.Identity.Name | `name` |
| `purpose` | text | Document.Identity.Purpose | `purpose` |
| `classification` | varchar(20) | Document.Identity.Classification | `classification` |
| `role` | varchar(20) | Document.Identity.Role | `role` |
| `status` | varchar(20) | Draft/Published/Deprecated из переходов | `status` |
| `version` | bigint | resulting `event.command.version` | `version` |
| `document` | jsonb | Полный документы дизайнаический `Root+Identity+Document` | Все section DTO |
| `content_hash` | char(64) | `bcc-document-v1-sha256` | Служебное/no-op |
| `updated_at` | timestamptz | Persisted event timestamp | `updatedAt` |

`document` — единственный JSONB-документ, а не шесть независимых JSON string-колонок.
`design_id` и `id` совпадают по D6; unique обеспечивает read-side инвариант 0/1, но не
заменяет command-side atomic first append.

### Индексы

- PK: `id`;
- UNIQUE: `design_id`;
- `(design_id, status)` для фильтров;
- `updated_at DESC, id` для стабильной pagination;
- trigram GIN по `name` и `purpose` для `q`;
- `(status, updated_at DESC, id)` для реестра по статусу.

### Проекционные правила

| Событие | Действие | Затронутые данные |
|---|---|---|
| `BoundedContextCanvasStarted` | INSERT | Полный документ, identity, status=Draft, version=1, hash, timestamp |
| `BoundedContextCanvasDraftSaved` | UPDATE только если resulting version новее | Полный документ, scalar-проекции, hash, version, updated_at |
| `BoundedContextCanvasPublished` | UPDATE | status=Published, version, полный документ и Publication |
| `BoundedContextCanvasRevised` | UPDATE | status=Draft, version, полный документ |
| `BoundedContextCanvasDeprecated` | UPDATE | status=Deprecated, version, Reason в документе |

No-op не создаёт UPDATE. Duplicate/stale не меняет запись. Same-version другой payload —
ошибка конфликта, а не перезапись. Projection writer атомарно применяет версию и документ.

## 3. `bc_canvas_history`

**Схема:** `read_model`  
**Назначение:** одна строка на каждое фактически сохранённое событие

### Колонки

| Колонка | Тип | Источник | Query DTO |
|---|---|---|---|
| `id` | bigserial PK | Технический ключ | — |
| `canvas_id` | uuid | AggregateId/designId | — |
| `version` | bigint | resulting `event.command.version` | `version` |
| `status` | varchar(20) | Состояние после события | `status` |
| `content_hash` | char(64) | Hash документы дизайнаического документа | `contentHash` |
| `event_name` | varchar(80) | Логическое имя события | `eventName` |
| `reason` | text NULL | Deprecate.Reason, иначе NULL/result reason по контракту | `reason`, если публикуется |
| `changed_at` | timestamptz | Persisted event timestamp | `changedAt` |

### Ограничения и индексы

- PK: `id`;
- UNIQUE `(canvas_id, version)` — идемпотентность history;
- `(canvas_id, version DESC)` — история версий;
- `(event_name, changed_at)` — диагностика по типам событий.

### Проекционные правила

Все пять событий выполняют **INSERT** с заполненными `canvas_id`, `version`, `status`,
`content_hash`, `event_name`, `changed_at` и `reason` при наличии.

- No-op не создаёт строку.
- Exact duplicate не создаёт вторую строку.
- Same-version другой event/payload отклоняется как конфликт.
- История не перезаписывается и не удаляется при обычной работе; reset допустим только
  внутри maintenance clean Rebuild с последующим полным replay.

## 4. Durable, идемпотентность и timestamps

1. Durable Event Store завершается до projections; его ошибка не даёт успешный HTTP response.
2. Проекции получают событие только после durable success и применяют чистые mapping functions.
3. `updated_at/changed_at` берутся только из event/persisted timestamp. Projector не вызывает
   `now()` и не использует replay wall-clock.
4. resulting version отделена от acted-on ExpectedVersion; Event Store fence ловит гонки.
5. Projection failure после durable success видна в алертах и восстанавливается Rebuild;
   exactly-once не декларируется.

## 5. Clean Rebuild

1. Зафиксировать maintenance mode и остановить/исключить live writes.
2. Зафиксировать incremental snapshots обеих таблиц.
3. Reset `bc_canvases` **и** `bc_canvas_history` отдельной application-owned операцией.
4. Replay событий по resulting version малыми batches через те же mapping functions.
5. Deep compare с incremental snapshots: документы, scalar, history, hash, timestamps.
6. Повторить Rebuild для доказательства идемпотентности; затем разрешить live writes.

Library Rebuild сам по себе не считается reset/координатором. Публичный rebuild endpoint
не добавляется без отдельного контракта и авторизации.

## 6. Корреляция Command API → MV → Query API

| Команда | Событие | `bc_canvases` | `bc_canvas_history` | Query |
|---|---|---|---|---|
| Start | Started | INSERT | INSERT | `GET /{id}`, реестр, `by-design` |
| Save changed | DraftSaved | UPDATE | INSERT | `GET /{id}`, Markdown, versions |
| No-op Save | — | — | — | Прежняя версия/документ |
| Publish | Published | status/version/document | INSERT | `GET /{id}`, versions |
| Revise | Revised | status=Draft/version/document | INSERT | `GET /{id}`, versions |
| Deprecate | Deprecated | status=Deprecated/version/document | INSERT с Reason | `GET /{id}`, versions |

Обязательная приёмка: `incremental == clean Rebuild` для обеих таблиц на потоке всех пяти
событий, включая duplicate/stale/no-op и correlation retry.
