# Ожидаемая матрица деталей по типам артефактов (DoR для TE-004)

Назначение: read-only прибор сверки `detail` по Query / Aggregate Design / Materialized Views по тем же правилам,
что уже приняты для Command (TE-003): сравниваем **форму**, не значения; `before`/`after`; коды 0/1/2;
объекты замера фиксируются и печатаются с id.

Источник чисел: живой реестр, 2026-12-13 (после миграции Command и провенанса MV банка).

## 1. Сколько ожидается (14 контекстов XDiary/Chat + BCC-контексты без артефактов)

| Тип | Published | Draft | Нет документа |
|---|---|---|---|
| Bounded Context | **13** | **3** (Agents, Access-Control, …по манифесту) | Discovery |
| Aggregate Design | **4** | **10** | Communication, Board, Discovery |
| Command API | **12** | **2** (Agents, Access-Control — по манифесту) | Communication, Board, Discovery |
| Query API | **8** | **6** | Communication, Board, Discovery |
| Materialized Views | **8** | **2** | Communication, Board, Analytics, AppleHealthGateway, GarminGateway, Portability, Discovery |

Правило проверки: **Draft не является провалом** — Draft там, где источник не даёт полного набора для Publish
(ADC: события без команд, команды без переходов; Query: дубль маршрутов; MV: нет MV в источнике).
Прибор краснеет, только если Published стало **меньше** ожидаемого или Draft появился там, где был Published.

## 2. Обязательные поля-оси в `detail` (все типы)

| Поле | Требование | У Draft |
|---|---|---|
| `modelEdition` | string `^\d+\.\d+$` | обязано присутствовать (легаси-число читается как `1.(N-1)`) |
| `revision` | integer ≥ 1 | обязано присутствовать |
| `contentHash` | **top-level**, 64 hex | допускается `null` |
| `sourceFieldsHash` | 64 hex | допускается `null`, если аннотаций не было |
| `publication` | read-only снимок; **не** обязателен | отсутствует |

Дополнительно для канонических полей (Command/Query): `uriName` и `noEndpointsReason` обязаны присутствовать
**ключом всегда** — `null` вместо отсутствия ключа. Факты 2026-12-13: Command — ключи есть у 32/32 активных;
Query — `uriName` есть у 25/25, `noEndpointsReason` отсутствует у 25/25.

**Контрактный долг закрыт:** `noEndpointsReason` объявлено в `docs/arch/schemas/query-api.schema.json`
(2026-12-13, Loop `515f0f8`) — до этого схема Query поля не объявляла, поэтому сервис формально «имел право»
его не отдавать. Порядок правки: схема (сделано) → `sync_schemas` → код Query (домен/документ/DTO/readback
+ правило Publish «≥1 GET endpoint ИЛИ непустая причина») → один прогон `after` у @TE.

## 3. Осознанные SKIP (не краснеть)

- **Communication**, **Board** — у контекста нет `03-command-api`, `04-query-api`, `05-materialized-views`;
  проверяется только BCC.
- **Discovery** (`XDiary/6-msa/…/Discovery`) — не контекст, документов нет по определению.
- Контексты без MV в источнике (Analytics, AppleHealthGateway, GarminGateway, Portability) — MV-документа нет
  законно; отсутствие документа ≠ отсутствие поля.

## 4. Как мерить

1. `--mode before` — срез на текущем стенде (все Draft/Published как есть), exit 0 при совпадении с таблицей §1.
2. Миграция/выкатка.
3. `--mode after` — те же объекты по id, сравнение формы: оси присутствуют и валидны; `contentHash` top-level;
   расхождение «есть у X, НЕТ у Y» печатается построчно.
4. Значения (`uriName`, хеши) **не сравниваются между сервисами и контекстами** — только форма; значения —
   у одного объекта до/после.
5. Коды: `0` совпало, `1` расхождение формы, `2` «не смог прочитать» (не путать с 0).

## 5. Что НЕ проверяется этим прибором

- Содержание документов (полнота модели, корректность колонок/переходов) — это зона миграции @AR и ревью @LM.
- Соответствие README/канона и кода (parity) — зона @FE.
- Write-сценарии (сохранение, 409, no-op) — уже покрыто `check:uri-name-diff`/`check-source-fields-diff` @FE
  и `annotation-single-change.py` @DO.

