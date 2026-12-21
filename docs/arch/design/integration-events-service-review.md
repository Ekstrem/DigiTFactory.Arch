# IntegrationEventsCanvas: проект сервиса и проверка на Chat Board

**[Веха 1, пункт 3а](../roadmap.md#2-веха-1--рабочие-сервисы-артефактов-dma), P0.** Проект для ревью, не файловый источник реализации. [Макет и семантика спецификации](integration-events-canvas.md).

16.12 через штатный API production опубликованы и повторно прочитаны [контекст, Aggregate Design Canvas и Materialized Views](../../../../Loop/5-backlog/arch/AR-007.md#рабочие-документы-1612). **3/5 Published**, редакция 1.0, ревизия 1. После создания они были Draft; повторять Start или Publish этих редакций не нужно. Разделы 3–4 остаются проектом: требуется [поддержка формата Command и Query](registry-mcp/integration-events-api-compatibility.md). Для передачи нужен [единый опубликованный комплект](../../../../Loop/5-backlog/arch/AR-007.md#план) из production, не тестовый lock. Реализация и приёмка самого сервиса — на `dtf-test`.

## 1. ОК / Bounded Context

**IntegrationEventsCanvas** — supporting context реестра дизайнов. Вход: архитектор проектирует, меняет и публикует реакции; DMA и читатель MCP читают список, детали и опубликованные ревизии. `SourceTrigger` ссылается на закреплённый ADC производителя (артефакт, редакция, агрегат, бизнес-метод и конкретное доменное событие/envelope). `DeliveryPlan` описывает привязку контракта к известному получателю/операции или каналу SSE. Выход — **опубликованный дизайн реакции**, из которого команда производителя реализует handler в Application и адаптер доставки в инфраструктуре. Канвас не принимает живые события Board, не вычисляет условие над рабочими сообщениями, не хранит токены, не обновляет GitHub и не подменяет Event Store или очереди производителя.

Язык: **реакция** — правило на доменное событие, **спецификация** — необязательный типизированный отбор, **контракт** — тип/версия выходного события и DTO, **план доставки** — куда и каким способом передать выход. `reactionRevision`, версия wire-контракта и позиция рабочего события — разные оси.

## 2. Агрегат / Aggregate Design

Корень **`IntegrationReaction`**; `reactionId` — стабильный UUID, `producerDesignRef` — неизменяемая внешняя привязка. Четыре VO: `SourceTrigger`, `SelectionSpecification?`, `IntegrationEventContract` (включает mapping выходных полей), `DeliveryPlan`. Допускается неполный Draft; Published обязан иметь разрешённый источник, выходной DTO и хотя бы один канал. REST: `destinationRef` + `receiverOperationRef` (зарегистрированный HTTP-получатель), SSE: `channelRef` + `eventName` (имя SSE-события); список вариантов в VO, не отдельные агрегаты. На один тип канала можно описать несколько разных назначений, дубли запрещены. Для Board нужен именно REST push **до внутреннего адаптера**, а не «SSE вызывает GitHub». Для Messages сохраняется SSE. Это проект семантики каналов, не заявление об утверждённом всех применений REST или реализации адаптеров.

| Метод/команда | Доменное событие дизайна | Переход и изменение |
|---|---|---|
| `StartReaction` | `ReactionStarted` | Uncreated → Draft, создаёт ID/привязку |
| `SaveReactionDraft` | `ReactionDraftSaved` | Draft → Draft, заменяет четыре VO одной ревизией |
| `PublishReaction` | `ReactionPublished` | Draft → Published, фиксирует полный снимок |
| `ReviseReaction` | `ReactionRevised` | Published → Draft, создаёт рабочую ревизию, предыдущая публикация остаётся доступной |
| `DeprecateReaction` | `ReactionDeprecated` | Published → Deprecated, история остаётся, активная публикация снимается |

Устаревшая `expectedRevision` или недопустимый переход не дают события. На Publish Application разрешает точные внешние ссылки и валидирует форму относительно закреплённых схем; Domain проверяет инварианты состояния, непротиворечивость mapping/DTO и отсутствие дублированных назначений внутри реакции. Нельзя переопределить уже опубликованный wire-контракт несовместимым DTO под тем же типом/версией; межагрегатное владение wire-типом — отдельное правило реестра, не поиск из Domain. `Exception` в runtime не генерирует интеграционное событие. Ошибка доставки в Board не меняет статус агрегата проектирования.

Метаданные корня для проекций: `status`, `revision`, `modelEdition`, `contentHash?`, `sourceFieldsHash?`, `publishedRevision?` (последняя публикация, не флаг активности). EDM `Version` — отдельная ось фреймворка. Локальная сверка с [правилами state machine](../../../../ADC__x/services/aggregate-design-canvas/crates/aggregate-design-domain/src/validation.rs#L195-L311) подтверждает один корень, пять команд/событий и достижимость четырёх состояний. Негативы: выход из Deprecated и недостижимый Deprecated отклонены. Это не результат публикации.

**Что сохраняет событие.** [SeedWorks отдаёт только изменившиеся VO](../../../../DigiTFactory.Rust.Libraries/crates/dtf-seedworks/src/invariants.rs#L43-L55). Если у `ReactionPublished` меняется только статус корня, а источник, контракт и план лежат отдельно, Publish, пришедший раньше Save, не сможет заполнить историю. Брать недостающие данные из `reaction_current` нельзя: там уже может быть другой черновик.

При вводе Aggregate Design Canvas в `valueObjects` у корня `IntegrationReaction` задать **вложенные** атрибуты `sourceTrigger`, `selectionSpecification`, `integrationEventContract`, `deliveryPlan` соответствующих типов из §2, `required=false`, `cardinality=0..1`. В `snapshots` и инвариантах закрепить: все пять событий содержат полный результирующий корень, включая неизменённые значения и явные `null`. `events[].changedVo` описывает предметные изменения, а не инструкцию дополнить событие из другой строки. Это не отдельное хранилище снимков. Неполное событие — ошибка, не частичное обновление.

Ещё два атрибута корня `0..1`: `publishedAt:DateTimeOffset` фиксируется при Publish вместе с `publishedRevision` и сохраняется до следующей публикации; `deprecationReason:string` принимает непустую причину из `DeprecateReaction` только в Deprecated (`inputVo` включает корень). Не брать их из времени обработки или `event.reason`: [при восстановлении события](../../../../DigiTFactory.Rust.Libraries/crates/dtf-commandrepo-core/src/entry.rs#L55-L77) причина теряется, а время записи строки в событие не переносится.

## 3. Command API / проект v1

Редакция проекта 16.12 по [принятому ADR-008](../ADL/accepted/adr-008.md). Все URI ниже — **новые операции самого сервиса проектирования**, не маршруты Chat и не текущие маршруты Registry MCP. Общий префикс `POST /api/v1/commands/integration-reactions`. `correlationToken` идентифицирует намерение; `expectedRevision` — ожидаемая ревизия каждой операции кроме Start. `draft` заменяется целиком: обязательны ключи `name` и четырёх VO. Значение `null` очищает поле; пропуск ключа — ошибка, не «оставить прежнее». Имя обязательно к Publish. `Deprecate` требует `reason`. Серверные `status`, `revision`, `contentHash` не принимаются в теле.

| Суффикс | DTO | Команда |
|---|---|---|
| `/start` | `StartReactionRequest {reactionId,producerDesignRef,correlationToken}` | `StartReaction` |
| `/{reactionId}/draft` | `SaveReactionDraftRequest {expectedRevision,correlationToken,draft}` | `SaveReactionDraft` |
| `/{reactionId}/publish` | `PublishReactionRequest {expectedRevision,correlationToken}` | `PublishReaction` |
| `/{reactionId}/revise` | `ReviseReactionRequest {expectedRevision,correlationToken}` | `ReviseReaction` |
| `/{reactionId}/deprecate` | `DeprecateReactionRequest {expectedRevision,correlationToken,reason}` | `DeprecateReaction` |

Для первых двух API пилота проектная `apiVersion=1.0.0` (`info.version`), не `modelEdition=1.0`. В Command `operationId` равен имени команды. В каждой операции `x-aggregate=IntegrationReaction`, `x-initial-state` — точное левое состояние из §2, `x-created-events` — массив с единственным событием той же строки. Это связи с дизайном, а не публикация рабочего события при любом HTTP-ответе. В `responseCodes` явно указать `[200,400,403,404,409,500]`.

Успех после durable append: стандартная квитанция EDM `200 OperationResponse {aggregateId,version,result,reasons,isSuccess}`: `aggregateId` — `reactionId`, `version` — resulting EDM Version, не `revision`. `status` и `revision` читать отдельным GET; `X-Correlation-Id` связывает запрос и результат. Каждый метод выполняется через Application handler и один aggregate commit. Ошибки: `400` неверная форма или непубликабельный дизайн с предметной причиной, `403` отказ авторизации, `404` неизвестный корень, `409` устаревшая ревизия или конфликт состояния, `5xx` инфраструктурный отказ. При непонятном исходе не повторять с новым токеном; сверять состояние и точное намерение. Успех команды не означает, что асинхронная проекция уже видна.

## 4. Query API / проект v1

Общий префикс `GET /api/v1/queries/integration-reactions`. Query читает **только Read Store**, не Event Store и не GitHub. Для трёх указанных сценариев хватает GET. Платформа должна поддерживать также POST с телом фильтра без выполнения команд, но отдельного сценария сложного поиска здесь нет. `/api/v1/events/…` относится к HTTP-интерфейсам событий: канвас их проектирует, а не принимает рабочие события.

| `operationId` | Суффикс пути | DTO и источник |
|---|---|---|
| `ListReactions` | нет | `ReactionPage {items:[ReactionSummary],page,pageSize,total}` из `reaction_current`; summary = `reactionId,producerDesignId,name,sourceMethod,wireType,contractVersion,deliveryKinds,status,revision,modelEdition,version`. Порядок `reactionId ASC`, `total` — int64 после фильтров, допустим ноль. |
| `GetReaction` | `/{reactionId}` | `ReactionDetail` из `reaction_current`: поля summary, `sourceTrigger,selectionSpecification,integrationEventContract,deliveryPlan,contentHash,publishedRevision,sourceFieldsHash` |
| `GetPublishedReactionRevision` | `/{reactionId}/revisions/{revision}` | Точный `ReactionPublishedRevision`: `reactionId,producerDesignId,name,revision,modelEdition,version,sourceTrigger,selectionSpecification,integrationEventContract,deliveryPlan,contentHash,sourceFieldsHash,publishedAt`; без fallback latest. |

У списка четыре `parameters` с `in=query`, не часть `uri`: обязательный `producerDesignId` (UUID), необязательные `status` (Draft, Published, Deprecated), `page` (целое от 1, по умолчанию 1), `pageSize` (целое 1–100, по умолчанию 20). У двух detail обязательны соответствующие параметры пути: `reactionId` — UUID, `revision` — положительный int64. У всех трёх GET нет тела. Коды списка `[200,400,403,500]`, у двух detail дополнительно `404`. `403` — нет права на операцию, `404` — точная запись не найдена в разрешённой выборке. Это проект операций пилота, не настройка доступа DSH.

Во всех ответах поля DTO присутствуют, даже если допускают `null`. У `ReactionDetail` для неполного Draft значения `sourceTrigger`, `selectionSpecification`, `integrationEventContract`, `deliveryPlan` имеют тип `object | null`. В `ReactionPublishedRevision` только `selectionSpecification` из этих четырёх сохраняет `object | null`; остальные три имеют тип `object` с обязательной проверкой соответствующей схемы. Не наследовать nullable-типы из текущего снимка. Список `deliveryKinds` типизирован одинаково в строке списка и в текущей реакции, для незаполненного плана — `[]`.

В списке и текущей реакции `name`, `sourceMethod`, `wireType`, `contractVersion` допускают `null`; в detail также `contentHash` и `publishedRevision`. В истории `name`, `contentHash` и `publishedAt` (`string/date-time`) обязательны и не `null`. `sourceFieldsHash` в обеих формах допускает `null` при отсутствии аннотаций. Идентификаторы — UUID, `version`, `revision`, `publishedRevision` — `int64` при наличии значения.

Авторская выборка может включать Draft. Для независимого чтения контрактов потребителями — опубликованные ревизии по точной идентичности и scope; Draft/новый черновик не подменяет уже опубликованный снимок. В списке одна строка на реакцию, не на канал или экземпляр события. При отсутствии реакции список пустой; detail неизвестного ref — `404`.

## 5. Materialized Views / проект v1

- `reaction_current`, PK `reaction_id`: колонки `ReactionDetail` в snake_case. Индексы `(producer_design_id,status,reaction_id)` и `(producer_design_id,reaction_id)` обслуживают фильтры и стабильный порядок. Поля незаполненного Draft nullable. Все пять событий проецируют полный снимок только если resulting `event.command.version` больше сохранённой `version`; `revision` не служит для порядка. Revise сохраняет ссылку на последнюю публикацию, Deprecate не удаляет историю.
- `reaction_publication`, PK `(reaction_id,revision)` — колонки `ReactionPublishedRevision` в snake_case. Только `ReactionPublished` выполняет INSERT; точный повтор — no-op, другой снимок с тем же ключом — ошибка. Поздняя публикация дополняет историю, не откатывает current. Rebuild использует те же mapping functions, **не исполняет outbound delivery**.

В `columns[].source` физический ключ `reaction_id` получает `AggregateId` (сверить с `reactionId`), `version` — `Version` результата. Для остальных полей использовать путь `Event.IntegrationReaction.<поле DTO>`; в частности, `published_at` ← `Event.IntegrationReaction.publishedAt`, не `PersistedTimestamp`. Исключения относительно того же корня: `producerDesignId` ← `producerDesignRef.designId`, `sourceMethod` ← `sourceTrigger.businessMethod.name`, `wireType` и `contractVersion` ← `integrationEventContract.wireType` и `.version` соответственно. `deliveryKinds` — `Formula:` уникальные виды `deliveryPlan.channels[].kind` по возрастанию, без плана `[]`. Для каждого UPSERT и INSERT в `affected` перечислять все колонки своей строки. [Проверка синтаксиса источника](../../../../ADC__x/services/materialized-views-canvas/crates/materialized-views-domain/src/validation.rs#L416-L428) не доказывает существование поля в событии.

Локальная сверка MV: четыре сценария используют правильный порядок ключей индекса (список, список со статусом, detail, опубликованный снимок). Негативы: перестановка `(producer_design_id,status,reaction_id)` и UPSERT истории отклонены. Это проверка контракта, не PostgreSQL `EXPLAIN` и не факт публикации.

## Совместимость с текущим Registry MCP — проверено до записи

Сверка по форме до уточнения 16.12 относилась к прежним кандидатам, не к обновлённым путям. Связи пяти команд с Aggregate Design Canvas, пяти событий с проекциями и трёх Query DTO с колонками двух MV не изменены. По исходникам сервисов:

| Где | Ограничение | Что нельзя делать |
|---|---|---|
| [Command API: типы полей](../../../../ADC__x/services/command-api-canvas/crates/command-api-domain/src/model.rs#L50-L65) | Runtime `FieldType` хранит только скаляры и `string[]`, хотя `fieldDefinition.type` в OpenAPI описан просто `string`. Два обязательных объекта `StartReactionRequest.producerDesignRef` и `SaveReactionDraftRequest.draft` по форме проходят, но не декодируются runtime. | Заменять объекты строками, убирать их из DTO или выдавать описание в аннотации за OpenAPI. |
| [Command API: Publish](../../../../DigiTFactory.Registry-mrd018/services/command-api-canvas/crates/command-api-domain/src/validation.rs#L240-L255) и [Query API: Publish](../../../../DigiTFactory.Registry-mrd018/services/query-api-canvas/crates/query-api-domain/src/validation.rs#L369-L383) | Оба ожидают `integration-reactions` сразу после `/api/v1/`, а в новом формате там `commands` или `queries`. Новый Query GET проходит начальную проверку префикса `/api/v`, но этого недостаточно для публикации. | Подменять `uriName` названием раздела, публиковать вымышленные маршруты или менять их ради `pin`. |

**Граница совместимости:** [дельта API канвасов](registry-mcp/integration-events-api-compatibility.md) добавляет проверку полных параметров, вложенных Query-схем и неизменности старых релизов. Это проект расширения, не реализованный патч. До проверки нельзя считать полный комплект и передачу @MRD готовыми.

## Проверка модели на Chat Board

[Сценарий Board → REST → GitHub Projects](integration-events-board-case.md): текущая граница Board, пример DTO, один целевой переход и проверки повторов/восстановления.
