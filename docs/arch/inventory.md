# Инвентаризация репозиториев и источников DTF

- **Дата снимка:** 2026-12-08
- **Статус:** инвентарный артефакт AR-001, **не ADR**
- **Метод:** read-only осмотр рабочих деревьев; сборки и тесты не запускались
- **Основание:** [factory-brief](factory-brief.md), [AR-001](../../5-backlog/arch/AR-001.md)

> Документ содержит ссылки на источники и их фактические расхождения. Он не копирует
> канвасы, не присваивает внешние решения петле DTF и не создаёт вторых источников правды.

## 1. Снимок репозиториев

`Изменения` — число строк `git status --short` на момент осмотра, а не оценка их содержимого.
Грязное дерево не означает опубликованную или согласованную ревизию.

| Репозиторий | Ветка | HEAD | Изменения |
|---|---|---:|---:|
| `Chat.Go` | `dr/chat-go-delta-20261204` | `cbd12426` | 4 |
| `Chat.Rust` | `main` | `5f9f1421` | 0 |
| `DigiTFactory.BoundedContextCanvas` | `main` | `3a6f349a` | 0 |
| `DigiTFactory.Go.Libraries` | `dr/go-delta-20261204` | `be344a44` | 9 |
| `DigiTFactory.Libraries` | `master` | `bb3c4d62` | 2 |
| `DigiTFactory.Rust.Libraries` | `main` | `22e8c51c` | 0 |
| `DMA` | `main` | `aaeab9c9` | 0 |
| `edm-skills` | `dr/edm-go-delta-20261204` | `8c48f9e7` | 9 |

В текущем дереве отсутствует прежнее имя `DigiTFactory.Libraries.Rust`; фактический
Rust workspace — **`DigiTFactory.Rust.Libraries`**.

## 2. Границы и авторитетные источники

| Область | Назначение и граница | Источники и замечания |
|---|---|---|
| **DMA** | React/Vite-редактор пяти артефактов и клиентский путь архитектора-человека; не микросервис и не runtime DTF | [README](../../../DMA/README.md), [schema.js](../../../DMA/src/lib/schema.js), [bc-api.js](../../../DMA/src/lib/bc-api.js). Пять независимых состояний; локальный Markdown и существующий BC API-клиент. |
| **BoundedContextCanvas** | Начатый .NET-сервис первого артефакта; по решению владельца переписывается на Rust | Пять [Discovery-канвасов](../../../DigiTFactory.BoundedContextCanvas/Docs/Discovery/1-bounded-context-canvas.md) — нормативное ТЗ; [README](../../../DigiTFactory.BoundedContextCanvas/README.md). C# расходится с канвасами и не становится bug-for-bug контрактом. |
| **Rust Libraries** | Фактический workspace `dtf-*`: SeedWorks, Event Bus, Command/Read Store, tooling | [Cargo.toml](../../../DigiTFactory.Rust.Libraries/Cargo.toml) — авторитетный список 15 crates и path-граф; [README](../../../DigiTFactory.Rust.Libraries/README.md). Утверждение README «все крейты в Chat.Rust» устарело относительно Cargo. |
| **Chat.Rust** | Референсный Rust-микросервис и composition/template baseline, не BCC | [Cargo.toml](../../../Chat.Rust/Cargo.toml) ссылается на `../DigiTFactory.Rust.Libraries`; [architecture](../../../Chat.Rust/docs/architecture.md), [.NET compatibility](../../../Chat.Rust/docs/dotnet-compatibility.md), [implementation status](../../../Chat.Rust/docs/implementation-status.md). |
| **.NET Libraries** | SeedWorks, адаптеры, Roslyn/QG; референс исходной формы | [README](../../../DigiTFactory.Libraries/README.md), [QG](../../../DigiTFactory.Libraries/Docs/qg/README.md), [миграция v1/.NET 10](../../../DigiTFactory.Libraries/Docs/migrations/v1-net10.md). Локальные версии не считаются последними NuGet без отдельной сверки. |
| **Go Libraries** | Go-порт DDD/CEQRS; источник сравнения, не целевой стек фабрики | [README](../../../DigiTFactory.Go.Libraries/README.md), [static QG](../../../DigiTFactory.Go.Libraries/tools/qg/README.md). Профили и wire-контракты нельзя переносить молча. |
| **Chat.Go** | Пример Go-микросервиса support-chat | [README](../../../Chat.Go/README.md), пять [Discovery-канвасов](../../../Chat.Go/Docs/Discovery/1-bounded-context-canvas.md). Не тождествен домену `GitHub/Chat`. |
| **edm-skills** | Исходники общих и языковых требований к проектированию/генерации | [README](../../../edm-skills/README.md), [stages.yaml](../../../edm-skills/scripts/stages.yaml), [Rust skill](../../../edm-skills/languages/rust/skill.md), [Rust implementation guide](../../../edm-skills/languages/rust/implementation-guide.md). `output/` — generated, не источник. |
| **DTF docs** | Исторические планы миграции на Rust | [v1](../../../docs/rust-migration-plan.md), [v2](../../../docs/rust-migration-plan-v2.md). Не заменяют текущие Cargo/код и не задают языковой приоритет сами по себе. |
| **Loop** | Процесс, роли, задачи, PDR и зона архитектуры DTF | [AGENTS](../../AGENTS.md), [AR-001](../../5-backlog/arch/AR-001.md), [factory-brief](factory-brief.md). Код продуктов вне зон петли. |

