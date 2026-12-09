# Реестр микросервисов фабрики — поставка и готовность

- **Версия:** 0.2, 2026-12-09
- **Владелец:** @AR
- **Назначение:** фактический реестр дизайна, разработки, deployment, миграций и FE-перехода
- **Правило:** наличие строки не означает готовность; статус подтверждается ссылками и фактическими проверками

## 1. Текущий реестр

Ревью результата проведено по решению владельца 2026-12-09: список тестов против требований,
содержание тестов — на авторе, цифры заявлены автором.

| Сервис | Design | Реализация и ревью | Deployment @DO / Gravitee | Миграция | FE-переход |
|---|---|---|---|---|---|
| **BoundedContextCanvas** | пакет 1–5: [1](design/bounded-context-canvas/1-bounded-context-canvas.md), [2](design/bounded-context-canvas/2-aggregate-design-canvas.md), [3](design/bounded-context-canvas/3-command-api.md) (0.5), [4](design/bounded-context-canvas/4-query-api.md), [5](design/bounded-context-canvas/5-materialized-views.md) | `services/bounded-context-canvas`; [ревью](design/reviews/MRD-001-003-004-005.md): контракт и список тестов проверены, AR-IMP-01…05 закрыты. До закрытия: коммит `mrd:`, `sourceFields` в Start/Save | **preview-стенд работает** (GET-only, ключ на Caddy, [preview-slice-bcc.md](design/preview-slice-bcc.md)); DO-002 — прод-контур, образ пересобирается от SHA | MRD-002: dry-run PASS (19 источников, 0 импортировано); живой импорт падал из-за `sourceFields` — контракт исправлен, реализация ждётся | [FE-007](../../5-backlog/fe/FE-007.md) read-часть: код и тесты проверены, ждёт Draft-данных; FE-001 (write) в паузе; MCP — MRD-011 ToDo |
| **AggregateDesignCanvas** | пакет 1–5: [1](design/aggregate-design-canvas/1-bounded-context-canvas.md), [2](design/aggregate-design-canvas/2-aggregate-design-canvas.md), [3](design/aggregate-design-canvas/3-command-api.md), [4](design/aggregate-design-canvas/4-query-api.md), [5](design/aggregate-design-canvas/5-materialized-views.md) | `services/aggregate-design-canvas`; ревью проверено. До закрытия: коммит `mrd:`, OpenAPI (`401`, `page ≥ 1`) | DO-003: запись в Gravitee создана без запуска; старт после правки спецификации и SHA | MRD-007: только dry-run, 11 источников готовы как Draft с вопросами | FE-002 в паузе |
| **CommandApiCanvas** | пакет 1–5: [1](design/command-api-canvas/1-bounded-context-canvas.md), [2](design/command-api-canvas/2-aggregate-design-canvas.md), [3](design/command-api-canvas/3-command-api.md), [4](design/command-api-canvas/4-query-api.md), [5](design/command-api-canvas/5-materialized-views.md) | `services/command-api-canvas`; ревью проверено. До закрытия: коммит `mrd:`, OpenAPI (`401`, `page ≥ 1`) | DO-004: то же, что DO-003 | MRD-008: dry-run, 14 кандидатов на импорт | FE-003 в паузе |
| **QueryApiCanvas** | пакет 1–5: [1](design/query-api-canvas/1-bounded-context-canvas.md), [2](design/query-api-canvas/2-aggregate-design-canvas.md), [3](design/query-api-canvas/3-command-api.md), [4](design/query-api-canvas/4-query-api.md), [5](design/query-api-canvas/5-materialized-views.md) | `services/query-api-canvas`; ревью проверено. До закрытия: коммит `mrd:`, спецификация OpenAPI не подтверждена | DO-005: то же, что DO-003 | MRD-009: dry-run, 6 конфликтов источников; live-прогоны заявлены @MRD, rollback ограничен Deprecate | FE-004 в паузе |
| **MaterializedViews** | пакет 1–5: [1](design/materialized-views-canvas/1-bounded-context-canvas.md), [2](design/materialized-views-canvas/2-aggregate-design-canvas.md), [3](design/materialized-views-canvas/3-command-api.md), [4](design/materialized-views-canvas/4-query-api.md), [5](design/materialized-views-canvas/5-materialized-views.md) | `services/materialized-views-canvas`; в работе: догнать `projectionExceptions` и `queryContract`; OpenAPI (`401`); ревью не запрошено | DO-006: то же, что DO-003 | MRD-010: dry-run, 16 источников, 504 вопроса | FE-005 в паузе |

