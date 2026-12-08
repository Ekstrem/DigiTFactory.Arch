# Платформенный ADR-backlog — перенос практики XDiary

- **Дата:** 2026-12-08
- **Статус:** очередь проектирования, **не принятые ADR DTF**
- **Направление владельца:** DTF — платформа; **Chat и XDiary формируются от неё и догоняют её**

> DTF движется вперёд по [roadmap](roadmap.md), не ожидая downstream-миграций. Переносим
> проверенные решения и проверки XDiary, а не его предметную модель, .NET-реализацию,
> исторические дефекты или конкретную топологию «как есть».

## 1. Модель платформы и downstream

| Уровень | Что находится здесь | Кто синхронизируется |
|---|---|---|
| **Платформа DTF** | Канонические ADR/контракты, reference implementation, conformance tests, migration guides, versioned artifacts | Развивается по RoadMap без ожидания downstream |
| **Chat / XDiary** | Продуктовые домены и их реализация на платформенном базисе | Принимают платформенные решения отдельными gap-задачами, не задерживая DTF |

Каждый пакет ниже должен дать: нормативный текст, ссылки на первоисточники, проверку
соответствия и downstream migration note. Статусы XDiary указаны по фактическим файлам,
а не по имени папки `accepted/proposed/superseded`.

## 2. Приоритетный список решений к переносу

### P-01. Contract-first, OpenAPI и жизненный цикл API

**Источники:** [ADR-023](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md), [ADR-025 (история)](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/superseded/adr-025.md), [ADR-035](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/proposed/adr-035.md).

Что переносим:

- git — источник контракта; OpenAPI генерируется из кода и импортируется в APIM;
- `operationId`/api-index, единый набор кодов, breaking-change и drift-check;
- API-first и согласованная версия сервиса/API; deprecation-окно вместо мгновенной замены;
- одинаковые контракты для frontend и машинных потребителей, без ручных копий.

Проверка: намеренный breaking change и drift отлавливаются CI; APIM не редактируется как источник.

### P-02. Базовый runtime и разделение данных

**Источники:** [ADR-002](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-002.md), [ADR-003](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-003.md), [ADR-005](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-005.md), [ADR-034](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-034.md).

Что переносим:

- стартовый Single + PostgreSQL Full Event Sourcing + InMemory EventBus;
- append-only события как источник; состояния и MV — производные и пересоздаваемые;
- обязательный `incremental == clean Rebuild`;
- эволюция профилей только после end-to-end доказательства, без декларации Cqrs/Ceqrs по наличию пакета.

Проверка: чистая БД, replay, reset/rebuild и сравнение MV проходят на текущей ревизии.

### P-03. Gravitee APIM — control plane и единственный публичный gateway

**Источники:** [ADR-023](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md), [ADR-025 (история)](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/superseded/adr-025.md), [ADR-030](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-030.md), [ADR-035](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/proposed/adr-035.md).

Что переносим:

- Gravitee как потребитель git-спецификаций и точка жизненного цикла API;
- единственный публичный gateway, без YARP/двух шлюзов/BFF;
- политики JWT, версий и маршрутов; `401/400/409/5xx` без смысловой подмены;
- health/public probes и явная, проверенная деградация;
- отсутствие APIM в local/dev без необходимости, production-путь — только по доказанному профилю.

Проверка: несуществующий путь, реальные коды сервиса, падение gateway, stale probe и возврат по ранбуку.
Сам выбор Gravitee для конкретной среды DTF остаётся deployment-решением @AR + @DO, а не догмой.

### P-04. Периметр, идентичность и сетевой доступ

**Источники:** [ADR-008](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-008.md), [ADR-026 (история)](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/superseded/adr-026.md), [ADR-030](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-030.md), [ADR-015](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-015.md), [ADR-017 (отложено)](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/deferred/adr-017.md).

Что переносим:

- JWT и неизменный `sub` через gateway в сервис; сервис продолжает собственную авторизацию;
- deny-by-default, анонимность только по allow-list, `/internal/**` только из внутренней сети;
- секреты только через orchestrator/secret store, никогда в git/чат;
- Tailscale/VPN и Funnel как **варианты доступа под продукт**, а не обязательный публичный вход;
- отдельная модель прав человека и агента для MCP.

Проверка: невалидный/отсутствующий токен, `sub` скоуп, internal route и отсутствие секретов в артефактах.

### P-05. Immutable release, SemVer и provenance

