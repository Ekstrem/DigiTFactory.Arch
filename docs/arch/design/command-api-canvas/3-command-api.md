# Command API: CommandApiCanvas — контракт BE ↔ FE

> **Ревизия:** 0.1, в проектировании  
> **Источники:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [DMA form](../../../../../DMA/src/canvases/CommandApiCanvas.jsx), [DMA schema](../../../../../DMA/src/lib/schema.js)  
> **Отличие:** это authoring API для Command API-документов, а не `endpoints[]` производимого домена

## 1. Общие правила

- Префикс: `/api/v1/command-apis`.
- Authoring-изменения — только `POST`; полный документ сохраняется атомарно.
- `designId + apiVersion` уникально через command-side atomic registration.
- `commandApiId` — отдельный идентификатор документа, не доменный AggregateId.
- После Start — `expectedRevision`, конфликт → **409**. Старое имя `expectedVersion` документа в примерах ниже не является требованием к DTO: [ADR-005](../ADR-005-semantic-versioning.md).
- `X-Correlation-Id: UUID` необязателен; сервер генерирует при отсутствии. Exact retry не
  дублирует событие; token + другой payload → **409**.
- `401/403`, `400`, `404`, `409`, `5xx` сохраняют смысл через Gravitee.
- Frontend и MCP используют одни прикладные операции и один `CommandApiDocument`.

## 2. Authoring-команды

| # | Метод и URI | Операция | Request | Успех |
|---:|---|---|---|---|
| 1 | `POST /api/v1/command-apis` | `StartCommandApi` | `StartCommandApiRequest` | 200 + Draft v1 |
| 2 | `POST /api/v1/command-apis/{id}/draft` | `SaveCommandApiDraft` | `SaveCommandApiDraftRequest` | 200 или no-op 200 |
| 3 | `POST /api/v1/command-apis/{id}/publish` | `PublishCommandApi` | `VersionRequest` | 200 + Published |
| 4 | `POST /api/v1/command-apis/{id}/revise` | `ReviseCommandApi` | `VersionRequest` | 200 + Draft |
| 5 | `POST /api/v1/command-apis/{id}/deprecate` | `DeprecateCommandApi` | `DeprecateRequest` | 200 + Deprecated |

`{id} = commandApiId`. Deprecated терминален; новая major API создаётся отдельным документом.

## 3. Request DTO

### StartCommandApiRequest

```json
{
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "contextName": "Chat",
  "apiVersion": "1.0.0",
  "endpoints": [
    {
      "method": "POST",
      "uri": "/api/v1/chat",
      "command": "SubscriberRequestQuestion",
      "requestDto": "SubscriberRequestQuestionRequest",
      "state": "New"
    }
  ],
  "busEvents": [],
  "requestDtos": [],
  "responseDto": {
    "aggregateId": "Guid",
    "version": "long",
    "result": "Success",
    "reasons": "string[]",
    "isSuccess": true
  }
}
```

`responseDto` — **фиксированный канонический шаблон** (эскиз типов, не данные экземпляра): клиент присылает его дословно, как в примере выше; `reasons` — строка `"string[]"` (не массив), `result` — одно значение enum `Success | Exception | WithWarnings`. Отклонения отклоняются при Publish; типы проверяются уже при Start.

`designId`, `contextName`, `apiVersion` обязательны. **`version` (integer) в запросах не передаётся** —
это монотонная версия документа, сервис возвращает её в ответе; в командах изменения используется
`expectedVersion` (вердикт @AR 2026-12-10, 80009161). Неполный Draft допускает пустые коллекции,
но неизвестные HTTP methods, типы и default substitutions запрещены.

> Request-схема Start содержит **только клиентские поля** (пример выше — норма): серверные поля документа
> (`commandApiId`, `status`, `version`, `contentHash`, `updatedAt`) в запросе отсутствуют; при
> `additionalProperties: false` их отправка — 400 (решение @AR 2026-12-10, вариант А).

