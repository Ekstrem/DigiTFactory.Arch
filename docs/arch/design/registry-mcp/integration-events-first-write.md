# Первый тест записи через Registry MCP: IntegrationEventsCanvas BCC

**Сценарий проверки, 2026-12-15.** Основание: [Registry MCP v1](README.md#доступ-и-запуск-с-нуля) и [AR-007](../../../../../Loop/5-backlog/arch/AR-007.md). Для этого испытания @EX уже разрешил чтение и запись DTF без отдельной авторизации. Не запрашивать повторное согласие на пользовательский запуск и не ждать ADR-007. Тест не подтверждает готовность рабочего MCP в проде.

**Штатный вызов пилота на `dtf-test`.** В DTF-сессии @AR нужен инструмент `mcp__dtf_registry_test_author__dtf_start` из пресета `dtf-test-author` (@DO `3fffaf63`). Ручной HTTP/SDK smoke проверяет только транспорт. Общий reader не заменяет author. [Три рабочие записи по API](../../../../../Loop/5-backlog/arch/AR-007.md#рабочие-документы-1612) не засчитываются в испытание MCP. Не направлять этот сценарий в production: BCC там уже создан.

| Поле | Значение для первого прогона |
|---|---|
| Среда | `dtf-test`; из тестового входа нет пути к prod |
| Проект | `document.sourceFields.project=DTF`; нельзя вывести из имени |
| Документ | BCC `IntegrationEventsCanvas`, `designId=116d6a78-9f8c-556d-84c5-0a4972368761` |
| Команда | `dtf_start {kind:"bcc",document,correlationToken}`; writable Start DTO того же API, которое подтверждено runtime OpenAPI |
| Ожидаемый результат | Новый Draft; устойчивый `documentId` из квитанции/повторного точного GET; одно событие Start |
| Объём первого прогона | Один подтверждённый BCC Start и точный GET. Ни таймер, ни ограничение прав на остальные команды из сценария не следуют |
| Вне первого прогона | ADC/MV/CMD/QRY Start; Save, Revise, Publish, Deprecate; перезапись существующего, старый release, другие проекты и прямые REST-команды |

## Свидетельство и границы

1. @DO подтверждает штатный author tool и его действующие права по Registry MCP v1, endpoint, image digest, live OpenAPI и отсутствие коллизии. Негативы проверяются против действующей политики **без бизнес-записи**. Этот сценарий не предписывает @DO новый маршрут, TTL или ACL и не отменяет действующих ограничений.
2. @AR проверяет `tools/list`, закреплённый `dtf_schema(kind=bcc,operation=start)` и точный DTO до записи. Если есть `dtf_validate`, это отдельная проверка формы. Затем один `dtf_start` с уникальной корреляцией. При timeout/неясном ответе — точное read-back и сверка события у @DO; не повторять с новой корреляцией. Результат сверяется по `kind/designId/documentId/status/project`, а не по заголовку или первой строке списка.
3. Проверить этот `documentId` в тестовом DMA как Draft (из разрешённого авторского просмотра). Если действующий DMA скрывает Draft либо работает со snapshot, зафиксировать, где именно; не выдавать read-back MCP за браузер и не публиковать ради проверки без отдельно подтверждённого scope. Завершение проверки не должно выключать рабочий MCP. Это первый артефакт, не полный release и не передача @MRD.

## Проверки до первого вызова

`dtf_schema(kind=bcc,operation=start)` живого MCP `2025-06-18` вернул digest `b5738b2b7c8d78d4940b9ff477a21af7cb4c673dedf854ddee6ec0ed2e4e6567`. Подготовленный точный BCC DTO прошёл локальную проверку структуры по полученной схеме, обязательные `designId` и `name` есть. Все пять Start-схем доступны для сверки на reader; совпадение структуры CMD/QRY не отменяет ограничений runtime. При авторском входе повторить schema digest check и сверить с @DO, если digest изменился. `tools/list` всё ещё выдаёт только `dtf_schema/list/get/pull`; вызовов команд записи не было.

**Дополнительная локальная сверка BCC:** [`normalize_draft`](../../../../../ADC__x/services/bounded-context-canvas/crates/bcc-domain/src/canonical.rs#L87-L103) декодирует тип связи из [runtime enum](../../../../../ADC__x/services/bounded-context-canvas/crates/bcc-domain/src/model.rs#L38-L50). OpenAPI допускает строку `Customer/Supplier`, но runtime принимает `CustomerSupplier`. Кандидат исправлен до записи; выборочные доменные предикаты имени, терминов, обязанностей и связей прошли локальный контроль с отрицательной проверкой старой строки. Это не результат `Start` или `Publish`.

## Контроль первого Draft и сбоя чтения

Для неизменённого **тестового** кандидата на `ce4ba21` [создание BCC](../../../../../ADC__x/services/bounded-context-canvas/crates/bcc-domain/src/aggregate.rs#L209-L235) даёт `Draft`, `modelEdition=1.0`, `revision=1`. До отправки воспроизведены точные байты и SHA-256 [эталона BCC](../../../../../ADC__x/services/bounded-context-canvas/crates/bcc-domain/tests/canonical_hash.rs#L65-L79). Прогноз `contentHash=d65ca433d7ca87e4ee4eaa20c1205944dd26043d0a9b84ec6b0fc5e9746088d9`, `sourceFieldsHash=68d0267419fcc472d71c40f16bdf96654f54a8b37d9f60f79bf99393a9d2473a`. Это **не** выданные реестром значения и не свидетельство получения `documentId`. При изменении DTO или алгоритма пересчитать ожидания, не подгонять документ.

Сверять `subdomain` отдельно: [он не входит в contentHash](../../../../../ADC__x/services/bounded-context-canvas/crates/bcc-domain/src/canonical.rs#L128-L168), а `sourceFieldsHash` покрывает только `sourceFields`. Подмена только `subdomain` не меняет ни один из двух хешей. Контроль перестановки терминов меняет первый хеш. Сверить и остальные поля с отправленным DTO, включая порядок массивов, а не только метаданные.

Если после POST не получен точный результат, не угадывать `documentId` из `designId`. Даже `unauthenticated` может относиться к GET **после** успешного POST. По исходной корреляции получить у @DO проверенный ref из квитанции/журнала, подтвердить ровно одно `BoundedContextCanvasStarted`. Для `projection_pending` `retryable=true` не разрешает повтор команды. В `dtf_get` передаётся только полный `ref`, не корреляция. Нет проверенной ссылки — сверка не завершена. [Примеры сверки свидетельств](test_start_evidence.py) работают только на синтетике, не отправляют запросов и не читают серверный журнал.
