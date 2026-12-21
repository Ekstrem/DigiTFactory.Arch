# Query API: BoundedContextCanvas — реестр и чтение

> **Ревизия:** 0.3, в проектировании (AR-002)  
> **Источник:** [Discovery 0.1](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/4-query-api.md)  
> **Топология:** DMA/MCP → Gravitee → BCC Read Store; Domain и Event Store в Query path не участвуют

## 1. HTTP-эндпоинты

| # | Метод | URI | Назначение | Response |
|---:|---|---|---|---|
| 1 | GET | `/api/v1/bounded-contexts/{id}` | Полный канвас по id | `CanvasDetailResponse` |
| 2 | GET | `/api/v1/bounded-contexts?designId=&status=&q=&page=&pageSize=` | **Реестр контекстов** и фильтры | `CanvasListResponse` |
| 3 | GET | `/api/v1/bounded-contexts/{id}/markdown` | Канонический Markdown | `text/markdown` |
| 4 | GET | `/api/v1/bounded-contexts/{id}/versions` | История версий | `CanvasVersionListResponse` |
| 5 | GET | `/api/v1/bounded-contexts/by-design/{designId}` | Полный канвас дизайна, 0 или 1 | `CanvasDetailResponse[]` |

`{id} = designId = aggregateId`. Статический маршрут `/by-design/{designId}` регистрируется
до динамического `/{id}`, если этого требует router.

## 2. Реестр «выбрать существующий или создать новый»

**Реестр — это read-side `GET /api/v1/bounded-contexts`. Отдельного master/SelectCanvas
контракта не требуется.** Выбор существующего контекста не меняет состояние и не является
доменной командой.

### Поток выбора

1. Клиент получает реестр с фильтрами `q`, `status`, `page`, `pageSize` и полным `total`.
2. Пользователь/агент выбирает запись по **`designId`**, а не по имени: `name` не является ключом.
3. Для пяти артефактов в клиентском состоянии сохраняются `designId` и `name` только для отображения.
4. Перед изменением клиент заново загружает полный документ и берёт `revision` из него как
   `expectedRevision` ([ADR-005](../ADR-005-semantic-versioning.md)); не брать ревизию из списка.
5. Если выбрано «создать новый», вызывается `StartCanvas`; для существующего `Start` не вызывается.

### Минимальная карточка реестра

`designId + name + status` достаточны для выбора. Существующий `CanvasListItem` также содержит
`version` и `updatedAt`: первый нужен для диагностики concurrency, второй — для сортировки
и отображения актуальности. Это один и тот же DTO реестра, а не отдельный master-contract.

## 3. Response DTO

### CanvasDetailResponse

Полный документ для формы/MCP:

```text
id, designId, name, purpose, classification, role, status, version,
inbound[], outbound[], language[], decisions[], assumptions[], relationships[], updatedAt
```

`id = designId`; поля соответствуют `bc_canvases.document` и scalar-колонкам MV.
Форма JSON совпадает с `initBC()` по смыслу, но маппинг выполняется только по
[Command API §4](3-command-api.md).

### CanvasListResponse

```json
{
  "items": [
    {
      "id": "3f4b1c2d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
      "designId": "7a1c9d0e-3b2f-4c8a-9e11-2f6a8b4c1d20",
      "name": "Chat",
      "classification": "Core",
      "role": "Execution",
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

- `total` — полное число записей после фильтров, **не** `items.Count` текущей страницы.
- `id = designId`; дубликатов по `designId` нет.
- `page` 1-based, `pageSize ≤ 100`, сортировка по `updatedAt DESC`, затем `id` для стабильности.
- `q` ищет по `name` и `purpose` через согласованный trigram index, а не декларацию без плана.

### CanvasVersionListResponse

```json
{
  "items": [
    {
      "version": 4,
      "status": "Draft",
      "contentHash": "9f2c…",
      "eventName": "BoundedContextCanvasDraftSaved",
      "changedAt": "2026-01-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

Поле называется `eventName`, а не `commandName`. `changedAt` берётся из persisted event timestamp.

## 4. Правила чтения

- Query Side читает только Read Store: `bc_canvases` и `bc_canvas_history`.
- Query API не валидирует документ, не меняет его и не вызывает Aggregate/Event Store.
- Полный документ используется для Start/Save roundtrip; реестр нужен только для выбора/фильтров.
- `by-design` возвращает массив длиной 0 или 1 благодаря `designId = aggregateId`.
- Markdown детерминированно строится из сохранённого документа: одинаковый документ →
  одинаковые bytes, UTF-8, согласованные newlines и escaping.
- Ошибки: `400` — невалидные page/pageSize/filter; `404` — документ/история не найдены по контракту;
  `401/403` — периметр; `5xx` — инфраструктура. Gravitee не подменяет их смысл.

## 5. Потребители

| Потребитель | Эндпоинты | Назначение |
|---|---|---|
| DMA, выбор существующего контекста | `GET /bounded-contexts` | Реестр «выбрать или создать» |
| DMA / MCP, полный документ | `GET /{id}`, `GET /by-design/{designId}` | Загрузка перед редактированием и для сквозного designId |
| DMA, скачать Markdown | `GET /{id}/markdown` | Серверный канонический экспорт |
| Панель истории | `GET /{id}/versions` | Версии, diff и аудит |
| Остальные артефакты дизайна | `GET /by-design/{designId}`, справочно `GET ?designId=` | Проверка существования BCC и чтение опубликованных границ |

Прямой доступ потребителей к внутреннему Read Store или BCC Service мимо Gravitee запрещён.

## 6. Обязательные контрактные проверки

1. Реестр возвращает `designId/name/status/version/updatedAt` и полный filtered total.
2. Выбор по `designId` не вызывает команду и не создаёт новый Canvas.
3. Выбор «создать» вызывает ровно один Start; выбор существующего — ни одного Start.
4. Перед Save клиент перечитывает detail и использует актуальную `version`; stale → 409.
5. Все пять queries читают только MV; Domain/Event Store не вызываются.
6. `by-design` возвращает 0/1; повторный Start для того же designId → 409.
7. Список сохраняет стабильную pagination и полный total при фильтрах и пустом результате.
8. History содержит `eventName`, `contentHash`, `changedAt`; no-op строки нет.
9. Одинаковый документ даёт одинаковый Markdown; изменение только версии не меняет его bytes.
10. Gravitee сохраняет `sub`, correlation и семантику ошибок; прямой обход запрещён.