### Правила `uri` и `contextName` (проверены живым сервисом 2026-12-10, FE-003)

- `uri` эндпоинта: `/api/v<major>/<contextName>[/{id}/{action}]` — начинается с `/api/v<major>/` (major из
  `apiVersion`), сегмент после версии равен `contextName` (без учёта регистра); **пробелы в `uri` запрещены**.
- Следствие: **`contextName` не содержит пробелов** — с пробелом валидный uri-сегмент невозможен.
- Draft допускает пустой список `endpoints`; правила применяются к каждому объявленному эндпоинту.

### Пустой Command API — `noEndpointsReason` (решение @AR 2026-12-11, по находке @FE 2868b124)

Publish требует **≥1 эндпоинт ИЛИ явный `noEndpointsReason`** (string ≤400). Пустой документ
без причины — непубликуем: пустота обязана быть объявлением, не молчанием. Легитимные случаи:
(1) источник описывает команды через operationId/MCP без HTTP-роутов (Messages, Client, Partners —
03-ddd не называет URI; выдумывать URI запрещено, полный текст таблиц — в sourceFields);
(2) read-only контекст без команд записи (Analytics). Проверка «каждый эндпоинт валиден»
НЕ проверяет непустоту — пятый класс дня.

### `uriName` — slug-сегмент URI (решение @AR 2026-12-11, по факту @MRD 6b9985ad)

Два честных конфликта правила выше: (1) русские `contextName` с пробелами (`Сообщения (Messages)`)
в принципе не могут стать сегментом URI; (2) действующие маршруты продуктов
(`/api/v1/apple-health/…`, `/api/v1/journal/records`) не равны `contextName` — а это живые
прод-роуты 6-msa, менять их значит ломать клиентов.

Поэтому у документа Command API (и Query API) есть опциональное поле **`uriName`** (string,
`[a-z0-9][a-z0-9-]*`, ≤60, без пробелов): если задано, сегмент URI сравнивается с `uriName`,
иначе — с `contextName`. `uriName` — технический идентификатор маршрута; `contextName` остаётся
отображаемым именем контекста. Мигрированные документы получают `uriName` из фактического
префикса 03-ddd (apple-health, catalog, daily-metrics, garmin, journal, portability, privacy,
somatic-series). Пробелы в URI остаются запрещены всегда.

### SaveCommandApiDraftRequest

