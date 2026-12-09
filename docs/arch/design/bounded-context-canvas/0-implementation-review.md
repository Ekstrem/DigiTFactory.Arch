# MRD-001 — архитектурный review текущей Rust-реализации

- **Дата:** 2026-12-09
- **Метод:** read-only статический анализ; **без сборки/тестов**
- **Снимок:** базовый HEAD `3a6f349a`; `crates/` на момент ревью не были закоммичены
- **Норматив:** D1–D9 и [test acceptance](0-test-acceptance.md)

> Обнаруженные пункты — реализационные gaps для MRD-001, не новые ADR. Ни один PASS
> этим документом не подтверждён. Требуется фактический прогон на итоговом SHA.

## 0. Повторная проверка 2026-12-09 — фактическое состояние

| ID | Статус | Подтверждение / остаток |
|---|---|---|
| **AR-IMP-01** | **Исправлено статически** | InMemory и PostgreSQL теперь выполняют `catch_up`: durable events загружаются по stream/version и out-of-order task догоняет predecessors, не теряя newer event |
| **AR-IMP-02** | **Исправлено статически** | Добавлен общий `validate_lifecycle_transition` для replay/projection; `Deprecated → Revised` запрещён; impossible-import named test заявлен PASS |
| **AR-IMP-03** | **Остаётся открытым** | `finish(no_op)` по-прежнему возвращает успех до durable receipt; no-op correlation registry и exact retry после продвижения версии не доказаны |
| **AR-IMP-04** | **Остаётся открытым** | `rebuild_with_batch_size` по-прежнему в storage, reset коммитится до replay; application-owned backup/restore и crash recovery отсутствуют |
| **AR-IMP-05** | **Остаётся открытым** | OpenAPI fixture по-прежнему допускает `page/pageSize minimum=0`, не имеет max100; correlation header и 401 не объявлены |

MRD зафиксировал фактические quality gates с логами: fmt/clippy/build **PASS**, workspace
**36 passed / 2 ignored**, explicit PostgreSQL **2 passed**, оба negative control **PASS**.
Docker/compose **NOT RUN**; отдельный Rust 1.85 run **NOT RUN**. Рабочее дерево всё ещё не имеет
нового Git commit/SHA, поэтому окончательная приёмка и DO handoff не выполняются.

Зелёный PostgreSQL Rebuild не закрывает автоматически crash-recovery gap AR-IMP-04, а golden
OpenAPI drift не закрывает семантический gap AR-IMP-05.

## 1. HIGH — исправить до приёмки

### AR-IMP-01. Out-of-order projection может необратимо пропустить newer event до Rebuild

**Доказательство:**

- [projection.rs:201–207](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-storage/src/projection.rs) принимает только строго `current.version + 1` и возвращает ошибку при gap;
- [in_memory.rs:81–107](../../../../../DigiTFactory.Rust.Libraries/crates/dtf-eventbus-inmemory/src/in_memory.rs) запускает projections независимыми Tokio tasks, ошибки только логирует.

**Контрпример:** v2 и v3 durable; task v3 выполняется первым и отклоняется, затем v2 применяется.
Повторной обработки v3 нет, MV остаётся на v2 до Rebuild. Это нарушает read-after-write,
`newer применяется ровно один раз` и `incremental == clean Rebuild`.

**Требуется:** упорядоченная per-stream обработка или очередь/retry с повторной доставкой;
`wait_for_idle()` не должен выдавать успех при отклонённой проекции. Добавить контрольный тест
`v3 до v2` с итоговым состоянием v3 и без пропуска события.

### AR-IMP-02. Replay и incremental projection не проверяют lifecycle-переход от предыдущего состояния

**Доказательство:**

- [projection.rs:226–259](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-storage/src/projection.rs) проверяет версии и Started, но перезаписывает состояние без проверки `fromState → toState`;
- writer проверяет версии, но не допустимость перехода;
- существующий тест в [state_machine_contract.rs:179–190](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-tests/tests/state_machine_contract.rs) проверяет отсутствие Document, а не запрещённый переход.

**Контрпример:** полный корректный поток `Deprecated vN → Revised vN+1` принимается и оживляет
Deprecated, хотя D5 запрещает Revise из Deprecated.