Общие условия для всех пяти: [repo-layout.md](repo-layout.md) §6 и строка «OpenAPI как контракт
шлюза» в [test-acceptance.md](design/test-acceptance.md) §1.

## 2. Единый репозиторий и схемы

- Репозиторий: `..\DigiTFactory.AggregateDesignCanvas`, ветка `main`, HEAD `e82c646`
  (механика объединения выполнена @LM, коммит `lm:`). Закрывающим для задач считается коммит
  `mrd:` поверх него.
- Проверка @AR ([repo-layout.md §8](repo-layout.md)): структура, пять сервисов и `schemas/` —
  соответствуют; копия схем побайтово равна источнику.
- Канонические схемы: [schemas/README.md](schemas/README.md) — источник правды `Loop/docs/arch/schemas`,
  в репозитории синхронизированная копия с манифестом.

## 3. BCC — маршрут и публичный контракт

- **Публичная форма:** `DMA / MCP → Caddy → Gravitee → сервис`.
- **API prefix:** `/api/v1/bounded-contexts`; Base URL preview-стенда включает путь до ресурса.
- **Identity:** `designId = aggregateId`; реестр — `GET /api/v1/bounded-contexts`.
- **OpenAPI:** генерируется из кода и импортируется в Gravitee из закоммиченных fixtures; вручную в APIM не редактируется.
- **Прямой доступ мимо Gravitee:** запрещён; migration CLI идёт сервер-сервер через SSH-туннель.
- **Аутентификация:** временно ключ на Caddy и план KEY_LESS ([gravitee-bcc.md §5a](design/gravitee-bcc.md));
  целевой контракт — [auth-contract.md](design/auth-contract.md), задача MRD-012.

## 4. Критический путь до живого экрана

1. @MRD: тесты на новом пути, правки спецификаций, `sourceFields` в BCC, коммит `mrd:`.
2. @DO: пересборка BCC от SHA, повторный импорт спецификаций, старт API.
3. @MRD: загрузка 3–5 Draft на стенд через туннель (MRD-002).
4. @FE: живой экран со скриншотом, итоговый вердикт @AR, закрытие FE-007.

## 5. DoD владельца

- [x] Все пять контекстов имеют полный и согласованный Discovery 1–5.
- [ ] Сервисы реализованы на Rust и имеют фактические ссылки на репозитории/SHA — код в едином репозитории, закрывающий коммит `mrd:` не сделан.
- [ ] Реестр доступен через Gravitee; OpenAPI/маршруты/health/JWT/errors/probes проверены — read-only preview работает, JWT не реализован.
- [ ] XDiary и Chat мигрированы по [миграционному дизайну](design/migration/xdiary-chat-migration.md), [source-manifest.json](design/migration/source-manifest.json) и [identity-map.json](design/migration/identity-map.json) с отчётами, идемпотентностью и rollback; исходники не изменены — везде dry-run, импортировано 0.
- [ ] Нет вторых источников правды: frontend/MCP/петли используют одни контракты — схемы и контракты едины, петли ещё не переведены.
- [ ] FE-переход выполнен; roundtrip и [test coverage matrix](design/test-acceptance.md) зелёные — read-часть готова, write-часть не начата.
- [ ] Для каждого сервиса указаны deployment environment, Base URL, image digest и доказательства — есть только для preview BCC.

## 6. Открытые решения владельца

- Издатель токенов для [auth-contract.md](design/auth-contract.md) и учётная запись миграции.
- Remote для `Loop`; флаг archive старого репозитория `DigiTFactory.BoundedContextCanvas` после заморозки.
- Источники со статусом `owner_decision_required`: Journal `03-ddd` против `6-msa`, Board, Communication, черновики Agents и Access-Control.
