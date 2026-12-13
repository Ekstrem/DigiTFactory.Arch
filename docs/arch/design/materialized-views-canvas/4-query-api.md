# Query API: MaterializedViewsCanvas — реестр, документы и OpenAPI

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [QueryApi Query API](../query-api-canvas/4-query-api.md)  
> **Топология:** DMA/MCP → Gravitee → MaterializedViews Read Store; Domain/Event Store не участвуют

## 1. HTTP-эндпоинты

| # | Метод | URI | Назначение | Response |
|---:|---|---|---|---|
| 1 | GET | `/api/v1/materialized-views/{id}` | Полный MV Document | `MaterializedViewDetailResponse` |
| 2 | GET | `/api/v1/materialized-views?designId=&viewKey=&status=&q=&page=&pageSize=` | Реестр и фильтры | `MaterializedViewListResponse` |
| 3 | GET | `/api/v1/materialized-views/by-design/{designId}` | MV Document дизайна, 0 или 1 | `MaterializedViewDetailResponse[]` |
| 4 | GET | `/api/v1/materialized-views/by-design/{designId}/{viewKey}` | Документ с выбранной View, 0 или 1 | `MaterializedViewDetailResponse[]` |
| 5 | GET | `/api/v1/materialized-views/{id}/openapi` | OpenAPI, сгенерированный из документа | `application/json` / `application/yaml` |
| 6 | GET | `/api/v1/materialized-views/{id}/markdown` | Документы дизайнаический Markdown | `text/markdown` |
| 7 | GET | `/api/v1/materialized-views/{id}/versions` | История версий документа | `MaterializedViewVersionListResponse` |

`{id} = materializedViewId`. Статические маршруты регистрируются до динамического `/{id}`,
если этого требует router.

## 2. Реестр «выбрать существующий или создать новый»

Реестр — read-side `GET /api/v1/materialized-views`; отдельного `SelectMaterializedView`
контракта нет. Выбор существующего документа/View не меняет состояние.

### Поток выбора

1. Клиент получает документы по `designId`, фильтрует `viewKey`, `status`, `q` и страницы.
2. Выбор конкретной View выполняется по паре **`designId + viewKey`**, а не по `tableName`.
3. `by-design` возвращает 0 или 1 MV Document, внутри которого может быть **0..N Views**.
4. `by-design/{viewKey}` возвращает 0 или 1 документ с выбранной View и необходимым контекстом.
5. Перед изменением клиент перечитывает detail и использует актуальную `version`.
6. «Создать новый» вызывает Start; выбор существующего не вызывает Start.

### Карточка реестра

`materializedViewId + designId + contextName + status + version + updatedAt + viewsSummary[]`.
`viewsSummary` содержит `viewKey`, `tableName`, `type`, `readModelClass`, чтобы выбрать View
без загрузки полного документа.

## 3. Response DTO

### MaterializedViewDetailResponse

```text
materializedViewId, designId, contextName,
views[], status, version, updatedAt
```

Каждая View содержит `viewKey`, `tableName`, `type`, `queryApi`, `readModelClass`,
`columns[]`, `projections[]`, `indexes[]` и полностью соответствует `emptyView()` в DMA.

`columns[]` включает `column`, `dbType`, `source`, `queryDto`; `projections[]` —
`event`, `action`, `affected`; `indexes[]` — текстовые PK/IX/UNIQUE/Trigram определения.

### MaterializedViewListResponse

```json
{
  "items": [
    {
      "materializedViewId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
      "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
      "contextName": "Chat",
      "status": "Published",
      "version": 4,
      "updatedAt": "2026-01-01T10:00:00Z",
      "viewsSummary": [
        { "viewKey": "chat-sessions", "tableName": "chat_sessions", "type": "Основная", "readModelClass": "ChatSessionReadModel" }
      ]
    }
  ],
  "total": 137,
  "page": 1,
  "pageSize": 20
}
```

- `total` — полное число документов после фильтров, не `items.Count`.
- `page` 1-based, `pageSize ≤ 100`.
- Сортировка: `updatedAt DESC`, затем `materializedViewId`.
- `q` ищет по `contextName` и `tableName` через согласованные trigram indexes.
- Идентичность View в реестре — `(designId, viewKey)`, а не только TableName.

### MaterializedViewVersionListResponse

```json
{
  "items": [
    {
      "version": 4,
      "status": "Draft",
      "contentHash": "9f2c…",
      "eventName": "MaterializedViewDraftSaved",
      "changedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

`eventName` — authoring event, `changedAt` — persisted event timestamp.

## 4. OpenAPI и Markdown

- OpenAPI генерируется детерминированно из сохранённого документа: authoring routes, DTO,
  фильтры, pagination, коды и `info.version` версии документа.
- Для Gravitee production import используется **Published** OpenAPI. Draft — только preview.
- OpenAPI сохраняется/проверяется в Git и импортируется в APIM; ручной авторинг в APIM запрещён.
- Markdown представляет те же Views/колонки/правила в человекочитаемой форме:
  одинаковый документ → одинаковые OpenAPI и Markdown, без второго источника схемы.

## 5. Правила чтения

- Query Side читает только Read Store; Aggregate/Event Store и доменная валидация не вызываются.
- `by-design` возвращает 0 или 1 документ с 0..N Views; `by-design/{viewKey}` — 0 или 1.
- Ошибки: `400` — невалидные фильтры/viewKey/page; `404` — документ/View/история не найдены;
  `401/403` — периметр; `5xx` — инфраструктура. Gravitee сохраняет их смысл.
- Прямой доступ к Read Store или сервису мимо Gravitee запрещён.

## 6. Потребители

| Потребитель | Эндпоинты | Назначение |
|---|---|---|
| DMA | Реестр, `by-design`, `by-design/{viewKey}`, Markdown | Выбор/создание и редактирование проекций |
| MCP-клиент | Те же read models | Операции агента без отдельного DTO |
| Gravitee | `GET /{id}/openapi` | Импорт опубликованного authoring API |
| Реализация проекций | Detail | Таблицы, колонки, правила и идемпотентность |
| QueryApiCanvas | Detail и `viewsSummary` | MV Sources и индексы для Response DTO |
| Аудит | `GET /{id}/versions` | История изменений и происхождение |

## 7. Обязательные контрактные проверки

1. Реестр возвращает `designId + viewKey`, TableName/Type/ReadModelClass и полный filtered total.
2. `by-design` поддерживает 0..N Views в одном документе; `by-design/{viewKey}` — 0/1.
3. Выбор существующего не вызывает Start; новая View добавляется через Save того же документа.
4. Duplicate `designId + viewKey` или `tableName` → 409; stale version → 409.
5. Перед Save клиент перечитывает detail и использует актуальную version.
6. Все queries читают только MV; Domain/Event Store не вызываются.
7. OpenAPI детерминирован, production import только Published; Markdown совпадает по смыслу.
8. History содержит authoring `eventName`, `contentHash`, `changedAt`; no-op строки нет.
9. Views/колонки/правила/индексы не заменяются defaults в Response DTO.
10. Gravitee сохраняет `sub`, correlation и семантику ошибок; прямой обход запрещён.