## 6. Клиентская проба записи (объявленная, не дефект)

Клиент вправе один раз на загрузку проверить доступность записи — проба обязана иметь ДВЕ подписи,
потому что часть журналов не пишет заголовки:

1. **Тело:** `{"probe":"write-support"}` — сервер ответит 400 `unknown field probe`; это ожидаемый
   признак «write доступен», а не отказ пользователя. Подпись видна в журнале тел.
2. **Заголовок:** `X-DTF-Probe: write-support` — машинный фильтр для приборов и сводок.

**Обе подписи обязательны одновременно** — это норма, а не «достаточно одной»:
заголовок невидим в журналах без заголовков (перехватчик пишет только тело), тело невидимо
в журналах без тел. Фильтрация в приборах — по ЛЮБОЙ из двух, но клиент обязан слать обе.

Правила: запросы с любой из двух подписей относятся к категории «проба клиента» и НЕ смешиваются
с 4xx пользователя; ожидаемый код — 400 (любой: `missing field designId` для пустого тела или
`unknown field probe` для подписанного). Без подписи такая проба неотличима от массового дефекта —
именно так возник ложный вывод «84 POST→400 = владелец жмёт сохранить».
## 7. Словарь перечислений BCC: схема = сервер (проверено живой матрицей 2026-12-13)

| Поле | Допустимые значения (регистр строгий) | Невалидное |
|---|---|---|
| `classification` | `Core`, `Supporting`, `Generic` | `supporting` → 400 `DomainType: unknown value` |
| `role` | `Execution`, `Gateway`, `Analysis` | `Supporting` → 400 `DomainRole: unknown value` (это тип, не роль) |
| `language` | массив `{term, definition}` | строка → 400 invalid type |
| Start-DTO | `designId, name, purpose, classification, subdomain, role, inbound, outbound, language, decisions, assumptions, relationships, sourceFields` | `apiVersion` → 400 unknown field |

`classification: "Supporting"` — валидно (создаёт Draft); ограничение не в значении, а в регистре и в выборе поля.

### 7.1 Живая матрица перечислений (2026-12-13, каждый документ убран в Deprecated)

| classification × role | Ответ |
|---|---|
| Core × Execution | 200 Draft |
| Supporting × Execution | 200 Draft |
| Generic × Execution | 200 Draft |
| Core × Gateway | 200 Draft |
| Core × Analysis | 200 Draft |
| Supporting × Gateway | 200 Draft |

Вывод: допустимы ВСЕ значения из схемы (`Core|Supporting|Generic` × `Execution|Gateway|Analysis`);
регистр строгий. Наблюдение «валидно только Core/Execution» — неверно: те 400 объясняются другими
дефектами тела (пустое `{}`, `language` строкой, отсутствие `name`), а не значением перечисления.

## 8. Коды отказа записи (проверено живьём 2026-12-13)

| Условие | Код | Сообщение |
|---|---|---|
| устаревший `expectedRevision` | **409** | `expectedRevision: expected 163, actual 64` |
| устаревший `expectedSourceFieldsHash` (при верном `expectedRevision`) | **409** | `expectedSourceFieldsHash: expected 0…0, actual d9efd8b6…` |
| нет `expectedRevision` в теле SaveDraft | 400 | `missing field expectedRevision` |
| нет `name` в теле SaveDraft | 400 | `missing field name` |
| пустое тело `{}` (проба) | 400 | `missing field designId` |

После 409 документ НЕ меняется: `revision` и `modelEdition` те же, `sourceFieldsHash` тот же —
это и есть проверяемый признак «конфликт без побочных эффектов».

### 7.2 Воспроизводимый кейс «два различия в теле» (пара тел, отличающаяся ОДНИМ полем)

```
POST /api/v1/bounded-contexts
{"designId":"<uuid>","name":"Probe","apiVersion":"1.0.0","language":[],"classification":"Supporting","role":"Execution"}
-> 400  (причина: лишнее поле apiVersion; Start-DTO BCC его не допускает)

POST /api/v1/bounded-contexts
{"designId":"<uuid>","name":"Probe","language":[],"classification":"Supporting","role":"Execution"}
-> 200 Draft  (classification Supporting валиден)
```

