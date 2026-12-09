# Реестр микросервисов фабрики — поставка и готовность

- **Версия:** 0.1, 2026-12-08
- **Владелец:** @AR
- **Назначение:** фактический реестр дизайна, разработки, deployment, миграций и FE-перехода
- **Правило:** наличие строки не означает готовность; статус подтверждается ссылками и фактическими проверками

## 1. Текущий реестр

| Контекст / сервис | Design | Разработка @MRD | Deployment @DO / Gravitee | Миграции | FE-переход |
|---|---|---|---|---|---|
| **BoundedContextCanvas** | **Готов пакет 1–5** + BE↔FE/test: [1](design/bounded-context-canvas/1-bounded-context-canvas.md), [2](design/bounded-context-canvas/2-aggregate-design-canvas.md), [3](design/bounded-context-canvas/3-command-api.md), [4](design/bounded-context-canvas/4-query-api.md), [5](design/bounded-context-canvas/5-materialized-views.md) | [MRD-001](../../5-backlog/mrd/MRD-001.md) — В работе; гейты 36+2 PG PASS, Docker NOT RUN; [review](design/bounded-context-canvas/0-implementation-review.md): открыты AR-IMP-03…05; [MRD-011](../../5-backlog/mrd/MRD-011.md) — MCP ToDo | [DO-002](../../5-backlog/devops/DO-002.md) — В работе, APIM/среда проверены | [MRD-002](../../5-backlog/mrd/MRD-002.md) — В работе, XDiary/Chat | [FE-001](../../5-backlog/fe/FE-001.md) — В паузе до BCC+Gravitee |
| **AggregateDesignCanvas** | **Готов пакет 1–5**: [BCC](design/aggregate-design-canvas/1-bounded-context-canvas.md), [Aggregate](design/aggregate-design-canvas/2-aggregate-design-canvas.md), [Command](design/aggregate-design-canvas/3-command-api.md), [Query](design/aggregate-design-canvas/4-query-api.md), [MV](design/aggregate-design-canvas/5-materialized-views.md) | [MRD-003](../../5-backlog/mrd/MRD-003.md) — В работе; отчёт 79+2 PG PASS, Docker/MSRV/Git SHA не подтверждены | [DO-003](../../5-backlog/devops/DO-003.md) — ToDo, после MRD-003 | [MRD-007](../../5-backlog/mrd/MRD-007.md) — В работе, миграция `02-*` | [FE-002](../../5-backlog/fe/FE-002.md) — В паузе до сервиса+Gravitee |
| **CommandApiCanvas** | **Готов пакет 1–5**: [BCC](design/command-api-canvas/1-bounded-context-canvas.md), [Aggregate](design/command-api-canvas/2-aggregate-design-canvas.md), [Command](design/command-api-canvas/3-command-api.md), [Query/OpenAPI](design/command-api-canvas/4-query-api.md), [MV](design/command-api-canvas/5-materialized-views.md) | [MRD-004](../../5-backlog/mrd/MRD-004.md) — В работе; отчёт 81+1 PG PASS, Docker/Gravitee/auth не подтверждены | [DO-004](../../5-backlog/devops/DO-004.md) — ToDo, после MRD-004 | [MRD-008](../../5-backlog/mrd/MRD-008.md) — В работе, миграция `03-*` | [FE-003](../../5-backlog/fe/FE-003.md) — В паузе до сервиса+Gravitee |
| **QueryApiCanvas** | **Готов пакет 1–5**: [BCC](design/query-api-canvas/1-bounded-context-canvas.md), [Aggregate](design/query-api-canvas/2-aggregate-design-canvas.md), [Command](design/query-api-canvas/3-command-api.md), [Query/OpenAPI](design/query-api-canvas/4-query-api.md), [MV](design/query-api-canvas/5-materialized-views.md) | [MRD-005](../../5-backlog/mrd/MRD-005.md) — В работе; отчёт 118+1 PG PASS, Docker/MSRV/Gravitee не подтверждены | [DO-005](../../5-backlog/devops/DO-005.md) — ToDo, после MRD-005 | [MRD-009](../../5-backlog/mrd/MRD-009.md) — В работе, миграция `04-*` | [FE-004](../../5-backlog/fe/FE-004.md) — В паузе до сервиса+Gravitee |
| **MaterializedViews** | **Готов пакет 1–5**: [BCC](design/materialized-views-canvas/1-bounded-context-canvas.md), [Aggregate](design/materialized-views-canvas/2-aggregate-design-canvas.md), [Command](design/materialized-views-canvas/3-command-api.md), [Query/OpenAPI](design/materialized-views-canvas/4-query-api.md), [MV](design/materialized-views-canvas/5-materialized-views.md) | [MRD-006](../../5-backlog/mrd/MRD-006.md) — В работе; отчёт 74+3 PG PASS; новые projectionExceptions/queryContract требуют догонки, Docker/Git SHA не подтверждены | [DO-006](../../5-backlog/devops/DO-006.md) — ToDo, после MRD-006 | [MRD-010](../../5-backlog/mrd/MRD-010.md) — В работе, миграция `05-*` | [FE-005](../../5-backlog/fe/FE-005.md) — В паузе до сервиса+Gravitee |

