# Command API: QueryApiCanvas — контракт BE ↔ FE

> **Ревизия:** 0.1, в проектировании  
> **Источники:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [DMA form](../../../../../DMA/src/canvases/QueryApiCanvas.jsx), [DMA schema](../../../../../DMA/src/lib/schema.js)  
> **Отличие:** это authoring API для Query API-документов, а не GET-запросы производимого Query Side

## 1. Общие правила

- Префикс: `/api/v1/query-apis`.
- Authoring-изменения — только `POST`; полный документ сохраняется атомарно.
- `designId + apiVersion` уникально через command-side atomic registration.
- `queryApiId` — отдельный идентификатор документа, не доменный AggregateId.
- После Start — `expectedRevision`, конфликт → **409**. Старое имя `expectedVersion` документа в примерах ниже не является требованием к DTO: [ADR-005](../ADR-005-semantic-versioning.md).
- `X-Correlation-Id: UUID` необязателен; сервер генерирует при отсутствии. Exact retry не
  дублирует событие; token + другой payload → **409**.
- `401/403`, `400`, `404`, `409`, `5xx` сохраняют смысл через Gravitee.
- Frontend и MCP используют одни прикладные операции и один `QueryApiDocument`.

## 2. Authoring-команды

| # | Метод и URI | Операция | Request | Успех |
|---:|---|---|---|---|
| 1 | `POST /api/v1/query-apis` | `StartQueryApi` | `StartQueryApiRequest` | 200 + Draft v1 |
| 2 | `POST /api/v1/query-apis/{id}/draft` | `SaveQueryApiDraft` | `SaveQueryApiDraftRequest` | 200 или no-op 200 |
| 3 | `POST /api/v1/query-apis/{id}/publish` | `PublishQueryApi` | `VersionRequest` | 200 + Published |
| 4 | `POST /api/v1/query-apis/{id}/revise` | `ReviseQueryApi` | `VersionRequest` | 200 + Draft |
| 5 | `POST /api/v1/query-apis/{id}/deprecate` | `DeprecateQueryApi` | `DeprecateRequest` | 200 + Deprecated |

`{id} = queryApiId`. Deprecated терминален; новая major создаётся отдельным документом.

## 3. Request DTO

### StartQueryApiRequest

```json
{
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "contextName": "Chat",
  "version": "1.0.0",
  "endpoints": [
    {
      "method": "GET",
      "uri": "/api/v1/chat/{id}",
      "description": "Детали сессии",
      "responseDto": "ChatDetailResponse",
      "mvSource": "chat_sessions"
    }
  ],
  "responseDtos": [],
  "consumers": []
}
```

`designId`, `contextName`, `version` обязательны. Неполный Draft допускает пустые коллекции,
но неизвестные методы, типы, MV Sources и default substitutions запрещены.

### SaveQueryApiDraftRequest

Все поля документа, кроме `designId` и `queryApiId`, плюс:

```json
{ "expectedVersion": 3 }
```

`apiVersion` не меняется через Draft. Для новой major создаётся отдельный документ.

### VersionRequest / DeprecateRequest

```json
{ "expectedVersion": 3 }
```

```json
{
  "expectedVersion": 3,
  "reason": "Заменено Query API 2.0.0; deprecation-окно до 2027-01-31"
}
```

`reason` и deprecation policy сохраняются в доменном состоянии и событии.

## 4. Маппинг `initQuery()` ↔ API

