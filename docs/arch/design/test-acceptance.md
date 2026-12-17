# Общая test coverage matrix для сервисов артефактов DTF

- **Статус:** норматив приёмки по решению владельца 2026-12-08
- **Область:** все сервисы артефактов DMA, их проекции, миграция и FE-переход
- **Дополнение BCC:** [0-test-acceptance.md](bounded-context-canvas/0-test-acceptance.md)

> Приёмка по `cargo test`/`npm test` без матрицы `requirement → named test → actual result`
> недопустима. Для каждого обязательного сценария нужны happy path и negative path.

## 1. Обязательные контуры доказательства

| Контур | Что должно быть доказано |
|---|---|
| Domain unit | Каждый инвариант, каждая операция, каждый запрещённый переход, no-op, unknown enum/type/source |
| Application contract | Durable completion/error, correlation retry, ExpectedVersion/resulting version, handler не собирает candidate |
| HTTP/OpenAPI | Каждый route happy + negative + malformed; exact DTO/status; OpenAPI drift |
| OpenAPI сервиса как контракт шлюза | Спецификация, сгенерированная из кода, совпадает с runtime: `page ≥ 1`, `1 ≤ pageSize ≤ 100` в параметрах запроса, `X-Correlation-Id` в командах и ответах, `401` у каждой business-операции; недопустимое значение отклоняется и в спеке, и в runtime. Импорт в Gravitee — только из этой спецификации. Имена path-параметров — `camelCase` (`designId`, `aggregateKey`, `apiVersion`, `viewKey`), единые для всех пяти сервисов; Start и SaveDraft одного сервиса симметричны по необязательным полям Draft |
| InMemory lifecycle | Команды и queries через production wiring; durable → projections → read |
| PostgreSQL integration | Clean DB, replay, concurrency, rollback, JSONB, history, Rebuild |
| Migration integration | N01/N1, полные/неполные/конфликтные входы, идемпотентность, отчёт, rollback |
| Guard клиент ↔ OpenAPI | Именованный тест `src/__tests__/openapi-guard.test.js` в DMA сверяет клиент с fixtures `services/*/crates/*` единого репозитория: маршруты, required-поля, имена path-параметров, enum, симметрия Start/SaveDraft. Зелёный guard на коммите `mrd:` — объективный критерий для ревью MRD-004/005; каждое падение — пункт вердикта @AR (решение @AR 2026-12-10, 54d0ce87) |
| Коллекции Draft | Отсутствие коллекции в запросе эквивалентно пустой: DTO держит `#[serde(default)]` на полях-`Vec` (endpoints, busEvents, requestDtos и аналоги); canonical-схема не требует их в Start/SaveDraft; Publish требует полноты. Паритет OpenAPI ⊆ DTO проверяется named test `@FE openapi-dto-parity` (решение @AR 2026-12-10, 1a8776d3) |
| Машинный канал вывода | Флаг `--json` обязывает stdout быть чистым JSON: `json.loads(stdout)` целиком, без текста до/после. Человекочитаемые итоги — в stderr или в поле внутри JSON (например, `summary`). Критерий — строгая проверка в тесте + негативный контроль (текст в stdout при `--json` → падение). Случай 2026-12-10: registry_summary.py печатал итог в stdout после JSON; ревью @AR проверило состав rows, но не парсимость канала — найдено @FE |
| Критерий с двумя сторонами слеп к согласованно неверным | Сверка «спека ↔ DTO» (или любых двух сторон между собой) не проверяет документы дизайна — нужна третья сторона: отдельный критерий «X = документы дизайна». Двунаправленный контроль обязан включать НЕКАНОНИЧЕСКИЙ случай (известный дефект), иначе «зелёный» может одобрять обход рантайма. Случай 2026-12-10: parity 47/47 на c97b4c4 при пункте 1, сделанном наоборот; закрыто canon-dto-optional-collections (54/54) |
| Слепая зона «гейт зелёный ≠ работает» | Любой гейт/критерий/тест принимается только с негативным контролем (доказательство, что он краснеет на настоящем дефекте); для UI — regression-тест на то, что реально рисуется (карточки из listSnapshot, а не сырые документы). За 2026-12-10 три случая: check_secrets (пути с `..` на Windows), guard (нормализация пути), группировка реестра (тесты по документам, UI по карточкам) |
| Дрейф модели | После реализации каждый `Published`-документ получает `verification` (`consistent`/`drift`/`unverifiable` + `serviceSha` + `evidence`) из named tests/паритета/guard/CI; заполнение человеком запрещено; `Published` без `verification` = непроверенный (ADR-002) |
| Имя поля версии | [ADR-005](ADR-005-semantic-versioning.md) заменил решение о полях документа от 10.12: `apiVersion` — версия API, `modelEdition` — редакция модели, `revision` — счётчик документа для CAS, `expectedRevision` — ожидаемая ревизия. Не подменять их EDM `Version` или `version` результата операции. Start и SaveDraft содержат только клиентские поля по схеме соответствующей команды. |
| State machine contract | Каждое `state × command`: разрешено/отклонено/409, side effects и отсутствие событий при ✗ |
| FE/Gravitee | Тот же контракт через APIM, без direct access, ошибки и correlation без подмены |

