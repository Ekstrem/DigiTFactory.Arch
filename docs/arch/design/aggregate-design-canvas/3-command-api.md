# Command API: AggregateDesignCanvas — контракт BE ↔ FE

> **Ревизия:** 0.1, в проектировании  
> **Источники:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [DMA form](../../../../../DMA/src/canvases/AggregateCanvas.jsx), [DMA schema](../../../../../DMA/src/lib/schema.js), [BCC Command API](../bounded-context-canvas/3-command-api.md)

## 1. Общие правила

- Префикс: `/api/v1/aggregate-designs`.
- Изменение состояния — только `POST`; sectional-команды для VO/transitions/invariants/
  commands/events отсутствуют: документ сохраняется атомарно.
- `designId` получен от BCC; `aggregateKey` различает агрегаты внутри дизайна.
- Пара `designId + aggregateKey` уникальна через command-side atomic registration;
  read-side unique index лишь проверяет инвариант, но не обеспечивает его.
- `aggregateDesignId` — отдельный идентификатор документа, не моделируемого агрегата.
- После Start — `expectedRevision`, конфликт → **409**. Старое имя `expectedVersion` документа в примерах ниже не является требованием к DTO: [ADR-005](../ADR-005-semantic-versioning.md).
- `X-Correlation-Id: UUID` необязателен; сервер генерирует при отсутствии. Exact retry не
  дублирует событие; token + другой payload → **409**.
- `401/403`, `400`, `404`, `409`, `5xx` имеют различный смысл и проходят Gravitee без подмены.
- Frontend и MCP используют одни прикладные операции и один `AggregateDesignDocument`.

## 2. Команды

| # | Метод и URI | Операция | Request | Успех |
|---:|---|---|---|---|
| 1 | `POST /api/v1/aggregate-designs` | `StartAggregateDesign` | `StartAggregateDesignRequest` | 200 + Draft v1 |
| 2 | `POST /api/v1/aggregate-designs/{id}/draft` | `SaveAggregateDesignDraft` | `SaveAggregateDesignDraftRequest` | 200 или no-op 200 |
| 3 | `POST /api/v1/aggregate-designs/{id}/publish` | `PublishAggregateDesign` | `VersionRequest` | 200 + Published |
| 4 | `POST /api/v1/aggregate-designs/{id}/revise` | `ReviseAggregateDesign` | `VersionRequest` | 200 + Draft |
| 5 | `POST /api/v1/aggregate-designs/{id}/deprecate` | `DeprecateAggregateDesign` | `DeprecateRequest` | 200 + Deprecated |

`{id} = aggregateDesignId`. Deprecated терминален; для новой модели создаётся новый документ.

## 3. Request DTO

### StartAggregateDesignRequest

```json
{
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "aggregateKey": "chat",
  "name": "Chat",
  "createdWhen": "Абонент задаёт вопрос",
  "endsWhen": "Сессия закрыта",
  "description": "Сессия чата поддержки",
  "valueObjects": [],
  "transitions": [],
  "invariants": [],
  "policies": [],
  "commands": [],
  "events": [],
  "tps": "",
  "concurrency": "",
  "onePerClient": null,
  "eventsPerLife": "",
  "lifetime": "",
  "snapshots": ""
}
```

`designId`, `aggregateKey`, `name`, `createdWhen` обязательны. Неполный Draft допускает
пустые коллекции/значения, но неизвестные типы и default substitutions запрещены.

### SaveAggregateDesignDraftRequest

Все поля документа, кроме `designId`, `aggregateKey` и `aggregateDesignId`, плюс:

```json
{ "expectedVersion": 3 }
```

Идентичность не меняется через Draft. Для смены `aggregateKey` нужен отдельный контракт.

### VersionRequest / DeprecateRequest

```json
{ "expectedVersion": 3 }
```

```json
{ "expectedVersion": 3, "reason": "Модель заменена новой версией агрегата" }
```

`reason` сохраняется в доменном состоянии и событии.

## 4. Маппинг `initAgg()` ↔ API

