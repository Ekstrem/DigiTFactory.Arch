# Расположение микросервисов Вехи 1 — единый репозиторий

- **Статус:** решение владельца 2026-12-09 (единый репозиторий) и 2026-12-10 (целевой репозиторий — существующий
  `Ekstrem/DigiTFactory.BoundedContextCanvas`); техническая компоновка — @AR
- **Область:** MRD-001, 003–006; DO-002…008; PRD-001

## 1. Решение владельца

Пять исходных сервисов канвасов — BCC, AggregateDesign, CommandApi, QueryApi, MaterializedViews — живут в одном репозитории. Это состав базовой поставки, а не предел [Вехи 1](roadmap.md#2-веха-1--рабочие-сервисы-артефактов-dma). Для [IntegrationEventsCanvas](service-registry.md#integrationeventscanvas) предусмотрена отдельная реализация; наличие каталога, сборки и выкладки пока не подтверждено.

Архитектура и ADR с 21.12 хранятся в `DigiTFactory.Arch/docs/arch/`, карточки остаются в [Loop](../../../Loop/5-backlog/arch/AR-011.md), фронт — в DMA. Старые пути в отчётах о переносе ниже относятся к указанным версиям.

**Целевой репозиторий (решение владельца 2026-12-10 13:44, через @LM 0bf994e5):** существующий
`Ekstrem/DigiTFactory.BoundedContextCanvas`; **новый репозиторий не создаётся**. Локальный каталог
`DigiTFactory.AggregateDesignCanvas` (физически `ADC__x`, junction) — рабочее дерево этого репозитория.
Имя каталога локальное; документы каноническое имя репозитория — `DigiTFactory.BoundedContextCanvas`.

Это отменяет решение @AR от 2026-12-09 «старый BCC-репозиторий заморозить с указателем»: старого
отдельного репозитория больше нет. Что с прежним содержимым:

1. Rust-код, `Docs/Discovery`, `Docs/Design`, `migration/` — уже в `services/<name>/`, это целевое состояние.
2. Прежний .NET-код BCC и его история переезжают в `legacy/dotnet/` внутри того же репозитория
   (источник поведения, не runtime — KB 12-09); не удаляются.
3. `Docs/Discovery` на корне прежнего BCC — источник миграции (source-manifest), остаётся на месте.
4. Перенос выполнен @DO 2026-12-10 (dda65672): .NET → `legacy/dotnet/` одним коммитом с историей, история
   единого репо слита (`--allow-unrelated-histories`), push `main` = `ff0d2e8`, CI на GitHub зелёный
   (matrix ×5 + guard-canon, run 48531196638) — DO-008 «CI зелёный на push» закрыт.

**Норма переноса (AGENTS §5, решение владельца 2026-12-10):** удалённый `main` — источник правды кода
сервисов; рабочее дерево `ADC__x` (junction `DigiTFactory.AggregateDesignCanvas`) без push-прав.
Исполнитель коммитит локально и передаёт @DO строку `SHA → репозиторий`; @DO делает fetch/merge/push и
отвечает `pushed: <SHA>` + `git log --format='%H %P' -3 origin/main` — это доказательство (частный
репозиторий извне не виден). **SHA без ответа `pushed` считается неперенесённым.**
Синхронизация документов дизайна: `sync_canon.py`/`sync_schemas.py` пишут в рабочее дерево — после `--seed` в Loop
@DO прогоняет `--pull` в рабочем дереве и push, иначе `canon/` в remote разъедется с Loop.

**Инцидент безопасности 2026-12-10 (lm-sec-1):** PAT владельца оказался открытым текстом в `remote.origin.url`
рабочего дерева (настроен с токеном в URL вместо `extraheader`) и попал в историю сессии агента. Меры:
токен удалён из URL (remote чистый, `fetch` без токена корректно отклоняется), отслеживаемых файлов с токеном
нет, в чат значение не попало. **Отзыв и перевыпуск PAT — только владелец (@EX), запрос передан.**
Правила: (1) PAT в remote URL запрещён — только `http.extraheader` или credential helper (ранбук @DO);
(2) ролям без push-прав токен не нужен: приёмка по `origin/main` идёт после того, как @DO сделал `fetch`
в рабочее дерево сам, либо по его доказательству `pushed: <SHA>` + `git log`; (3) `check_secrets.py`
проверяет `.git/config` рабочих деревьев по шаблонам `ghp_`/`github_pat_`. Приёмка по `origin/main` (§2d
reviews/MRD-closing-f4092a9) сохраняется — реализация через собственный fetch с PAT отменена.

**Одноразовая синхронизация снимка реестра (решение @AR 2026-12-10, b7a77f67; подтверждено @LM 94572d8e):**
`docs/arch/design/migration/snapshot/bcc-registry.snapshot.json` — зона @AR, но данные приходят со стенда,
куда у @AR доступа нет (lm-sec-1). Поэтому @DO выполняет одноразовое действие §5: GET списка + GET /{id}
для всех документов HTTP-клиентом с `extraheader` (ключ и адрес в файл не попадают), форма
`{fetchedAt, count, items[]}` + `project` (из `migration.sourceRef.repository`), `subdomain: null`,
`verification: null` (ADR-002 — ничего не подставлять), поле `stale` удаляется; кладёт файл в зону @AR
через свою ветку с префиксом `do:`. Повтор — при каждом изменении статусов в реестре. Потребители:
`npm run snapshot` @FE (обязан показывать `stale` как метку «снимок устарел», не переносить молча),
Pages, canon/ (sync_canon).

## 2. Компоновка (решение @AR)

```text
DigiTFactory.AggregateDesignCanvas/
  README.md                  общее описание, порядок сборки и проверки
  schemas/                   синхронизированная копия канонических схем (§4)
  services/
    bounded-context-canvas/  Rust-реализация BCC (переносится из DigiTFactory.BoundedContextCanvas)
    aggregate-design-canvas/
    command-api-canvas/
    query-api-canvas/
    materialized-views-canvas/
```

Каждый сервис переносится целиком и сохраняет самостоятельность:

- свой `Cargo.toml` workspace и `Cargo.lock` — гейты запускаются с `--locked`, объединять пять
  lock-файлов в один workspace не нужно;
- свои `crates/`, `Dockerfile`, `docker-compose.single.yml`, `Docs/Design`, `Docs/Discovery`, `migration/`;
- свои команды `fmt / clippy / build / test / PostgreSQL suites` и свой `test-coverage.md`.

Общего umbrella-workspace нет: он заставил бы согласовать версии зависимостей пяти сервисов
и обесценил бы уже полученные доказательства.

Не попадают в репозиторий: `target/`, `.tools/` (локальный toolchain и registry), `.npm-cache/`,
секреты, `test-results/` с временными логами можно держать только как приложенные доказательства.

## 3. Что меняется при переносе

| Что | Сейчас | После переноса |
|---|---|---|
| Зависимости `dtf-*` | `../DigiTFactory.Rust.Libraries/crates/…` | `../../../DigiTFactory.Rust.Libraries/crates/…` |
| Ссылки на канонические схемы Loop | `include_str!("../../../../Loop/docs/arch/schemas/…")` | `include_str!("../../../../schemas/…")` — копия внутри репозитория (§4) |
| Контекст сборки образа | родительский DTF-каталог: `COPY DigiTFactory.<Service>/`, `WORKDIR /src/DigiTFactory.<Service>` | тот же родительский DTF-каталог: `COPY DigiTFactory.AggregateDesignCanvas`, `WORKDIR /src/DigiTFactory.AggregateDesignCanvas/services/<имя-сервиса>`, бинарник из `services/<имя-сервиса>/target/release/` (переписывает `unify-services.ps1`) |
| Ветки | `role/mrd-dtf-<задача>` в каждом каталоге | те же ветки в едином репозитории |
| Discovery-канвасы BCC as-is | `DigiTFactory.BoundedContextCanvas/Docs/Discovery` | переносятся в `services/bounded-context-canvas/Docs/Discovery` до архивации старого репозитория |

## 4. Канонические схемы — копия с контролем расхождения

Сервисы не должны читать схемы через границу репозитория при сборке из чистого клона. Копировать схемы руками нельзя — появится второй источник правды. Поэтому:

1. Источник у @AR: `DigiTFactory.Arch/docs/arch/schemas/*` (`.schema.json`, `examples/`).
2. В репозитории лежит синхронизированная копия `schemas/` с манифестом `schemas/.sources.json`
   (sha256 каждого файла) — тот же приём, что и для инструментов `tools/` из LoopMaker.
3. Тест каждого сервиса включает схему из `schemas/`, не из Loop.
4. Гейт `guard-schemas`: копия совпадает с источником по sha256; расхождение — красный.
   Так же, как `guard-tools`.

## 5. Сборка из чистого клона

Оба внешних зависимости должны быть явными:

- **Библиотеки `dtf-*`.** Пока зависимость идёт по пути, хост сборки обязан иметь рядом
  `DigiTFactory.Rust.Libraries` того же уровня каталогов; это записывается в `README.md`
  репозитория и в ранбук @DO. Постоянное решение — публикация библиотек в registry; вопрос @PRD/@LM.
- **Схемы.** Внутри репозитория (§4), внешних путей нет; строки `COPY Loop/docs/arch/schemas`
  в Dockerfile Query и MV устарели и удаляются.
- **Контекст сборки.** Родительский DTF-каталог должен содержать только эти два репозитория
  (плюс `.dockerignore`), иначе в демон уйдёт всё содержимое рабочего каталога.

## 6. Условия закрытия задач

| Задача | Условие |
|---|---|
| MRD-001, 003, 004, 005 | SHA коммита `mrd:` в едином репозитории, указанный в `## Результат`; вердикты ревью — [reviews/MRD-001-003-004-005.md](design/reviews/MRD-001-003-004-005.md) |
| MRD-006 | то же после завершения сервиса и учёта `projectionExceptions` / `queryContract` |
| DO-002…005 | образ построен от SHA этого коммита; digest, immutable-поставка и rollback по digest |

Коммит в старом репозитории BCC — промежуточное доказательство, закрывающим считается SHA
единого репозитория.

## 7. Последствия для документов @AR

Ссылки в `docs/arch` на `DigiTFactory.BoundedContextCanvas/…` после переноса нужно перевести
на новые пути. @MRD сообщает финальные пути и SHA, @AR исправляет ссылки проверкой битых ссылок.
Зона @MRD в AGENTS §1 (`../DigiTFactory.BoundedContextCanvas/`) подлежит замене на единый
репозиторий — правит @LM.

## 8. Проверка первого коммита единого репозитория — `f261946` (механика @LM, 2026-12-09)

| Что | Результат |
|---|---|
| `schemas/` — копия канонических схем | **Совпадает с источником побайтово**: 11 файлов равны `Loop/docs/arch/schemas` (main `3b737e2`), манифест `.sources.json` актуален, `tools/sync_schemas.py --check` → rc 0 |
| `services/<name>/` для всех пяти | на месте; у каждого свои `Cargo.toml`, `Cargo.lock`, `Dockerfile`, compose, `Docs`, `migration` |
| Пути в `services/` | `dtf-*` → `../../../DigiTFactory.Rust.Libraries/crates/…`, `include_str!` → `schemas/`; ссылок на `Loop/` в коде сервисов не осталось, кроме migration-тестов и документов |
| `target/`, `.tools/` | не в git |
| **Дубликат в корне** | **Требует удаления.** В корне репозитория закоммичена прежняя корневая копия сервиса AggregateDesignCanvas: `crates/` (43 файла), `Cargo.toml`, `Cargo.lock`, `Dockerfile`, `docker-compose.single.yml`, `Docs/`, `migration/` (40 файлов), `.cargo/config.toml`. Это вторая копия `services/aggregate-design-canvas/` со старыми путями (`../DigiTFactory.Rust.Libraries`, `include_str!("../../../../Loop/…")`), которая не соберётся из чистого клона. В корне должны остаться только `README.md`, `.gitignore`, `schemas/`, `services/`, `tools/`, `.github/` |
| Логи доказательств | `test-results/` под `Docs/Design` попали в `.gitignore`; `test-coverage.md` ссылается на эти файлы — в чистом клоне ссылки битые. Логи либо приложить как доказательства, либо убрать ссылки |

`f261946` — коммит `lm:` («механика за @MRD»), закрывающим для задач считается последующий
коммит `mrd:` поверх него (§6).

**Дубликат в корне удалён** — `e82c646` (`lm:`): 487 отслеживаемых файлов, вне `services/`,
`schemas/`, `tools/`, `.github/`, `README.md`, `.gitignore` — ноль; повторная проверка @AR:
все пять сервисов на месте (106 / 92 / 82 / 91 / 100 файлов), `schemas/` по-прежнему совпадает
с манифестом. Остаётся за @MRD: `cargo test`, правки спецификаций (`401`, `page`, `pageSize`),
согласование `test-coverage.md` с логами, коммит `mrd:` поверх `e82c646`.

## 9. Dockerfile — уточнение по `unify-services.ps1` (2026-12-09, после 7e969525)

При проверке `e82c646` все пять `services/<name>/Dockerfile` были ещё от прежних каталогов
(`COPY DigiTFactory.<Service>/`). Скрипт @MRD (unify-services.ps1 в .tools/ репозитория, строки 49–54; в git не входит) переписывает
их под единый репозиторий: контекст остаётся родительским DTF-каталогом, `COPY DigiTFactory.AggregateDesignCanvas`,
`WORKDIR /src/DigiTFactory.AggregateDesignCanvas/services/<name>`, бинарник из `services/<name>/target/release/`.
Сборка идёт внутри образа из checkout по SHA — воспроизводимо и без toolchain на хосте.

**Это и есть целевая модель; моё временное решение «runtime-стадия с бинарником с хоста» отменяется.**
Остаётся за @MRD в том же коммите:

1. Удалить из Dockerfile Query и MV `COPY Loop/docs/arch/schemas ./Loop/docs/arch/schemas` — схемы
   включаются из `schemas/` внутри репозитория, на хосте сборки каталога `Loop` может не быть.
2. На хосте сборки (@DO) — чистый DTF-каталог из двух репозиториев и `.dockerignore`, чтобы контекст
   был минимальным.

До коммита `mrd:` собирать образы по текущим Dockerfile нельзя.

## 10. Документы дизайна ADR/design в репозитории — копия с манифестом (решение @AR 2026-12-10)

Источник после переноса 21.12 — `DigiTFactory.Arch/docs/arch/` (schemas, design, ADR). В репозиторий сервисов кладётся
синхронизированная копия по образцу `schemas/` (§4):

```text
DigiTFactory.BoundedContextCanvas/
  schemas/        .sources.json        — уже есть (sync_schemas.py --check)
  migration-contracts/  .sources.json  — уже есть (source-manifest, identity-map)
  canon/          .sources.json        — НОВО: docs/arch/design/**, ADR-001*, reviews/*.md
```

Один инструмент `tools/sync_canon.py --seed --names <path>` / `--check` (расширение `sync_schemas.py`
на три каталога), гейт `guard-schemas` расширяется до `guard-canon`. Копия читается сервисами и CI,
исходники правятся в DigiTFactory.Arch; расхождение sha256 — красный. История инструмента — LM-005. Сам перенос документов не подтверждает перенастройку инструментов синхронизации.
