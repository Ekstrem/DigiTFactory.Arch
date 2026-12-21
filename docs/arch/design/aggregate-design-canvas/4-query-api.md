# Query API: AggregateDesignCanvas — реестр и чтение

> **Ревизия:** 0.1, в проектировании  
> **Источник:** [Aggregate Design 0.1](2-aggregate-design-canvas.md), [BCC Query API](../bounded-context-canvas/4-query-api.md)  
> **Топология:** DMA/MCP → Gravitee → AggregateDesign Read Store; Domain/Event Store не участвуют

## 1. HTTP-эндпоинты

| # | Метод | URI | Назначение | Response |
|---:|---|---|---|---|
| 1 | GET | `/api/v1/aggregate-designs/{id}` | Полный документ агрегата | `AggregateDesignDetailResponse` |
| 2 | GET | `/api/v1/aggregate-designs?designId=&aggregateKey=&status=&q=&page=&pageSize=` | Реестр агрегатов и фильтры | `AggregateDesignListResponse` |
| 3 | GET | `/api/v1/aggregate-designs/by-design/{designId}` | Все агрегаты дизайна, 0..N | `AggregateDesignDetailResponse[]` |
| 4 | GET | `/api/v1/aggregate-designs/by-design/{designId}/{aggregateKey}` | Один агрегат по устойчивому ключу, 0 или 1 | `AggregateDesignDetailResponse[]` |
| 5 | GET | `/api/v1/aggregate-designs/{id}/markdown` | Канонический Markdown | `text/markdown` |
| 6 | GET | `/api/v1/aggregate-designs/{id}/versions` | История версий документа | `AggregateDesignVersionListResponse` |

`{id} = aggregateDesignId`. Статические маршруты `/by-design/...` регистрируются до
динамического `/{id}`, если этого требует router.

## 2. Реестр «выбрать существующий или создать новый»

Реестр — read-side `GET /api/v1/aggregate-designs`; отдельного master/SelectAggregateDesign
контракта нет. Выбор существующего документа не меняет состояние.

### Поток выбора

1. Клиент получает реестр по `designId`, затем при необходимости фильтрует `aggregateKey`,
   `status`, `q` и страницы.
2. Выбор выполняется по паре **`designId + aggregateKey`**, а не по `name` или `aggregateDesignId`.
3. Для отображения достаточно `designId + aggregateKey + name + status`.
4. Перед изменением клиент заново загружает полный документ и использует его `revision`
   как `expectedRevision` ([ADR-005](../ADR-005-semantic-versioning.md)).
5. «Создать новый» вызывает `StartAggregateDesign`; выбор существующего не вызывает Start.
6. При неоднозначном/изменённом `aggregateKey` показывается вопрос, а не подмена ключа именем.

### Карточка реестра

`designId + aggregateDesignId + aggregateKey + name + status + version + updatedAt`.
Для выбора обязательны только первые четыре поля идентичности/отображения; остальные нужны
для сортировки, concurrency diagnostics и актуальности.

## 3. Response DTO

### AggregateDesignDetailResponse

Полный документ:

```text
aggregateDesignId, designId, aggregateKey,
name, createdWhen, endsWhen, description,
valueObjects[], transitions[], invariants[], policies[], commands[], events[],
tps, concurrency, onePerClient, eventsPerLife, lifetime, snapshots,
status, version, updatedAt
```

Все коллекции соответствуют `initAgg()` и канонической JSON Schema. `props` миграции
не подменяется подтверждёнными `attributes[]`: пока типы не согласованы, исходный текст
и unresolved-статус возвращаются явно.

### AggregateDesignListResponse

```json
{
  "items": [
    {
      "aggregateDesignId": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
      "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
      "aggregateKey": "chat",
      "name": "Chat",
      "status": "Draft",
      "version": 4,
      "updatedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 137,
  "page": 1,
  "pageSize": 20
}
```

- `total` — полное число документов после фильтров, а не число строк страницы.
- `page` 1-based, `pageSize ≤ 100`.
- Сортировка: `updatedAt DESC`, затем `aggregateDesignId` для стабильности.
- `q` ищет по `name` и `description` через согласованный trigram index.
- Уникальность реестра — `(designId, aggregateKey)`, а не имя агрегата.

### AggregateDesignVersionListResponse

```json
{
  "items": [
    {
      "version": 4,
      "status": "Draft",
      "contentHash": "9f2c…",
      "eventName": "AggregateDesignDraftSaved",
      "changedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

`eventName` соответствует authoring-событию, а не Created Event моделируемого агрегата.
`changedAt` — persisted event timestamp.

## 4. Правила чтения

- Query Side читает только Read Store; Aggregate/Event Store и доменная валидация не вызываются.
- `by-design` возвращает 0..N документов; `by-design/{aggregateKey}` — 0 или 1.
- Отсутствие публикации не скрывает Draft: `status` и `version` явно присутствуют в реестре.
- Markdown строится детерминированно из сохранённого документа: одинаковый документ →
  одинаковые bytes, UTF-8, согласованные newlines и escaping.
- Ошибки: `400` — невалидные фильтры/page/pageSize; `404` — документ/история не найдены;
  `401/403` — периметр; `5xx` — инфраструктура. Gravitee сохраняет их смысл.

## 5. Потребители

| Потребитель | Эндпоинты | Назначение |
|---|---|---|
| DMA | Реестр, `by-design`, `by-design/{aggregateKey}` | Выбор/создание агрегата и загрузка формы |
| MCP-клиент | Реестр и полный документ | Те же операции агента без отдельного DTO |
| CommandApiCanvas | `by-design/{aggregateKey}` и versions при необходимости | Handled Commands, VO, lifecycle и Created Events |
| MaterializedViews | `by-design/{aggregateKey}` | Каталог Created Events и изменённые VO |
| История/аудит | `GET /{id}/versions` | Версии документа и происхождение изменений |

Прямой доступ к внутреннему Read Store или сервису мимо Gravitee запрещён.

## 6. Обязательные контрактные проверки

1. Реестр возвращает идентичность `designId + aggregateKey`, name/status и полный filtered total.
2. `by-design` поддерживает несколько агрегатов одного дизайна; `by-design/{aggregateKey}` — 0/1.
3. Выбор существующего не вызывает Start; «создать новый» вызывает ровно один Start.
4. Повторный Start с той же парой `designId + aggregateKey` → 409.
5. Перед Save клиент перечитывает detail и использует актуальную version; stale → 409.
6. Все queries читают только MV; Domain/Event Store не вызываются.
7. History содержит authoring `eventName`, `contentHash`, `changedAt`; no-op строки нет.
8. Одинаковый документ даёт одинаковый Markdown; изменение только версии не меняет его bytes.
9. `props` и unresolved типы не подменяются defaults в Response DTO.
10. Gravitee сохраняет `sub`, correlation и семантику ошибок; прямой обход запрещён.
