# IntegrationEventsCanvas: проект сервиса и проверка на Chat Board

Проект для ревью и ввода через Registry MCP, не файловый источник для реализации. [Макет и семантика спецификации](integration-events-canvas.md). Целевая среда первого прогона `dtf-test`. Новых документов через MCP пока не записано: прежний author вход недоступен и не разрешает этот набор. Черновики не считаются release; код, GitHub Projects и прод не менялись.

## 1. ОК / Bounded Context

**IntegrationEventsCanvas** — supporting context реестра дизайнов. Вход: архитектор проектирует, меняет и публикует реакции; DMA и читатель MCP читают список, детали и опубликованные ревизии. `SourceTrigger` ссылается на закреплённый ADC производителя (артефакт, редакция, агрегат, бизнес-метод и конкретное доменное событие/envelope). `DeliveryPlan` описывает привязку контракта к известному получателю/операции или каналу SSE. Выход — **опубликованный дизайн реакции**, из которого команда производителя реализует handler в Application и адаптер доставки в инфраструктуре. Канвас не принимает живые события Board, не вычисляет условие над рабочими сообщениями, не хранит токены, не обновляет GitHub и не подменяет Event Store или очереди производителя.

Язык: **реакция** — правило на доменное событие, **спецификация** — необязательный типизированный отбор, **контракт** — тип/версия выходного события и DTO, **план доставки** — куда и каким способом передать выход. `reactionRevision`, версия wire-контракта и позиция рабочего события — разные оси.

## 2. Агрегат / Aggregate Design

Корень **`IntegrationReaction`**; `reactionId` — стабильный UUID, `producerDesignRef` — неизменяемая внешняя привязка. Четыре VO: `SourceTrigger`, `SelectionSpecification?`, `IntegrationEventContract` (включает mapping выходных полей), `DeliveryPlan`. Допускается неполный Draft; Published обязан иметь разрешённый источник, выходной DTO и хотя бы один канал. REST: `destinationRef` + `receiverOperationRef` (зарегистрированный HTTP-получатель), SSE: `channelRef` + `eventName` (имя SSE-события); список вариантов в VO, не отдельные агрегаты. На один тип канала можно описать несколько разных назначений, дубли запрещены. Для Board нужен именно REST push **до внутреннего адаптера**, а не «SSE вызывает GitHub». Для Messages сохраняется SSE. Это проект семантики каналов, не заявление об утверждённом всех применений REST или реализации адаптеров.

| Метод/команда | Доменное событие дизайна | Переход и изменение |
|---|---|---|
| `StartReaction` | `ReactionStarted` | новый → Draft, создаёт ID/привязку |
| `SaveReactionDraft` | `ReactionDraftSaved` | Draft → Draft, заменяет четыре VO одной ревизией |
| `PublishReaction` | `ReactionPublished` | Draft → Published, фиксирует полный снимок |
| `ReviseReaction` | `ReactionRevised` | Published → Draft, создаёт рабочую ревизию, предыдущая публикация остаётся доступной |
| `DeprecateReaction` | `ReactionDeprecated` | Published → Deprecated, история остаётся, активная публикация снимается |

Устаревшая `expectedRevision` или недопустимый переход не дают события. На Publish Application разрешает точные внешние ссылки и валидирует форму относительно закреплённых схем; Domain проверяет инварианты состояния, непротиворечивость mapping/DTO и отсутствие дублированных назначений внутри реакции. Нельзя переопределить уже опубликованный wire-контракт несовместимым DTO под тем же типом/версией; межагрегатное владение wire-типом — отдельное правило реестра, не поиск из Domain. `Exception` в runtime не генерирует интеграционное событие. Ошибка доставки в Board не меняет статус агрегата проектирования.

## 3. Command API / проект v1

Все URI ниже — **новые операции самого сервиса проектирования**, не маршруты Chat и не текущие маршруты Registry MCP. Общий префикс `POST /api/command/integration-reactions`. `correlationToken` идентифицирует намерение; `expectedRevision` — актированная ревизия каждой операции кроме Start. Снимок `draft` содержит `name` и четыре VO; имя обязательно к Publish. `Deprecate` требует `reason`. Серверные `status`, `revision`, `contentHash` не принимаются в теле.

| Суффикс | DTO | Команда |
|---|---|---|
| `/start` | `StartReactionRequest {reactionId,producerDesignRef,correlationToken}` | `StartReaction` |
| `/{reactionId}/draft` | `SaveReactionDraftRequest {expectedRevision,correlationToken,draft}` | `SaveReactionDraft` |
| `/{reactionId}/publish` | `PublishReactionRequest {expectedRevision,correlationToken}` | `PublishReaction` |
| `/{reactionId}/revise` | `ReviseReactionRequest {expectedRevision,correlationToken}` | `ReviseReaction` |
| `/{reactionId}/deprecate` | `DeprecateReactionRequest {expectedRevision,correlationToken,reason}` | `DeprecateReaction` |

Успех после durable append: стандартная квитанция EDM `200 OperationResponse {aggregateId,version,result,reasons,isSuccess}`: `aggregateId` — `reactionId`, `version` — resulting EDM Version, не `revision`. `status` и `revision` читать отдельным GET; `X-Correlation-Id` связывает запрос и результат. Каждый метод выполняется через Application handler и один aggregate commit. Ошибки: `400` неверная форма или непубликабельный дизайн с предметной причиной, `403` отказ авторизации, `404` неизвестный корень, `409` устаревшая ревизия или конфликт состояния, `5xx` инфраструктурный отказ. При непонятном исходе не повторять с новым токеном; сверять состояние и точное намерение. Успех команды не означает, что асинхронная проекция уже видна.

## 4. Query API / проект v1

