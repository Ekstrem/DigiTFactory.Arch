# BCC — дельта проектирования и переносимая практика XDiary

- **Статус:** в проектировании (AR-002)
- **As-is:** [текущий MSA BCC](0-current-msa-bcc.md)
- **Первая дельта домена:** [BCC 0.2](1-bounded-context-canvas.md), [Aggregate 0.2](2-aggregate-design-canvas.md)

> Документ отделяет подтверждённую практику производственной базы XDiary от новых
> решений BCC. Внешние ADR не становятся решениями DTF автоматически.

## 1. Переносимые свойства производственной базы

| Область | Практика XDiary | Как применяется в дельте BCC |
|---|---|---|
| **Contract-first** | Git — источник контракта; OpenAPI генерируется из кода; APIM импортирует спецификацию, а не является местом её ручного авторинга ([ADR-023](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md)) | HTTP API и OpenAPI имеют одну происхождение. Frontend/MCP не получают независимые ручные копии DTO. Изменение контракта и drift/breaking-check поставляются одной итерацией. |
| **Семантика ошибок** | `401/400/409/5xx` проходят через APIM по смыслу без подмены; `sub` из JWT доходит до сервиса ([ADR-023](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md), [ADR-030](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-030.md)) | Конфликт версии — **409**, инвариант — **400**, отказ доступа — **401/403**, durable failure — **5xx** с correlation. Шлюз не превращает их в безразличный 502. |
| **Минимальный профиль** | Single + PostgreSQL Full Event Sourcing + InMemory EventBus ([ADR-002](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-002.md), [ADR-003](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-003.md)) | Стартовый baseline BCC тот же. Kafka/Cqrs/Ceqrs не заявляются готовыми без отдельного end-to-end доказательства. |
| **Разделение данных** | События — append-only источник; состояния и MV производны и пересоздаются ([ADR-034](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-034.md)) | `bc_canvases` и `bc_canvas_history` обязаны перестраиваться из событий. Clean Rebuild — обязательный сценарий, а не replay поверх старой MV. |
| **Immutable release** | Digest + revision из git; прод по lock, откат — предыдущий digest ([ADR-027](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-027.md)) | Для BCC фиксируются artifact revision, canvas revision, image digest и результаты проверок. Мутабельный `latest/single` не является доказательством поставки. |
| **Изолированный lifecycle** | Тесты живут рядом с компонентом и запускаются в его lifecycle ([ADR-028](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-028.md)) | Domain/integration/contract tests BCC располагаются в репозитории BCC; стенд и внешние E2E не подменяют их. |

## 2. Дельта по отношению к as-is

1. **Runtime:** .NET → Rust, без автоматического переноса C#-дефектов.
2. **Модель:** сохранить атомарный документ, `designId`, lifecycle, публикацию и инварианты;
   восстановить `Publication`, `Deprecate.Reason` и полноту Term/Responsibility.
3. **API:** сохранить plural `/api/v1/bounded-contexts`, full-draft и 200/400/409;
   старый sectional клиент DMA заменяется, а не поддерживается как второй канон.
4. **MCP:** добавить агентный вход на те же прикладные операции и канонический документ;
   tools/resources/auth выносятся в отдельный контракт.
5. **События:** разрешить противоречие full-document/diff явно; важен не выбранный заранее
   формат, а гарантия одинакового replay, incremental projection и clean Rebuild.
6. **No-op:** канонизированный документ сравнивается по ContentHash; transport formatting
   не должен создавать ложные изменения.
7. **Read side:** реализовать и основную MV, и append-only history; timestamps детерминированы
   для incremental и Rebuild.
8. **Миграция:** действующие канвасы переносятся с отчётом и вопросами; legacy/generated/demo
   не становятся каноном. Петли переключаются на MCP после проверки и с откатом.

## 3. Что сознательно не копируется из XDiary

- Число сервисов и отображение `1 BC = 1 микросервис = 1 агрегат`.
- Gravitee как обязательный компонент фабрики и конкретная gateway-топология.
- Физическая схема БД XDiary и её имена схем без отдельного BCC data-design.
- Ansible/k3s/ArgoCD и процедуры deployment XDiary.
- Исторические дефекты C# BCC и ограничения существующих адаптеров как целевое поведение.

## 4. Следующие проектные артефакты

- `3-command-api.md` — HTTP/MCP-независимая семантика команд, DTO, 200/400/409 и no-op.
- `4-query-api.md` — Response DTO из MV, история, поиск, Markdown и детерминированные timestamps.
- `5-materialized-views.md` — основная MV + history + правила reset/Rebuild.
- Отдельные контракты сериализации, ContentHash, MCP и миграции — после согласования пяти канвасов.

## 5. Критерий готовности дельты для @MRD

Пять ревизированных канвасов согласованы по именам и атрибутам; открытые предметные вопросы
имеют вердикт владельца; известные расхождения C# перечислены как «не переносить»;
есть проверяемая цепочка `command → event → MV → query` и правила `incremental == clean Rebuild`.
