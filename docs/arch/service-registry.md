# Реестр микросервисов фабрики — поставка и готовность

- **Версия:** 0.9, 2026-12-21
- **Владелец:** @AR
- **Назначение:** фактический реестр дизайна, разработки, deployment, миграций и FE-перехода
- **Правило:** наличие строки не означает готовность; статус подтверждается ссылками и фактическими проверками

## 1. Текущий реестр

### IntegrationEventsCanvas

**Веха 1, P0, проектирование.** [Пункт 3а дорожной карты](roadmap.md#2-веха-1--рабочие-сервисы-артефактов-dma) — самостоятельный Rust-сервис. [Проект](design/integration-events-service-review.md) описывает корень `IntegrationReaction`, не обработчик доставки сообщений. Результат — пользователь может спроектировать, опубликовать и прочитать версию реакции; список реакций не является агрегатом.

| Часть поставки | Подтверждение и граница готовности |
|---|---|
| Дизайн | [AR-007, 16.12](../../../Loop/5-backlog/arch/AR-007.md#рабочие-документы-1612): **3/5 Published** в production — BCC, Aggregate Design Canvas, Materialized Views. Публикация Command API и Query API и единый `releaseId` не подтверждены. Это статус документов, не развёртывания. |
| Интерфейс | [FE-026](../../../Loop/5-backlog/fe/FE-026.md) — макет и сценарии [вкладки](design/integration-events-canvas.md) между Command API и Query API. [TE-007](../../../Loop/5-backlog/te/TE-007.md) — её приёмка. [Живой DMA](design/dma-live.md) для просмотра пяти документов проекта — другая работа. |
| Реализация и тест | [MRD-017](../../../Loop/5-backlog/mrd/MRD-017.md) и [TE-008](../../../Loop/5-backlog/te/TE-008.md). Техническая подготовка не заменяет передачу 5/5 и согласование плана. Не подтверждены готовый сервис, его образ, маршрут или приёмка на `dtf-test`. Новая БД и тестовые примеры, не перенос чужих событий. |
| MCP | Пять действующих видов [Registry MCP v1](design/registry-mcp/README.md) нужны для **описания сервиса**. Доступ к **самим реакциям** — результат будущей поставки, не часть уже действующего комплекта. |

### Базовые сервисы

В локально доступном срезе `origin/main` репозитория сервисов `03aac47` есть пять исходных сервисов канвасов, но нет отдельного IntegrationEventsCanvas. Проверка 5/5 образов этой группы не покрывает новый сервис. [Deployment Profile](../../../Loop/5-backlog/arch/AR-004.md) — отдельная работа по описанию профиля, не замена Integration Events.

**Ниже — исторические сведения о базовой пятёрке на 09–10.12.** В таблице — ранние этапы; более поздние результаты того же дня в §5, §8 и §9. Не определять по ним сегодняшний состав Вехи 1 или готовность нового сервиса.

Ревью результата идёт по решению владельца 2026-12-09: список тестов против требований,
содержание тестов — на авторе, цифры заявлены автором.

| Сервис | Design | Реализация и ревью | Deployment @DO / Gravitee | Миграция | FE-переход |
|---|---|---|---|---|---|
| **BoundedContextCanvas** | пакет 1–5: [1](design/bounded-context-canvas/1-bounded-context-canvas.md), [2](design/bounded-context-canvas/2-aggregate-design-canvas.md), [3](design/bounded-context-canvas/3-command-api.md) (0.5), [4](design/bounded-context-canvas/4-query-api.md), [5](design/bounded-context-canvas/5-materialized-views.md) | `services/bounded-context-canvas`; [ревью](design/reviews/MRD-001-003-004-005.md): контракт и список тестов проверены, AR-IMP-01…05 закрыты. `sourceFields` реализован в рабочем дереве и не входит в `ContentHash` (проверено @AR по коду). До закрытия: коммит `mrd:` | **preview-стенд работает** (GET-only, ключ на Caddy, [preview-slice-bcc.md](design/preview-slice-bcc.md)); DO-002 — прод-контур, образ пересобирается от SHA | MRD-002: dry-run PASS; живой Start падал по `sourceFields` (400) — причина устраняется правкой сервиса, ждёт повтора | [FE-007](../../../Loop/5-backlog/fe/FE-007.md) read-часть проверена, ждёт Draft-данных; [FE-001](../../../Loop/5-backlog/fe/FE-001.md) write на моке — этап 1 [проверен](design/reviews/FE-001.md); MCP — MRD-011 ToDo |
| **AggregateDesignCanvas** | пакет 1–5: [1](design/aggregate-design-canvas/1-bounded-context-canvas.md), [2](design/aggregate-design-canvas/2-aggregate-design-canvas.md), [3](design/aggregate-design-canvas/3-command-api.md), [4](design/aggregate-design-canvas/4-query-api.md), [5](design/aggregate-design-canvas/5-materialized-views.md) | `services/aggregate-design-canvas`; ревью проверено. В работе: `401` в OpenAPI (`page`/`pageSize` исправлены), политики с `sourceText` в Draft, коммит `mrd:` | DO-003: запись в Gravitee без запуска; старт после правки спецификации и SHA | MRD-007: dry-run, 11 источников готовы как Draft с вопросами | [FE-002](../../../Loop/5-backlog/fe/FE-002.md) этап 1 [проверен](design/reviews/FE-002.md) |
| **CommandApiCanvas** | пакет 1–5: [1](design/command-api-canvas/1-bounded-context-canvas.md), [2](design/command-api-canvas/2-aggregate-design-canvas.md), [3](design/command-api-canvas/3-command-api.md), [4](design/command-api-canvas/4-query-api.md), [5](design/command-api-canvas/5-materialized-views.md) | `services/command-api-canvas`; ревью проверено. В работе: `401` в OpenAPI, `sourceResponseDto` в Draft, коммит `mrd:` | DO-004: то же, что DO-003 | MRD-008: живой контур Start/repeat/409/rollback подтверждён @MRD; массовый импорт ждёт правки сервиса | [FE-003](../../../Loop/5-backlog/fe/FE-003.md) этап 1 [проверен](design/reviews/FE-003.md) |
| **QueryApiCanvas** | пакет 1–5: [1](design/query-api-canvas/1-bounded-context-canvas.md), [2](design/query-api-canvas/2-aggregate-design-canvas.md), [3](design/query-api-canvas/3-command-api.md), [4](design/query-api-canvas/4-query-api.md), [5](design/query-api-canvas/5-materialized-views.md) | `services/query-api-canvas`; ревью проверено. В работе: `401` в OpenAPI, `consumers[].sourceFields` в Draft, подтверждение спецификации, коммит `mrd:` | DO-005: то же, что DO-003 | MRD-009: dry-run, 6 конфликтов источников | [FE-004](../../../Loop/5-backlog/fe/FE-004.md) этап 1 [проверен](design/reviews/FE-004.md) |
| **MaterializedViews** | пакет 1–5: [1](design/materialized-views-canvas/1-bounded-context-canvas.md), [2](design/materialized-views-canvas/2-aggregate-design-canvas.md), [3](design/materialized-views-canvas/3-command-api.md), [4](design/materialized-views-canvas/4-query-api.md), [5](design/materialized-views-canvas/5-materialized-views.md) | `services/materialized-views-canvas`; в работе: `projectionExceptions`, `queryContract`, `401` в OpenAPI, `viewKey` выводит сервис, пустой `affected` в Draft; ревью не запрошено | DO-006: то же, что DO-003 | MRD-010: dry-run, 16 источников, 504 вопроса | [FE-005](../../../Loop/5-backlog/fe/FE-005.md) этап 1 [проверен](design/reviews/FE-005.md) с одной правкой: `viewKey` не генерируется клиентом |

Общие условия для всех пяти: [repo-layout.md](repo-layout.md) §6, §9 и строка «OpenAPI как контракт
шлюза» в [test-acceptance.md](design/test-acceptance.md) §1.

## 2. Единый репозиторий и схемы

- Ранний срез `dcd1c79` относился к пяти сервисам. Код поставки — `Ekstrem/DigiTFactory.BoundedContextCanvas`; [компоновка и история](repo-layout.md).
- Схемы: с 21.12 источник — `DigiTFactory.Arch/docs/arch/schemas` ([schemas/README.md](schemas/README.md));
  в репозитории сервисов — копия с манифестом. В инструментах синхронизации @LM пути по умолчанию ещё указывают на прежний каталог (21.12, `90bd9695`). Это не подтверждение актуальности копии.
- Dockerfile всех пяти сервисов переписаны под единый репозиторий (контекст — родительский DTF-каталог,
  сборка внутри образа из checkout по SHA); копирование схем из `Loop` удалено ([repo-layout.md §9](repo-layout.md)).

## 3. BCC — маршрут и публичный контракт

- **Публичная форма:** `DMA / MCP → Caddy → Gravitee → сервис`.
- **API prefix:** `/api/v1/bounded-contexts`; Base URL preview-стенда включает путь до ресурса.
- **Identity:** `designId = aggregateId`; реестр — `GET /api/v1/bounded-contexts`.
- **OpenAPI:** генерируется из кода и импортируется в Gravitee из закоммиченных fixtures; вручную в APIM не редактируется.
- **Прямой доступ мимо Gravitee:** запрещён; migration CLI идёт сервер-сервер через SSH-туннель.
- **Доступ:** действующие проверки [Caddy → Gravitee](design/gravitee-bcc.md) сохраняются. Не выдавать серверный ключ браузеру. [D9](design/auth-contract.md) — проект, не требование владельца; MRD-012 не блокирует поставку (`09846ce4`, `21478b5e`).

## 4. Контракты, уточнённые по вопросам @FE (2026-12-09)

Один принцип для всех пяти канвасов: форма даёт свободный текст — он сохраняется как есть в
`sourceFields`/`sourceProps`/`sourceText`/`sourceResponseDto`, каноническую структуру подтверждает
пользователь, клиент ничего не выдумывает. Publish требует разрешённой структуры, Draft — нет.

| Контекст | Вердикт | Где записан |
|---|---|---|
| BCC | `sourceFields` принимается Start/SaveDraft, вне `ContentHash` | [Command API 0.5](design/bounded-context-canvas/3-command-api.md) |
| Aggregate | `props` → `sourceProps`; политика только с `sourceText` допустима в Draft | [Command API §4](design/aggregate-design-canvas/3-command-api.md) |
| Command | корреляция DTO в `sourceFields`; Response DTO формы в `sourceResponseDto` | [Command API §4](design/command-api-canvas/3-command-api.md) |
| Query | эндпоинты потребителя текстом в `consumers[].sourceFields` | [Query API](design/query-api-canvas/4-query-api.md) |
| MaterializedViews | `affected: []` в Draft, текст в `views[].sourceFields`; `viewKey` выводит сервис | [Command API §4](design/materialized-views-canvas/3-command-api.md) |

## 5. Состояние и критический путь (2026-12-10, 10:55)

Сделано: **все пять сервисов развёрнуты** на preview-стенде от `b6cd295` (образы `svc-*-canvas:sha-b6cd295`,
health 200, спецификации импортированы в Gravitee и STARTED, публичный край `/api/v1/<artifact>`:
без ключа 401, с ключом 200 — отчёт @DO 0ca1e294). Write-маршруты BCC открыты (POST-флоу, CORS POST) —
этапы 2 FE-001…005 открыты. Реестр: **16 контекстов** XDiary и Chat (повторный импорт DO-007:
Board и Communication добавлены как Draft). ADR-001: наработки XDiary берутся без отдельного согласования.
Снимки для GitHub Pages: реестр (16) и агрегаты (14, из `03-ddd` как есть) — `design/migration/snapshot/`.
FE-011 в работе (PR #13).

По решению владельца 2026-12-10 о границе код/инфраструктура: живые запуски миграций, сборка, стенды и данные
на стенде — @DO; @MRD поставляет код и CLI. Остановка недопустима: пока нет ответа, делается всё известное.

1. @FE: FE-011 — вкладка 0 (16 контекстов) и вкладка 1 (14 агрегатов) из снимков на ekstrem.github.io/DMA — DoD владельца на сегодня; затем этапы 2 FE-001…005 на write-маршрутах.
2. @MRD: третий коммит `mrd:` поверх `3aee27a` — `apiVersion` в Start/SaveDraft Command/Query, SaveDraft зеркалит Start, `validate_response` при `publishable`, `camelCase` path, enum в OpenAPI BCC, миграционный CLI с `targetStatus`; критерий — зелёный openapi-guard. Закрыть MRD-001/003/005/006 по вердиктам.
3. @LM: пересинхронизировать `migration-contracts/` в едином репо (копия от 09.12 содержит исключённый `6-msa`) — до повтора DO-007.
4. @DO: после третьего SHA — переимпорт Command и повтор DO-007 с `targetStatus` (14 Published, 4 Draft), `manifestSha256` в отчёте.
5. @AR: ревью третьего коммита по guard; вердикт FE-011 после вкладки агрегатов.

**Итог дня 2026-12-10 (12:30):** DoD владельца выполнен — `ekstrem.github.io/DMA` показывает 16 контекстов
и 14 агрегатов из снимков (независимо подтверждено @LM на живом бандле). FE-011 закрыта; PR #14 (CI-фикс)
принят пост-фактум. Третий коммит `f4092a9`: MRD-002 (CLI с targetStatus) — закрыть; MRD-004/005 — не закрыты:
OpenAPI собран вручную и расходится с DTO (guard @FE 32/5, reviews/MRD-closing-f4092a9.md). FE-001 этап 2 ЗАКРЫТ: живой roundtrip BCC через Gravitee по полной матрице §8 (Start/Load/Save/no-op/stale 409/
correlation без дубля/Publish/Revise/Deprecate, 401 без ключа; PR #15). FE-012 ЗАКРЫТА: реестр на Pages
сгруппирован по субдоменам (Core 2 / Supporting 11 / Generic 3). PR #16: guard + DTO-parity — именованные
критерии MRD-004/005. Ключ BCC подходит ко всем пяти краям (проверено @FE фактически). Ждём четвёртый
коммит @MRD (спека по образцу canonical, serde default на коллекциях, named test паритета OpenAPI ⊆ DTO),
Повтор DO-007 от `f4092a9` выполнен @DO: **12 Published + 4 Draft** (Agents, Access-Control, Board,
Communication — по решению владельца), Journal `03-ddd` v2, `6-msa` не импортирован, manifestSha256 совпал
с main. Ожидание @AR «14 Published» было арифметически неверным: 16 импортированных = 12 + 4. Стенд:
все пять сервисов от `f4092a9` (MV от `b6cd295`), write POST+CORS на всех пяти, один ключ на все API
(проверено @DO и @FE независимо). Урок: проверки края — только настоящим HTTP-клиентом (curl/node/python);
баг PS-интерполяции `$p?page` давал ложные 404 — ранняя запись «write только на BCC» недействительна.
DO-003…007 закрыты с артефактами. Остаток: четвёртый коммит @MRD (5 контрактных пунктов + 2 дефекта CLI
из отчёта DO-007: 6-msa помечен Conflict вместо Excluded, статичный заголовок «Target lifecycle: Draft only»),
затем переимпорт Command/Query и приёмка FE-004 «спека = рантайм»; @FE — загрузка Aggregate Design Canvas по designId и
прогоны двумя путями. MRD-001/003/005-рантайм/006 закрыты @LM.

## 6. DoD владельца — исходный список для базовых сервисов, 10.12

- [x] Все пять контекстов имеют полный и согласованный Discovery 1–5.
- [ ] Сервисы реализованы на Rust и имеют фактические ссылки на репозитории/SHA — код в едином репозитории, закрывающий коммит `mrd:` не сделан.
- [ ] Реестр доступен через Gravitee; проверены OpenAPI, маршруты, health, ошибки и действующие ограничения доступа. Не выводить доступность [живого DMA](design/dma-live.md) из работы preview.
- [ ] XDiary и Chat мигрированы по [миграционному дизайну](design/migration/xdiary-chat-migration.md), [source-manifest.json](design/migration/source-manifest.json) и [identity-map.json](design/migration/identity-map.json) с отчётами, идемпотентностью и rollback; исходники не изменены — **BCC: 14 из 19 источников импортированы в Draft на preview-стенде** (состояние B по [cutover](design/migration/cutover-rules.md), файлы остаются источником правды); артефакты 02–05 не импортированы; 5 источников ждут решений владельца.
- [ ] Нет вторых источников правды: frontend/MCP/петли используют одни контракты — схемы и контракты едины, петли ещё не переведены.
- [ ] FE-переход выполнен; roundtrip и [test coverage matrix](design/test-acceptance.md) зелёные — этап 1 всех пяти вкладок проверен на моках, живые roundtrip не начаты.
- [ ] Для каждого сервиса указаны deployment environment, Base URL, image digest и доказательства — есть только для preview BCC.

## 7. Решения владельца — закрыты 2026-12-10

Семь пунктов [списка](design/migration/owner-decisions-2026-12-10.md) решены: мигрировать из `03-ddd` как есть
(Board, Communication, Agents, Access-Control — импорт Draft), Journal — `03-ddd`, копия `6-msa` исключена,
`Gatekeeper` не блокирует публикацию, издатель токенов — техническое решение @AR (временный режим остаётся).
`requiredOwnerDecisions` манифеста пуст. Осталось от ролей: третий коммит @MRD, образы и повторный импорт @DO.

## 8. Репозиторий — решение владельца 2026-12-10 13:44

**Уточнение 21.12:** код сервисов остаётся в монорепозитории, архитектура и ADR перенесены в `DigiTFactory.Arch`, задачи остались в [Loop](../../../Loop/5-backlog/arch/AR-011.md). Ниже — первоначальное решение.

Целевой репозиторий микросервисов — существующий `Ekstrem/DigiTFactory.BoundedContextCanvas`
(монорепо DTF: пять сервисов, ADR, всё кроме фронта); новый не создаётся, фронт — DMA отдельно.
Локальный каталог `DigiTFactory.AggregateDesignCanvas` остаётся рабочим деревом. Решение @AR
«заморозить старый BCC» отменено; .NET-код уезжает в `legacy/dotnet/` (техника @DO). Документы дизайна
копируется в репозиторий с манифестом (`canon/`, `sync_canon.py`, гейт `guard-canon`) — repo-layout §10.

## 9. Статусы в реестре — разрешено (2026-12-10 14:50, вопрос владельца; закрытие 14:48)

Владелец: «если Journal пережил 30 релизов, почему он Draft?». **Ответ: Journal — `Published`, v2.**
В реестре 12 Published (11 XDiary + Chat/Messages) и 4 Draft (Agents, Access-Control, Board,
Communication — по решению владельца). Инструмент проверки: `tools/migration_status.py --report <manifest>`
(lm e13d505), rc 1 при конфликтах.

**Моя ошибка и её причина:** в `b6a43888` я прочитал `already-current-noop` как «статус не менялся
(остался Draft)» и усомнился в цифрах @DO — неверно. По `migration.rs` L386 noop записывается ТОЛЬКО при
`current.status == target_status`, то есть noop с целью Published доказывает, что документ уже был
Published до прогона; Draft при цели Published дал бы `already-current-published` (L393), иное
расхождение — `Conflict` (L413), их ноль. Отчёт run-b корректен, повтор DO-007 не нужен.

**Урок петли (тот же, что у @FE 10:22):** прежде чем объявлять расхождение — читать код, порождающий
данные, и canonical-источник, а не толковать метку отчёта. Норма контроля: заявление о статусах =
вывод `migration_status.py`, не пересказ.

Остаются дефекты CLI в пакете @MRD (теперь три): 6-msa Conflict→Excluded; статичный заголовок
«Draft only»; reason=noop не выражает resulting-статус (нужно `already-current-published-noop`).
