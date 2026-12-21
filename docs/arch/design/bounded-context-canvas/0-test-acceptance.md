# BCC — обязательная test coverage matrix и ревью результата

- **Статус:** норматив приёмки по решению владельца 2026-12-08
- **Область:** команды, Materialized Views, миграция данных, инварианты и state machine
- **Правило:** зелёный `cargo test` без матрицы и фактических named tests не является приёмкой

> Для команд документа действует [ADR-005](../ADR-005-semantic-versioning.md). В старых примерах ниже `ExpectedVersion` документа читается как `expectedRevision`, не как имя поля в действующем DTO. Это не меняет EDM Version. При изменении только аннотаций проверяются хеш аннотаций и фактическое чтение, не рост ревизии.

> @MRD обязан связать каждую строку матрицы с конкретным тестом и приложить фактический
> вывод на текущем SHA. Ревьюер проверяет покрытие требований и отрицательные сценарии,
> а не только существование тестового проекта или happy path.

## 1. Матрица обязательных контуров

| Контур | Обязательные доказательства |
|---|---|
| Domain unit | Каждая операция, каждый инвариант, каждый запрещённый переход, no-op, enums, Unicode |
| Application contract | Durable completion/error, correlation retry, acted-on/resulting versions, no candidate в handler |
| HTTP/OpenAPI contract | Каждый route happy + negative + malformed; exact DTO/status; OpenAPI drift |
| InMemory lifecycle | Все команды и queries через production wiring; durable → projections → read |
| PostgreSQL integration | Clean DB, migrations, replay, concurrency, rollback, JSONB, history, Rebuild |
| Migration integration | N01/N1, полные/неполные данные, идемпотентность, отчёт, rollback |
| State machine contract | Каждое допустимое и недопустимое `state × command`, side effects и отсутствие событий |

## 2. Команды и события — happy path и обязательные отказы

| Команда | Happy path | Обязательные негативные/контрактные проверки |
|---|---|---|
| `StartCanvas` | Draft v1; полный документ; `Started`; основная MV + history | Пустой name; duplicate `designId`; malformed/unknown enums; повторный exact correlation; token+другой payload → 409 |
| `SaveCanvasDraft` | Изменённый документ; новая версия; `DraftSaved` с полным документом | Не-Draft; stale ExpectedVersion → 409; пустые/невалидные строки; unknown enum → 400; storage error → 5xx без projection |
| No-op Save | 200 с прежней version/status; нет события/history | Сначала ExpectedVersion: stale всё равно 409; formatting/JSON key order не создаёт ложное изменение |
| `PublishCanvas` | Полный Draft → Published; `Publication` и `Draft+Publication` в событии | Нет purpose/classification/role/responsibility/полного term → 400; stale → 409; повторная публикация Published → ошибка |
| `ReviseCanvas` | Published → Draft; новая версия; полный документ доступен replay | Из Draft/New/Deprecated → ошибка; stale → 409; Deprecated не оживает |
| `DeprecateCanvas` | Draft/Published → Deprecated; Reason в состоянии/событии/history | Пустой Reason по контракту; из New/Deprecated → ошибка; stale → 409; последующие изменения запрещены |

Дополнительно для всех команд:

- `Exception` не публикуется и не сохраняется как publishable event;
- durable failure не даёт 200 и не запускает committed projection;
- exact retry не создаёт второй event/строку history;
- одинаковый correlation token с другим payload → 409;
- `401/403`, `400`, `404`, `409`, `5xx` различаются по смыслу и проходят gateway без подмены.

## 3. State machine — полная контрактная матрица

Обозначения: `✓` разрешено; `✗` доменная ошибка; `409` version conflict; `—` неприменимо.
Для каждой `✗` проверяются отсутствие события, изменения состояния и новой строки history.

| State | Start | Save | Publish | Revise | Deprecate |
|---|---|---|---|---|---|
| **New** | ✓ | ✗/404 | ✗/404 | ✗/404 | ✗/404 |
| **Draft** | duplicate → 409 | ✓ / no-op | ✓ только publishable | ✗ | ✓ |
| **Published** | duplicate → 409 | ✗ | ✗ | ✓ | ✓ |
| **Deprecated** | duplicate → 409 | ✗ | ✗ | ✗ | ✗ |

Обязательные сценарии:

1. Каждый разрешённый переход имеет правильные `fromState`, `toState`, resulting version,
   полный event payload и MV-эффекты.
2. Каждый запрещённый переход не меняет состояние, Event Store, MV или history.
3. Два параллельных Save/Publish с одним ExpectedVersion: ровно один успешен, второй → 409.
4. `ExpectedVersion` проверяется до no-op; stale no-op → 409.
5. `Deprecated` терминален: `Revise` запрещён, замена создаётся только как новый Canvas/new designId.
6. Невозможный импорт состояния обнаруживается контрактным тестом replay и не исправляется молча.

## 4. Materialized Views — обязательные проверки

### `bc_canvases`

