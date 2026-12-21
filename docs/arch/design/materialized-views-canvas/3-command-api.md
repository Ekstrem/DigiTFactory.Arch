# Command API: MaterializedViewsCanvas — контракт BE ↔ FE

> **Ревизия:** 0.1, в проектировании  
> **Источники:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [DMA form](../../../../../DMA/src/canvases/MaterializedViewsCanvas.jsx), [DMA schema](../../../../../DMA/src/lib/schema.js)  
> **Отличие:** это authoring API для MV-спецификаций, а не сами проекции производимого домена

## 1. Общие правила

- Префикс: `/api/v1/materialized-views`.
- Authoring-изменения — только `POST`; полный документ сохраняется атомарно.
- `designId + viewKey` и `tableName` уникальны через command-side registration/validation.
- `materializedViewId` — отдельный идентификатор документа, не фактическая Materialized View.
- После Start — `expectedRevision`, конфликт → **409**. Старое имя `expectedVersion` документа в примерах ниже не является требованием к DTO: [ADR-005](../ADR-005-semantic-versioning.md).
- `X-Correlation-Id: UUID` необязателен; сервер генерирует при отсутствии. Exact retry не
  дублирует событие; token + другой payload → **409**.
- `401/403`, `400`, `404`, `409`, `5xx` сохраняют смысл через Gravitee.
- Frontend и MCP используют одни прикладные операции и один `MaterializedViewDocument`.

## 2. Authoring-команды

| # | Метод и URI | Операция | Request | Успех |
|---:|---|---|---|---|
| 1 | `POST /api/v1/materialized-views` | `StartMaterializedView` | `StartMaterializedViewRequest` | 200 + Draft v1 |
| 2 | `POST /api/v1/materialized-views/{id}/draft` | `SaveMaterializedViewDraft` | `SaveMaterializedViewDraftRequest` | 200 или no-op 200 |
| 3 | `POST /api/v1/materialized-views/{id}/publish` | `PublishMaterializedView` | `VersionRequest` | 200 + Published |
| 4 | `POST /api/v1/materialized-views/{id}/revise` | `ReviseMaterializedView` | `VersionRequest` | 200 + Draft |
| 5 | `POST /api/v1/materialized-views/{id}/deprecate` | `DeprecateMaterializedView` | `DeprecateRequest` | 200 + Deprecated |

`{id} = materializedViewId`. Deprecated терминален; новая версия спецификации создаётся
отдельным документом.

## 3. Request DTO

### StartMaterializedViewRequest

```json
{
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "contextName": "Chat",
  "views": [
    {
      "viewKey": "chat-sessions",
      "tableName": "chat_sessions",
      "type": "Основная",
      "queryApi": "GET /api/v1/chat/{id}",
      "readModelClass": "ChatSessionReadModel",
      "columns": [
        { "column": "id", "dbType": "uuid", "source": "ChatSessionCreated.AggregateId", "queryDto": "id" }
      ],
      "projections": [
        { "event": "ChatSessionCreated", "action": "INSERT", "affected": ["id", "user_id", "session_id"] }
      ],
      "indexes": ["PK: id", "IX_user_id: user_id"]
    }
  ]
}
```

`designId`, `contextName`, хотя бы один полный `ViewDefinition` обязательны для Start.
Неполные Views допускаются только в Draft; публикация проверяет полноту отдельно.

### SaveMaterializedViewDraftRequest

Все поля документа, кроме `designId` и `materializedViewId`, плюс:

```json
{ "expectedVersion": 3 }
```

`viewKey` существующей View не меняется молча. Для переименования нужен отдельный контракт
миграции идентичности и данных.

### VersionRequest / DeprecateRequest

```json
{ "expectedVersion": 3 }
```

```json
{
  "expectedVersion": 3,
  "reason": "Проекция заменена новой спецификацией"
}
```

`reason` сохраняется в доменном состоянии и событии.

## 4. Маппинг `initMV()/emptyView()` ↔ API

