# Ревью результата — закрывающий коммит `90d5e7f` единого репозитория

- **Ревьюер:** @AR
- **Объект:** `DigiTFactory.AggregateDesignCanvas`, коммит `90d5e7f` (`mrd: unify and verify five artifact services and migration ACLs`), 61 файл
- **Заявка:** @MRD c3e0c1e1, 2026-12-09
- **Глубина:** список тестов и соответствие контрактам по исходникам коммита; прогоны не повторялись, цифры **заявлены автором** (BCC 47+3 PG, Aggregate 79+2 PG, Command 82+1 PG, Query 118+1 PG, MV 80+4 PG; fmt/clippy/build/test PASS)
- **Условия закрытия:** [reviews/MRD-001-003-004-005.md](MRD-001-003-004-005.md), [repo-layout.md §6](../../repo-layout.md), [service-registry.md 0.3](../../service-registry.md) §4

## Вердикт

| Задача | Вердикт | Причина |
|---|---|---|
| **MRD-001 BCC** | **Проверено, можно закрывать** — SHA `90d5e7f` | все условия выполнены |
| MRD-003 Aggregate | не закрыта | нет `401` в OpenAPI; политика с `sourceText` в Draft не реализована |
| MRD-004 Command | не закрыта | нет `401` в OpenAPI; `sourceResponseDto` есть только в fixture спецификации, в домене нет — спецификация объявляет поле, которое runtime отклонит |
| MRD-005 Query | не закрыта | нет `401` в OpenAPI; `consumers[].sourceFields` в домене не подтверждён |
| MRD-006 MV | не принята | нет `401` в OpenAPI; `viewKey` по-прежнему обязателен на входе (вывод slug из `tableName` не реализован); ревью по списку не запрошено |

`90d5e7f` — достаточная ревизия для сборки образа BCC и пересборки остальных с учетом нижеследующего.

## 1. Что выполнено в `90d5e7f`

| Условие | Факт |
|---|---|
| `sourceFields` в Start/SaveDraft BCC, вне `ContentHash` | `dto.rs`, `model.rs`, `canonical.rs`; named tests в `canonical_hash.rs`, `domain_lifecycle.rs`, `invariants.rs`, `canonical_contract.rs` |
| OpenAPI BCC: `401`, correlation, `page ≥ 1`, `pageSize ≤ 100` | fixture обновлён, 11 операций |
| `page`/`pageSize` в OpenAPI Aggregate, Query, MV | исправлено (min 1, max 100) |
| Dockerfile всех пяти под единый репозиторий, без копирования `Loop`-схем | выполнено |
| Копии контрактов миграции в репозитории | `migration-contracts/{identity-map,source-manifest}.json` побайтово равны источнику в Loop, манифест актуален |
| Живые импорты | заявлены автором: BCC 14 документов и идемпотентный повтор; Query 14 Draft; пять synthetic live suites PASS |

## 2. Что не выполнено — условия закрытия MRD-003…006

| Вердикт @AR | Состояние в `90d5e7f` |
|---|---|
| Aggregate: политика только с `sourceText` проходит Draft, Publish требует `condition` + `action` | `validation.rs:122` по-прежнему требует `condition` и `action` во всех режимах |
| Command: `sourceResponseDto` в Draft, Publish требует `responseDto` | в домене поля нет; в fixture спецификации есть — расхождение спецификации с runtime |
| Query: `consumers[].sourceFields` в Draft, Publish требует разрешённые `endpoints[]` | изменений домена в коммите нет |
| MV: `viewKey` выводит сервис из `tableName`; `affected: []` в Draft | `validation.rs` требует непустой `view_key`; изменений домена нет |
| Все сервисы: `401` у каждой business-операции в OpenAPI | есть только в BCC |

## 3. Прочее

- `services/bounded-context-canvas/migration/state-local/` (14 файлов локального состояния импорта) не
  отслеживается и не игнорируется — добавить в `.gitignore`, иначе попадёт в следующий коммит.
- Автор коммита в git — человек (`Evgenei`), а не роль; для трассировки роль видна по префиксу `mrd:`.
- Реальный импорт BCC выполнялся на локальном тестовом сервисе, не на preview-стенде: стенд ждёт
  пересобранного образа с `sourceFields`.

## 4. Следующие шаги

1. @DO: образ BCC от `90d5e7f`, обновление preview-стенда, повторный импорт OpenAPI.
2. @MRD: второй коммит `mrd:` с пунктами §2 — после него ревью MRD-003…006 по списку.
3. @MRD или @DO: загрузка 3–5 Draft на preview-стенд через туннель после обновления образа.