Все поля документа, кроме `designId`, `commandApiId`, `status` и `version` (включая необязательные
`sourceFields` и `sourceResponseDto` — **симметрично Start**), плюс:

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
  "reason": "Заменено версией 2.0.0; deprecation-окно до 2027-01-31"
}
```

`reason` и deprecation policy сохраняются в доменном состоянии и событии.

## 4. Маппинг `initCmd()` ↔ API

| Состояние DMA | API/домен | Правило |
|---|---|---|
| `contextName` | `contextName` | Согласуется с BCC, не выдумывается |
| `version` | `apiVersion` | SemVer; связано с версией сервиса и deprecation-окном |
| `endpoints[].method` | `endpoints[].method` | Только POST; PUT/DELETE → 400 |
| `endpoints[].uri` | `endpoints[].uri` | `POST /api/v{major}/{context}[/{id}/{action}]` |
| `endpoints[].command` | `endpoints[].command` | Объявленная Handled Command |
| `endpoints[].requestDto` | `endpoints[].requestDto` | Существующий RequestDtoDefinition |
| `endpoints[].state` | `endpoints[].initialState` | Состояние из state machine агрегата |
| `busEvents[].event` | `busEvents[].event` | Внешнее событие, не HTTP endpoint |
| `busEvents[].command` | `busEvents[].command` | Объявленная Handled Command |
| `busEvents[].source` | `busEvents[].source` | Источник события, не секретный endpoint |
| `requestDtos[].name` | `requestDtos[].name` | Уникальное имя DTO в документе |
| `requestDtos[].fields` | `requestDtos[].fields[]` | Структурированные `name,type,required,source,voCorrelation` |
| `requestDtos[].voCorrelation` | `requestDtos[].sourceFields` (в составе исходного текста), после подтверждения — `requestDtos[].fields[].voCorrelation` | Корреляция на уровне DTO в форме — одна на весь DTO; клиент не разносит её по полям. Пока поля не подтверждены, значение сохраняется в тексте `sourceFields` этого DTO; новое поле не вводится (вердикт @AR 2026-12-09, 285878b1) |
| `responseDto` | `sourceResponseDto` в Draft; `responseDto` — после подтверждения | Форма даёт JSON-строку с перечислениями (`result: Success \| Exception \| WithWarnings`, `reasons: string[]`); клиент не выбирает одно значение. Исходная строка уходит в `sourceResponseDto`, канонический `responseDto` заполняется, только когда пользователь подтвердит конкретные значения. Подстановка (`result: "Success"`, пустой `reasons`) запрещена (вердикт @AR 2026-12-09, 285878b1) |

Legacy `fields` как JSON-like строка сохраняется в `sourceFields` до подтверждения типов;
не подменяется автоматически подтверждёнными `FieldDefinition[]`.

Обязательные свойства Response DTO: `aggregateId`, `version`, `result`, `reasons`, `isSuccess`.
В Draft достаточно `sourceResponseDto`; **Publish требует разрешённый `responseDto`** и отклоняет
документ только с `sourceResponseDto`.
`result` = `Success | WithWarnings | Exception`; `reasons` массив, а не `null` по умолчанию.

## 5. Response DTO

```json
{
  "commandApiId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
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
| Start | `CommandApiStarted` | Полный канонический документ |
| Save changed | `CommandApiDraftSaved` | Полный канонический документ |
| Publish | `CommandApiPublished` | Полный документ + Publication |
| Revise | `CommandApiRevised` | Полный документ |
| Deprecate | `CommandApiDeprecated` | Полный документ + Reason |

Created Events производимых доменных агрегатов (`busEvents` и события Aggregate Design)
остаются данными документа и не смешиваются с этими authoring-событиями.

## 7. Обязательная работа backend

1. Реализовать пять authoring-команд, DTO и OpenAPI из одних routes.
2. Разрешить только POST в `endpoints[]`; валидировать Handled Command/InitialState/DTO/codes.
3. Обеспечить атомарную уникальность `designId + apiVersion`, ExpectedVersion и correlation.
4. Сохранять полный документ и детерминированный ContentHash в authoring events.
5. Не заменять неизвестные enum/types/URI/fields defaults и не путать authoring/доменные events.

## 8. Обязательная работа frontend после готовности сервиса

1. `contextName/version` связаны с общим `designId`; для новой major создаётся новый документ.
2. Методы формы ограничены POST; `PUT/DELETE` не предлагаются как документы дизайна.
3. Каждая Handled Command отображается в endpoint, bus event или явное «без маршрута» с причиной.
4. Повторный Save идёт в `/draft`; `_apiVersion` обновляется из каждого response.
5. Сохранять все `fields/voCorrelation` без превращения JSON-like в непроверенные defaults.
6. Base URL только от Gravitee; OpenAPI не копируется вручную в отдельную frontend-схему.

## 9. Совместные проверки приёмки

- Start → Save → Load сохраняет все поля `initCmd`, включая bus events и correlations.
- PUT/DELETE в endpoint → 400; POST с несуществующей Handled Command/InitialState → 400.
- Duplicate `designId + apiVersion` → 409; новая major создаётся отдельным документом.
- Повторный Save обновляет тот же `commandApiId`; no-op не меняет версию/history.
- Stale version → 409; durable failure → 5xx без committed projection.
- Все authoring events имеют full document; incremental и clean Rebuild совпадают.
- `sub`, correlation и коды ошибок сохраняются через Gravitee; прямой обход запрещён.
