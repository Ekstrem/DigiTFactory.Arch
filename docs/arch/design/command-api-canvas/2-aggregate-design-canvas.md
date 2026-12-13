# Aggregate Design Canvas: CommandApiDocument

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 3. Command API  
> **Источник:** [Bounded Context 0.1](1-bounded-context-canvas.md), [DMA schema](../../../../../DMA/src/lib/schema.js)

## 1. Name

- **Имя:** CommandApiDocument
- **Создаётся когда:** человек или агент начинает контракт записи для дизайна/версии
- **Завершается когда:** контракт выведен из работы без удаления истории
- **Lifecycle:** часы — месяцы проектирования API

## 2. Description

Агрегат моделирует **полный Command API Document для `designId + apiVersion`**.
Он защищает атомарность маршрутов, DTO, кодов и сквозной цепочки
`Request DTO → Handled Command → Aggregate Method → Created Event`.

Документ не исполняет команды моделируемого агрегата и не отождествляется с одним
микросервисом или одним агрегатом: в дизайне их может быть несколько.

### Value Objects

| Value Object | Свойства | Описание |
|-------------|----------|----------|
| **Root** (`CommandApiRoot`) | `Id: Guid`, `DesignId: Guid`, `ContextName: string`, `ApiVersion: string` | Идентичность документа и версии |
| **EndpointDefinition** | `Method: string`, `Uri: string`, `Command: string`, `RequestDto: string`, `InitialState: string` | HTTP-отображение Handled Command |
| **BusEventDefinition** | `Event: string`, `Command: string`, `Source: string` | Входящее событие шины, вызывающее команду |
| **FieldDefinition** | `Name: string`, `Type: string`, `Required: bool`, `Source: string`, `VoCorrelation: string` | Поле Request/Response DTO и его происхождение |
| **RequestDtoDefinition** | `Name: string`, `Fields: FieldDefinition[]` | Плоский Request DTO |
| **OperationResponseDefinition** | `AggregateId`, `Version`, `Result`, `Reasons`, `IsSuccess` | Единый результат всех команд |
| **Draft** (`CommandApiDraft`) | `ContextName`, `Version`, `Endpoints[]`, `BusEvents[]`, `RequestDtos[]`, `ResponseDto`, `ContentHash` | Полный редактируемый контракт |
| **Publication** | `Version: long`, `PublishedAt: DateTimeOffset`, `ContentHash: string` | Замороженная версия контракта |

`fields` из DMA JSON-like формы преобразуется в `FieldDefinition[]` только после подтверждения
типов и correlations; исходный текст сохраняется для разбора.

### Перечисления

| Enum | Значения |
|------|---------|
| HttpCommandMethod | POST |
| DomainOperationResult | Success, WithWarnings, Exception |
| CanvasStatus | Draft, Published, Deprecated |

Другие HTTP methods запрещены. Типы полей — согласованный словарь, а не default `string`.

## 3. State Transitions

```text
[New] ──StartCommandApi──▶ [Draft] ──SaveCommandApiDraft──▶ [Draft]
                              │
                              ├──PublishCommandApi──▶ [Published] ──ReviseCommandApi──▶ [Draft]
                              │                                     │
                              └──DeprecateCommandApi──▶ [Deprecated] ◀──DeprecateCommandApi──┘
```

| Из состояния | Команда | В состояние |
|-------------|---------|-------------|
| New | StartCommandApi | Draft |
| Draft | SaveCommandApiDraft | Draft |
| Draft | PublishCommandApi | Published |
| Published | ReviseCommandApi | Draft |
| Draft / Published | DeprecateCommandApi | Deprecated |

Deprecated терминален; новая версия API создаётся отдельным документом, а не скрытым Revise.

## 4. Enforced Invariants

