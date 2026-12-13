# Миграционный дизайн XDiary и Chat — все пять артефактов

- **Статус:** в проектировании (AR-003)
- **Источники:** [inventory](../../inventory.md), [0-test-acceptance BCC](../bounded-context-canvas/0-test-acceptance.md), [JSON Schemas](../../schemas/README.md), [source-manifest.json](source-manifest.json), [identity-map.json](identity-map.json)
- **Задачи:** MRD-002, MRD-007, MRD-008, MRD-009, MRD-010

> Миграция — это ACL между файловыми канвасами и новыми сервисами, а не копирование
> файлов в другую папку. Исходники не изменяются, не разрешаются предметные противоречия
> и не публикуются автоматически.

## 1. Инварианты миграции

1. **Исходники неизменны.** Ни Markdown, ни существующие петли не правятся импортом.
2. **Нет второго источника правды.** Документы дизайнаический документ соответствует JSON Schema; исходный текст
   и неразобранные поля сохраняются в `sourceFields`.
3. **Нет defaults.** Неизвестные enum/type/source/action не заменяются значениями по умолчанию.
4. **Нет автопубликации.** Draft/TOBE/противоречия остаются Draft с вопросами владельцу.
5. **Идемпотентность.** Повторный импорт того же `sourceRef` не создаёт новые дизайны,
   события/history или duplicates.
6. **Детерминированность.** Идентичность, mapping, порядок, timestamps и отчёт повторяемы.
7. **Откат без деструктивной перезаписи.** Production cutover выполняется только после приёмки;
   откат — возврат на прежний deployment/snapshot, а не удаление исходных или append-only событий.
8. **Секреты не импортируются в отчёты/логи/fixtures.** Чувствительные поля — по allow-list.

## 2. `sourceRef` и идентичность

Каждый импортированный документ получает служебный `sourceRef`:

```text
repository, path, sourceSha, sourceFormat (N01|N1),
sourceKind (active|draft|tobe|conflict|legacy|generated),
originalId?, originalHash, migrationRunId
```

### `designId`

- Если существует подтверждённый `designId`, он сохраняется.
- Иначе используется детерминированный UUID v5:
  `uuid_v5(DTF_DMA_DESIGN_V1, "<sourceRoot>/<contextKey>")`.
- **Подтверждённый namespace `DTF_DMA_DESIGN_V1`:** `d1f7a2e4-9c3b-4f56-8a2d-6e1c0b7a5f90`.
  Алгоритм — UUID v5 (SHA-1), **не** `uuid.NAMESPACE_URL`. Значения и алгоритм проверки
  зафиксированы в [identity-map.json](identity-map.json).
- `sourceRoot`: `Chat/03-ddd`, `XDiary/03-ddd`, `Chat.Go`, `DigiTFactory.BoundedContextCanvas`.

**Стабильность идентичности при переносе (2026-12-09).** `sourceRef` и `sourceRoot` — это ключи
`designId`; они не меняются при переезде файлов. Физический путь источника в манифесте (`path`,
`repository`) может обновляться отдельно: самоописание BCC теперь физически лежит в
`DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery`, но его
`sourceRef` остаётся `DigiTFactory.BoundedContextCanvas/Docs/Discovery` со своим `designId`
из [identity-map.json](identity-map.json). Обновление `path` в манифесте — за @MRD, при этом
пересчёт `designId` недопустим.
- `contextKey`: стабильное имя контекста из BCC (`BC-Messages`, `BC-Journal`, …).
- `6-msa/BC-Journal` получает `sourceKind=conflict` и **не сливается** с `03-ddd/BC-Journal`.

Имя/path используется только как namespace идентичности, а не как второй источник:
при повторном импорте той же связи получается тот же `designId`.

### Остальные ключи