- Start → INSERT со всеми scalar/document полями и правильным status/version/timestamp.
- DraftSaved → UPDATE полного `document`, `content_hash`, `version`, `updated_at`.
- Publish/Revise/Deprecate → корректные status/version; Reason доступен истории.
- Duplicate/stale event не меняет запись; same-version другой payload → ошибка, не перезапись.
- Newer event применяется ровно один раз; ошибка проекции восстанавливается Rebuild.
- `designId`, status filters, `q` по name/purpose, pagination и **полный filtered total**.
- `by-design` возвращает ровно 0 или 1 элемент.

### `bc_canvas_history`

- Одна строка на каждое фактически сохранённое событие, включая Revised/Deprecated.
- No-op не создаёт строку; duplicate не создаёт вторую строку.
- `event_name` соответствует логическому событию, а не подменяется случайным `commandName`.
- `version`, `status`, `content_hash`, `changed_at` детерминированы; Reason не теряется.
- Уникальность `(canvas_id, version)` и корректная сортировка версий.

### Incremental == clean Rebuild

1. Нагнать разнообразный поток всех пяти событий и no-op/duplicate/stale variants.
2. Снять deep snapshot обеих MV после incremental projections.
3. Запретить live writes на maintenance, reset **обеих** MV, replay малыми batches.
4. Повторно снять snapshot и сравнить глубоко, включая timestamps и history.
5. Повторить Rebuild: результат идемпотентен; live write корректно возобновляется.

## 5. Query API — обязательные проверки

| Query | Happy path | Негативные/контрактные проверки |
|---|---|---|
| `GET /{id}` | Полный документ из MV | 404; нет Domain/Event Store в query path |
| `GET ?designId/status/q/page/pageSize` | Фильтры, сортировка, полный total | pageSize>100; пустой результат; нет total=rows.Count страницы |
| `GET /{id}/markdown` | Детерминированный Markdown из сохранённого document | 404; одинаковый документ → одинаковые bytes; escaping/UTF-8/newlines |
| `GET /{id}/versions` | Полная history с `eventName/contentHash/changedAt` | 404/пустая history по контракту; порядок версий |
| `GET /by-design/{designId}` | 0 или 1 полный документ | Нет дубликатов designId; фильтры не обращаются к Domain |

## 6. Миграция данных — обязательные проверки

| Сценарий | Обязательное ожидание |
|---|---|
| Канонический N1 и N01 | Все пять артефактов распознаются по имени/содержимому; порядок 4=Query, 5=MV |
| Полный валидный BCC | Все поля roundtrip, включая who/whom/format и relationships |
| Отсутствующий `designId` | Выдаётся по миграционному правилу и фиксируется в отчёте; повтор не создаёт новый |
| Незавершённый Draft | Сохраняется как Draft с вопросами; автоматической публикации нет |
| Unknown enum/type/field | Нет default; миграционная ошибка/вопрос с исходным текстом |
| Конфликт версий | 409/отчёт без перезаписи более новых данных |
| Повторный импорт | Идемпотентность по устойчивому source/id; дубликатов событий/history нет |
| Два источника одного дизайна | Конфликт не решается молча; требуется выбор владельца |
| Legacy/generated/demo | Исключаются явно и попадают в отчёт exclusions |
| Откат | Исходники неизменны; восстановление прежнего состояния и повторный импорт работают |
| Секретные/чувствительные поля | Не попадают в логи/отчёт/тестовые fixtures; доступ по allow-list |

Обязательные артефакты миграции: mapping report, counts source/imported/skipped/conflicts,
список вопросов, идемпотентный повтор и доказанный rollback.

## 7. Инварианты и отрицательный контроль тестов

Каждый инвариант имеет минимум один позитивный и один отрицательный named test:

- name/Unicode length;
- purpose только при Publish;
- known enums без fallback;
- Term text+definition и case-insensitive uniqueness;
- Responsibility who/whom/what/format и игнорирование полностью пустых строк;
- Relationship target≠self и known pattern;
- Publish completeness;
- ExpectedVersion и no-op ordering;
- Publication и Deprecate.reason;
- full canonical document и deterministic ContentHash/timestamps.

Для критичных gates выполняется **отрицательный контроль самих тестов**: намеренная поломка
инварианта/проекции/миграции должна дать падение ожидаемого теста. Зелёный тест, который не
падает на дефекте, не доказывает проверку.

## 8. Форма результата для ревью @AR

@MRD прикладывает к MRD-001:

1. Таблицу `requirement → named test → suite → actual result` по всем строкам §2–§7.
2. Фактический вывод `fmt/clippy/build/test` и explicit PostgreSQL/migration suites на текущем SHA.
3. Ссылки на fixtures OpenAPI/event payloads/migration sources и отчёт Rebuild/migration.
4. Доказательства negative paths и отрицательного контроля критичных gates.
5. Список непокрытых требований с причиной и отдельной задачей; молчаливых пропусков нет.

**Правило ревью:** отсутствие обязательной строки или negative path = неполная приёмка,
даже если сборка и все имеющиеся тесты зелёные.