| Состояние DMA | API/домен | Правило |
|---|---|---|
| `name` | `name` | Обязательное имя моделируемого агрегата |
| `createdWhen` | `createdWhen` | Условие создания; обязательно при Start |
| `endsWhen` | `endsWhen` | Условие завершения; может уточняться в Draft |
| `description` | `description` | Обязательно при Publish |
| `valueObjects[].name` | `valueObjects[].name` | Уникальное имя VO в документе |
| `valueObjects[].props` | `valueObjects[].sourceProps` | Исходный текст передается как есть в `sourceProps`; `attributes[]` заполняется только подтвержденными атрибутами. Пока форма не даёт структурированных атрибутов — `attributes` пустой, документ остаётся Draft с unresolved props (вердикт @AR 2026-12-09, 677e415b) |
| `valueObjects[].isRoot` | `valueObjects[].isRoot` | `Да→true`, `Нет→false`; ровно один true |
| `transitions[].from` | `transitions[].from` | Объявленное состояние |
| `transitions[].command` | `transitions[].command` | Объявленная Handled Command |
| `transitions[].to` | `transitions[].to` | Объявленное состояние |
| `invariants[].text` | `invariants[].text` | Непустое правило; validator/result добавляются без скрытых defaults |
| `policies[].text` | `policies[].sourceText` | Клиент не разбивает текст на условие и действие — это выдумывание. Текст идёт в `sourceText`; такая policy допустима в Draft. Для Publish каждая policy должна быть разрешена в `condition` + `action` (пользователь подтверждает разбивку в форме). Дублировать текст в оба поля запрещено (вердикт @AR 2026-12-09, 677e415b) |
| `commands[].name` | `commands[].name` | Уникальная команда в документе |
| `commands[].inputVo` | `commands[].inputVo[]` | Только объявленные VO |
| `commands[].description` | `commands[].description` | Смысл операции |
| `events[].name` | `events[].name` | Уникальное событие в документе |
| `events[].changedVo` | `events[].changedVo[]` | Только объявленные VO |
| `events[].when` | `events[].when` | Связь с командой/условием порождения |
| `tps` | `tps` | Ожидаемая нагрузка, не измерение |
| `concurrency` | `concurrency` | Описание конкурентности |
| `onePerClient` | `onePerClient` | `Да→true`, `Нет→false`, пусто→null |
| `eventsPerLife` | `eventsPerLife` | Ожидаемое число/диапазон событий |
| `lifetime` | `lifetime` | Ожидаемый lifecycle |
| `snapshots` | `snapshots` | Требование/обоснование, не выбранный автоматически профиль |

`initialState` команды выводится только из однозначных transitions. При нескольких возможных
начальных состояниях или их отсутствии формируется вопрос, а не выбирается первая строка.

Пустые строки таблиц игнорируются. Незаполненные обязательные поля проверяются при Publish.

## 5. Response DTO

```json
{
  "aggregateDesignId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "aggregateKey": "chat",
  "version": 4,
  "status": "Draft",
  "result": "Success",
  "reasons": [],
  "isSuccess": true
}
```

- No-op → 200 с прежней версией/status, новых события/history нет.
- `WithWarnings` → 200 с причинами; `Exception` → 400.
- ExpectedVersion или duplicate `designId + aggregateKey` → 409.
- Отсутствие документа → 404, durable/infrastructure failure → 5xx с correlation.

## 6. Авторинговые события

| Операция | Событие | Payload |
|---|---|---|
| Start | `AggregateDesignStarted` | Полный канонический документ |
| Save changed | `AggregateDesignDraftSaved` | Полный канонический документ |
| Publish | `AggregateDesignPublished` | Полный документ + Publication |
| Revise | `AggregateDesignRevised` | Полный документ |
| Deprecate | `AggregateDesignDeprecated` | Полный документ + Reason |

Created Events описываемого агрегата (`events[]` в документе) — отдельная предметная модель,
а не authoring events этого API. Их нельзя смешивать.

## 7. Обязательная работа backend

1. Реализовать пять команд, DTO и OpenAPI из одних routes; sectional routes не добавлять.
2. Проверить Root, команды, события, transitions и полноту Publish по Aggregate Canvas.
3. Обеспечить атомарную уникальность `designId + aggregateKey`, ExpectedVersion и correlation.
4. Сохранять полный документ в authoring events и детерминированный ContentHash.
5. Не использовать enum/default fallback, `props` как подтверждённые типы или `total=rows.Count`.

## 8. Обязательная работа frontend после готовности сервиса

1. Форма использует `designId + aggregateKey` и `aggregateDesignId`; Start только для нового документа.
2. Повторный Save идёт в `/draft`; `_apiVersion` обновляется из каждого response.
3. Сохранять `isRoot`, `onePerClient`, все строки команд/событий/transitions без потери порядка.
4. Показывать вопросы валидации и unresolved `props/inputVo/changedVo`, не заменять их defaults.
5. Base URL только от Gravitee; OpenAPI не копируется вручную в отдельную frontend-схему.

## 9. Совместные проверки приёмки

- Start двух разных агрегатов одного `designId` работает; duplicate `aggregateKey` → 409.
- Start → Save → Load сохраняет все поля `initAgg`, включая `isRoot`, transitions и события.
- Несколько начальных состояний команды даёт вопрос, а не выбор первой строки.
- Повторный Save обновляет тот же `aggregateDesignId`; no-op не меняет версию/history.
- Stale version → 409; durable failure → 5xx без committed projection.
- Unknown enum/тип → 400, не default; публикация неполного документа → 400.
- Все authoring events имеют full document; incremental и clean Rebuild совпадают.
- Прямой доступ мимо Gravitee запрещён; `sub`, correlation и коды ошибок сохраняются.