| Ключ | Правило |
|---|---|
| `aggregateKey` | Стабильный ключ моделируемого агрегата из `02.name` после подтверждения; `designId + aggregateKey` уникален |
| `apiVersion` | Существующая SemVer или `1.0.0` с пометкой `generated=true`; новая major не затирает прежнюю |
| `viewKey` | Стабильный ключ View из `viewKey` или подтверждённого `tableName`; `designId + viewKey` уникален |
| `materializedViewId` / `commandApiId` / `queryApiId` | Детерминированные UUID v5 от `designId + apiVersion` для соответствующего документа |
| `version` | Монотонная версия нового агрегата документа, а не timestamp файла |
| `updatedAt/changedAt` | Persisted event timestamp миграционного события, а не clock проектора/replay |

## 3. Порядок импорта

```text
source manifest + hashes
  → BCC `01-*`
  → Aggregate Design `02-*`
  → Command API `03-*`
  → Query API `04-*`
  → Materialized Views `05-*`
  → cross-canvas correlation + acceptance
  → staging registry
  → owner acceptance
  → production cutover + перевод петель
```

Каждый шаг выполняется независимо: ошибка артефакта не подменяется успешным импортом
следующего. Связи BCC/Aggregate/Command/Query/MV проверяются до cutover — LeftShift.

## 4. Маппинг по артефактам

| Артефакт | Документы дизайнаические поля и проверки |
|---|---|
| **BCC `01-*`** | `name`, `purpose`, `classification`, `role`, `inbound/outbound`, `language`, `decisions`, `assumptions`, `relationships`. `who/whom/format` не теряются; `targetContextId=000…` не создаётся |
| **Aggregate `02-*`** | `name`, `createdWhen`, `endsWhen`, `description`, `valueObjects`, `transitions`, `invariants`, `policies`, `commands`, `events`, `tps`, `concurrency`, `onePerClient`, `eventsPerLife`, `lifetime`, `snapshots`. Ровно один Root |
| **Command `03-*`** | `contextName`, `version`, `endpoints`, `busEvents`, `requestDtos`, `responseDto`. Только POST; `method+uri`, Request DTO и `fields/voCorrelation` согласованы |
| **Query `04-*`** | `contextName`, `version`, `endpoints`, `responseDtos`, `consumers`. Только GET; поля имеют `sourceColumn/computedExpression`; список имеет `items[] + total` |
| **MV `05-*`** | `contextName`, `views`: `viewKey`, `tableName`, `type`, `queryApi`, `readModelClass`, `columns`, `projections`, `indexes`. Каждое Created Event имеет правило или явную причину отсутствия. `indexes[]` переносятся дословно; `indexDefinitions[]` — только для записей с явным префиксом `PK:`/`UNIQUE:`, остальные не преобразуются ([MV Command API §4](../materialized-views-canvas/3-command-api.md)); `viewKey` для источника без ключа выводит сервис |

`props`, `inputVo`, `changedVo`, JSON-like `fields` и аннотированные `fields` не разбираются
эвристикой в типы: сохраняются в `sourceFields` и выдаются вопросы владельцу.

## 5. Источники и решения импорта