## 2. BCC — маршрут и публичный контракт

- **Публичная форма:** `DMA / MCP → Gravitee → BCC Service (Rust)`.
- **API prefix:** `/api/v1/bounded-contexts`.
- **Identity:** `designId = aggregateId`; реестр — `GET /api/v1/bounded-contexts`.
- **JSON Schema:** [bounded-context-canvas.schema.json](schemas/bounded-context-canvas.schema.json).
- **OpenAPI:** генерируется из кода в Git и импортируется в Gravitee, не редактируется вручную в APIM.
- **Base URL / health / secrets / среда:** назначает @DO в DO-002; в реестре появятся только фактические значения после deploy.
- **Прямой доступ мимо Gravitee:** запрещён.
- **Gravitee publication contract:** [gravitee-bcc.md](design/gravitee-bcc.md).

## 3. [Канонические JSON Schema](schemas/README.md)

- [Bounded Context Canvas](schemas/bounded-context-canvas.schema.json)
- [Aggregate Design Canvas](schemas/aggregate-design-canvas.schema.json)
- [Command API](schemas/command-api.schema.json)
- [Query API](schemas/query-api.schema.json)
- [Materialized Views](schemas/materialized-views.schema.json)

## 4. Очередь передачи остальных контекстов

| Порядок | Контекст | Условие передачи @MRD | Последующие условия |
|---:|---|---|---|
| 1 | AggregateDesignCanvas | Полный Discovery 1–5 + test acceptance | Задача разработки, deployment/Gravitee, миграции `02-*`, FE |
| 2 | CommandApiCanvas | Полный Discovery 1–5 + связи с Aggregate/MV/Query | То же |
| 3 | QueryApiCanvas | Полный Discovery 1–5 + Response DTO из MV | То же |
| 4 | MaterializedViews | Полный Discovery 1–5 + projection/rebuild contracts | То же |

Порядок итераций не является догмой о числе физических deployment-единиц: фактические
границы сервисов фиксируются в их Discovery и реестре.

## 5. DoD владельца

- [ ] Все пять контекстов имеют полный и согласованный Discovery 1–5.
- [ ] Сервисы реализованы на Rust и имеют фактические ссылки на репозитории/SHA.
- [ ] Реестр доступен через Gravitee; OpenAPI/маршруты/health/JWT/errors/probes проверены.
- [ ] XDiary и Chat мигрированы по [миграционному дизайну](design/migration/xdiary-chat-migration.md), [source-manifest.json](design/migration/source-manifest.json) и [identity-map.json](design/migration/identity-map.json) с отчётами, идемпотентностью и rollback; исходники не изменены.
- [ ] Нет вторых источников правды: frontend/MCP/петли используют одни контракты.
- [ ] FE-переход выполнен; roundtrip и [test coverage matrix](design/test-acceptance.md) зелёные.
- [ ] Для каждого сервиса указаны deployment environment, Base URL, image digest и доказательства.

После каждой итерации эта таблица обновляется фактическими ссылками, а не декларациями.