**Требуется:** единая проверка допустимых переходов для live, incremental и replay; терминальность
Deprecated; тесты на каждый запрещённый переход, включая `Deprecated → Revised`, с отсутствием
события/MV/history.

### AR-IMP-03. No-op не резервирует correlation token

**Доказательство:**

- [commands.rs:313–334](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-application/src/commands.rs) ищет exact retry только среди ранее сохранённых событий;
- no-op handler возвращает успех до durable completion;
- Notifier не публикует событие, InMemory lookup ищет только в `events`.

**Контрпример:** no-op Save с token T, затем изменённый Save/Publish с тем же T выполняется
вместо обязательного 409. Exact retry исходного no-op после продвижения версии также может
вернуть 409 вместо исходного результата.

**Требуется:** durable command receipt/token reservation с payload binding и для no-op,
не только для publishable events. Если примитива нет в dtf-* — gap передаётся @PRD,
не скрывается самодельной реализацией.

## 2. MEDIUM — устранить до закрытия соответствующих DoD

### AR-IMP-04. Clean Rebuild координируется не в application-owned сценарии и не имеет полного recovery

**Доказательство:**

- [postgres_event_store.rs:204–217](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-storage/src/postgres_event_store.rs) содержит `maintenance lock → clear → library replay` в storage;
- [postgres_projection.rs:99–117](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-storage/src/postgres_projection.rs) фиксирует reset отдельной транзакцией до replay;
- в отличие от InMemory, backup/restore и deep compare в production-операции отсутствуют.

**Риск:** ошибка replay оставляет очищенные или частично восстановленные MV; координация
расходится с application-owned требованием design.

**Требуется:** application-owned maintenance/reset/replay/backup/restore с deep compare,
отказом live writes и негативным тестом «ошибка replay → прежняя MV восстановлена».

### AR-IMP-05. OpenAPI golden-снимок не совпадает с фактическим HTTP-контрактом

**Доказательство:**

- [openapi.json:46–63](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/crates/bcc-api/tests/fixtures/openapi.json) допускает `page=0`, `pageSize=0`, не задаёт `pageSize ≤ 100`;
- фактический runtime отклоняет эти значения;
- `X-Correlation-Id` реализован, но не объявлен в command operations;
- `ensure_local` может вернуть 401, тогда как fixture/annotations содержат только 200/400/404/409/500.

**Требуется:** генерировать спецификацию из того же HTTP-контракта, добавить headers/401/
границы page/pageSize и семантические contract tests. Golden drift не должен проверять
только совпадение генератора с неполным fixture.

## 3. Что статически соответствует D1–D9

- **D1:** полный `Root+Identity+Document` во всех production events; Publication только Published,
  Reason только Deprecated.
- **D2:** canonical JSON с фиксированным порядком, camelCase, NFC/LF, SHA-256 lowercase.
- **D3:** `Option` для неполного Draft; unknown enum → ошибка без fallback.
- **D4:** ExpectedVersion до hash/no-op; no-op не публикует событие. Исключение — correlation AR-IMP-03.
- **D5/D6 в live domain:** Deprecated терминален, Reason сохраняется, `aggregateId = designId`,
  есть `UNIQUE design_id` и atomic first-append fence.
- **D7 для committed events и D8:** exact retry/conflict реализованы; projector использует
  persisted/event timestamp и не вызывает `now()`.
- **MV/изоляция:** unique history, trigram/pagination indexes; Query зависит только от read port;
  Domain не зависит от Axum/Tokio/sqlx, Application не содержит SQL/HTTP.

## 4. Обязательные доказательства после исправлений

1. Named tests для каждого AR-IMP-01…05, включая negative paths и out-of-order/concurrency.
2. `cargo fmt`, `clippy -D warnings`, `build`, `test` и explicit PostgreSQL suites на итоговом SHA.
3. Обновлённая test coverage matrix без PENDING для закрываемых строк.
4. Rebuild/rollback/recovery и OpenAPI semantic contract evidence.
5. Миграция/MRD-002 и Gravitee/FE отдельно; этот review их не покрывает.

До выполнения этих условий MRD-001 не считается принятой по DoD.