| Инвариант | Описание | Проверка |
|-----------|----------|----------|
| Идентичность | `DesignId + ApiVersion` уникально; `ContextName` согласован с BCC | Atomic registration + BCC reference |
| Только POST | `Method = POST`; PUT/DELETE/другие методы отклоняются | `IsPostOnly` |
| Уникальный маршрут | `Method + Uri` уникален в документе | `IsEndpointUnique` |
| Покрытие команд | Каждая Handled Command имеет endpoint, bus event или явную причину отсутствия | `AreAllCommandsMapped` |
| Начальное состояние | `InitialState` существует в state machine соответствующего агрегата | `IsInitialStateKnown` |
| Request DTO | Плоский, camelCase, поля имеют тип и correlation с VO/metadata/auth | `AreRequestFieldsConsistent` |
| AggregateId/Actor | AggregateId берётся из URI, Actor из авторизации, а не дублируется без причины | `HasTrustedIdentitySource` |
| Bus commands | Событие имеет имя, команду и источник; HTTP endpoint для него не создаётся | `AreBusEventsWellFormed` |
| Operation Response | Единый DTO содержит `aggregateId`, `version`, `result`, `reasons`, `isSuccess` | `IsOperationResponseComplete` |
| Коды | 200/400/404/409/5xx различаются; ExpectedVersion → 409 | `AreStatusCodesConsistent` |
| Версия | ApiVersion соответствует SemVer и deprecation-окну предыдущей major | `IsVersioningValid` |
| Публикация | Команды, DTO, события, коды и correlations полны и согласованы | `IsPublishable` |
| No-op | Документы дизайнаизированный документ не изменился → нет события/history | `HasContentChanged` |

## 5. Corrective Policies

Автоматической генерации URI, типов, defaults или исправления противоречий нет. Человек
или агент получает вопрос до публикации. Legacy JSON-like `fields` не превращается в
подтверждённую схему без согласования — LeftShift.

При конфликте версии клиент перечитывает документ; автоматический merge не выполняется.

## 6. Handled Commands

| Команда | Входные данные | Описание | Начальное состояние |
|---------|----------------|----------|---------------------|
| `StartCommandApi` | Root, ContextName, ApiVersion | Создать Draft контракта | New |
| `SaveCommandApiDraft` | Draft, ExpectedVersion | Атомарно сохранить полный контракт | Draft |
| `PublishCommandApi` | ExpectedVersion | Проверить и заморозить контракт | Draft |
| `ReviseCommandApi` | ExpectedVersion | Открыть опубликованный контракт для правок | Published |
| `DeprecateCommandApi` | ExpectedVersion, Reason | Вывести контракт из работы с deprecation-окном | Draft / Published |

Это authoring-команды CommandApiCanvas, а не команды `endpoints[]` производимого домена.

## 7. Created Events

| Authoring-событие | Когда порождается | Данные |
|--------------------|-------------------|--------|
| `CommandApiStarted` | После StartCommandApi | Полный документы дизайнаический документ |
| `CommandApiDraftSaved` | После SaveCommandApiDraft при изменённом ContentHash | Полный документы дизайнаический документ |
| `CommandApiPublished` | После PublishCommandApi | Полный документ + Publication |
| `CommandApiRevised` | После ReviseCommandApi | Полный документ |
| `CommandApiDeprecated` | После DeprecateCommandApi | Полный документ + Reason |

Принят full-document authoring payload для атомарного контракта и одинакового replay.
Created Events производимых доменных агрегатов остаются данными документа и не смешиваются
с этими authoring-событиями.

## 8. Throughput

- **Ожидаемая частота команд:** единицы/минуты при редактировании и autosave
- **Конкурентность:** низкая, обычно один автор/агент на документ
- **Один `designId + apiVersion` — один документ:** да; команд и агрегатов внутри может быть много
- **Конфликты:** ExpectedVersion → 409
- **Профиль:** baseline Single + Full Event Sourcing; далее только после end-to-end доказательства

## 9. Size

- **Событий за жизнь документа:** ожидается 20–300
- **Время жизни:** недели — месяцы
- **Снапшоты:** не требуются для исходного объёма
- **Стратегия Event Store:** FullEventSourcing
- **Read side:** основная проекция + append-only history; обе пересоздаются clean Rebuild
