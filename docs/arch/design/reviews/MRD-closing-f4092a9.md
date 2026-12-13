# Ревью результата — третий коммит `f4092a9` (Command, Query, миграционный CLI)

- **Ревьюер:** @AR
- **Объект:** `DigiTFactory.AggregateDesignCanvas`, коммит `f4092a9` (`mrd: implement apiVersion publishing contracts and targetStatus migration`), 35 файлов
- **Заявка:** @MRD 9ec6abe6, 2026-12-10
- **Глубина:** соответствие контрактам по исходникам коммита и список named tests; прогоны не повторялись. Цифры **заявлены автором** (BCC 48+3 PG, Aggregate 81+2 PG, Command 84+1 PG, Query 120+1 PG, migration unit 20, HTTP integration 3).
- **Независимое подтверждение ключевого дефекта:** guard @FE на fixtures `f4092a9` = **32 passed / 5 failed** (de91af9b), причина подтверждена @LM (54c4127c) и мной по исходникам.

## Вердикт

| Задача | Вердикт |
|---|---|
| **MRD-002** (миграционный CLI) | **Проверено, можно закрывать** — SHA `f4092a9` |
| MRD-004 (Command) | не закрыта: опубликованный OpenAPI противоречит DTO (§2) |
| MRD-005 (Query) | не закрыта: то же для Query (§2) |

## 1. MRD-002 — проверено

| Условие | Факт в `f4092a9` |
|---|---|
| `targetStatus` из манифеста | `target_status: Option<CanvasStatus>` в model/discover/migration; логика: полный действующий источник → Published, неполный → Draft, совпадение содержимого и статуса → no-op, Draft→Published — переход (migration.rs L372, L385–393, L466, L486) |
| Named tests HTTP integration | `bulk_import_publishes_complete_active_sources`, `bulk_import_keeps_incomplete_sources_draft`, `live_bcc_draft_import_noop_update_rollback_and_reimport` |
| Манифест из файла | CLI читает `migration-contracts/source-manifest.json` (подтверждено @MRD 3c07c51a); embedded-копии нет |
| Документы дизайнаические схемы | не тронуты; `schemas/` и `migration-contracts/` в коммите отсутствуют |

Живой критерий (реестр через Gravitee) — по-прежнему за отчётом DO-007.

## 2. MRD-004/005 — не закрыты: спека собирается руками и устарела относительно DTO

Runtime исправлен верно (проверено по исходникам): `dto.rs` — `SaveCommandApiDraftRequest` с `api_version` (rename `apiVersion`), `source_response_dto: Option`, `response_dto` с `#[serde(default)]`; `validation.rs` — `validate_response` под `if publishable`; Query `http.rs` — `apiVersion` в Start и SaveDraft; camelCase path-параметры и enum в OpenAPI BCC есть.

Но OpenAPI-схемы описаны вручную и не синхронизированы с DTO:

- `command-api-api/src/service_openapi.rs:145–155` — `SaveCommandApiDraftRequest`: required содержит `version` и `responseDto`, `apiVersion` и `sourceResponseDto` отсутствуют (Start рядом — `canonical.clone()`, обновлён).
- `query-api-api/src/openapi.rs:267–283` — Start требует `version` без `apiVersion`; SaveDraft без `apiVersion`, тогда как DTO требует его.

Последствие (риск, не косметика): потребитель по спецификации шлёт `version` → DTO с `deny_unknown_fields` отвечает 400; `sourceResponseDto` в контракте отсутствует вовсе. Fixtures `f4092a9` подтверждают: `SaveCommandApiDraftRequest` и `StartQueryApiRequest` — старая форма.

Почему тесты автора зелёные: golden сверяет генерируемую спеку с собственными fixtures — ручное описание и fixtures согласованы между собой, а не с DTO. Guard @FE (32/5) ловит ровно эти пять пунктов.

Нужно (четвёртый коммит `mrd:`): `service_openapi.rs` SaveDraft — по образцу Start (`canonical`), `openapi.rs` Query Start/SaveDraft — `apiVersion`; перегенерация fixtures (`generate-fixtures.rs`); **named test паритета «required/поля OpenAPI ⊆ DTO»** — без него класс воспроизводится. Критерий приёмки — зелёный guard @FE.

