# Aggregate Design Canvas: BoundedContextCanvas

> **Ревизия:** 0.2, в проектировании (AR-002)  
> **Вкладка DMA:** 1. BC Canvas  
> **Исходник без перезаписи:** [Discovery 0.1](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/2-aggregate-design-canvas.md)

## 1. Name

- **Имя:** BoundedContextCanvas
- **Создаётся когда:** человек или агент начинает новый дизайн (`StartCanvas`)
- **Завершается когда:** канвас выведен из работы (`DeprecateCanvas`); физически не удаляется
- **Lifecycle:** часы — месяцы (жизнь дизайна)

## 2. Description

Агрегат моделирует **один документ BC Canvas**: стратегические сведения о контексте
и его публичную декларацию. Он защищает целостность документа, монотонность версии и
корректность публикации. Граница консистентности выбрана по документу целиком:
frontend и MCP сохраняют канвас атомарно, а не независимыми секциями.

Агрегат не определяет число микросервисов и не отождествляет себя с deployment-единицей.

### Value Objects

| Value Object | Свойства | Описание |
|-------------|----------|----------|
| **Root** (`CanvasRoot`) | `Id: Guid`, `DesignId: Guid`, `ContextName: string` | Идентификация канваса и дизайна |
| **Identity** (`CanvasIdentity`) | `Name: string`, `Purpose: string`, `Classification: DomainType`, `Role: DomainRole` | Секции 2–4 BCC |
| **Responsibility** (`Responsibility`) | `Who: string`, `What: string`, `Format: string`, `Direction: Direction` | Строка inbound/outbound |
| **Term** (`Term`) | `Text: string`, `Definition: string` | Термин ubiquitous language |
| **Decision** / **Assumption** | `Text: string` | Бизнес-решение / предположение |
| **Relationship** (`Relationship`) | `TargetContext: string`, `Pattern: IntegrationPattern` | Ребро карты контекстов |
| **Draft** (`CanvasDraft`) | `Identity`, `Inbound[]`, `Outbound[]`, `Language[]`, `Decisions[]`, `Assumptions[]`, `Relationships[]`, `ContentHash: string` | Редактируемый документ целиком |
| **Publication** (`Publication`) | `Version: long`, `PublishedAt: DateTimeOffset`, `ContentHash: string` | Зафиксированная версия |

Полезная нагрузка `Publication` должна существовать в модели независимо от выбранного
способа сериализации события; удалять её вслед за фактическим C# нельзя.

### Перечисления

| Enum | Значения |
|------|---------|
| DomainType | Core, Supporting, Generic |
| DomainRole | Execution, Gateway, Analysis |
| IntegrationPattern | SharedKernel, Partnership, CustomerSupplier, Conformist, AnticorruptionLayer, OpenHostService, PublishedLanguage, SeparateWays |
| Direction | Inbound, Outbound |
| CanvasStatus | Draft, Published, Deprecated |

Неизвестные значения enum отклоняются; молчаливая подмена значением по умолчанию запрещена.

## 3. State Transitions

```text
[New] ──StartCanvas──▶ [Draft] ──SaveCanvasDraft──▶ [Draft]
                          │
                          ├──PublishCanvas──▶ [Published] ──ReviseCanvas──▶ [Draft]
                          │                          │
                          └──DeprecateCanvas──▶ [Deprecated] ◀──DeprecateCanvas──┘
```

| Из состояния | Команда | В состояние | Примечание |
|-------------|---------|-------------|------------|
| New | StartCanvas | Draft | Создаётся версия 1 |
| Draft | SaveCanvasDraft | Draft | Только при изменении документы дизайнаизированного содержимого появляется событие |
| Draft | PublishCanvas | Published | Проверяется полнота публикации |
| Published | ReviseCanvas | Draft | Открывается новая редактируемая версия |
| Draft / Published | DeprecateCanvas | Deprecated | Reason сохраняется в доменной модели |

## 4. Enforced Invariants