| Состояние DMA | API/домен | Правило |
|---|---|---|
| `contextName` | `contextName` | Согласуется с BCC |
| `version` | `apiVersion` | SemVer и deprecation-окно |
| `endpoints[].method` | `endpoints[].method` | Только GET |
| `endpoints[].uri` | `endpoints[].uri` | `GET /api/v{major}/{context}[/{id}][?filter=]` |
| `endpoints[].description` | `endpoints[].description` | Read Scenario конкретного Consumer |
| `endpoints[].responseDto` | `endpoints[].responseDto` | Существующий ResponseDtoDefinition |
| `endpoints[].mvSource` | `endpoints[].mvSource` | Существующая Materialized View |
| `responseDtos[].name` | `responseDtos[].name` | Уникальное имя DTO в документе |
| `responseDtos[].fields` | `responseDtos[].fields[]` | `name,type,sourceColumn,computedExpression?` |
| `consumers[].consumer` | `consumers[].consumer` | UI/интеграция/дашборд/агент |
| `consumers[].endpoints` | `consumers[].endpoints[]` | Существующие Read Scenarios |
| `consumers[].purpose` | `consumers[].purpose` | Зачем потребителю нужны данные |

Legacy аннотированные `fields` сохраняются в `sourceFields` до подтверждения `← MV: table.column`;
не подменяются автоматически подтверждёнными `ResponseFieldDefinition[]`.

Для списков Response включает `items[]` и полный filtered `total`; `page` 1-based,
`pageSize ≤ 100`, сортировка имеет индекс MV.

## 5. Response DTO

```json
{
  "queryApiId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "apiVersion": "1.0.0",
  "version": 4,
  "status": "Draft",
  "result": "Success",
  "reasons": [],
  "isSuccess": true
}
```

- No-op → 200 с прежней версией/status, новых authoring events/history нет.
- `WithWarnings` → 200 с причинами; `Exception` → 400.
- Duplicate `designId + apiVersion`, ExpectedVersion или correlation conflict → 409.
- Отсутствие документа → 404; durable/infrastructure failure → 5xx с correlation.

## 6. Authoring events

| Операция | Authoring event | Payload |
|---|---|---|
| Start | `QueryApiStarted` | Полный канонический документ |
| Save changed | `QueryApiDraftSaved` | Полный канонический документ |
| Publish | `QueryApiPublished` | Полный документ + Publication |
| Revise | `QueryApiRevised` | Полный документ |
| Deprecate | `QueryApiDeprecated` | Полный документ + Reason |

Проекции Materialized Views производимого домена остаются данными другого артефакта
и не смешиваются с этими authoring-событиями.

## 7. Обязательная работа backend

1. Реализовать пять authoring-команд, DTO и OpenAPI из одних routes.
2. Разрешить только GET в Query Endpoint definitions; Domain/Event Store не использовать в Query path.
3. Проверить Consumer/Purpose, MV Source, `SourceColumn/ComputedExpression`, pagination и total.
4. Обеспечить атомарную уникальность `designId + apiVersion`, ExpectedVersion и correlation.
5. Сохранять полный документ и детерминированный ContentHash в authoring events.
6. Не заменять неизвестные MV Sources/fields/defaults и не путать authoring/доменные events.

## 8. Обязательная работа frontend после готовности сервиса

1. `contextName/version` связаны с общим `designId`; новая major создаётся отдельным документом.
2. Методы формы ограничены GET; каждый Endpoint имеет Consumer и Read Scenario.
3. Каждое поле Response DTO имеет `← MV: table.column` или явную формулу от колонок MV.
4. Повторный Save идёт в `/draft`; `_apiVersion` обновляется из каждого response.
5. Списки содержат `items[] + total`; `page/pageSize` и фильтры проверяются по контракту.
6. Base URL только от Gravitee; OpenAPI не копируется вручную в отдельную frontend-схему.

## 9. Совместные проверки приёмки

- Start → Save → Load сохраняет все поля `initQuery`, включая Consumers и MV annotations.
- POST/PUT/DELETE в Query Endpoint definition → 400; отсутствие MV Source/field source → 400.
- Duplicate `designId + apiVersion` → 409; новая major создаётся отдельным документом.
- Повторный Save обновляет тот же `queryApiId`; no-op не меняет версию/history.
- Stale version → 409; durable failure → 5xx без committed projection.
- List возвращает полный filtered total, а не число строк страницы; пустой список ≠ 404.
- Все authoring events имеют full document; incremental и clean Rebuild совпадают.
- `sub`, correlation и коды ошибок сохраняются через Gravitee; прямой обход запрещён.