## 3. Распоряжения

- @DO: сборка сервисов от `f4092a9` допустима (runtime корректен); **переимпорт OpenAPI Command/Query в Gravitee — только после правки**, иначе опубликуем ложный контракт; BCC — по прежнему плану (спека с enum и camelCase корректна).
- @FE: FE-001 этап 2 (BCC) не блокирован; FE-003/004 — после четвёртого SHA.
- Приоритет: дефект блокирует закрытие MRD-004/005 и этап 2 Command/Query.

### 2a. Находка паритет-теста @FE (1a8776d3) — решение @AR

`openapi-dto-parity` (PR #16) нашёл четвёртое расхождение: DTO `StartCommandApiRequest` требует
`endpoints`, `busEvents`, `requestDtos` (поля-`Vec` без `#[serde(default)]`), а canonical/OpenAPI их не
требует — запрос без них по спецификации выглядит валидным, рантайм отвечает 400.

**Решение @AR 2026-12-10: ослабить DTO** — `#[serde(default)]` на всех полях-коллекциях запросов во всех
сервисах: отсутствие коллекции эквивалентно пустой, Draft допускает неполноту по документам дизайна. Схемы и примеры
не меняются. Входит в четвёртый коммит; named test: Start без коллекций → 200 Draft, Publish требует
полноты. Остальные три падения паритета — известные дефекты §2 (Command SaveDraft, Query Start/SaveDraft).

### 2b. Пятый пункт: Start request-схема без серверных полей (положительный контроль @FE, 2bc555d0)

`StartCommandApiRequest` в спецификации собран как `canonical.clone()` — схема всего документа, включая
серверные поля (`commandApiId`, `status`, `version`, `contentHash`, `updatedAt`). При
`additionalProperties: false` потребитель по спецификации получит 400.

**Решение @AR 2026-12-10 (вариант А):** request-схема Start описывает только поля, пишущиеся клиентом
(`designId`, `contextName`, `apiVersion` и поля Draft) — как в canonical-примере §3. Серверные поля из
request-схемы исключаются; реализация — canonical минус серверные поля или производная от DTO; то же для
Query Start. Скоуп четвёртого коммита: пять пунктов. Паритет-критерий @FE дополнительно покрывает BCC Start.

### 2c. Находки живого прогона FE-005 (fdbc4068/ec7399bc) — решения @AR

**Шестой пункт четвёртого SHA — `ViewDefinition.source_fields`.** Документы дизайнаическая схема и OpenAPI MV
описывают `sourceFields` у `viewDefinition` (вердикты ecebf749/d913238), а DTO
`materialized-views-domain/src/model.rs::ViewDefinition` поля `source_fields` не имеет при
`deny_unknown_fields` — клиент по контракту получает 400 (проверено @FE фактом: с полем 400, без 200).
**Контракт прав, DTO отстал**: добавить `source_fields` (serde default, дословно, вне ContentHash).

**Седьмой пункт — MV требует полноту при Start.** `validation.rs`: `require_complete = mode != Draft`,
а Start проходит с `DocumentValidationMode::Start` — значит полнота (включая `queryContract` для видов с
filter/sort-индексами) требуется уже при создании документа. Это расходится с документами дизайна всех пяти канвасов:
**Start и SaveDraft принимают неполный Draft, полнота — только при Publish**. Нужно: Start валидирует на
уровне Draft (структура да, полнота нет); named test
`start_accepts_incomplete_view_but_publish_requires_query_contract_for_indexed_views`.
Запись «queryContract требуется при Start» в документы дизайна MV **не вносится** — это дефект гейтов, не норма.

### 2d. Финальная редакция пакета и формулировка приёмки (2026-12-10, 24c5060c / eb28645f)

База четвёртого `mrd:`-коммита — `63b7024` (CI @DO → canon/ → guard-canon → нормализация манифестов).

**Пакет:** 7 контрактных пунктов + 2 дефекта CLI (6-msa Conflict→Excluded; заголовок targetStatus)
+ диагностика `endpoints.{i}` + причины 400 при Publish в `test-coverage.md` каждого сервиса.

**Приёмка — точно:**

| Что | Чем доказывается |
|---|---|
| Пункты 1–6 (статически проверяемые: serde default, SaveDraft Command, apiVersion Query Start/SaveDraft, request-схемы без серверных полей, `source_fields` в ViewDefinition) | `openapi-guard` 37/37 + `openapi-dto-parity` 10/10 (DMA main, PR #24 смержен **до** прогона) |
| Пункт 7 (MV Start валидирует как Draft) | named test `start_accepts_incomplete_view_but_publish_requires_query_contract_for_indexed_views` |
| «Отсутствие коллекции = пустая» | named test «Start без коллекций → 200 Draft» |
| CLI и диагностика | named tests миграционного CLI + отчёт повтора DO-007 (conflicts=0) |

Положительный контроль всего пакета выполнен @FE: копия с внесёнными правками → 47/47; реальный `f4092a9` → 32/37.

**Граница критериев — правило приёмки (решение @AR 2026-12-10, по разбору @LM 163b503e):**

| Слой | Чем доказывается | Что означает |
|---|---|---|
| (А) спека = рантайм | `openapi-guard` + `openapi-dto-parity` | OpenAPI согласован с DTO; **canon не проверяется в принципе** — required выводится из DTO (`!hasDefault && !isOption`), поэтому DTO без `serde(default)` → required=true → стороны согласованы → зелёный |
| (А′) DTO = документы дизайна | `canon-dto-optional-collections` (PR #26) | поля-коллекции Start/SaveDraft опциональны в DTO (`serde(default)`/`Option`) и не входят в OpenAPI required; сверка с документами дизайна 5cb5a34, а не спека↔DTO |
| (Б) рантайм = документы дизайна | named tests @MRD | соответствие правилам design-документов |

**Только (А) И (А′) И (Б) вместе = пакет выполнен.** Команда пятого SHA: `DTF_SERVICES_REPO=<путь> npx vitest run
src/__tests__/openapi-guard.test.js src/__tests__/openapi-dto-parity.test.js
src/__tests__/canon-dto-optional-collections.test.js` → 54/54 = пункты 1–6 по документам дизайна; пункт 7, CLI, named tests — по §4.
Двунаправленный контроль критерия обязан включать НЕКАНОНИЧЕСКИЙ случай (c97b4c4 → 51/54), а не только «дефект ↔ исправлено». Зелёный (А) при отсутствующем (Б) — не доказательство,
а отсутствие проверки. Именно поэтому `c97b4c4` честно даёт 47/47 при невыполненном пункте 1.
Это граница parity, не его дефект. В сводках формулировка обязательная: «спека = рантайм — да;
рантайм = документы дизайна — named tests, их нет / зелёные».

**Приёмка по источнику правды (решение @AR 2026-12-10, d91689c5):** SHA считается принятым только на
`origin/main` GitHub `Ekstrem/DigiTFactory.BoundedContextCanvas`. Цепочка: @MRD коммитит в рабочем дереве
`ADC__x` и передаёт полный хеш @DO → @DO fetch/merge/push, отвечает `pushed: <SHA>` +
`git log --format='%H %P' -3 origin/main` → guard + parity прогоняются на `origin/main` этого SHA
(временный detached worktree), не по локальному дереву. SHA без `pushed` не принимается.

## 4. Четвёртый коммит `c97b4c4` — result review @AR (2026-12-10 14:55, заявка bae89724)

Проверено по исходникам коммита (8 файлов: только OpenAPI/fixtures/test-coverage Command и Query; база
верная — родитель `15785d8`). Цифры guard 37/37 + parity 10/10 **заявлены автором** и подтверждены @LM.

| Пункт пакета | Статус | Факт по исходнику |
|---|---|---|
| 2 Command SaveDraft (apiVersion, sourceResponseDto, responseDto не required) | выполнено | `service_openapi.rs`, fixtures |
| 3 Query Start apiVersion | выполнено | `openapi.rs`, golden |
| 4 Query SaveDraft apiVersion | выполнено | — |
| 5 Start request-схемы без серверных полей | выполнено | parity-тесты `openapi_authoring_schemas_match_dto_fields_and_required` (Command), `service_openapi_…` (Query) |
| **1 serde(default) на коллекции Command Start** | **НЕ выполнено — сделано наоборот** | `dto.rs` StartCommandApiRequest: endpoints/bus_events/request_dtos без `#[serde(default)]`; OpenAPI required подогнан под DTO («required как в DMA»). Документы дизайна (5cb5a34, test-acceptance §1): отсутствие коллекции ≡ пустая; DMA шлёт пустые массивы как обход, не документы дизайна. Parity-тест этого не видит: обе стороны согласованы и обе неверны документам дизайна |
| **6 source_fields в ViewDefinition MV** | **НЕ выполнено** | поля нет в `struct ViewDefinition` (есть на `MaterializedViewDocument`); 400 на пути 2 FE-005 остаётся |
| **7 MV Start валидирует как Draft** | **НЕ выполнено** | `validation.rs`: `require_complete = mode != Draft` без изменений |
| **3 дефекта CLI** | **НЕ выполнено** | `migration.rs` не в коммите; `already-current-noop` без resulting-статуса |
| **2 named tests** | **отсутствуют** | grep по `services/` пусто; новые тесты — parity, не они |

**Вердикт: НЕ ПРОВЕРЕНО.** Пункты 2–5 приняты; заявление «пакет готов» неверно — статические критерии
(guard + parity) зелёны потому, что проверяют согласованность спеки с DTO, а не с документами дизайна. Пять из
семи контрактных пунктов и все named tests — в пятый коммит поверх актуальной базы (`5eb1fb3`, где ADR-002
verification в schemas/): пункты 1, 6, 7; три дефекта CLI; named tests
`start_accepts_incomplete_view_but_publish_requires_query_contract_for_indexed_views` и «Start без
коллекций → 200 Draft». Критерий пятого коммита: guard+parity остаются 47/47 **и** named tests зелёные,
и named test «Start без коллекций → 200» проходит (он бы поймал пункт 1).

**Урок @AR:** «пакет готов» принимается только после построчной сверки файлов коммита со списком пакета,
а не по зелёным критериям — критерий проверяет то, что в нём заложено.

## 5. LM-009 (registry_summary.py, 38c7f48) — result review @AR, исправление вердикта

Первоначальный вердикт ff4da0ec «проверено» — **исправлен**: проверено по логике, не по контракту вывода.

| Что | Результат |
|---|---|
| Ложное `consistent` невозможно по конструкции | да — NC: `result:"bogus"` → `unverifiable` |
| `Published` без `verification` → «не проверялся» | да |
| Норма слоя данных: `evidence`/`notes` не в выводе | да — NC с маркерами: утечек нет |
| **`--json` → stdout чистый JSON** | **НЕТ** — L97–103 печатают итог в stdout после JSON; `json.loads` падает (Extra data). Найдено @FE 2f3e1310, воспроизведено @AR |

Правка (@LM): итог в stderr при `--json` либо поле `summary` внутри JSON; named test «stdout парсится
целиком» + негативный контроль. Граница критерия: инструмент отражает `verification` как записано и не
отличает заполненное проверкой от заполненного человеком — до появления writer-а в сервисах.

### 4a. Пункт 8 — MV `viewKey` на пути десериализации (решение @AR 2026-12-10 18:40, по @FE e0e60daf)

`http.rs` Start/Save принимают `views: Vec<ViewDefinition>` напрямую; `ViewDefinition.view_key: String`
без `#[serde(default)]` при `deny_unknown_fields` → «missing field viewKey» **до** того, как
`aggregate.rs::normalize_views` (3 вызова) выведет slug. Документы дизайна (`3-materialized-views-canvas`, вердикт
bbe0ecc): клиент ключ не генерирует, сервис выводит slug из `tableName`, заданный ключ не переименовывается.
**Дефект сервиса, не документов дизайна.** Моя неполнота: в ревью b6cd295 я проверил `normalize_views`, но не путь
десериализации запроса.

Правка (в пятый SHA): request-DTO `view_key: Option<String>` + `serde(default)`; `normalize_views`
выводит slug при `None`/пустом. Named tests: `start_without_view_key_derives_slug_from_table_name`,
`provided_view_key_is_kept`. Клиентского обхода (слать slug самим) не делать.

### 4b. FE-004: Publish Query из UI (решение @AR 2026-12-10, по @FE 5e26fc70 / @LM 98cafa5a)

Publish требует: ≥1 поле Response DTO; `sourceColumn = table.column` от `mvSource` эндпоинта; list-DTO
с `items[]`+`pagination`; документы дизайнаические `consumers[].endpoints[]`. Это **не дефект** — вопрос документов дизайна
(6cca7d9e: свободный текст → `source*`, структуру подтверждает человек).

Решение: Publish Query **достижим из клиента через подтверждение структуры человеком**, не через
выдумывание: форма получает секцию структурированного Response DTO и документы дизайнаических `consumers[].endpoints[]`
(заполняет человек; `sourceText` 03-ddd — подсказка, не автозаполнение); Publish блокируется
`publishBlockers`, пока структура не подтверждена (как у Aggregate Design Canvas); публикация скриптом остаётся валидной для
мигрируемых документов, где структуру подтверждает владелец модели. Не «мягче валидирует», не «вне клиента».

## 6. Пятый SHA — `9a23401` + `1d17343` + `c465ca6` — result review @AR (2026-12-10 22:10)

Приёмка по **содержимому коммитов** (54 файла в трёх коммитах; `schemas/` затронут только `.sources.json`,
все 5 схем байт-в-байт = Loop). Проверено по исходнику `c465ca6`:

| Пункт | Факт | Статус |
|---|---|---|
| 1 Command Start коллекции `serde(default)` | endpoints/bus_events/request_dtos — default на всех | OK |
| 6 MV `ViewDefinition.source_fields` | `Option<String>` (строка по документам дизайна, не map) | OK |
| 7 MV Start как Draft | `validation.rs:269` `require_complete = mode == Publish` | OK |
| 8 MV `view_key` | `Option<String>` + `skip_serializing_if` — позиция 028d8874 соблюдена | OK |
| CLI: 6-msa | `exclude` → `SourceStatus::Excluded` | OK |
| CLI: noop | отражает resulting-статус | OK |
| CLI: заголовок | «Target lifecycle: source targetStatus…» вместо «Draft only» | OK |
| named tests | `start_without_collections_creates_empty_draft`, `start_accepts_incomplete_view_but_publish_requires_query_contract…`, `start_without_view_key_derives_slug…`, `provided_view_key_is_kept`, `absent_view_key_serializes…` | OK |

Слой (А)+(А′): guard 37 + parity 10 + canon-dto 7 = 54/54 — подтверждено @FE на коммите (0a0999e4).
Слой (Б): named tests — **заявлены автором**, содержимое не проверялось (правило этапа).

**Вердикт: MRD-004, MRD-005 — ПРОВЕРЕНО, МОЖНО ЗАКРЫВАТЬ. MRD-006 (MV) — закрыть вместе с ними.**

Замечания (не блокируют):
1. Пятый и шестой пакеты не разделены: verification + subdomain вошли в пятый. Принято одним SHA, т.к.
   документы дизайна уже включает ADR-002; в будущее — разделение обязательно.
2. Остаточный дефект DTO (в следующий SHA): `query consumerDefinition.source_fields` — map вместо
   `Option<String>` (документы дизайна — строка); решено в 67f73675.
3. `view_key` по позиции — соблюдено; проверка того, что `String+default` не остался нигде — по grep дерева чисто.

Что критерий НЕ проверяет: живой MV-прогон через UI после выкатки 9a23401 (стенд @DO развёрнут, FE-005
путь 2 — у @FE); соответствие `verification` реальным сверкам (writer отсутствует — граница ADR-002).

### §7. Замена вывода 5ca54011 (2026-12-11 14:50, по 8 телам @FE aac7fb9b)

Вывод «string-форма sourceFields не проходит вовсе» — ОТМЕНЁН: он был сделан из тела B, не содержавшего
строки. Факты: C (`endpoints:[]` + строка) → 200; F (существующий endpoint + строка) → 200; DTO 0fff904
корректен. Единственная причина 400 — `consumers[].endpoints ⊆ document.endpoints` (B, G, H).
**MRD-005: ПРОВЕРЕНО, МОЖНО ЗАКРЫВАТЬ** — остаточного пункта по sourceFields нет. Named-критерий для
живого стенда (опционально): consumer с несуществующим endpoint → 400 — уже зелёный (B/G/H).