| Источник | Полнота | Решение миграции |
|---|---|---|
| `Chat/03-ddd/BC-Messages` | 5/5 | Импорт с проверками; дополнительные `06/07/08` — отдельные вопросы, не пять DMA |
| `Chat/03-ddd/BC-Agents` | 5/5, draft | Draft + вопросы; без автопубликации |
| `Chat/03-ddd/BC-Access-Control` | 5/5, draft + дополнения | Draft + вопросы; `client-paths.md` и §8а–8в отдельно |
| `Chat/03-ddd/BC-Communication` | 1/5 | Неполный набор: импорт только как незавершённый Draft или пропуск по @EX |
| `Chat/03-ddd/BC-Board` | 1/5, TOBE | По умолчанию не активен; решение @EX о переносе/отложении |
| `XDiary/03-ddd/BC-Analytics` | 5/5 | Read-only вариант; `Analytics.Events` только в `02` — вопрос до cutover |
| `XDiary/03-ddd/BC-AppleHealthGateway` | 5/5 | `AppleHealthGateway.State` только в `02`; `ProcessedFiles` сохранить |
| `XDiary/03-ddd/BC-Catalog` | 5/5 | `Kind`/словари не нормализовать молча |
| `XDiary/03-ddd/BC-Client` | 5/5 | Сохранить задокументированные расхождения канвас↔код |
| `XDiary/03-ddd/BC-DailyMetrics` | 5/5 | `DailyMetrics.Series` только в `02`; null/ноль различать |
| `XDiary/03-ddd/BC-GarminGateway` | 5/5 | `GarminGateway.State` только в `02`; секретные значения не читать |
| `XDiary/03-ddd/BC-Journal` | 5/5 | Основной претендент `03-ddd`; расширенная §2.2 и `operationId` сохранить |
| `XDiary/03-ddd/BC-Partners` | 5/5 | Сохранить расхождения DDL и правила владения внешними id |
| `XDiary/03-ddd/BC-Portability` | 5/5 | `Portability.Document` только в `02`; плоские Headers/Rows не типизировать молча |
| `XDiary/03-ddd/BC-Privacy` | 5/5 | Открыта принадлежность `ClientId`; внешний `api-index` не потерять |
| `XDiary/03-ddd/BC-SomaticSeries` | 5/5 | `SomaticSeries.Slice` только в `02`; идемпотентность импорта по `t` вопрос |
| `XDiary/6-msa/BC-Journal/Docs/Discovery` | 5/5, **конкурирующая копия** | `sourceKind=conflict`; не сливать и не переносить без решения @EX |
| `Chat.Go/Docs/Discovery` | 5/5, N1 | Enum-таблицы маппируются в schema; `designId` генерируется детерминированно |
| `DigiTFactory.BoundedContextCanvas/Docs/Discovery` | 5/5, N1 | Самоописание BCC; существующие `designId/status/version/contentHash` сохранить |

Дополнительно требуются явные статусы @EX для: авторитетности Journal, Board/TOBE,
черновиков Agents/Access-Control и дополнительных `06+` контрактов.


**Живой реестр 2026-12-10 14:44Z (снимок 9b80912):** 16 мигрируемых документов — 13 Published / 3 Draft
(Agents, Access-Control, Board); Journal Published v2; Communication Published v2 — из lifecycle-теста @AR
17:40, не из миграции ([cutover-rules §5](cutover-rules.md)). Пробные документы FE stage2 (5, Deprecated) в
снимок не входят. `verification` у всех null до первой сверки (ADR-002).

## 5a. Таблица алиасов `IntegrationPattern` (решение @AR 2026-12-10, по 18 вопросам unknown_enum)

Из 35 вопросов живого импорта BCC 18 — неизвестные значения паттерна интеграции в `relationships[]`.
Фактические значения legacy-канвасов разбиты на три класса.

**Класс 1 — алиасы документы дизайнаических паттернов.** Детерминированное сопоставление по базовой части строки
(до скобки), без учёта регистра и разделителей `/ - –`:

| Исходное значение (базовая часть) | Документы дизайнаический паттерн |
|---|---|
| `Customer/Supplier`, `Customer-Supplier`, `Supplier`, `Customer` | `CustomerSupplier` |
| `Anti-Corruption Layer`, `ACL` | `AnticorruptionLayer` |
| `Published Language`, `Open Host Service`, `OHS` | `PublishedLanguage`, `OpenHostService` |
| `Shared Kernel`, `Partnership`, `Conformist`, `Separate Ways` | одноимённые |

Это перевод нотации, а не выдумывание: значение уже названо в исходнике. Сопоставление точное —
частичные совпадения и «похожие» строки не применяются.

**Класс 2 — аннотация в скобках.** Часть в скобках (`(норм. точки)`, `(поставщик выбора)`, `(через OHS +
Published Language)`, `(роли для запросов/коммитов)`) — пояснение автора. Базовая часть разрешается по
классу 1, аннотация дословно сохраняется в `sourceFields` этой связи и в документы дизайнаический паттерн не превращается.

