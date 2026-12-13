# Query API: CommandApiCanvas — реестр, документы и OpenAPI

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [BCC Query API](../bounded-context-canvas/4-query-api.md)  
> **Топология:** DMA/MCP → Gravitee → CommandApi Read Store; Domain/Event Store не участвуют

## 1. HTTP-эндпоинты

| # | Метод | URI | Назначение | Response |
|---:|---|---|---|---|
| 1 | GET | `/api/v1/command-apis/{id}` | Полный Command API Document | `CommandApiDetailResponse` |
| 2 | GET | `/api/v1/command-apis?designId=&apiVersion=&status=&q=&page=&pageSize=` | Реестр и фильтры | `CommandApiListResponse` |
| 3 | GET | `/api/v1/command-apis/by-design/{designId}` | Все версии дизайна, 0..N | `CommandApiDetailResponse[]` |
| 4 | GET | `/api/v1/command-apis/by-design/{designId}/{apiVersion}` | Одна версия дизайна, 0 или 1 | `CommandApiDetailResponse[]` |
| 5 | GET | `/api/v1/command-apis/{id}/openapi` | OpenAPI, сгенерированный из документа | `application/json` / `application/yaml` |
| 6 | GET | `/api/v1/command-apis/{id}/markdown` | Человекочитаемый документы дизайнаический Markdown | `text/markdown` |
| 7 | GET | `/api/v1/command-apis/{id}/versions` | История версий документа | `CommandApiVersionListResponse` |

`{id} = commandApiId`. Статические маршруты `/by-design/...`, `/openapi`, `/markdown`,
`/versions` регистрируются до динамического `/{id}`, если этого требует router.

## 2. Реестр «выбрать существующий или создать новый»

Реестр — read-side `GET /api/v1/command-apis`; отдельного `SelectCommandApi` не требуется.

### Поток выбора

1. Клиент получает версии по `designId`, фильтрует `apiVersion`, `status`, `q` и страницы.
2. Выбор выполняется по паре **`designId + apiVersion`**, а не по `contextName`.
3. Для отображения достаточно `designId + contextName + apiVersion + status`.
4. Перед изменением клиент перечитывает detail и берёт актуальную `version`.
5. «Создать новый» вызывает Start; выбор существующего не вызывает Start.
6. Для новой major создаётся новый `commandApiId`, а не перезапись предыдущей версии.

### Карточка реестра

`commandApiId + designId + contextName + apiVersion + status + version + updatedAt`.
Первые пять полей используются для выбора/отображения, остальные — для сортировки и concurrency.

## 3. Response DTO

### CommandApiDetailResponse

```text
commandApiId, designId, contextName, apiVersion,
endpoints[], busEvents[], requestDtos[], responseDto,
status, version, updatedAt
```

Все поля соответствуют `initCmd()`: `method`, `uri`, `command`, `requestDto`, `state`,
`event/source`, `name`, `fields`, `voCorrelation` и единый Operation Response.

Legacy `sourceFields` возвращается отдельно от подтверждённых `fields[]`, чтобы не выдавать
неразобранный JSON-like текст за типизированную схему.

### CommandApiListResponse

```json
{
  "items": [
    {
      "commandApiId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
      "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
      "contextName": "Chat",
      "apiVersion": "1.0.0",
      "status": "Published",
      "version": 4,
      "updatedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 137,
  "page": 1,
  "pageSize": 20
}
```

- `total` — полное число версий после фильтров, не `items.Count`.
- `page` 1-based, `pageSize ≤ 100`.
- Сортировка: `updatedAt DESC`, затем `commandApiId`.
- `q` ищет по `contextName` через согласованный trigram index.
- Уникальность — `(designId, apiVersion)`.

### CommandApiVersionListResponse

```json
{
  "items": [
    {
      "version": 4,
      "status": "Draft",
      "contentHash": "9f2c…",
      "eventName": "CommandApiDraftSaved",
      "changedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

`eventName` — authoring event, `changedAt` — persisted event timestamp.

## 4. OpenAPI и Markdown

- OpenAPI генерируется детерминированно из сохранённого документа: routes, DTO, коды,
  correlations, `info.version = apiVersion` и deprecation metadata.
- Для Gravitee production import используется **Published** OpenAPI. Draft может быть preview,
  но не считается готовым deployment-контрактом и помечается соответствующим status.
- OpenAPI сохраняется/проверяется в Git и импортируется в APIM; ручной авторинг в APIM запрещён.
- Markdown представляет те же данные в человекочитаемой форме и не является вторым источником
  схемы: одинаковый документ → одинаковые OpenAPI и Markdown.

## 5. Правила чтения

- Query Side читает только Read Store; Aggregate/Event Store и доменная валидация не вызываются.
- `by-design` возвращает 0..N версий; `by-design/{apiVersion}` — 0 или 1.
- Ошибки: `400` — невалидные фильтры/version/page; `404` — документ/история/OpenAPI не найдены;
  `401/403` — периметр; `5xx` — инфраструктура. Gravitee сохраняет их смысл.
- Прямой доступ к Read Store или сервису мимо Gravitee запрещён.

## 6. Потребители

| Потребитель | Эндпоинты | Назначение |
|---|---|---|
| DMA | Реестр, `by-design`, detail, Markdown | Выбор/создание версии и редактирование |
| MCP-клиент | Те же read models | Операции агента без отдельного DTO |
| Gravitee | `GET /{id}/openapi` | Импорт опубликованного API и версий |
| MaterializedViews | Detail | Created Events и изменённые VO |
| QueryApiCanvas | Detail | Result/version/error semantics |
| Аудит | `GET /{id}/versions` | История изменений и происхождение |

## 7. Обязательные контрактные проверки

1. Реестр возвращает `designId + apiVersion`, contextName/status и полный filtered total.
2. `by-design` поддерживает несколько версий; `by-design/{apiVersion}` — 0/1.
3. Выбор существующего не вызывает Start; новая major создаётся отдельным документом.
4. Перед Save клиент перечитывает detail и использует актуальную version; stale → 409.
5. Все queries читают только MV; Domain/Event Store не вызываются.
6. OpenAPI детерминирован, `info.version = apiVersion`, production import только Published.
7. Одинаковый документ даёт одинаковые OpenAPI и Markdown без ручных копий.
8. History содержит authoring `eventName`, `contentHash`, `changedAt`; no-op строки нет.
9. Legacy `sourceFields` не выдаётся за подтверждённые `fields[]`.
10. Gravitee сохраняет `sub`, correlation и семантику ошибок; прямой обход запрещён.