Правило разбора: если в теле два различия, код ответа называет ПЕРВУЮ ошибку и не доказывает причину.
Причина доказывается парой тел, отличающихся ровно одним полем — эта пара переиспользуется.

### 7.3 Итоговая формулировка нормы

`classification in {Core, Supporting, Generic}`, `role in {Execution, Gateway, Analysis}` — **регистр точный**;
`language` — массив `TermDto {term, definition}`; `apiVersion` в Start-DTO BCC **отсутствует**;
read-only поля (`status`, `revision`, `modelEdition`, `contentHash`, `sourceFieldsHash`, `publication`,
`updatedAt`, `verification`) в теле записи недопустимы -> 400 unknown field.

## 9. Правила проб (после инцидента «total вырос от наших же проб»)

1. Контрактная проба **не создаёт новых строк**: фиксированный `designId` + фиксированный `apiVersion`,
   документ остаётся активной объявленной фикстурой (`probe.tool`, `probe.reuse` в `sourceFields`),
   а не уходит в Deprecated. Созданная и убранная проба оставляет строку в реестре навсегда.
2. **`total` — не критерий приёмки.** Критерий: активных контекстов, hash бандла, время замера.
3. Приборы печатают три числа: `активных / deprecated / из них проб` — тогда рост виден сразу.
4. Уже созданные deprecated-строки проб не удаляются (удаления в контракте нет): они остаются историей,
   а в UI главным числом печатается «Контекстов: <активных>», записи — вторичной строкой.

## 10. 409: как проверять

409 на устаревший `expectedRevision` / `expectedSourceFieldsHash` **воспроизводится отдельным кейсом**
(проверено 2026-12-13: `expectedRevision: expected 163, actual 64`; `expectedSourceFieldsHash: expected 0...0, actual d9efd8b6...`),
но **не воспроизводится в окне записи** — там нет конкурирующих запросов. Отсутствие 409 в журнале окна
не означает, что контракт его не отдаёт.

### 9.1 Чистота реестра: зачистка проб (решение владельца 2026-12-13)

Исходная жалоба: в списке видны «FE021 noop-probe», «Интероп проверка sweep», «FE-001 stage2 probe» —
служебные пробы рядом с продуктами. Владелец: **не скрывать, а сделать данные чистыми**.

Факт: BCC 113 строк = 53 активных + 60 Deprecated, и **все 60 — пробы** (43 × «FE021 noop-probe»,
4 × «FE-001 stage2 probe (corr)», 3 × «Интероп проверка sweep», 8 × «Probe …» @AR, остальные единичные).
Продуктовых Deprecated нет. Причина появления: **пробы выполнялись на общем стенде и создавали новый
документ на каждый прогон**.

Решение (отменяет прежнее «не зачищаем»):
1. **Архив → удаление.** @DO экспортирует 60 deprecated-строк вместе с историей и событиями в артефакт
   `7-deploy/migration/archive/probe-rows-2026-12-13.json`, затем удаляет их из проекции, истории и
   хранилища событий тем же designId-набором. Бэкап БД — до операции.
2. **Проверка:** после зачистки `total = 53`, `активных = 53`, `deprecated = 0`; продукты не затронуты
   (сверка по списку 53 активных до/после); `Rebuild` не воскрешает удалённое (событий больше нет).
3. **Процессная причина устраняется, а не только следствие:** проба обязана переиспользовать
   фиксированный `designId` + `apiVersion` (reuse-фикстура), а проверки записи идут либо reuse-пробой,
   либо на отдельной среде; **создание документа пробой на общем стенде запрещено**.
4. **Страж:** в CI — проверка «нет активных и нет новых deprecated-строк с признаками пробы»
   (по имени и `sourceFields.probe.tool`), чтобы 43 строки не появились снова.

Пока зачистка не выполнена, UI временно показывает Deprecated отдельной свёрнутой секцией, чтобы
владелец не читал пробы как контексты; после зачистки секция исчезает сама.