## 2. Общая state machine для authoring-документов

Обозначения: `✓` разрешено, `✗` доменная ошибка, `409` version conflict.
Для каждой `✗` проверяются: нет события, нет изменения состояния, нет новой строки history.

| State | Start | Save | Publish | Revise | Deprecate |
|---|---|---|---|---|---|
| **New** | ✓ | ✗/404 | ✗/404 | ✗/404 | ✗/404 |
| **Draft** | duplicate → 409 | ✓ / no-op | ✓ только publishable | ✗ | ✓ |
| **Published** | duplicate → 409 | ✗ | ✗ | ✓ | ✓ |
| **Deprecated** | duplicate → 409 | ✗ | ✗ | ✗ | ✗ |

Обязательные сценарии:

1. Каждый разрешённый переход имеет корректные `fromState`, `toState`, resulting version,
   полный authoring payload и MV-эффекты.
2. Каждый запрещённый переход не меняет состояние, Event Store, MV или history.
3. Параллельные команды, меняющие ревизию, с одним `expectedRevision`: ровно одна успешна, вторая → 409.
4. `expectedRevision` проверяется до no-op; stale no-op → 409. Только аннотации — проверять `sourceFieldsHash` и чтение результата, не рост счётчика.
5. `Deprecated` терминален: Revise запрещён, новая версия создаётся отдельным документом.
6. Durable failure не даёт 200 и не запускает committed projection.

## 3. Матрица по контекстам

### 3.1 BoundedContextCanvas

Норматив полного набора: [0-test-acceptance.md](bounded-context-canvas/0-test-acceptance.md).
Обязательны: `designId = aggregateId`, Start/full-draft, `expectedRevision`, `ContentHash`,
Publication, Deprecate.Reason, `bc_canvases`, `bc_canvas_history`, Markdown и registry.

### 3.2 AggregateDesignCanvas

| Область | Обязательные happy и negative tests |
|---|---|
| `designId + aggregateKey` | Несколько агрегатов одного дизайна; duplicate → 409; изменение ключа без миграции запрещено |
| Root/VO | Ровно один Root; неизвестные атрибуты/типы не заменяются defaults; `props` остаётся unresolved |
| Policies | Policy только с `sourceText` проходит Start/SaveDraft (Draft); Publish с неразрешённой policy → 400; дублирование текста в `condition` и `action` не требуется схемой |
| Commands | Name/inputVo/description/InitialState; ссылка на несуществующую VO/state → 400 |
| Events | Name/changedVo/when; changedVo не объявлен → 400; отсутствие события требует явной причины |
| State machine | Нет initial state, unreachable state, duplicate terminal, from/command/to неизвестны → 400 |
| Публикация | Нет description/Root/commands/valid state machine/events или причины → 400 |
| MV/history | Несколько `aggregateKey` в одном `designId`, duplicate/stale/no-op и Rebuild совпадают |

