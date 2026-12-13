# Bounded Context Canvas: QueryApiCanvas

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 4. Query API (документы дизайнаический порядок)  
> **Источники:** [DMA Query API](../../../../../DMA/src/canvases/QueryApiCanvas.jsx), [EDM template](../../../../../edm-skills/common/query-api.md)  
> **Документы дизайнаическая JSON Schema:** [query-api.schema.json](../../schemas/query-api.schema.json)

## 1. Имя

**QueryApiCanvas** — контекст хранения, проверки и публикации контрактов чтения
проецируемого состояния.

## 2. Назначение

Принимать от Materialized Views таблицы, колонки и сценарии проекций, а от человека
или агента — потребителей, GET-эндпоинты, Response DTO, фильтры и пагинацию. Проверять,
что каждый сценарий чтения имеет Read Model источник, а каждое поле Response DTO —
колонку Materialized View.

Публиковать версионируемый Query API для frontend/MCP и реализации. Контекст описывает
чтение, но **не обращается к Domain или Event Store** и не выполняет доменные инварианты.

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
| MaterializedViews | Таблицы, колонки, индексы и правила проекций | Опубликованный MV Document |
| CommandApiCanvas | Общие identity/version/error semantics | Published Language |
| DMA, вкладка «4. Query API» | Создание/редактирование Query API Document | HTTP/JSON, целевой контракт проектируется |
| DMA, панель публикации | Публикация, ревизия и устаревание контракта | HTTP/JSON, по общему authoring-паттерну |
| Агент-архитектор | Те же операции и вопросы согласования | MCP; tools/resources проектируются |
| Миграционный импорт | Существующие `04-query-api.md` | Файлы/JSON через ACL миграции |

## 6. Исходящая коммуникация (Outbound)

| Кому отправляет | Что отправляет | Формат |
|----------------|---------------|--------|
| Реализация Query Side | GET-эндпоинты, Response DTO, фильтры, pagination и MV-источники | Опубликованный Query API + OpenAPI |
| DMA / MCP-клиент | Документы дизайнаический документ, статус, версия и ошибки согласованности | JSON / Markdown |
| MaterializedViews | Обратная связь о недостающих колонках/индексах для чтения | Вопросы и несоответствия LeftShift |
| Анализ дизайна | Опубликованные сценарии чтения и их потребители | События публикации; wire-format проектируется |

## 7. Ubiquitous Language

- **Query API Document** — версионируемый контракт чтения для `designId + apiVersion`.
- **Read Scenario** — конкретный сценарий получения данных конкретным потребителем.
- **GET Endpoint** — `method=GET + URI + Response DTO + MV Source`.
- **Response DTO** — структура ответа, каждое поле которой имеет колонку MV-источника.
- **MV Source** — таблица Materialized View, поставляющая данные сценарию.
- **Correlation** — аннотация `responseField ← MV: table.column`.
- **Consumer** — UI, интеграция, дашборд или агент, которому нужен Read Scenario.
- **Pagination** — 1-based `page`, ограниченный `pageSize` и полный filtered `total`.
- **Publication** — замороженная версия Query API Document после сквозных проверок.

## 8. Бизнес-решения (Business Decisions)

- Query Side использует **только GET и только Read Store**. Domain и Event Store не
  вызываются, доменная валидация в Query path не выполняется.
- Каждый GET Endpoint обслуживает конкретный Read Scenario конкретного Consumer;
  универсальный endpoint «вернуть всё для всех» не создаётся без необходимости.
- Каждое поле Response DTO соответствует колонке конкретной MV и содержит аннотацию
  `responseField ← MV: table.column`. Поля «из головы» запрещены.
- Вычисляемые поля допускаются только как явная формула от колонок MV с указанием
  источника и правил вычисления; скрытая доменная логика запрещена.
- `method + URI` уникален внутри документа. Для списков Response включает `items[]` и
  полный filtered `total`, а не число строк текущей страницы.
- Pagination 1-based, `pageSize ≤ 100`; фильтры и сортировка имеют индексы в MV-источнике.
- Response для ошибок не маскируется как успешный пустой список: `400/404/401/403/5xx`
  различаются и проходят Gravitee без подмены.
- Полный Query API Document сохраняется атомарно; секции не версионируются независимо.
- Публикация требует согласованных Consumers, GET Endpoints, Response DTO, MV Sources,
  pagination и полей correlations. Неизвестные значения не заменяются defaults.
- OpenAPI генерируется из опубликованного документа и хранится в Git; frontend/MCP/APIM
  не создают второй источник DTO.

## 9. Предположения и открытые вопросы (Assumptions / Open Questions)

### Исходные допущения

- Query API и Materialized Views проектируются совместно: сценарий чтения определяет,
  какие колонки и индексы должны существовать.
- Черновик можно сохранять неполным; строгая полнота требуется для публикации.
- `designId + apiVersion` может содержать несколько Consumers и Read Scenarios;
  документ не отождествляется с одним агрегатом или микросервисом.
- Миграция аннотированных `fields` выполняется с сохранением исходника и вопросов,
  без выдумывания колонок MV.

### Открытые вопросы следующих канвасов

- Идентичность `queryApiId`, `designId + apiVersion` и правила смены major/minor/patch.
- Представление вычисляемых полей, вложенных DTO и `items[] + total` в документы дизайнаической JSON Schema.
- Документы дизайнаические фильтры, сортировка, `page`, `pageSize`, `q`, timestamps и NULL semantics.
- Полный документ или diff в authoring-событиях, ContentHash и детерминированные timestamps.
- Как различать отсутствие ресурса 404 и пустой список 200 в каждом Read Scenario.

## 10. Зависимости / интеграции

| Контекст | Тип интеграции |
|----------|----------------|
| BoundedContextCanvas | CustomerSupplier (BCC upstream: идентичность и границы) |
| MaterializedViews | CustomerSupplier (MV upstream: таблицы, колонки, индексы) |
| CommandApiCanvas | PublishedLanguage (общие identity/version/error semantics) |
| DMA (UI) | OpenHostService (форма + OpenAPI) |
| MCP-клиенты / петли | OpenHostService + PublishedLanguage (те же операции и документ) |
| Миграционные источники | AnticorruptionLayer (N01/N1 и аннотированные DTO без молчаливой нормализации) |
| IdentityAccess (позже) | Conformist (Actor и права чтения человека/агента) |
