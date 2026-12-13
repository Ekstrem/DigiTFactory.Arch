# Aggregate Design Canvas: AggregateDesignDocument

> **Ревизия:** 0.1, в проектировании  
> **Вкладка DMA:** 2. Aggregate Design  
> **Источник:** [Bounded Context 0.1](1-bounded-context-canvas.md), [DMA schema](../../../../../DMA/src/lib/schema.js)

## 1. Name

- **Имя:** AggregateDesignDocument
- **Создаётся когда:** человек или агент начинает описание нового моделируемого агрегата
- **Завершается когда:** документ выведен из работы; физически не удаляется
- **Lifecycle:** часы — месяцы проектирования предметной модели

## 2. Description

Агрегат моделирует **документ тактического описания одного моделируемого агрегата**.
Он защищает целостность Value Objects, state machine, инвариантов, команд и событий,
атомарность полного документа и монотонность его версии.

Это не экземпляр моделируемого доменного агрегата и не правило о числе микросервисов.
Один `designId` может содержать несколько таких документов, различаемых `aggregateKey`.

### Value Objects

| Value Object | Свойства | Описание |
|-------------|----------|----------|
| **Root** (`AggregateDesignRoot`) | `Id: Guid`, `DesignId: Guid`, `AggregateKey: string`, `ContextName: string` | Идентичность документа и моделируемого агрегата |
| **AttributeDefinition** | `Name: string`, `Type: string`, `Required: bool`, `Cardinality: string` | Атрибут VO; тип и кардинальность не выдумываются из `props` |
| **ValueObjectDefinition** | `Name: string`, `IsRoot: bool`, `Attributes: AttributeDefinition[]` | VO моделируемого агрегата |
| **StateDefinition** | `Name: string`, `IsInitial: bool`, `IsTerminal: bool` | Состояние state machine |
| **TransitionDefinition** | `From: string`, `Command: string`, `To: string` | Переход между состояниями |
| **InvariantDefinition** | `Text: string`, `Validator: string`, `DomainResult: DomainOperationResult` | Проверяемое правило |
| **PolicyDefinition** | `Condition: string`, `Action: string` | Компенсирующее действие |
| **CommandDefinition** | `Name: string`, `InputVo: string[]`, `Description: string`, `InitialState: string` | Handled Command |
| **EventDefinition** | `Name: string`, `ChangedVo: string[]`, `When: string` | Created Event |
| **Throughput** | `Tps: string`, `Concurrency: string`, `OnePerClient: bool?` | Ожидаемая нагрузка, не измерение |
| **Size** | `EventsPerLife: string`, `Lifetime: string`, `Snapshots: string` | Объём и storage-требования |
| **Draft** (`AggregateDesignDraft`) | `Name`, `CreatedWhen`, `EndsWhen`, `Description`, `States[]`, `ValueObjects[]`, `Transitions[]`, `Invariants[]`, `Policies[]`, `Commands[]`, `Events[]`, `NoEventsReason?`, `Throughput`, `Size`, `ContentHash` | Полный редактируемый документ; при пустом Events[] причина обязательна |
| **Publication** | `Version: long`, `PublishedAt: DateTimeOffset`, `ContentHash: string` | Замороженная версия документа |

`props`, `inputVo` и `changedVo` из DMA при миграции преобразуются в структурированные
определения только после подтверждения; исходный текст сохраняется для разбора.

### Перечисления

| Enum | Значения |
|------|---------|
| DomainOperationResult | Success, WithWarnings, Exception |
| CanvasStatus | Draft, Published, Deprecated |

Типы атрибутов и кардинальность — предметные строки из согласованного словаря, а не
молчаливая подмена `string` или `Core/Execution`.

## 3. State Transitions

```text
[New] ──StartAggregateDesign──▶ [Draft] ──SaveAggregateDesignDraft──▶ [Draft]
                                   │
                                   ├──PublishAggregateDesign──▶ [Published]
                                   │                                  │
                                   │                                  └──ReviseAggregateDesign──▶ [Draft]
                                   │
                                   └──DeprecateAggregateDesign──▶ [Deprecated] ◀──DeprecateAggregateDesign──┘
```

| Из состояния | Команда | В состояние |
|-------------|---------|-------------|
| New | StartAggregateDesign | Draft |
| Draft | SaveAggregateDesignDraft | Draft |
| Draft | PublishAggregateDesign | Published |
| Published | ReviseAggregateDesign | Draft |
| Draft / Published | DeprecateAggregateDesign | Deprecated |

Deprecated терминален. Для новой модели создаётся новый документ, а не скрытый Revise.

## 4. Enforced Invariants