| Состояние DMA | API/домен | Правило |
|---|---|---|
| `contextName` | `contextName` | Согласуется с BCC |
| `views[].tableName` | `views[].tableName` | Уникальное имя таблицы в документе |
| `views[].type` | `views[].type` | Основная / Специализированная / Append-only / Агрегированная / Убывающая |
| `views[].queryApi` | `views[].queryApi` | Существующий Read Scenario Query API |
| `views[].readModelClass` | `views[].readModelClass` | Типизированное представление строки |
| `views[].columns[].column` | `views[].columns[].column` | Имя колонки |
| `views[].columns[].dbType` | `views[].columns[].dbType` | Тип БД из согласованного словаря |
| `views[].columns[].source` | `views[].columns[].source` | Created Event/AggregateId/Version/timestamp или формула |
| `views[].columns[].queryDto` | `views[].columns[].queryDto` | Поле Response DTO Query API |
| `views[].projections[].event` | `views[].projections[].event` | Created Event из Aggregate Design |
| `views[].projections[].action` | `views[].projections[].action` | INSERT / UPDATE / DELETE / UPSERT |
| `views[].projections[].affected` | `views[].projections[].affected[]`, исходный текст — в `views[].sourceFields` | Форма даёт свободный текст (`id, user_id`); клиент не разбивает его по запятой. В Draft правило уходит с `affected: []`, текст — в `views[].sourceFields`; **Publish требует хотя бы одну affected-колонку** в каждом правиле (вердикт @AR 2026-12-09, 3e62f1f0) |
| `views[].indexes[]` | `views[].indexes[]` + `views[].indexDefinitions[]` | Исходные строки индексов сохраняются как есть. Структурированное `indexDefinitions` заполняется только для записей с явным префиксом: `PK:` → `PrimaryKey`, `UNIQUE:` → `Unique`; записи вида `IX_…` и без префикса не преобразуются — вид индекса не выдумывается, текст остаётся в `indexes[]` и `views[].sourceFields`. Имя индекса: явное `<name>:` в исходной строке, иначе детерминированно `PK_<tableName>` / `UNIQUE_<tableName>` — одно правило для миграции и клиента (вердикт @AR 2026-12-09, e548ff35). **Draft может не иметь PK/UNIQUE; Publish требует хотя бы один `PrimaryKey`/`Unique`** (вердикт @AR 2026-12-09, bd172330) |
| `viewKey` (новое служебное) | `views[].viewKey` | Устойчивый ключ View внутри `designId`. Клиент его **не генерирует**: если `viewKey` не передан или пуст, сервис выводит его из `tableName` как slug (строчные латиница, цифры, дефис) и возвращает в ответе; клиент показывает как read-only. После Start не меняется (уже есть инвариант). Если из `tableName` ключ не выводится — 400 (вердикт @AR 2026-12-09, 3e62f1f0) |
| частично заполненная строка колонки | `views[].sourceFields` | В канонические `columns[]` попадают только строки со всеми четырьмя полями (`column`, `dbType`, `source`, `queryDto`); неполная строка сохраняется как текст в `views[].sourceFields`, пустая — отбрасывается (вердикт @AR 2026-12-09, 3e62f1f0) |

Пустые строки игнорируются. Неизвестные ViewType, ProjectionAction, DbType и Source
отклоняются, а не заменяются defaults.

## 5. Response DTO

```json
{
  "materializedViewId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "version": 4,
  "status": "Draft",
  "result": "Success",
  "reasons": [],
  "isSuccess": true
}
```

- No-op → 200 с прежней версией/status, новых authoring events/history нет.
- `WithWarnings` → 200 с причинами; `Exception` → 400.
- Duplicate `designId + viewKey`, `tableName`, ExpectedVersion или correlation conflict → 409.
- Отсутствие документа → 404; durable/infrastructure failure → 5xx с correlation.

## 6. Authoring events

| Операция | Authoring event | Payload |
|---|---|---|
| Start | `MaterializedViewStarted` | Полный канонический документ |
| Save changed | `MaterializedViewDraftSaved` | Полный канонический документ |
| Publish | `MaterializedViewPublished` | Полный документ + Publication |
| Revise | `MaterializedViewRevised` | Полный документ |
| Deprecate | `MaterializedViewDeprecated` | Полный документ + Reason |

Created Events производимого домена в `projections[]` остаются спецификациями и не смешиваются
с этими authoring-событиями.

## 7. Обязательная работа backend

1. Реализовать пять authoring-команд, DTO и OpenAPI из одних routes.
2. Проверить ViewDefinition, колонки/источники, события/действия и индексы по Aggregate/Query.
3. Обеспечить атомарную уникальность `designId + viewKey` и `tableName`, ExpectedVersion и correlation.
4. Сохранять полный документ и детерминированный ContentHash в authoring events.
5. Не заменять неизвестные ViewType/Action/DbType/Source defaults и не путать authoring/доменные events.
6. Обеспечить `incremental == clean Rebuild` для текущей MV и append-only history.

## 8. Обязательная работа frontend после готовности сервиса

1. Каждая View имеет `viewKey`, TableName, Type, QueryApi и ReadModelClass.
2. Колонки редактируются вместе с `dbType/source/queryDto`; поля без источника не публикуются.
3. Projection Rules содержат Event, Action и affected columns; индексы привязаны к Read Scenario.
4. Повторный Save идёт в `/draft`; `_apiVersion` обновляется из каждого response.
5. `by-design` поддерживает несколько Views; duplicate `viewKey/tableName` → 409.
6. Base URL только от Gravitee; OpenAPI не копируется вручную в отдельную frontend-схему.

## 9. Совместные проверки приёмки

- Start → Save → Load сохраняет все поля `initMV`, включая колонки, проекции и индексы.
- Duplicate `viewKey/tableName` → 409; Source/DbType/Action неизвестны → 400, не default.
- Повторный Save обновляет тот же `materializedViewId`; no-op не меняет версию/history.
- Stale version → 409; durable failure → 5xx без committed projection.
- Каждое Created Event имеет Projection Rule или явную причину отсутствия.
- Все authoring events имеют full document; incremental и clean Rebuild совпадают.
- `sub`, correlation и коды ошибок сохраняются через Gravitee; прямой обход запрещён.
