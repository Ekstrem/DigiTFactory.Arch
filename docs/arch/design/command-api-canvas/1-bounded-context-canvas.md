# Bounded Context Canvas: CommandApiCanvas

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 3. Command API  
> **Источники:** [DMA Command API](../../../../../DMA/src/canvases/CommandApiCanvas.jsx), [EDM template](../../../../../edm-skills/common/command-api.md), [AggregateDesign 0.1](../aggregate-design-canvas/2-aggregate-design-canvas.md)  
> **Документы дизайнаическая JSON Schema:** [command-api.schema.json](../../schemas/command-api.schema.json)

## 1. Имя

**CommandApiCanvas** — контекст хранения, проверки и публикации контрактов изменения
состояния предметных агрегатов.

## 2. Назначение

Принимать от Aggregate Design Handled Commands, входные VO, lifecycle и Created Events,
а от человека или агента — HTTP/шинные маршруты и Request/Response DTO. Проверять
сквозную корреляцию `Request DTO → Command → Aggregate Method → Event` и публиковать
версионированный Command API для реализации, frontend/MCP и Materialized Views.

Контекст описывает и публикует **контракты команд**, но не исполняет команды производимого
доменного агрегата и не подменяет его инварианты.

## 3. Стратегическая классификация

- [ ] Core Domain (конкурентное преимущество)
- [x] Supporting (поддержка core)
- [ ] Generic (типовой функционал)

## 4. Роль домена

- [x] Execution (исполняет бизнес-операции)
- [ ] Gateway (интеграция с внешними системами)
- [ ] Analysis (аналитика, отчёты)

## 5. Входящая коммуникация (Inbound)

| Кто вызывает | Что вызывает | Формат |
|-------------|-------------|--------|
| BCC | `designId`, `contextName`, границы и единый язык | Published Language |
| AggregateDesignCanvas | Handled Commands, входные VO, начальные состояния и Created Events | Опубликованный Aggregate Design Document |
| DMA, вкладка «3. Command API» | Создание/редактирование Command API Document | HTTP/JSON, целевой контракт проектируется |
| DMA, панель публикации | Публикация, ревизия и устаревание контракта | HTTP/JSON, по общему authoring-паттерну |
| Агент-архитектор | Те же операции и вопросы согласования | MCP; tools/resources проектируются |
| Миграционный импорт | Существующие `03-command-api.md` | Файлы/JSON через ACL миграции |

## 6. Исходящая коммуникация (Outbound)

| Кому отправляет | Что отправляет | Формат |
|----------------|---------------|--------|
| Реализация производимого сервиса | Маршруты, Request/Response DTO, коды и связь команда → событие | Опубликованный Command API + OpenAPI |
| MaterializedViews | Created Events и изменённые VO | Опубликованный каталог событий |
| QueryApiCanvas | Общие правила Operation Response и идентичность aggregate/version | Published Language |
| DMA / MCP-клиент | Документы дизайнаический документ, статус, версия и ошибки согласованности | JSON / Markdown |
| Анализ дизайна | Опубликованные контракты для проверки межконтекстных связей | События публикации; wire-format проектируется |

## 7. Ubiquitous Language

- **Command API Document** — версионируемый контракт записи для одного `designId + apiVersion`.
- **Handled Command** — команда из Aggregate Design, отображаемая на HTTP или входящее событие шины.
- **HTTP Endpoint** — `method + URI + command + Request DTO + initialState`.
- **Bus Command** — входящее событие шины, вызывающее Handled Command без HTTP endpoint.
- **Request DTO** — плоская структура входных данных команды; не копия доменной модели.
- **Operation Response** — единый результат команды: идентичность, версия, результат и причины.
- **Correlation** — связь полей Request DTO с входными VO и `correlationToken` с повторной доставкой.
- **Initial State** — состояние агрегата, в котором команда допустима.
- **API Version** — версия публичного контракта, связанная с версией сервиса и deprecation-окном.
- **Publication** — замороженная версия Command API Document после сквозных проверок.

## 8. Бизнес-решения (Business Decisions)

- Изменение состояния выполняется только через **POST**. `PUT` и `DELETE` из текущего DMA
  не переносятся в документы дизайна; неизвестный HTTP method отклоняется при валидации.
- Каждая Handled Command из Aggregate Design имеет HTTP Endpoint, Bus Command или явную
  причину отсутствия публичного маршрута. Команды не выдумываются из названий URI.
- `method + URI` уникальны внутри документа. `AggregateId` для действий берётся из URI,
  Actor — из авторизации, а не дублируется без необходимости в теле.
- Request DTO плоский, camelCase и содержит только необходимые входные поля команды.
  Каждое поле имеет тип и корреляцию с VO либо явный источник metadata/auth.
- Operation Response един для всех команд и содержит `aggregateId`, `version`, `result`,
  `reasons`, `isSuccess`; идентичность документа при необходимости отличается от доменного AggregateId.
- `Success/WithWarnings` → 200, нарушение инварианта/malformed input → 400,
  отсутствие ресурса → 404, ExpectedVersion/correlation conflict → 409,
  durable/infrastructure failure → 5xx с correlation. Коды не смешиваются.
- Версия API и сервиса меняется согласованно с изменением контракта. Breaking change получает
  новый major и deprecation-окно, а не мгновенную замену старого потребителя.
- Полный Command API Document сохраняется атомарно; секции не версионируются независимо.
- Публикация требует покрытия всех Handled Commands, согласованных DTO, маршрутов, событий,
  кодов и correlations. Неизвестные значения не заменяются defaults.
- OpenAPI генерируется из опубликованного контракта и хранится в Git; APIM/frontend/MCP
  не создают второй источник DTO.

## 9. Предположения и открытые вопросы (Assumptions / Open Questions)

### Исходные допущения

- Один `designId` может содержать несколько моделируемых агрегатов и их команд;
  Command API Document не отождествляется с одним агрегатом или микросервисом.
- Черновик можно сохранять неполным; строгая полнота требуется для публикации.
- Входящие события шины не получают HTTP endpoint, но проходят те же предметные проверки.
- Миграция JSON-like `fields` выполняется с сохранением исходника и вопросов, без выдумывания типов.

### Открытые вопросы следующих канвасов

- Идентичность `commandApiId`, `designId + apiVersion` и правила смены major/minor/patch.
- Документы дизайнаическая схема Operation Response, `correlationToken`, `Idempotency-Key` и `X-Correlation-Id`.
- Правила выбора URI/action из Handled Command без механической транслитерации с ошибками.
- Как представлять несколько агрегатов и одинаковые имена команд из разных контекстов.
- Полный документ или diff в authoring-событиях, ContentHash и детерминированные timestamps.
- Какие ошибки являются доменными Exception, а какие transport failures в OpenAPI.

## 10. Зависимости / интеграции

| Контекст | Тип интеграции |
|----------|----------------|
| BoundedContextCanvas | CustomerSupplier (BCC upstream: идентичность и границы) |
| AggregateDesignCanvas | CustomerSupplier (AggregateDesign upstream: команды, VO, события, lifecycle) |
| DMA (UI) | OpenHostService (форма + OpenAPI) |
| MCP-клиенты / петли | OpenHostService + PublishedLanguage (те же операции и документ) |
| MaterializedViews | CustomerSupplier (Command API upstream: события и изменённые VO) |
| QueryApiCanvas | PublishedLanguage (общие result/version/error semantics) |
| Миграционные источники | AnticorruptionLayer (N01/N1 и JSON-like DTO без молчаливой нормализации) |
| IdentityAccess (позже) | Conformist (Actor и права человека/агента) |