| Инвариант | Описание | Проверка |
|-----------|----------|----------|
| Идентичность | `DesignId + AggregateKey` уникальны; `Id` документа не подменяет эту связь | Command-side atomic registration + unique read index |
| Один Root | В моделируемом агрегате ровно один VO с `IsRoot=true` | `HasSingleRoot` |
| Имя и lifecycle | Name/CreatedWhen обязательны при Start; Description обязателен при Publish | `IsIdentityComplete` |
| Атрибуты VO | Name/Type непусты; Required/Cardinality известны или явно unresolved | `AreAttributesWellFormed` |
| Команды | Уникальны, имеют InitialState и ссылаются только на объявленные VO | `AreCommandsWellFormed` |
| События | Связаны с командой и содержат только объявленные VO; отсутствие требует явной причины | `AreEventsConsistent` |
| Переходы | From/Command/To ссылаются на объявленные State и Command | `AreTransitionsConsistent` |
| State machine | Есть initial state; нет недостижимых обязательных состояний или дублей terminal без причины | `IsStateMachineValid` |
| Публикация | Root, команда, согласованный state machine и событие/причина отсутствия обязательны | `IsPublishable` |
| Оптимистичная блокировка | ExpectedVersion равен текущей версии; конфликт → 409 | `IsExpectedVersion` + storage fence |
| No-op | Канонизированный документ не изменился → нет события/history | `HasContentChanged` |
| Версия агрегата | `Version` (long) — **монотонный счётчик изменений состояния**, +1 на принятое изменение; **из времени не выводится** (`UtcNow.ToUnixTimeMilliseconds()` как версия и «откат часов → последний+1» запрещены; время — `occurredAt`/`changedAt` из persisted event) | ADR-005 §2 |

**Версионирование документа (ADR-005):** `version` документа — семантическая `MAJOR.MINOR`; пока модель
не реализована в сервисе, **все правки MINOR**, MAJOR включается при заполненном `verification.serviceSha`;
аннотации (`sourceFields`) и `verification` версию не меняют; конкурентность — отдельное `revision`
(`expectedRevision` → 409), аннотации не меняют и его.

**Блокеры Publish — явный список** (проверены живым сервисом 2026-12-10, FE-002; Draft их **не**
требует, публикация возвращает 400 ровно с этими причинами):

1. `commands`: хотя бы одна Handled Command;
2. `events`: хотя бы одно Created Event **или** явный `noEventsReason`;
3. `commands[X].initialState` обязателен при Publish;
4. `events[Y].when` называет Handled Command;
5. `stateMachine`: ровно одно terminal state, **если** объявлен конец жизненного цикла (`endsWhen` непусто);
   **ноль** — если агрегат вечный (`endsWhen` пусто / «—» / «не удаляется»; решение @AR 2026-12-11: AppleImport,
   Client — «удаления в контракте нет», Message — «не удаляется»; PinCredential — «удаление PIN» → terminal обязателен);
6. `valueObjects`: ровно один VO с `IsRoot=true`.

## 5. Corrective Policies

Автоматической нормализации предметной модели нет. При неизвестном типе, нарушенной ссылке,
unreachable state или конфликте BCC/Aggregate человек или агент получает вопрос до публикации.

Legacy `props/inputVo/changedVo` не разбирается эвристикой в новые типы: исходный текст
сохраняется, а вопрос выносится владельцу модели — LeftShift.

## 6. Handled Commands

| Команда | Входные данные | Описание | Начальное состояние |
|---------|----------------|----------|---------------------|
| `StartAggregateDesign` | Root, Name, CreatedWhen | Создать Draft описания агрегата | New |
| `SaveAggregateDesignDraft` | Draft, ExpectedVersion | Атомарно сохранить полный документ | Draft |
| `PublishAggregateDesign` | ExpectedVersion | Проверить и заморозить документ | Draft |
| `ReviseAggregateDesign` | ExpectedVersion | Открыть опубликованный документ для правок | Published |
| `DeprecateAggregateDesign` | ExpectedVersion, Reason | Вывести документ из работы | Draft / Published |

Все операции доступны frontend и MCP через одну прикладную модель; отдельных sectional
команд для VO, transitions, invariants, commands и events нет.

## 7. Created Events

| Логическое событие | Когда порождается | Данные |
|--------------------|-------------------|--------|
| `AggregateDesignStarted` | После StartAggregateDesign | Полный канонический документ |
| `AggregateDesignDraftSaved` | После SaveAggregateDesignDraft при изменённом ContentHash | Полный канонический документ |
| `AggregateDesignPublished` | После PublishAggregateDesign | Полный документ + Publication |
| `AggregateDesignRevised` | После ReviseAggregateDesign | Полный документ |
| `AggregateDesignDeprecated` | После DeprecateAggregateDesign | Полный документ + Reason |

Для документного агрегата принят full-document payload, как и для BCC: документ атомарен,
поток небольшой, replay/history должны давать одинаковый результат. Created Events описываемых
доменных агрегатов — данные документа, а не эти authoring-события; их не смешивать.

## 8. Throughput

- **Ожидаемая частота команд:** сопоставима с BCC — единицы/минуты при autosave
- **Конкурентность:** низкая, обычно один автор/агент на документ
- **Один `designId + aggregateKey` — один документ:** да; агрегатов в дизайне может быть несколько
- **Конфликты:** ExpectedVersion → 409
- **Профиль:** baseline Single + Full Event Sourcing; целевой профиль после end-to-end проверки

## 9. Size

- **Событий за жизнь документа:** ожидается 20–300, зависит от итераций редактирования
- **Время жизни:** недели — месяцы
- **Снапшоты:** не требуются для исходного объёма
- **Стратегия Event Store:** FullEventSourcing
- **Read side:** основная проекция + append-only history; обе пересоздаются clean Rebuild
