# Aggregate Design Canvas: QueryApiDocument

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 4. Query API  
> **Источник:** [Bounded Context 0.1](1-bounded-context-canvas.md), [DMA schema](../../../../../DMA/src/lib/schema.js)

## 1. Name

- **Имя:** QueryApiDocument
- **Создаётся когда:** человек или агент начинает контракт чтения для дизайна/версии
- **Завершается когда:** контракт выведен из работы без удаления истории
- **Lifecycle:** часы — месяцы проектирования Query API

## 2. Description

Агрегат моделирует **полный Query API Document для `designId + apiVersion`**.
Он защищает атомарность Read Scenarios, Response DTO и их источников в Materialized Views.
Query Side документа не обращается к Domain или Event Store и не выполняет доменную валидацию.

Документ может содержать несколько Consumers и Read Scenarios; он не отождествляется
с одним агрегатом или микросервисом.

### Value Objects

| Value Object | Свойства | Описание |
|-------------|----------|----------|
| **Root** (`QueryApiRoot`) | `Id: Guid`, `DesignId: Guid`, `ContextName: string`, `ApiVersion: string` | Идентичность документа и версии |
| **ConsumerDefinition** | `Consumer: string`, `Endpoints: string[]`, `Purpose: string` | Потребитель и его Read Scenarios |
| **QueryEndpointDefinition** | `Method: string`, `Uri: string`, `Description: string`, `ResponseDto: string`, `MvSource: string` | GET-отображение Read Scenario |
| **ResponseFieldDefinition** | `Name: string`, `Type: string`, `SourceColumn: string`, `ComputedExpression: string?` | Поле DTO и колонка/формула MV |
| **ResponseDtoDefinition** | `Name: string`, `Fields: ResponseFieldDefinition[]`, `IsList: bool` | Response DTO детали или списка |
| **PaginationDefinition** | `Page: int`, `PageSize: int`, `Total: long`, `Sort: string` | 1-based paging и сортировка списка |
| **Draft** (`QueryApiDraft`) | `ContextName`, `Version`, `Endpoints[]`, `ResponseDtos[]`, `Consumers[]`, `ContentHash` | Полный редактируемый контракт |
| **Publication** | `Version: long`, `PublishedAt: DateTimeOffset`, `ContentHash: string` | Замороженная версия контракта |

Аннотированные `fields` из DMA преобразуются в `ResponseFieldDefinition[]` только после
подтверждения `← MV: table.column`; исходный текст сохраняется для разбора.

### Перечисления

| Enum | Значения |
|------|---------|
| HttpQueryMethod | GET |
| CanvasStatus | Draft, Published, Deprecated |

Типы полей — согласованный словарь, а не default `string`.

## 3. State Transitions

```text
[New] ──StartQueryApi──▶ [Draft] ──SaveQueryApiDraft──▶ [Draft]
                             │
                             ├──PublishQueryApi──▶ [Published] ──ReviseQueryApi──▶ [Draft]
                             │                                   │
                             └──DeprecateQueryApi──▶ [Deprecated] ◀──DeprecateQueryApi──┘
```

| Из состояния | Команда | В состояние |
|-------------|---------|-------------|
| New | StartQueryApi | Draft |
| Draft | SaveQueryApiDraft | Draft |
| Draft | PublishQueryApi | Published |
| Published | ReviseQueryApi | Draft |
| Draft / Published | DeprecateQueryApi | Deprecated |

Deprecated терминален; новая версия Query API создаётся отдельным документом.

## 4. Enforced Invariants

| Инвариант | Описание | Проверка |
|-----------|----------|----------|
| Идентичность | `DesignId + ApiVersion` уникально; `ContextName` согласован с BCC | Atomic registration + BCC reference |
| Только GET | `Method = GET`; записи/доменные операции отсутствуют | `IsGetOnly` |
| Read Store only | Endpoint не обращается к Domain/Event Store | `HasOnlyReadStoreSource` |
| Уникальный маршрут | `Method + Uri` уникален в документе | `IsEndpointUnique` |
| Потребитель | Каждый Read Scenario имеет Consumer и Purpose | `HasConsumerAndPurpose` |
| Источник MV | Каждый Endpoint имеет существующую MV Source | `HasMaterializedViewSource` |
| Поля DTO | Каждое поле имеет `SourceColumn` или явную `ComputedExpression` от колонок MV | `AreResponseFieldsSourced` |
| Список | List Response содержит `items[]` и полный filtered `total` | `IsListResponseComplete` |
| Pagination | `page ≥ 1`, `1 ≤ pageSize ≤ 100`, сортировка имеет индекс MV | `IsPaginationValid` |
| Ошибки | Пустой список 200 не подменяет отсутствие ресурса 404 | `AreEmptyAndMissingDistinct` |
| Версия | ApiVersion соответствует SemVer и deprecation-окну предыдущей major | `IsVersioningValid` |
| Публикация | Consumers, Endpoints, DTO, MV Sources и correlations полны | `IsPublishable` |
| No-op | Документы дизайнаизированный документ не изменился → нет события/history | `HasContentChanged` |

## 5. Corrective Policies

Автоматического добавления полей/колонок/индексов или defaults нет. Если Read Scenario
требует отсутствующую колонку, вопрос возвращается в Materialized Views до публикации — LeftShift.

Legacy аннотированные `fields` не превращаются в подтверждённые MV Sources эвристикой.

## 6. Handled Commands

| Команда | Входные данные | Описание | Начальное состояние |
|---------|----------------|----------|---------------------|
| `StartQueryApi` | Root, ContextName, ApiVersion | Создать Draft контракта чтения | New |
| `SaveQueryApiDraft` | Draft, ExpectedVersion | Атомарно сохранить полный контракт | Draft |
| `PublishQueryApi` | ExpectedVersion | Проверить и заморозить контракт | Draft |
| `ReviseQueryApi` | ExpectedVersion | Открыть опубликованный контракт для правок | Published |
| `DeprecateQueryApi` | ExpectedVersion, Reason | Вывести контракт из работы с deprecation-окном | Draft / Published |

Это authoring-команды QueryApiCanvas, а не GET-запросы `endpoints[]` производимого Query Side.

## 7. Created Events

| Authoring-событие | Когда порождается | Данные |
|--------------------|-------------------|--------|
| `QueryApiStarted` | После StartQueryApi | Полный документы дизайнаический документ |
| `QueryApiDraftSaved` | После SaveQueryApiDraft при изменённом ContentHash | Полный документы дизайнаический документ |
| `QueryApiPublished` | После PublishQueryApi | Полный документ + Publication |
| `QueryApiRevised` | После ReviseQueryApi | Полный документ |
| `QueryApiDeprecated` | После DeprecateQueryApi | Полный документ + Reason |

Принят full-document authoring payload. События Materialized Views производимого домена
остаются данными другого артефакта и не смешиваются с этими authoring-событиями.

## 8. Throughput

- **Ожидаемая частота команд:** единицы/минуты при редактировании и autosave
- **Конкурентность:** низкая, обычно один автор/агент на документ
- **Один `designId + apiVersion` — один документ:** да; Read Scenarios внутри может быть много
- **Конфликты:** ExpectedVersion → 409
- **Профиль:** baseline Single + Full Event Sourcing; далее только после end-to-end доказательства

## 9. Size

- **Событий за жизнь документа:** ожидается 20–300
- **Время жизни:** недели — месяцы
- **Снапшоты:** не требуются для исходного объёма
- **Стратегия Event Store:** FullEventSourcing
- **Read side:** основная проекция + append-only history; обе пересоздаются clean Rebuild