**Источники:** [ADR-027](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-027.md), [ADR-035](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/proposed/adr-035.md).

Что переносим:

- immutable `sha-<short>` + digest из lock; `:single/latest` не доказывает поставку;
- OCI revision/source/created, связь canvas revision → source SHA → test → image digest;
- человекочитаемая SemVer, согласованная с сервисом/API, но не заменяющая digest;
- явный rollback через lock и retention, сохраняющий текущие и rollback-образы.

Проверка: `RepoDigests == lock`, image revision == source SHA, откат на предыдущий digest.

### P-06. Инфраструктура и GitOps для всех сред

**Источник:** [ADR-038](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/proposed/adr-038.md) — по содержимому «Принято».

Что переносим:

- Ansible для узлов, k3s для dev/stage/prod, ArgoCD для приложений;
- один immutable multi-arch digest, Terraform только при наличии API;
- декларативные среды и отсутствие ручных серверных «поправок мимо git»;
- независимые lifecycle компонентов и изолированные ресурсы/namespace по профилю.

Проверка: чистое provision/deploy по git, drift среды обнаруживается, rollback повторяем.

### P-07. Наблюдаемость и проверка публичного входа

**Источники:** [ADR-014](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-014.md), [ADR-037](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/proposed/adr-037.md), [ADR-023](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md).

Что переносим:

- структурные логи и OpenTelemetry `command → event → projection`;
- метрики/алерты, Prometheus/Grafana в k3s при выбранном GitOps-профиле;
- correlation/actor без секретов и чувствительных данных в логах;
- внешние probes gateway/API и индикатор «давно не было успешной пробы» = UNKNOWN, а не OK.

Проверка: искусственный отказ виден по алерту; отсутствие самой проверки не выглядит успехом.

### P-08. Изолированный lifecycle компонента и тесты

**Источник:** [ADR-028](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-028.md).

Что переносим:

- unit/integration/consumer-contract tests в репозитории и lifecycle компонента;
- межсервисные black-box и frontend E2E — отдельные наборы, не подмена компонентных проверок;
- обязательные поведенческие gates: domain, API, projections, rebuild, migration, deployment smoke;
- отрицательный контроль самих gates, чтобы «зелёный» не означал отсутствие проверки.

Проверка: компонент собирается и тестируется отдельно; чужой сервис/стенд не требуется.

### P-09. Данные, размещение и миграции

**Источники:** [ADR-011](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-011.md), [ADR-016](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-016.md).

Что переносим:

- идемпотентная миграция/upsert по устойчивому id и повторяемый отчёт;
- мосты миграции (CSV/JSON/files) как явные адаптеры, не второй канон;
- размещение PostgreSQL по измерениям и ресурсам, без догмы co-locate или отдельной ВМ;
- backup/rollback как обязательная часть миграции, а не операция «потом».

Проверка: повторный импорт не дублирует данные; отчёт полноты и проверенный rollback.

## 3. Что не переносим

- **YARP и два шлюза:** ADR-007, резервный YARP из ADR-025 — история, действующий канон — ADR-030.
- **BFF:** остаётся под мораторием XDiary и не требуется платформе по умолчанию.
- **Docker Compose/pull-cron как production GitOps:** ADR-010/020 заменены ADR-038.
- **Мутабельные release tags и ручной deploy в обход lock:** заменены ADR-027/035.
- **«Без отдельной схемы ReadModel»:** ADR-004 заменён ADR-034 по смыслу производных данных.
- **ADR-029/031/032/033/036:** rejected, не являются платформенным каноном.
- **Публичный Funnel по умолчанию:** ADR-017 отложен; доступ выбирается под продукт.
- **Дефекты реализации и конкретные .NET-топологии:** не становятся архитектурными решениями DTF.

## 4. Порядок внедрения без ожидания downstream

1. **Сейчас:** P-01, P-02, P-05 — нужны уже для BCC contract/rebuild/artifact identity.
2. **Следом:** P-03, P-04 — Gravitee/perimeter после готовности BCC HTTP/MCP и deployment-задачи @DO.
3. **Платформенный слой:** P-06, P-07 — GitOps и наблюдаемость по профилю среды.
4. **Постоянно:** P-08, P-09 — тесты и миграции в каждой итерации.

Каждый пункт превращается в самостоятельный проектный документ/ADR только после проверки
источников и текущего контекста DTF. Chat и XDiary получают migration notes и догоняют
отдельными задачами; ожидание их согласования не блокирует RoadMap платформы.
