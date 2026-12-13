# Aggregate Design Canvas: MaterializedViewDocument

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 5. Materialized Views  
> **Источник:** [Bounded Context 0.1](1-bounded-context-canvas.md), [DMA schema](../../../../../DMA/src/lib/schema.js)

## 1. Name

- **Имя:** MaterializedViewDocument
- **Создаётся когда:** человек или агент начинает спецификацию проекций дизайна
- **Завершается когда:** спецификация выведена из работы без удаления истории
- **Lifecycle:** часы — месяцы проектирования проекций

## 2. Description

Агрегат моделирует **полный MV Document для `designId`**, включающий одну или несколько
Materialized Views. Он защищает атомарность таблиц, колонок, источников, проекционных
правил, индексов и сквозной цепочки `Created Event → Projection Rule → MV Column → Query DTO`.

Документ не является фактической Materialized View и не отождествляется с одним доменным
агрегатом или микросервисом. Он описывает производные Read Models, а не источник истины.

### Value Objects

| Value Object | Свойства | Описание |
|-------------|----------|----------|
| **Root** (`MaterializedViewRoot`) | `Id: Guid`, `DesignId: Guid`, `ContextName: string` | Идентичность MV Document |
| **ViewDefinition** | `ViewKey: string`, `TableName: string`, `Type: ViewType`, `QueryApi: string`, `ReadModelClass: string` | Спецификация одной MV |
| **ColumnDefinition** | `Column: string`, `DbType: string`, `Source: string`, `QueryDto: string` | Колонка, её источник и поле Response DTO |
| **ProjectionRule** | `Event: string`, `Action: ProjectionAction`, `Affected: string[]` | Правило применения Created Event |
| **ProjectionException** | `Event: string`, `Reason: string` | Явная причина отсутствия Projection Rule |
| **QueryContract** | `Filters[]`, `Sort[]`, `Pagination` | Машинно-проверяемый scope Query API |
| **IndexDefinition** | `Name`, `Kind`, `Columns[]`, `Predicate?` | PK/UNIQUE/Filter/Sort/FilterSort/Trgm |
| **Draft** (`MaterializedViewDraft`) | `ContextName`, `Views: ViewDefinition[]`, `ContentHash: string` | Полный редактируемый документ |
| **Publication** | `Version: long`, `PublishedAt: DateTimeOffset`, `ContentHash: string` | Замороженная версия документа |

`ViewDefinition` дополнительно содержит `columns[]`, `projections[]`, `projectionExceptions[]`,
`queryContract`, `indexes[]` и `indexDefinitions[]`. `queryApi` остаётся ссылкой/отображаемым URI,
но не служит доказательством индексов: фильтры и сортировка проверяются по `queryContract`
и `indexDefinitions`. Без структурированного контракта разрешён только простой lookup по PK;
расширенный filter/sort имеет статус UNKNOWN и не может быть Published как доказанный.
`Source` колонки имеет явное происхождение: Created Event, AggregateId, resulting Version,
persisted timestamp или формула от них.

### Перечисления

| Enum | Значения |
|------|---------|
| ViewType | Основная, Специализированная, Append-only, Агрегированная, Убывающая |
| ProjectionAction | INSERT, UPDATE, DELETE, UPSERT |
| FilterOperator | Eq, In, Range, Like |
| SortDirection | ASC, DESC |
| IndexKind | PrimaryKey, Unique, Filter, Sort, FilterSort, Trgm |
| CanvasStatus | Draft, Published, Deprecated |

Неизвестные типы и действия отклоняются; default substitutions запрещены.

## 3. State Transitions

```text
[New] ──StartMaterializedView──▶ [Draft] ──SaveMaterializedViewDraft──▶ [Draft]
                                    │
                                    ├──PublishMaterializedView──▶ [Published] ──ReviseMaterializedView──▶ [Draft]
                                    │                                       │
                                    └──DeprecateMaterializedView──▶ [Deprecated] ◀──DeprecateMaterializedView──┘
```

| Из состояния | Команда | В состояние |
|-------------|---------|-------------|
| New | StartMaterializedView | Draft |
| Draft | SaveMaterializedViewDraft | Draft |
| Draft | PublishMaterializedView | Published |
| Published | ReviseMaterializedView | Draft |
| Draft / Published | DeprecateMaterializedView | Deprecated |

Deprecated терминален; новая версия спецификации создаётся отдельным документом.

## 4. Enforced Invariants