Общий префикс `GET /api/query/integration-reactions`. Query читает **только Read Store**, не Event Store и не GitHub.

| Суффикс | DTO и источник |
|---|---|
| `?producerDesignId=&status=&page=&pageSize=` | `ReactionPage {items:[ReactionSummary],page,pageSize,total}` из `reaction_current`; summary = `reactionId,producerDesignId,name,sourceMethod,wireType,contractVersion,deliveryKinds,status,revision`. Страницы с 1, размер 20/100, порядок `reactionId ASC`, `total` после фильтров. |
| `/{reactionId}` | `ReactionDetail` из `reaction_current`: поля summary, `sourceTrigger,selectionSpecification,integrationEventContract,deliveryPlan,contentHash,publishedRevision` |
| `/{reactionId}/revisions/{revision}` | `ReactionPublishedRevision` — точный опубликованный снимок из `reaction_publication`: `reactionId,revision,sourceTrigger,selectionSpecification,integrationEventContract,deliveryPlan,contentHash,publishedAt`; без подстановки latest |

Авторская выборка может включать Draft. Для независимого чтения контрактов потребителями — опубликованные ревизии по точной идентичности и scope; Draft/новый черновик не подменяет уже опубликованный снимок. В списке одна строка на реакцию, не на канал или экземпляр события. При отсутствии реакции список пустой; detail неизвестного ref — `404`.

## 5. Materialized Views / проект v1

- `reaction_current` PK `reaction_id`: `producer_design_id`, `name`, `source_method`, `wire_type`, `contract_version`, `delivery_kinds`, `status`, `revision`, `source_trigger`, `selection_specification` nullable, `integration_event_contract`, `delivery_plan`, `content_hash`, `published_revision` nullable. Индексы `(producer_design_id,status,reaction_id)` и `(producer_design_id,reaction_id)` под фильтры и стабильный порядок постраничного чтения. Summary поля незаполненного Draft nullable. Все 5 событий обновляют current только при rising resulting revision; `ReactionRevised` сохраняет указатель предыдущей публикации; `ReactionDeprecated` не удаляет данных.
- `reaction_publication` PK `(reaction_id,revision)`: `source_trigger`, `selection_specification`, `integration_event_contract`, `delivery_plan`, `content_hash`, `published_at`. Только `ReactionPublished` добавляет точный снимок; повтор того же события — no-op, коллизия того же ключа с разным содержимым — ошибка. При доставке событий не по порядку публикации заполняются по своим точным ключам, current никогда не регрессирует; обработка упорядочена по агрегату либо использует полный снимок с идентичностью актуальной публикации. Rebuild использует те же mapping functions и даёт ту же current и историю; **не исполняет outbound delivery**.

## Совместимость с текущим Registry MCP — проверено до записи

Локальная сверка кандидатов по пяти закреплённым OpenAPI и входу `dtf_validate` проходит по форме. Проверены ссылки пяти команд на ADC, пяти событий на проекции и трёх Query DTO на колонки двух MV. Но **schema-valid не значит допустимо для Start/Publish**. По исходникам сервисов:

| Где | Ограничение | Что нельзя делать |
|---|---|---|
| [Command API: типы полей](../../../../ADC__x/services/command-api-canvas/crates/command-api-domain/src/model.rs#L50-L65) | Runtime `FieldType` хранит только скаляры и `string[]`, хотя `fieldDefinition.type` в OpenAPI описан просто `string`. Два обязательных объекта `StartReactionRequest.producerDesignRef` и `SaveReactionDraftRequest.draft` по форме проходят, но не декодируются runtime. | Заменять объекты строками, убирать их из DTO или выдавать описание в аннотации за OpenAPI. |
| [Command API: Publish](../../../../ADC__x/services/command-api-canvas/crates/command-api-domain/src/validation.rs#L226-L255) и [Query API: Start/Publish](../../../../ADC__x/services/query-api-canvas/crates/query-api-domain/src/validation.rs#L146-L160) | Канвасы принимают только `/api/v{major}/...`; разделённые `/api/command/...` и `/api/query/...` нового Rust-сервиса не проходят. | Публиковать вымышленные маршруты или менять их ради прохождения `pin`. |

**Наименьшее совместимое расширение контракта реестра:** (1) Общее серверное правило `routeProfile`: отсутствующий или `Versioned` ведёт себя как сегодня; явный `EdmSeparated` разрешает строго `POST /api/command/{uriName}[/…]` для Command и `GET /api/query/{uriName}[/…]` для Query. Проверки метода, slug, уникальности и `apiVersion` сохраняются. (2) Для Command DTO добавить структурированное поле с типом `object` и обязательной именованной ссылкой `schemaRef` на закрытую локальную схему в каталоге DTO документа; никакого URL/remote refs. Схема должна описывать вложенные VO и типизированный AST, а генератор OpenAPI — выдавать эти схемы в `components`, не общий `object`. Старые скалярные DTO неизменны. Источник данных — контракт документа, не `sourceFields`.

Контроль достаточности: образцы прежних release по своим исходным маршрутам проходят без изменений; смешанный маршрут/тип профиля, неверный метод и неизвестная `schemaRef` отклоняются; `Start` и `SaveDraft` читаются обратно с теми же двумя объектными схемами; `openapi-diff` отличает `draft`-объект от строки; release нового сервиса проходит `pull` по строго тем же маршрутам и типам. Это зафиксированная граница совместимости, не реализованный патч. До проверки обновлённого контура не выпускать комплект и не передавать MRD.

## Проверка модели на Chat Board

[Сценарий Board → REST → GitHub Projects](integration-events-board-case.md): текущая граница Board, пример DTO, один целевой переход и проверки повторов/восстановления.