### 3.3 CommandApiCanvas

| Область | Обязательные happy и negative tests |
|---|---|
| `designId + apiVersion` | Несколько версий; duplicate → 409; новая major отдельным документом |
| Endpoint | Только POST; PUT/DELETE → 400; duplicate `method+uri` → 400 |
| Handled Command | Отсутствует mapping/InitialState/RequestDto → 400; несуществующая команда/state → 400 |
| Bus Events | Event/command/source обязательны; HTTP endpoint не создаётся |
| Request DTO | Плоские camelCase поля; unknown type/source/correlation → 400; `sourceFields` не выдаётся за типы |
| Operation Response | `aggregateId/version/result/reasons/isSuccess`; неполный DTO → 400 |
| Response DTO unresolved | Draft только с `sourceResponseDto` проходит Start/SaveDraft; Publish без разрешённого `responseDto` → 400; DTO-level `voCorrelation` в `requestDtos[].sourceFields` допустим в Draft |
| OpenAPI | `info.version = apiVersion`; Draft preview ≠ Published production; drift красный |
| MV/history | Все authoring events full document; duplicate/stale/no-op и Rebuild совпадают |

### 3.4 QueryApiCanvas

| Область | Обязательные happy и negative tests |
|---|---|
| `designId + apiVersion` | Несколько версий; duplicate → 409; новая major отдельным документом |
| Query Endpoint | Только GET; POST/PUT/DELETE → 400; duplicate `method+uri` → 400 |
| Consumer | Нет Consumer/Purpose/MV Source → 400; endpoint не обращается к Domain/Event Store. Draft с `consumers[].endpoints: []` и `sourceFields` проходит Start/SaveDraft; Publish без разрешённых `endpoints[]` у потребителя → 400 |
| Response fields | Нет `sourceColumn` и `computedExpression` → 400; неизвестная колонка → 400 |
| Список | `items[] + total`; total ≠ rows.Count страницы; пустой список 200 ≠ 404 |
| Pagination | page < 1 и pageSize < 1/>100 → 400; сортировка без индекса → 400 |
| OpenAPI | `info.version = apiVersion`; Draft preview ≠ Published production |
| MV/history | Все authoring events full document; duplicate/stale/no-op и Rebuild совпадают |

### 3.5 MaterializedViewsCanvas

| Область | Обязательные happy и negative tests |
|---|---|
| `designId + viewKey` | Несколько Views; duplicate viewKey/tableName → 409 |
| ViewDefinition | Нет tableName/type/queryApi/readModelClass → 400; unknown ViewType → 400 |
| Колонки | Нет dbType/source/queryDto → 400; неизвестный DbType/Source → 400 |
| Projection Rules | Нет Event/Action/Affected → 400; unknown Action → 400; событие без правила допускается только с `projectionExceptions {event,reason}`, иначе 400 |
| Query scope | `queryApi` свободной строкой не доказывает индексы. Draft без `queryContract` проходит Start/SaveDraft; Publish без `queryContract` → 400; миграция `queryContract` не выдумывает — legacy-дизайны остаются Draft до заполнения человеком |
| Индексы | Каждый filter/sort покрыт `indexDefinitions`; отсутствие нужного индекса или неизвестная колонка → 400 |
| Неразобранный текст View | Draft: правило с `affected: []` и текстом в `views[].sourceFields` проходит Start/SaveDraft; Publish с пустым `affected` → 400; неполная строка колонки — только в `sourceFields` |
| viewKey | Start/SaveDraft без `viewKey` → сервис выводит slug из `tableName` и возвращает его; невыводимый ключ → 400; попытка изменить `viewKey` после Start → 409 |
| Identity index | Draft без PK/UNIQUE-индекса проходит Start/SaveDraft; Publish без `PrimaryKey`/`Unique` в `indexDefinitions` → 400; миграция преобразует только записи с явным префиксом `PK:`/`UNIQUE:`, прочие остаются текстом без defaults |
| Timestamps | Только event/persisted timestamp; `now()`/replay wall-clock запрещены |
| Rebuild | `incremental == clean Rebuild` для текущей MV и append-only history, duplicate/stale/no-op |