| Инвариант | Описание | Валидатор / проверка |
|-----------|----------|----------------------|
| Редактируемость | `SaveCanvasDraft` допустим только в Draft | `IsDraftEditable` |
| Оптимистичная блокировка | `ExpectedVersion` равен текущей версии; конфликт → HTTP 409 | `IsExpectedVersion` + storage fence |
| Имя | `Name` непустое, 1–120 символов; длина определяется согласованным Unicode-правилом | `IsCanvasNameValid` |
| Назначение | `Purpose` непустое при публикации | `IsPurposeFilled` |
| Классификация | `Classification` ∈ DomainType | `IsClassificationKnown` |
| Роль | `Role` ∈ DomainRole | `IsRoleKnown` |
| Термины | Уникальность без учёта регистра; `Text` и `Definition` непустые | `AreTermsUniqueAndComplete` |
| Ответственности | Каждая непустая строка содержит `Who`, `What`, `Format`; пустые строки игнорируются | `AreResponsibilitiesWellFormed` |
| Связи | `TargetContext` непустой, не равен `ContextName`; `Pattern` ∈ IntegrationPattern | `AreRelationshipsWellFormed` |
| Полнота публикации | Identity, назначение, классификация, роль; ≥1 responsibility; ≥1 полный термин | `IsPublishable` |
| No-op | Если документы дизайнаизированный документ не изменился, `DraftSaved` не создаётся | `HasContentChanged` |
| Deprecate reason | Причина устаревания не теряется между API и событием | `HasDeprecateReason` |

Конфликт версии не маскируется как общий HTTP 400. Ошибка durable-записи не приводит
к публикации события в проекции или успешному ответу команды.

## 5. Corrective Policies

Автоматических исправлений предметного содержимого нет. Межконтекстная проверка
`Core ↛ Conformist к Generic` выполняется сервисом анализа и не меняет консистентность
этого агрегата.

При конфликте версии клиент заново читает документ и принимает решение о повторном
применении изменения; автоматический merge не выполняется.

### Открытые вопросы ревизии

- В исходном state machine `Deprecated` терминален, а текст допускает «новую ревизию
  из опубликованной версии». Разрешён ли `Revise` из Deprecated или создаётся новый Canvas —
  требуется решение владельца; переход из Deprecated здесь не добавлен.
- Является ли no-op успешным ответом с прежней версией или имеет отдельный результат.
- Что происходит при одновременных `ExpectedVersion` conflict и неизменным ContentHash:
  конфликт проверяется до no-op, если владелец не решит иное.

## 6. Handled Commands

| Команда | Входные данные | Описание | Начальное состояние |
|---------|----------------|----------|---------------------|
| `StartCanvas` | Root, Identity | Создать черновик канваса для дизайна | New |
| `SaveCanvasDraft` | Draft, ExpectedVersion | Атомарно сохранить документ целиком | Draft |
| `PublishCanvas` | ExpectedVersion | Опубликовать черновик | Draft |
| `ReviseCanvas` | ExpectedVersion | Открыть опубликованный канвас для правок | Published |
| `DeprecateCanvas` | ExpectedVersion, Reason | Вывести канвас из работы | Draft / Published |

Все команды также доступны агенту через MCP по тем же прикладным правилам; отдельного
набора по-секционных команд нет.

## 7. Created Events

| Логическое событие | Когда порождается | Требование к данным |
|--------------------|-------------------|---------------------|
| `BoundedContextCanvasStarted` | После StartCanvas | Root + Identity + исходный документ |
| `BoundedContextCanvasDraftSaved` | После SaveCanvasDraft при изменённом ContentHash | Достаточно данных для восстановления документы дизайнаического документа и истории |
| `BoundedContextCanvasPublished` | После PublishCanvas | Draft + Publication |
| `BoundedContextCanvasRevised` | После ReviseCanvas | Root, версия и метаданные команды |
| `BoundedContextCanvasDeprecated` | После DeprecateCanvas | Root, версия, Reason и метаданные команды |

**Открытый контрактный вопрос:** событие содержит полный `Root+Identity+Document`
или diff VO. Этот выбор не делается неявно. В любом случае replay обязан восстанавливать
тот же документы дизайнаический документ, а incremental projection и clean Rebuild — совпадать.

Пять логических имён не обязаны быть пятью Rust-типами события; wire-имя, envelope и
`CommandName` фиксируются отдельным контрактом сериализации.

## 8. Throughput

- **Ожидаемая частота команд:** 0.2/мин в среднем, до 10/мин (autosave)
- **Конкурентность:** низкая — 1–2 клиента на агрегат
- **Один дизайн — один агрегат BCC:** да; это не правило числа микросервисов
- **Конфликты:** разрешаются `ExpectedVersion` и HTTP 409
- **Профиль:** исходный baseline Single; целевой профиль выбирается после end-to-end проверки

## 9. Size

- **Событий за жизнь:** 20–300 (одно `DraftSaved` на фактическое изменение)
- **Время жизни:** недели — месяцы
- **Снапшоты:** не требуются для исходного объёма
- **Стратегия Event Store:** FullEventSourcing
- **Read side:** основная проекция + append-only history; обе учитываются при clean Rebuild
