# Command API: BoundedContextCanvas — контракт BE ↔ FE

> **Ревизия:** 0.5, в проектировании (AR-002; 0.5 — `sourceFields` в Start/Save, решение @AR 2026-12-09)  
> **Источники:** [Discovery 0.1](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/3-command-api.md), [DMA form](../../../../../DMA/src/canvases/BoundedContextCanvas.jsx), `DMA/src/lib/bc-api.js` и `DMA/src/components/ApiPanel.jsx` как на `main` `aaeab9c` (удалены в FE-001, PR #3)  
> **Назначение:** единый контракт для backend @MRD и frontend-задачи DMA, без sectional-копий

## 1. Общие правила

- Префикс: `/api/v1/bounded-contexts` (**plural**, не `/bounded-context`).
- Все команды изменения — `POST`; старые восемь sectional endpoints не поддерживаются.
- Frontend и MCP используют одни прикладные операции и один `CanvasDocument`.
- Полный документ сохраняется атомарно через `/draft`; каждый Save после Start обновляет
  тот же агрегат, а не создаёт новый.
- `designId` обязателен. Для BCC `aggregateId = designId`: это обеспечивает 0/1 BCC на design
  через atomic first append, а не read-side проверку.
- После Start — `expectedRevision`, конфликт → **409**. По [ADR-005](../ADR-005-semantic-versioning.md) старое имя `expectedVersion` в примерах ниже — история, не требование к DTO; `revision` берётся из точного документа, не из EDM Version. При Save учитывать хеш аннотаций по действующей схеме.
- `X-Correlation-Id: UUID` необязателен для обратной совместимости. При отсутствии сервер
  генерирует token. Exact retry не создаёт второй event; token + другой payload → **409**.
- `401/403` — периметр; `400` — malformed input/инвариант; `404` — агрегат не найден;
  `409` — ExpectedVersion/correlation/storage concurrency; `5xx` — durable/infrastructure error
  с correlation. Gateway не подменяет смысл кодов.

## 1.1. Топология DMA ↔ Gravitee ↔ сервис

**Решение владельца 2026-12-08:** интерфейс DMA сейчас не менять; интеграция выполняется
после появления сервисов и **только через Gravitee, не напрямую**.

```text
DMA → Caddy → Gravitee (public API + OpenAPI lifecycle + действующие политики) → BCC Service (Rust)
```

- Публичный Base URL и маршруты назначает @DO отдельной deployment-конфигурацией;
  `localhost:5000` допустим только как local dev baseline, не как production-контракт.
- Внешние пути остаются `/api/v1/bounded-contexts...`; внутренний адрес сервиса в DMA не зашивается.
- OpenAPI поставляется из кода в Git → импортируется в Gravitee. Gravitee не является местом
  ручного авторинга спецификации и не создаёт второй источник DTO.
- `X-Correlation-Id`, тела `401/400/409/5xx` и уже используемая подтверждённая идентичность проходят без смысловой подмены. Сохранять действующие проверки, не вводить новые из проекта D9.
- Публичный `/health` и его маршрутизация фиксируются @DO; бизнес-запрос списка не используется
  как health check.
- Прямой доступ DMA к сервису мимо Gravitee в acceptance не разрешён.

## 2. Команды

| # | Метод и URI | Операция | Request | Успех |
|---:|---|---|---|---|
| 1 | `POST /api/v1/bounded-contexts` | `StartCanvas` | `StartCanvasRequest` | 200 + Draft v1 |
| 2 | `POST /api/v1/bounded-contexts/{id}/draft` | `SaveCanvasDraft` | `SaveCanvasDraftRequest` | 200 или no-op 200 |
| 3 | `POST /api/v1/bounded-contexts/{id}/publish` | `PublishCanvas` | `VersionRequest` | 200 + Published |
| 4 | `POST /api/v1/bounded-contexts/{id}/revise` | `ReviseCanvas` | `VersionRequest` | 200 + Draft |
| 5 | `POST /api/v1/bounded-contexts/{id}/deprecate` | `DeprecateCanvas` | `DeprecateRequest` | 200 + Deprecated |

`{id}` = `designId` = `aggregateId`. `Revise` из `Deprecated` отсутствует: Deprecated терминален;
для замены создаётся новый Canvas с новым `designId`.

## 3. Request DTO и маппинг DMA → BE

### StartCanvasRequest

```json
{
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "name": "Chat",
  "purpose": "Управление обращениями",
  "classification": "Core",
  "role": "Execution",
  "inbound": [],
  "outbound": [],
  "language": [],
  "decisions": [],
  "assumptions": [],
  "relationships": [],
  "sourceFields": { "sourceRef": "Chat/03-ddd/BC-Messages" }
}
```

`designId` и `name` обязательны уже при Start. Остальные поля могут быть неполными в Draft,
но `null`/отсутствие не превращается в default enum. Публикация проверяет полноту отдельно.

**`sourceFields`** (ревизия 0.5) — необязательный объект с произвольными ключами
(`additionalProperties: true`, как в [канонической схеме](../../schemas/bounded-context-canvas.schema.json)).
Правила одни для всех пяти сервисов:

- принимается `Start` и `SaveDraft`, сохраняется в документе, возвращается в `CanvasDetailResponse`;
- не входит в `ContentHash`, но изменение только `sourceFields` **НЕ no-op** (ревизия по ee13e55,
  2026-12-11): `SaveDraft` с diff `sourceFields` **применяет и сохраняет** изменения; request fingerprint
  учитывает `sourceFields`. До ee13e55 такой save был молчаливым no-op — правки аннотаций терялись
  (инцидент 2026-12-11);
- **не поднимает `modelEdition` и `revision`** (ADR-005, решение владельца 2026-12-13): `modelEdition`,
  `revision` и `contentHash` остаются прежними, меняется только `sourceFieldsHash` (хеш аннотаций,
  не счётчик). Критерий применения аннотаций — readback значения, а не приращение номера;
- не влияет на канонические поля и инварианты, ничего не подразумевается и не типизируется;
- пустой или отсутствующий объект допустим; `null` — нет.

Кто его заполняет: миграция (provenance `sourceRef/sourceSha/sourceFormat/sourceKind/originalHash/
migrationRunId` и неразобранные legacy-поля) и клиент DMA для исходных аннотаций. Без него миграция
не может выполнить своё правило «исходник сохранён без потерь»: запрос `Start` с `sourceFields`
обязан проходить, а не отклоняться как неизвестное поле.

### SaveCanvasDraftRequest

Те же поля документа, **без `designId`** (включая необязательный `sourceFields`), плюс:

```json
{ "expectedVersion": 3 }
```

### VersionRequest / DeprecateRequest

```json
{ "expectedVersion": 3 }
```

```json
{ "expectedVersion": 3, "reason": "Контекст объединён с Billing" }
```

`reason` сохраняется в доменном состоянии и событии.

## 4. Маппинг полей `initBC()` ↔ API

| Состояние DMA | API/домен | Правило |
|---|---|---|
| `name` | `name` | Не `technicalName`; обязательное, 1–120 |
| `purpose` | `purpose` | Не `businessPurpose`; обязательно при Publish |
| `classification` | `classification` | `core→Core`, `supporting→Supporting`, `generic→Generic`; неизвестное → 400 |
| `role` | `role` | `execution→Execution`, `gateway→Gateway`, `analysis→Analysis`; неизвестное → 400 |
| `inbound[].who` | `inbound[].who` | Сохраняется при roundtrip |
| `inbound[].what` | `inbound[].what` | Сохраняется при roundtrip |
| `inbound[].format` | `inbound[].format` | Не заменяется `""` |
| `outbound[].whom` | `outbound[].whom` | Документы каноническое имя для получателя; не `technicalName` |
| `outbound[].what` | `outbound[].what` | Сохраняется при roundtrip |
| `outbound[].format` | `outbound[].format` | Не заменяется `""` |
| `language[].term` | `language[].term` | Непустой у непустой строки |
| `language[].definition` | `language[].definition` | Не заменяется `"—"`; обязателен при Publish |
| `decisions[].text` | `decisions[].text` | Без искусственного `rationale` |
| `assumptions[].text` | `assumptions[].text` | Без искусственного `risk` |
| `dependencies[].context` | `relationships[].targetContext` | Не `targetContextId=000…` |
| `dependencies[].type` | `relationships[].pattern` | Таблица ниже; неизвестное → 400 |
| `_apiId` (служебное) | `id` / `{id}` | Сохраняется между Start/Save/Load |
| Ревизия загруженного документа | `expectedRevision` | Не `apiVersion` и не версия агрегата EDM |
| `_designId` (служебное) | `designId` | Идентификатор дизайна BCC, не общий ключ пяти документов |

Пустые строки таблиц игнорируются. Непустая responsibility требует `who/whom`, `what`, `format`.
Поле `direction` вычисляется по принадлежности к inbound/outbound и не дублируется в DTO.

### IntegrationPattern

| DMA `dependencies[].type` | API `pattern` |
|---|---|
| SharedKernel | SharedKernel |
| Partners | Partnership |
| ClientSuppliers | CustomerSupplier |
| Conformist | Conformist |
| AntiCorruptionLayer | AnticorruptionLayer |
| OpenHostService | OpenHostService |
| PublishedLanguage | PublishedLanguage |
| SeparateWays | SeparateWays |

Никакого fallback в `Core`, `Execution` или `SeparateWays` для неизвестного значения.

## 5. Response DTO

```json
{
  "aggregateId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
  "version": 4,
  "status": "Draft",
  "result": "Success",
  "reasons": [],
  "isSuccess": true
}
```

- `aggregateId` и `designId` совпадают по D6.
- No-op: `200` с текущими `version/status`, новых события/history нет.
- `WithWarnings` также → 200 и содержит непустые `reasons`.
- `Exception` → 400 с причинами; version conflict → 409, а не Exception/400.

## 6. Обязательная работа backend @MRD

1. Реализовать ровно пять команд и DTO выше; OpenAPI генерируется из тех же routes/DTO.
2. Проверять name, enums, blank rows, Term, Responsibility, Relationship и Publish completeness.
3. Сохранять полный документ в событиях, включая `Publication` и `Deprecate.reason`.
4. Обеспечить ExpectedVersion → 409, no-op, durable-first и correlation idempotency.
5. Не использовать старые sectional routes, C# fallback-и, `technicalName/ownerTeam`,
   `targetContextId=000…` или `total=rows.Count` текущей страницы.

## 7. Обязательная работа frontend DMA (после появления сервиса, отдельная задача владельца)

До готовности BCC Service и Gravitee интерфейс DMA не меняется (FE-001 в паузе).
После готовности:

1. **`bc-api.js`:** заменить orchestration из восьми sectional вызовов на Start/Save/Publish/
   Revise/Deprecate; сохранять `_apiId`, `_apiVersion`, `_designId`; повторный Save идёт в `/draft`,
   а не в Start; реализовать полный roundtrip всех полей и 400/404/409.
2. **`ApiPanel.jsx`:** различить Start и Save по `_apiId`; список читает `name/status`,
   не `technicalName/ownerTeam`; health check использует `/health`, а не бизнес-запрос;
   загрузка идёт через `/by-design/{designId}` или `/{id}`.
3. **`BoundedContextCanvas.jsx`:** сохранять все `who/whom/format`; не вводить defaults;
   enum mapping только по таблице; пустые строки не отправлять как фактические значения.
4. **`App.jsx`:** хранить общий `designId` пяти артефактов; канонический порядок вкладок —
   Query API №4, MV №5; экспорт и серверный Markdown не создают второй источник правды.
5. Не редактировать независимую схему frontend: типы генерируются/сверяются с OpenAPI backend.
6. `bc-api.js` обращается только к публичному Base URL Gravitee, назначенному @DO;
   прямых обращений к внутреннему BCC Service нет.

## 8. Совместные BE+FE проверки приёмки

| Сценарий | Ожидание |
|---|---|
| Start → Save → Load | Все поля совпадают, включая who/whom/format и relationships |
| Повторный Save | Тот же `id`, новая версия; нового Canvas нет |
| Save без изменений | 200 с прежней версией; события/history нет |
| Save с устаревшей версией | 409; документ и история не изменились |
| Неизвестный enum | 400, никакого default |
| Пустой `purpose` при Publish | 400, Draft сохраняется |
| Старый список | `name/status` отображаются корректно; total = полное filtered count |
| Retry с тем же token/payload | Тот же результат, второго события нет |
| Token + другой payload | 409 |
| DMA мимо Gravitee | Прямой внутренний адрес сервиса не используется и недоступен для acceptance |
| Gravitee → сервис | `sub`, correlation и `401/400/409/5xx` сохраняют смысл; нет подмены 5xx на безразличный 502 |
| Gravitee недоступен | Срабатывает probe/alert и проверенный runbook; отсутствие пробы = UNKNOWN, не OK |
| OpenAPI/frontend drift | Красный гейт до приёмки |

Этот документ является общим входом для backend MRD-001 и отдельной frontend-задачи DMA.