| Инвариант | Описание | Проверка |
|-----------|----------|----------|
| Идентичность | `DesignId + ViewKey` и `TableName` уникальны в документе | `AreViewsUnique` |
| Read Model | Каждая View имеет TableName, Type, QueryApi и ReadModelClass | `IsViewComplete` |
| Колонки | Каждая колонка имеет DbType, Source и QueryDto | `AreColumnsSourced` |
| Источник | Source относится к Created Event/AggregateId/Version/timestamp или явной формуле | `IsSourceKnown` |
| События | Каждое Created Event имеет Projection Rule или `ProjectionException {event, reason}`; ни одного из них → 400 | `AreEventsMapped` |
| Действия | Action ∈ {INSERT, UPDATE, DELETE, UPSERT} и имеет affected columns | `IsProjectionActionValid` |
| Идемпотентность | Duplicate/stale не меняет состояние; same-version другой payload → конфликт | `IsVersionConflictSafe` |
| Индексы | **Publish:** наличие `queryContract` обязательно (без объявленного scope Query API достаточность индексов недоказуема), каждый filter/sort покрыт `indexDefinitions`, есть `PrimaryKey`/`Unique`, виды индексов известны (`PK:`/`IX`/`UNIQUE`/`Trigram`). **Draft:** ничего из этого не требуется — исходные строки индексов переносятся как есть (вердикт @AR 2026-12-09, aca97978) | `AreIndexesSufficient` |
| Timestamps | `updated_at/changed_at` происходят только из event/persisted timestamp | `HasDeterministicTimestamps` |
| Rebuild | Одни mapping functions поддерживают incremental и reset+replay обеих форм | `IsRebuildEquivalent` |
| Публикация | Таблицы, колонки, события, правила, индексы и DTO correlations полны | `IsPublishable` |
| No-op | Документы дизайнаизированный документ не изменился → нет события/history | `HasContentChanged` |

## 5. Corrective Policies

Автоматического добавления колонок/индексов, defaults или скрытого исправления проекций нет.
Если Query API требует отсутствующие данные, вопрос возвращается в MV до публикации — LeftShift.

Projection failure после durable success не скрывается: требуется alert и проверка recovery
через clean Rebuild, а не заявление exactly-once.

## 6. Handled Commands

| Команда | Входные данные | Описание | Начальное состояние |
|---------|----------------|----------|---------------------|
| `StartMaterializedView` | Root, ContextName | Создать Draft спецификации проекций | New |
| `SaveMaterializedViewDraft` | Draft, ExpectedVersion | Атомарно сохранить полный документ | Draft |
| `PublishMaterializedView` | ExpectedVersion | Проверить и заморозить документ | Draft |
| `ReviseMaterializedView` | ExpectedVersion | Открыть опубликованный документ для правок | Published |
| `DeprecateMaterializedView` | ExpectedVersion, Reason | Вывести документ из работы | Draft / Published |

Это authoring-команды MaterializedViewsCanvas, а не Projection Rules производимого домена.

## 7. Created Events

| Authoring-событие | Когда порождается | Данные |
|--------------------|-------------------|--------|
| `MaterializedViewStarted` | После StartMaterializedView | Полный документы дизайнаический документ |
| `MaterializedViewDraftSaved` | После SaveMaterializedViewDraft при изменённом ContentHash | Полный документы дизайнаический документ |
| `MaterializedViewPublished` | После PublishMaterializedView | Полный документ + Publication |
| `MaterializedViewRevised` | После ReviseMaterializedView | Полный документ |
| `MaterializedViewDeprecated` | После DeprecateMaterializedView | Полный документ + Reason |

Принят full-document authoring payload. Created Events производимых доменных агрегатов
остаются данными спецификаций `projections[]` и не смешиваются с этими authoring-событиями.

## 8. Throughput

- **Ожидаемая частота команд:** единицы/минуты при редактировании и autosave
- **Конкурентность:** низкая, обычно один автор/агент на документ
- **Один `designId + viewKey` — одна View:** да; Views в документе может быть несколько
- **Конфликты:** ExpectedVersion → 409
- **Профиль:** baseline Single + Full Event Sourcing; далее только после end-to-end доказательства

## 9. Size

- **Событий за жизнь документа:** ожидается 20–300
- **Время жизни:** недели — месяцы
- **Снапшоты:** не требуются для исходного объёма
- **Стратегия Event Store:** FullEventSourcing
- **Read side:** основная проекция + append-only history; обе пересоздаются clean Rebuild
