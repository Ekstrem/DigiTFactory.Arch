# Query API: QueryApiCanvas — реестр, документы и OpenAPI

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [CommandApi Query API](../command-api-canvas/4-query-api.md)  
> **Топология:** DMA/MCP → Gravitee → QueryApi Read Store; Domain/Event Store не участвуют

## 1. HTTP-эндпоинты

| # | Метод | URI | Назначение | Response |
|---:|---|---|---|---|
| 1 | GET | `/api/v1/query-apis/{id}` | Полный Query API Document | `QueryApiDetailResponse` |
| 2 | GET | `/api/v1/query-apis?designId=&apiVersion=&status=&q=&page=&pageSize=` | Реестр и фильтры | `QueryApiListResponse` |
| 3 | GET | `/api/v1/query-apis/by-design/{designId}` | Все версии дизайна, 0..N | `QueryApiDetailResponse[]` |
| 4 | GET | `/api/v1/query-apis/by-design/{designId}/{apiVersion}` | Одна версия дизайна, 0 или 1 | `QueryApiDetailResponse[]` |
| 5 | GET | `/api/v1/query-apis/{id}/openapi` | OpenAPI, сгенерированный из документа | `application/json` / `application/yaml` |
| 6 | GET | `/api/v1/query-apis/{id}/markdown` | Документы дизайнаический Markdown | `text/markdown` |
| 7 | GET | `/api/v1/query-apis/{id}/versions` | История версий документа | `QueryApiVersionListResponse` |

`{id} = queryApiId`. Статические маршруты регистрируются до динамического `/{id}`,
если этого требует router.

## 2. Реестр «выбрать существующий или создать новый»

Реестр — read-side `GET /api/v1/query-apis`; отдельного `SelectQueryApi` не требуется.

### Поток выбора

1. Клиент получает версии по `designId`, фильтрует `apiVersion`, `status`, `q` и страницы.
2. Выбор выполняется по паре **`designId + apiVersion`**, а не по `contextName`.
3. Для отображения достаточно `designId + contextName + apiVersion + status`.
4. Перед изменением клиент перечитывает detail и использует актуальную `version`.
5. «Создать новый» вызывает Start; выбор существующего не вызывает Start.
6. Для новой major создаётся новый `queryApiId`, а не перезапись предыдущей версии.

### Карточка реестра

`queryApiId + designId + contextName + apiVersion + status + version + updatedAt`.
Первые пять полей используются для выбора/отображения, остальные — для сортировки и concurrency.

## 3. Response DTO

### QueryApiDetailResponse

```text
queryApiId, designId, contextName, apiVersion,
endpoints[], responseDtos[], consumers[],
status, version, updatedAt
```

Все поля соответствуют `initQuery()`: `method`, `uri`, `description`, `responseDto`,
`mvSource`, `name`, `fields`, `consumer`, `endpoints`, `purpose`.

Legacy `sourceFields` возвращается отдельно от подтверждённых `fields[]`, чтобы не выдавать
аннотированный текст за подтверждённые MV Sources.

То же для `consumers[].endpoints`: форма даёт свободный текст (`"GET /api/v1/chat/{id}, GET /api/v1/chat"`).
Клиент не разбивает его по запятой. В Draft передаётся `endpoints: []` и исходный текст в
`consumers[].sourceFields` (строка); `endpoints[]` заполняется после подтверждения пользователем.
**Publish требует, чтобы у каждого endpoint был потребитель с разрешёнными `endpoints[]`**
(вердикт @AR 2026-12-09, 65839c74).

### QueryApiListResponse

```json
{
  "items": [
    {
      "queryApiId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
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
- Сортировка: `updatedAt DESC`, затем `queryApiId`.
- `q` ищет по `contextName` через согласованный trigram index.
- Уникальность — `(designId, apiVersion)`.

### QueryApiVersionListResponse

```json
{
  "items": [
    {
      "version": 4,
      "status": "Draft",
      "contentHash": "9f2c…",
      "eventName": "QueryApiDraftSaved",
      "changedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

`eventName` — authoring event, `changedAt` — persisted event timestamp.

## 4. OpenAPI и Markdown

- OpenAPI генерируется детерминированно из сохранённого документа: GET routes, DTO,
  фильтры, pagination, коды и `info.version = apiVersion`.
- Для Gravitee production import используется **Published** OpenAPI. Draft — только preview.
- OpenAPI сохраняется/проверяется в Git и импортируется в APIM; ручной авторинг в APIM запрещён.
- Markdown представляет те же данные в человекочитаемой форме: одинаковый документ →
  одинаковые OpenAPI и Markdown, без второго источника схемы.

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
| Gravitee | `GET /{id}/openapi` | Импорт опубликованного Query API |
| Реализация Query Side | Detail и OpenAPI | GET Endpoints, Response DTO, фильтры и MV Sources |
| MaterializedViews | Detail | Обратная связь о недостающих колонках/индексах |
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
