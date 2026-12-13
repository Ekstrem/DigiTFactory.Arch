# BCC MCP contract — операции агента и границы доступа

- **Ревизия:** 0.1, в проектировании (AR-003)
- **Назначение:** единый вход агента в BCC без второй бизнес-API
- **Источники:** [BCC Discovery](1-bounded-context-canvas.md), [Command API](3-command-api.md), [Query API](4-query-api.md), [test acceptance](0-test-acceptance.md)

> MCP вызывает те же application operations, DTO, инварианты и ошибки, что и HTTP.
> Отдельных предметных правил или маршрутов мимо них нет.

## 1. Топология и доступ

```text
Агент / LoopMaker → MCP client → Gravitee/APIM → BCC MCP adapter → BCC Application
```

- Публичный/remote MCP проходит через Gravitee, назначенный @DO; прямой доступ к внутреннему
  сервису мимо APIM запрещён.
- Local stdio/loopback допустим только как dev adapter; это не production auth.
- Актор берётся из аутентифицированного `sub`/роли, а не из свободного текста запроса.
- Права разделяются по операциям; anonymous production access не заявляется.
- Секреты и токены не попадают в аргументы, ответы, логи или MCP resources.

## 2. Resources — только чтение

| Resource | Содержимое | Источник |
|---|---|---|
| `dtf://bounded-contexts` | Реестр с `designId/name/status/version/updatedAt` и полным filtered total | Query API реестра |
| `dtf://bounded-context-canvas/{id}` | Полный документы дизайнаический документ | `bc_canvases` |
| `dtf://bounded-context-canvas/{id}/history` | Версии с `eventName/contentHash/changedAt` | `bc_canvas_history` |
| `dtf://bounded-context-canvas/{id}/markdown` | Детерминированный Markdown | Сохранённый документ |

`{id} = designId = aggregateId`. Чтение resources не меняет состояние и не создаёт Start.

## 3. Write tools

| Tool | Назначение | Обязательные аргументы |
|---|---|---|
| `bcc_start_canvas` | Создать новый Draft | `designId`, `name`, полный `document` при наличии |
| `bcc_save_draft` | Атомарно сохранить полный Draft | `id`, `expectedVersion`, `document` |
| `bcc_publish_canvas` | Проверить и опубликовать Draft | `id`, `expectedVersion` |
| `bcc_revise_canvas` | Открыть Published для новой ревизии | `id`, `expectedVersion` |
| `bcc_deprecate_canvas` | Вывести документ из работы | `id`, `expectedVersion`, `reason` |

Дополнительно допускается read-only `bcc_validate_draft` для LeftShift-проверки без записи.
Он не создаёт событие и не меняет версию.

`document` соответствует [JSON Schema](../../schemas/bounded-context-canvas.schema.json)
и [example](../../schemas/examples/bounded-context-canvas.example.json). `sourceFields`
используется только для исходных legacy-полей и не влияет на документы дизайна до подтверждения.

## 4. Идентичность, версии и idempotency

- `designId` обязателен; `id = designId = aggregateId`.
- Повторный Start с тем же `designId` → `409`, а не новый Canvas.
- `expectedVersion` обязателен после Start; stale → `409` до no-op.
- `correlationToken`/`X-Correlation-Id` необязателен; сервер генерирует при отсутствии.
- Exact retry с тем же token/payload возвращает исходный результат без второго события/history.
- Token + другой payload → `409`; это применимо и к no-op.
- No-op Save → успешный ответ с прежней `version/status`, новых событий/history нет.
- Версия документа не является timestamp; `occurredAt` передаётся отдельно в metadata.

## 5. Ошибки MCP

| Семантика | Результат агента | Запрещено |
|---|---|---|
| malformed/unknown field/enum/инвариант | `invalid_argument` с конкретной причиной | default substitution или молчаливая нормализация |
| нет документа | `not_found` | успешный пустой объект вместо not found |
| ExpectedVersion/duplicate/correlation conflict | `conflict` с current version по возможности | overwrite более новой версии |
| нет прав/токена | `permission_denied` / `unauthenticated` | anonymous production fallback |
| durable/storage/база | `unavailable`/`internal` с correlation | успешный ответ после durable failure |
| Rebuild/maintenance | `unavailable` с retry guidance | скрытое игнорирование ошибки replay |

`Exception` доменного результата не создаёт publishable event. Ошибки проекции не маскируются
как успешная MV; recovery выполняется через явный Rebuild.

## 6. Read-only query tools

Если resources недоступны у конкретного MCP client, допускаются эквивалентные read-only tools:

- `bcc_get_canvas(id)`;
- `bcc_list_canvases(q,status,page,pageSize)`;
- `bcc_get_history(id)`;
- `bcc_get_markdown(id)`.

Они используют те же Query DTO и Read Store, не создают команд и не требуют второй схемы.
Перед Save агент обязан заново прочитать полный документ и взять актуальную `version`.

## 7. Миграция и петли

- Миграция использует те же Start/Save/Publish операции и `sourceRef`, без отдельного bypass API.
- Существующие `sourceFields` не становятся документами дизайна автоматически.
- `owner_decision_required` и конфликтные источники не импортируются.
- Петли после cutover используют MCP, а не прежние файловые каналы; rollback возвращает прежний
  deployment/канал, без удаления append-only событий.

## 8. Обязательные MCP tests

1. Каждый write tool: happy + каждый инвариант + каждый запрещённый state transition.
2. Exact retry, token+other payload, no-op и stale ExpectedVersion.
3. Read resources/tools: полный roundtrip, фильтры, полный total, history и Markdown.
4. Права human/agent, `sub`, отсутствие anonymous production и секретов в выводе.
5. Durable failure, projection failure, maintenance и recovery без ложного успеха.
6. Согласованность MCP с HTTP/OpenAPI и JSON Schema example.
7. Интеграция через Gravitee и отдельная проверка direct-deny.