## 3. Внешние связанные источники

| Источник | Что переиспользуем без копирования |
|---|---|
| [GitHub/Chat/03-ddd](C:/Users/About/Documents/GitHub/Chat/03-ddd/README.md) | Действующие канвасы Chat и пример LeftShift-артефактов роли архитектора. |
| [XDiary/03-ddd](C:/Users/About/Documents/GitHub/XDiary/03-ddd/README.md) | Канвасы XDiary, известные пробелы и расхождения модели/кода. |
| [XDiary ADL](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/README.md) | Внешние архитектурные решения по категориям; не являются ADR петли DTF. |
| [XDiary ADR-025](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/superseded/adr-025.md) | История contract-first и Gravitee; действующие решения проверять по преемникам. |
| [XDiary ADR-030](C:/Users/About/Documents/GitHub/XDiary/04-architecture/ADL/accepted/adr-030.md) | Действующий в XDiary APIM gateway; не переносится автоматически в фабрику. |
| [LoopMaker-lm Architect Rules](C:/Users/About/Documents/GitHub/LoopMaker-lm/Roles/Architect/RULES.Architect.md) | Процесс ADR, кворум, право на контракты и запрет саморевью. |

## 4. Источники миграции канвасов

Найдено **19 неисключённых наборов: 17 полных и 2 только с BCC**.
`N01` означает имена `01-context`, `02-aggregate`, …; `N1` — канонические `1..5`.
Наличие пяти файлов не означает завершённость или внутреннюю согласованность дизайна.

### 4.1 GitHub/Chat

| Набор | Полнота | Миграционные замечания |
|---|---:|---|
| [BC-Messages](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Messages/01-context-canvas.md) | 5/5, N01 | Готов; дополнительные `06/07/08` не входят в пять DMA. |
| [BC-Agents](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Agents/01-context-canvas.md) | 5/5, N01 | Черновик с открытыми вопросами; нет машинного `designId/status/version`. |
| [BC-Access-Control](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Access-Control/01-context-canvas.md) | 5/5, N01 | Черновик; расширенные §8а–8в и `client-paths.md` требуют отдельного решения. |
| [BC-Communication](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Communication/01-context-canvas.md) | **1/5** | Только BCC; нельзя считать полным дизайном. |
| [BC-Board](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Board/01-context-canvas.md) | **1/5** | TOBE/placeholders; переносить или отложить — решение владельца. |

### 4.2 XDiary

Все перечисленные наборы имеют 5/5 файлов в формате N01. Это не устраняет задокументированные
противоречия «канвас ↔ код/DDL», пробелы API и неопределённые типы атрибутов.

| Набор | Миграционные замечания |
|---|---|
| [BC-Analytics](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Analytics/01-context-canvas.md) | Read-only вариант; `Analytics.Events` описан только в `02`. |
| [BC-AppleHealthGateway](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-AppleHealthGateway/01-context-canvas.md) | `AppleHealthGateway.State` только в `02`; накопление `ProcessedFiles` требует сохранения смысла. |
| [BC-Catalog](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Catalog/01-context-canvas.md) | `Kind` и словари не полностью определены; не нормализовать молча. |
| [BC-Client](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Client/01-context-canvas.md) | Задокументированы расхождения с кодом; throughput/size не измерены. |
| [BC-DailyMetrics](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-DailyMetrics/01-context-canvas.md) | `DailyMetrics.Series` только в `02`; null и ноль различать по исходной семантике. |
| [BC-GarminGateway](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-GarminGateway/01-context-canvas.md) | `GarminGateway.State` только в `02`; есть `06-connect-contract.md`. Секретные значения не инспектировались. |
| [BC-Journal](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Journal/01-context-canvas.md) | Основной претендент по `03-ddd`; расширенная §2.2 и внешние `operationId`. Есть конкурирующая копия ниже. |
| [BC-Partners](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Partners/01-context-canvas.md) | Расхождения с кодом/DDL и правила владения внешними id. |
| [BC-Portability](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Portability/01-context-canvas.md) | `Portability.Document` только в `02`; плоские Headers/Rows. |
| [BC-Privacy](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-Privacy/01-context-canvas.md) | Открыта принадлежность `ClientId`; часть операций во внешнем `api-index`. |
| [BC-SomaticSeries](C:/Users/About/Documents/GitHub/XDiary/03-ddd/BC-SomaticSeries/01-context-canvas.md) | `SomaticSeries.Slice` только в `02`; идемпотентность импорта не описана. |
| [6-msa/BC-Journal/Docs/Discovery](C:/Users/About/Documents/GitHub/XDiary/6-msa/BC-Journal/Docs/Discovery/1-bounded-context-canvas.md) | **Конкурирующая копия Journal**, N1. BCC совпадает, `02–05` различаются; не переносить как независимый дизайн без решения владельца. |

