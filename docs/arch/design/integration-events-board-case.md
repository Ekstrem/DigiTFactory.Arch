# Chat Board → GitHub Projects: проверка Integration Events

[Пять артефактов сервиса](integration-events-service-review.md).


**Что есть в коде.** Checkout Chat `d8989e4`: [QueryController](../../../../../GitHub/Chat/src/Board.Api/Controllers/QueryController.cs#L8-L33) — read-only, три GET. [GitSnapshotReader](../../../../../GitHub/Chat/src/Board.Api/Indexing/GitSnapshotReader.cs#L13-L51) читает зафиксированный git ref; [BoardPublisher](../../../../../GitHub/Chat/src/Board.Api/Indexing/BoardPublisher.cs#L44-L57) собирает карточки из манифеста и [публикует поколение с `cardId`/`status`](../../../../../GitHub/Chat/src/Board.Api/Indexing/BoardPublisher.cs#L98-L125). [BoardSourceCard](../../../../../GitHub/Chat/src/Board.Api/Indexing/BoardSourceCard.cs#L3-L12) не содержит GitHub project/item IDs. Готового доменного события перехода, write API Board и записи в GitHub Projects в просмотренном `Board.Api` нет. Источник Board сегодня — git; GitHub в этом сценарии — получатель однонаправленной синхронизации, не второй источник истины.

**Одна проектируемая реакция Board** (имена нового бизнес-метода и события ниже — проект, не отражение существующего API):

| Поле канваса | Значение для сценария |
|---|---|
| `SourceTrigger` | `Board` → `AcceptBoardRevision` → `TaskStatusObservedChanged`, новое явное событие об обнаруженном переходе при принятии следующего валидного снимка. Не использовать техническое `PublishAsync` или перестроение проекции как бизнес-триггер. |
| `SelectionSpecification` | `oldStatus != newStatus` семантически проверяется producer при создании нового события. В VO первой версии это выражать **не сравнением двух полей**, а отсутствием дополнительной спецификации (тип уже гарантирует переход) или фильтром `newStatus == «В работе»` для одной выбранной реакции. Для синхронизации всех поддерживаемых состояний — без дополнительного фильтра. |
| `IntegrationEventContract` | `board.task-status-changed.v1`; `eventId,product,cardId,previousStatus,status,sourceGeneration,sourceCommit`. `eventId` устойчив к повтору того же принятого поколения и перехода. Без URL, токенов, GitHub node IDs и текста карточки. |
| `DeliveryPlan` | REST push `destinationRef=board-github-sync`, `receiverOperationRef=apply-project-item-status` (проект внутренних ссылок). В DMA показать канал REST, получателя и операцию. SSE можно описать для наблюдателей тем же DTO, но он не подтверждает применение команды в GitHub. |

Пример DTO для контролируемого теста (`sourceCommit` заменяется полным SHA временной репы; никакая реальная карточка не менялась):

```json
{
  "eventId": "8eaf169a-fdd0-543e-8aa1-7ea6652cf89d",
  "product": "board-test",
  "cardId": "TEST-101",
  "previousStatus": "ToDo",
  "status": "В работе",
  "sourceGeneration": 8,
  "sourceCommit": "<fixture-commit-sha>"
}
```

Тип `board.task-status-changed.v1` выбирает версию схемы при доставке; если используется общий envelope, wire-тип и `eventId` имеют один канонический источник, не дублируются неоднозначно. Авторизация получателя не определяется содержимым `product`: доверенная identity привязана к разрешённым продуктам и назначениям отдельно.

**Формирование и доставка:** при первой загрузке фиксируем baseline, не двигаем карточки; на принятом более новом полном снимке сравниваем статус того же `(product,cardId)` только для уже известных карточек; отсутствие карточки, повтор, откат/смена правил и Rebuild не считаются бизнес-переходом. Polling наблюдает состояния, а не гарантирует доставку каждого промежуточного изменения: если задаче нужна история каждого перехода, его должен порождать владелец write-side, не периодический снимок. Рабочее событие и запись на доставку сохраняются durable; восстановление проекций I/O не запускает. Отправка начинается только после фиксации перехода.

**Принимающий адаптер:** по доверенному mapping `(product,cardId) → (projectId,itemId)` и `status → optionId` определяет точное поле `Status`; отсутствие/неоднозначность — ошибка без записи. По [GitHub Projects API](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects#updating-a-single-select-field) запись статуса — GraphQL `updateProjectV2ItemFieldValue` с `projectId`, `itemId`, `fieldId`, `value.singleSelectOptionId`, **не REST вызов GitHub**. REST здесь — вход своего адаптера. У адаптера свой сервисный доступ к разрешённой доске, вне DTO. Применяется желаемый статус; если он уже установлен, no-op. Дедуп по `eventId`, монотонная последняя подтверждённая позиция на карточку, сериализация обработки по ключу. Старый event не откатывает новый статус; неожиданный статус назначения — конфликт/сверка вместо молчаливой перезаписи; атомарный CAS GitHub и exactly-once не обещаются. Не замыкать обратную синхронизацию из GitHub в тот же поток.

**Проверки перед реальным подключением:** тестовый mapping `ToDo → В работе` обновляет ровно одну тестовую карточку и поле `Status`; повтор, устаревшая позиция, baseline/Rebuild — ноль мутаций; отсутствующая привязка — явная ошибка; временная ошибка GitHub — повтор того же намерения без потери позиции. До отдельного стенда это проект и проверка трассировки, не свидетельство live-мутации.