## 4. Миграция данных — общие сценарии для всех контекстов

| Сценарий | Обязательное ожидание |
|---|---|
| N1 и N01 | Распознаются имена и порядок 1=BCC, 2=Aggregate, 3=Command, 4=Query, 5=MV |
| Полный валидный документ | Все поля roundtrip, включая who/whom/format/VO/DTO/correlations |
| Отсутствующий `designId` | Детерминированное назначение по `sourceRef`; повтор даёт тот же ID |
| Незавершённый Draft | Сохраняется как Draft с вопросами, без автопубликации |
| Unknown enum/type/source/action | Нет default; ошибка/вопрос с исходным текстом |
| Конфликт Journal | `03-ddd` и `6-msa` не сливаются; требуется решение @EX |
| Повторный импорт | Нет дубликатов документов, событий или history; отчёт идемпотентен |
| Конфликт версий | 409/отчёт без перезаписи более новых данных |
| Legacy/generated/demo | Исключаются с причиной и не становятся документами дизайна |
| Откат | Прежний deployment/snapshot и канал петель восстанавливаются; исходники неизменны |
| Форма X из тела без X | Проверка «поле формы X отклоняется» требует тела, СОДЕРЖАЩЕГО X, плюс негативный контроль: тело без X не доказывает отказ X. Случай 2026-12-11: @AR заключил «string sourceFields не проходит» из тела, где строки не было; 8 тел @FE (aac7fb9b) опровергли — C/F → 200, причина 400 только в consumers[].endpoints ⊆ document.endpoints |
| Read-side контракт вне схемы | Поля list-ответа, описанные только в design-документе (например `CanvasListItem.project/subdomain`), `openapi-guard` не проверяет — их нет ни в спеке, ни в DTO: расхождение невидимо для CI. Критерий — живой GET списка на стенд без заглушек (`npm run check:list-item-contract`: 0 реализован / 1 нет / 2 стенд недоступен). Юнит-тест на моке — не доказательство. Случай 2026-12-11: 8c4480c4, FE-019 |
| Чувствительные данные | Не попадают в логи/отчёт/fixtures; доступ по allow-list |

Обязательные артефакты: mapping report, counts source/imported/skipped/conflicts/excluded,
вопросы владельцу, идемпотентный повтор и доказанный rollback.

## 5. Gravitee и FE-переход

1. OpenAPI из кода импортируется в Gravitee; ручной авторинг APIM запрещён.
2. `X-Correlation-Id`, `401/400/403/404/409/5xx` и уже передаваемые подтверждённые атрибуты сохраняют смысл через APIM. Это не требование внедрить проект D9.
3. Direct access мимо Gravitee запрещён и проверяется отдельным negative test.
4. `Start → Save → Load` полностью roundtrip; повторный Save идёт в `/draft`, не в Start.
5. Устаревший `expectedRevision` → 409; no-op сохраняет прежнюю ревизию.
6. Существующий выбор не вызывает Start; создание нового вызывает ровно один Start.
7. `incremental == clean Rebuild` для всех MV; публичный Base URL/health/runbook от @DO.
8. Probe различает OK/failure/UNKNOWN; отсутствие пробы не считается OK.

## 6. Форма результата для ревью @AR

Для каждого MRD-001…010 и FE-001…005 прикладываются:

1. Таблица `requirement → named test → suite → actual result` по всем применимым строкам §1–§5.
2. Фактические выводы `cargo fmt/clippy/build/test` или `npm lint/test/build` на текущем SHA.
3. Ссылки на OpenAPI/event/migration fixtures и отчёты Rebuild/migration.
4. Доказательства negative paths и отрицательного контроля критичных gates.
5. Список непокрытых требований с причиной и отдельной задачей; молчаливых пропусков нет.

**Пропуск обязательной строки или negative path = приёмка неполна, даже при зелёной сборке.**