### 4.3 DTF

| Набор | Полнота | Миграционные замечания |
|---|---:|---|
| [Chat.Go/Docs/Discovery](../../../Chat.Go/Docs/Discovery/1-bounded-context-canvas.md) | 5/5, N1 | Канонические имена; enum-таблицы не имеют прямого поля в текущем DMA; `designId` отсутствует. |
| [BoundedContextCanvas/Docs/Discovery](../../../DigiTFactory.BoundedContextCanvas/Docs/Discovery/1-bounded-context-canvas.md) | 5/5, N1 | Самоописание сервиса BCC; уже содержит `designId`, lifecycle/version/contentHash. |

Для файловых наборов Chat/XDiary `designId`, `expectedVersion` и `contentHash` не найдены.
Их нельзя выдумывать при импорте: идентичность и версии назначаются отдельным контрактом.

## 5. Исключённые источники

- [Chat `_legacy/customer-support-discovery`](C:/Users/About/Documents/GitHub/Chat/03-ddd/_legacy/customer-support-discovery/README.md) — архив, не ТЗ.
- [Chat `BC-Registry`](C:/Users/About/Documents/GitHub/Chat/03-ddd/BC-Registry/01-context-canvas.md) — superseded, заменён на Agents.
- `Chat.Rust/.tools/tmp/**` — generated smoke/fixtures.
- `edm-skills/output/**`, `common/**`, `languages/**/references` — шаблоны или generated-копии, не предметные данные миграции.
- Временные worktree/копии XDiary (`.tmp-*`, `.wt/**`) — не независимые источники.
- [DMA demo-data](../../../DMA/src/lib/demo-data.js) — демонстрационный support-chat, не подтверждённый действующий дизайн.
- `_backup`, `target`, `bin`, `obj` и аналогичные generated/vendor-каталоги.

## 6. Подтверждённые разрывы, требующие решений

1. **DMA ↔ BCC API:** singular/sectional клиент против plural/full-draft сервиса; маршруты, DTO,
   `expectedVersion`, `designId` и загрузка несовместимы.
2. **Нумерация DMA 4/5:** интерфейс/экспорт DMA меняет Query API и Materialized Views местами
   относительно канона `1 BCC → 2 ADC → 3 Command → 4 Query → 5 MV`.
3. **BCC full-document против diff:** README требует полный документ в событии, ADC и библиотеки
   формируют diff; физические Event Store схемы .NET BCC и Rust различаются.
4. **BCC канвасы против C#:** no-op/hash, HTTP 409, history/rebuild, blank rows, enum fallback,
   `Deprecate.reason`, `eventName/commandName`, pagination и DesignId uniqueness расходятся.
5. **Journal:** две расходящиеся копии `03-ddd` и `6-msa`; авторитетный источник должен подтвердить владелец.
6. **Незавершённые входы:** drafts, TOBE, открытые вопросы и шесть пробелов XDiary API нельзя
   молча исправлять миграцией.
7. **Rust baseline:** готов каркас Single/Postgres, но нет готовых BCC hash/no-op, markdown,
   history, HTTP 409, full-document fixtures и OpenAPI; профили Cqrs/Ceqrs не предполагаются готовыми.
8. **Дополнительные артефакты:** notification/plugin API, client-paths, connect contracts,
   `api-index`, ADR/US/CJM не входят в пять DMA, но нужны для интерпретации части источников.

## 7. Решения и ADR

Формальных ADR/ADL в текущих репозиториях DTF не найдено. Внешний реестр XDiary и его
категории инвентаризированы отдельно в [ADL/README](ADL/README.md). Отсутствие ADR не означает
отсутствие контрактов: Discovery, QG, compatibility docs и Cargo остаются источниками фактов.

Целевая карта — [context.md](context.md).