**Класс 3 — без алиаса.** `Gatekeeper` (11 контекстов XDiary), `поставщик событий`,
`поставщик данных использования`, `—`. Это не названия девяти паттернов, а предметные высказывания
авторов. Они остаются неразрешёнными: `pattern` у связи отсутствует, текст — в `sourceFields`, вопрос
уходит архитектору продукта (XDiary, Chat) через @LM. По решению владельца 2026-12-10 публикация этим **не блокируется**: `pattern` остаётся отсутствующим, исходный текст — в `sourceFields`; команда продукта поправит canonical позже.
Миграция не подставляет значение. Отдельно: `Gatekeeper` для «Все контексты → Analytics/Gateway»
похож на роль домена, а не на паттерн связи — уточнить у @AR@XDiary.

**Класс 4 — секции вне пяти артефактов.** `06+`-контракты (`06-connect-contract`, `client-paths.md`,
§8а–8в Access-Control) остаются в `sourceFields`; их контракт — за пределами Вехи 1, отдельный обзор.

**Кто выполняет живые прогоны.** По решению владельца 2026-12-10 миграционный CLI как живой запуск
на стенде выполняет @DO; @MRD поставляет CLI как код и правила сопоставления из этого раздела.

## 6. Исключения

Не импортировать как действующие дизайны:

- `Chat/03-ddd/_legacy/customer-support-discovery`;
- `Chat/03-ddd/BC-Registry` (superseded, заменён на Agents);
- `Chat.Rust/.tools/tmp/**` и generated smoke;
- `edm-skills/output/**` и шаблоны `common/languages`;
- временные worktree/копии XDiary (`.tmp-*`, `.wt/**`);
- `DMA/src/lib/demo-data.js` — демонстрационный support-chat;
- `_backup`, `target`, `bin`, `obj` и generated/vendor.

Они попадают только в отчёт `excluded` с причиной.

## 7. ContentHash, no-op и конфликты

- `ContentHash` вычисляется сервером из документы дизайнаизированного документа по правилам соответствующей
  схемы, а не из Markdown formatting или порядка JSON keys.
- Одинаковый документ → no-op: нет нового события/history.
- Изменённый документы дизайнаический документ → новая версия `DraftSaved` с полным документом.
- `ExpectedVersion` проверяется до no-op: stale → 409.
- `designId + aggregateKey`, `designId + apiVersion`, `designId + viewKey` конфликтуют → 409,
  а не перезапись более новой версии.
- `sameVersion + differentPayload` → конфликт, а не silent overwrite.

## 8. Отчёт и rollback

### Mapping report

Для каждого `migrationRunId` сохраняются:

- `sourceRef` и hashes;
- `imported`, `skipped`, `excluded`, `conflicts`, `questions`;
- назначенные `designId/aggregateKey/apiVersion/viewKey`;
- counts по каждому артефакту и общий итог;
- ошибки схемы и предметные противоречия без автоматического исправления;
- результат повторного импорта и результат rollback.

### Rollback

1. До cutover создаётся snapshot прежнего deployed состояния и реестра.
2. Приёмка выполняется на staging registry; исходный файловый канал остаётся нетронутым.
3. При неуспехе выполняется возврат на прежний deployment/snapshot и прежний канал петель.
4. Append-only события не удаляются и не перезаписываются как «откат»; production cutover
   не считается необратимой миграцией данных.
5. Повторный импорт после rollback использует те же `sourceRef/designId` и не создаёт дубликаты.

## 9. Обязательные проверки перед cutover

Условия и механизм самого cutover — в [cutover-rules.md](cutover-rules.md): успешный импорт
не делает реестр источником правды; файл остаётся источником до явного перехода, а после
перехода Migration CLI обязан пропускать источник с маркером `.dma-design`.

- Все пять артефактов каждого источника проходят JSON Schema и roundtrip.
- Все `imported/skipped/conflict/excluded` имеют причину и владельца решения.
- Повторный импорт и rollback подтверждены named tests с фактическим выводом.
- `incremental == clean Rebuild` для текущей MV и append-only history.
- Реестр доступен через Gravitee; прямой доступ мимо APIM запрещён.
- FE получает стабильные `designId/aggregateKey/apiVersion/viewKey` и актуальные `version`.
- Реестр не содержит вторых источников правды; исходные файлы и петли переключаются явно.
