# Bounded Context Canvas: MaterializedViewsCanvas

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 5. Materialized Views (документы дизайнаический порядок)  
> **Источники:** [DMA Materialized Views](../../../../../DMA/src/canvases/MaterializedViewsCanvas.jsx), [EDM template](../../../../../edm-skills/common/materialized-views.md)  
> **Документы дизайнаическая JSON Schema:** [materialized-views.schema.json](../../schemas/materialized-views.schema.json)

## 1. Имя

**MaterializedViewsCanvas** — контекст хранения, проверки и публикации спецификаций
денормализованных проекций событий.

## 2. Назначение

Принимать от Aggregate Design и Command API Created Events и изменённые VO,
а от Query API — сценарии чтения и необходимые поля. Описывать таблицы Read Store,
их колонки, источники, проекционные правила и индексы. Проверять идемпотентность,
корреляцию `событие → действие → колонка → Response DTO` и возможность clean Rebuild.

Контекст владеет **спецификациями Materialized Views**, а не фактическими данными проекций
и не исполняет доменные команды производимого агрегата.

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
| AggregateDesignCanvas | Created Events и изменённые VO | Опубликованный Aggregate Design Document |
| CommandApiCanvas | Команды, события и их API-семантика | Опубликованный Command API |
| QueryApiCanvas | Read Scenarios, Response DTO, фильтры и pagination | Опубликованный Query API |
| DMA, вкладка «5. Materialized Views» | Создание/редактирование MV Document | HTTP/JSON, целевой контракт проектируется |
| Агент-архитектор | Те же операции и вопросы согласования | MCP; tools/resources проектируются |
| Миграционный импорт | Существующие `05-materialized-views.md` | Файлы/JSON через ACL миграции |

## 6. Исходящая коммуникация (Outbound)

| Кому отправляет | Что отправляет | Формат |
|----------------|---------------|--------|
| Реализация проекций | Таблицы, колонки, INSERT/UPDATE/DELETE/UPSERT-правила и идемпотентность | Опубликованный MV Document |
| QueryApiCanvas | MV Sources, колонки и индексы для Response DTO | Published Language |
| Реализация Rebuild | Reset/replay-правила и mapping functions | Опубликованная Rebuild-спецификация |
| DMA / MCP-клиент | Документы дизайнаический документ, статус, версия и ошибки согласованности | JSON / Markdown |
| Анализ дизайна | Опубликованные проекции для проверки полноты событий и покрытия чтения | События публикации; wire-format проектируется |

## 7. Ubiquitous Language

- **MV Document** — версионируемая спецификация одной или нескольких Materialized Views дизайна.
- **Materialized View** — денормализованная Read Model под конкретный Read Scenario.
- **Read Model Class** — типизированное представление строки MV в реализации.
- **Column Definition** — имя, DB-тип, источник события/метаданных и соответствующее поле Response DTO.
- **Projection Rule** — `Created Event + action + affected columns`.
- **Action** — INSERT, UPDATE, DELETE или UPSERT по правилам идемпотентности.
- **Event Version** — resulting version события, используемая для отсечения duplicate/stale.
- **Append-only View** — проекция только на INSERT, например история.
- **Убывающая проекция** — проекция с DELETE при изменении состояния.
- **Clean Rebuild** — reset MV и полный replay с результатом, совпадающим с incremental projection.
- **Publication** — замороженная версия MV Document после сквозных проверок.

## 8. Бизнес-решения (Business Decisions)

- Materialized View — **производная, а не источник истины**. Её можно удалить и полностью
  перестроить из Event Store; ручная запись в MV не создаёт новую предметную истину.
- Одна MV обслуживает один или несколько связанных Read Scenarios, но не все запросы
  без разбора. Денормализация допустима, скрытая вторичная доменная модель — нет.
- Каждая колонка имеет DB-тип и источник: Created Event, AggregateId, Version,
  persisted timestamp или явная формула от этих данных. Поля без источника запрещены.
- Каждое поле Response DTO соответствует колонке MV: `responseField ← MV: table.column`.
  Обратная связь о недостающих колонках возвращается в MV до публикации — LeftShift.
- Каждое Created Event имеет Projection Rule или явную причину отсутствия проекции.
  INSERT/UPDATE/DELETE/UPSERT описываются с affected columns и version semantics.
- Идемпотентность по resulting version: duplicate/stale не меняет состояние; same-version
  другой payload — конфликт, а не перезапись. No-op не создаёт запись/history.
- Индексы проектируются под фактические фильтры/сортировки Query API, включая pagination,
  `q`, `designId`, `status` и unique constraints идентичности.
- `updated_at/changed_at` берутся только из event/persisted timestamp; projector не
  использует собственные `now()` и replay wall-clock.
- Полный MV Document сохраняется атомарно; секции не версионируются независимо.
- Публикация требует согласованных таблиц, колонок, событий, правил, индексов, Response DTO
  и сценария `incremental == clean Rebuild`. Неизвестные значения не заменяются defaults.

## 9. Предположения и открытые вопросы (Assumptions / Open Questions)

### Исходные допущения

- Черновик можно сохранять неполным; строгая полнота требуется для публикации.
- Один `designId` может содержать несколько MV разных типов; документ не отождествляется
  с одним агрегатом или микросервисом.
- Append-only history и текущая MV учитываются вместе при Rebuild, если обе объявлены.
- Миграция таблиц/колонок/проекционных правил выполняется с сохранением исходного текста
  и вопросов, без выдумывания типов/источников.

### Открытые вопросы следующих канвасов

- Идентичность `mvDocumentId`, `viewKey`, `designId` и версий спецификаций.
- Правила DELETE/tombstones, same-version conflict и same-id different aggregate type.
- Reset/live-write coordination, batches, ошибки проекций и recovery после durable success.
- Полный документ или diff в authoring-событиях, ContentHash и детерминированные timestamps.
- Как представлять вычисляемые/агрегированные колонки и их детерминированность при Rebuild.

## 10. Зависимости / интеграции

| Контекст | Тип интеграции |
|----------|----------------|
| BoundedContextCanvas | CustomerSupplier (BCC upstream: идентичность и границы) |
| AggregateDesignCanvas | CustomerSupplier (AggregateDesign upstream: события и VO) |
| CommandApiCanvas | CustomerSupplier (Command API upstream: команды и события) |
| QueryApiCanvas | CustomerSupplier (Query API upstream: Read Scenarios и DTO) |
| DMA (UI) | OpenHostService (форма + OpenAPI) |
| MCP-клиенты / петли | OpenHostService + PublishedLanguage (те же операции и документ) |
| Миграционные источники | AnticorruptionLayer (N01/N1 и таблицы/правила без молчаливой нормализации) |
| IdentityAccess (позже) | Conformist (Actor и права чтения/публикации) |
