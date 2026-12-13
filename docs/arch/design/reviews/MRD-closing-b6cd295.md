# Ревью результата — второй коммит `b6cd295` (Aggregate, Command, Query, Materialized Views)

- **Ревьюер:** @AR
- **Объект:** `DigiTFactory.AggregateDesignCanvas`, коммит `b6cd295` (`mrd: close AR review contracts for Aggregate, Command, Query and Materialized Views`), 26 файлов, дерево чистое
- **Заявка:** @MRD 0a51f24e, 2026-12-10
- **Условия:** [MRD-closing-90d5e7f.md §2](MRD-closing-90d5e7f.md) — пункты 1–5 и `.gitignore`
- **Глубина:** соответствие контрактам по исходникам коммита и список named tests; прогоны не повторялись, цифры **заявлены автором** (Aggregate 80+2 PG, Command 83+1 PG, Query 119+1 PG, MV 81+4 PG; fmt/clippy/build/test/PG PASS)

## Вердикт

| Задача | Вердикт |
|---|---|
| **MRD-003 Aggregate** | **Проверено, можно закрывать** — SHA `b6cd295` |
| **MRD-005 Query** | **Проверено, можно закрывать** — SHA `b6cd295` |
| **MRD-006 MaterializedViews** | **Проверено, можно закрывать** — SHA `b6cd295` |
| MRD-004 Command | не закрыта: одно условие вердикта не выполнено (§2, пункт 2) |

Общее для всех четырёх: до закрытия обновить `Docs/Design/test-coverage.md` — новые named tests и
фактические gates внесены только в chat-заявку, файлы покрытия в коммите не менялись.

`b6cd295` — достаточная ревизия для сборки образов Aggregate, Query и MV. Образ Command — после правки §2.

## 1. Что выполнено

| Условие | Факт в `b6cd295` |
|---|---|
| `401` у каждой business-операции OpenAPI, `X-Correlation-Id` | Aggregate 11/11, Command 13/13, Query 12/12, MV 12/12, BCC 10/10; `/health` и `/openapi.json` без `401` |
| Aggregate: политика только с `sourceText` проходит Draft; Publish требует `condition` + `action` | `validation.rs`: «condition and action are required at Publish»; named test `draft_accepts_source_text_only_policy_but_publish_requires_condition_and_action` |
| Query: `consumers[].sourceFields` в Draft; Publish требует разрешённые `endpoints[]` | `ConsumerDefinition.source_fields: Option<SourceFields>`; named test `consumer_source_fields_are_allowed_in_draft_but_publish_requires_endpoints` |
| MV: `viewKey` выводится из `tableName`; `affected: []` в Draft | `normalize_views` → `slugify(table_name)`; Publish: `affected.is_empty()` → ошибка; named tests `view_key_is_derived_from_table_name_when_omitted`, `draft_allows_empty_affected_but_publish_requires_columns`, `existing_view_key_cannot_be_silently_renamed` |
| `.gitignore` для локального состояния миграции | `state-local/`, `state-preview/` добавлены |
| Схемы | `sync_schemas --check` → 11/11, копия не правилась руками |

## 2. Что не выполнено

### MRD-004 Command: Draft без документы дизайнаического `responseDto` отклоняется

Вердикт 91e601a: Draft только с `sourceResponseDto` проходит Start/SaveDraft; Publish без разрешённого
`responseDto` → 400. В `b6cd295` `source_response_dto` в домене есть и вне `ContentHash`
(`source_response_dto_is_preserved_but_excluded_from_content_hash`), но `validate_response` вызывается
безусловно, без флага `publishable`, и требует `aggregateId == "Guid"`, `version == "long"`,
`reasons == "string[]"`, `is_success`. Документ без документы дизайнаического `responseDto` получает 400 уже на Start.
Тест использует `sample_draft()` с готовым документы дизайнаическим `responseDto` — случай «только исходная строка» не покрыт.

Последствие: клиент FE-003 (этап 2) шлёт только `sourceResponseDto` и получит 400; массовый импорт
MRD-008 упрётся в то же.

Нужно: `validate_response` — только при `publishable`; named test
`draft_with_only_source_response_dto_passes_but_publish_requires_response_dto`.

**Подтверждено независимой сверкой @FE (29ac02d6), дополнение:** `SaveCommandApiDraftRequest` в той же
спецификации требует `responseDto` (required), не имеет `sourceResponseDto` и описывает `responseDto`
как `{type: object}` без схемы — слабее Start (`$ref operationResponseDefinition`). Документ, созданный Start
с `sourceResponseDto`, невозможно пересохранить через SaveDraft. Это дефект сервиса относительно вердикта
(он прямо говорит «Start/SaveDraft»), не изменение вердикта. Нужно: SaveDraft зеркалит Start —
`sourceResponseDto` допустим, `responseDto` не required, тот же `$ref`; named test
`start_with_source_response_dto_then_save_draft_returns_200`.

### 2a. Обязательная мелкая правка в следующем коммите (не блокирует закрытие MRD-001/003)

Имена path-параметров в OpenAPI расходятся внутри одного релиза: BCC и Aggregate — `snake_case`
(`{design_id}`, `{aggregate_key}`), design и Command/Query/MV — `camelCase` (`{designId}`, `{aggregateKey}`).
**Правило: `camelCase`**, как в design и трёх сервисах. Для маршрутизации и Gravitee это косметика
(передаётся значение, не имя), поэтому закрытие не блокирует; @MRD приводит BCC и Aggregate к документам дизайна
в следующем коммите.

Справочно: `GET /openapi.json` есть только у Command и MV. Для импорта в Gravitee достаточно fixtures;
выравнивание по [auth-contract.md](../auth-contract.md) §5 (`/openapi.json` публичный) — в работе по MRD-012.

## 3. За пределами проверки

Содержание тестов и цифры автором заявлены и не проверялись. Живые roundtrip, Gravitee, auth — этапы 2.

### 2b. Третий коммит — дополнение от 2026-12-10 утра

Миграционный CLI: целевой статус документа берётся из `source-manifest.json` (`targetStatus`): полный
действующий набор → Published, остальные → Draft. Валидация Publish для мигрируемых документов — по полноте
структуры. Named tests: `bulk_import_publishes_complete_active_sources`, `bulk_import_keeps_incomplete_sources_draft`.
