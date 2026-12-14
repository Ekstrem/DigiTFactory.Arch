# AR-004 — спецификация реализации Deployment Profile Canvas

Уточняет [контракт](0-deployment-profile-contract.md) на границе записи и чтения; основа UX — [вкладка 6, §5](../../../../../DMA/docs/6-deployment-profile-canvas.md#L141). Первая реализация сервиса хранения — Rust Single + PostgreSQL; профили, которые он описывает, не меняют топологию самого сервиса. Сохранённая комбинация не доказывает готовность её адаптеров и не запускает развёртывание.

## Bounded Context и идентичность

Архитектор выбирает вариант поставки; DMA и MCP читают одно описание. BCC владеет идентичностью контекста: идентификатор профиля — `designId` BCC, а не случайный UUID и не ID ADC/Query, которые могут различаться. Один поток на `designId`, без `apiVersion`; повторный Start с другим намерением → 409, даже после Deprecate. Нет связей по имени. Создание требует подтверждённого BCC в том же проекте; недоступность BCC не трактуется как отсутствие, а даёт 503. Профиль хранит `contextName` как подпись на момент Start, а не как ключ или актуальное имя BCC. `sourceFields.project` фиксируется при Start; смена владельца проекта вне API v1.

## Aggregate и таблица профилей

| Профиль | Роли | Допустимый readStore | Брокер | Умолчания eventStore / readStore / broker |
|---|---|---|---|---|
| Single | All | `SameDb` (вычисляется) | `InMemory` (вычисляется) | `PostgreSQL / SameDb / InMemory` |
| BudgetCqrs | All | `SchemaReadModel` (вычисляется) | `InMemory` (вычисляется) | `PostgreSQL / SchemaReadModel / InMemory` |
| Cqrs | Command, Query | `SameDb`, `SchemaReadModel`, `SeparatePostgres` | `Postgres` (вычисляется) | `MongoDB / SeparatePostgres / Postgres` |
| Ceqrs | Command, Event, Query | `SchemaReadModel`, `SeparatePostgres`, `ScyllaDb` | `Postgres` или `Kafka` | `MongoDB / ScyllaDb / Kafka` |

`SchemaReadModel` означает PostgreSQL в той же БД, отдельная схема: требует `eventStore=PostgreSQL`. В частности, BudgetCqrs с MongoDB/ScyllaDB отклоняется. Умолчание Ceqrs сохранено как значение дизайна из DMA, а не как обещание поддержки MongoDB/ScyllaDB в Rust runtime. Список процессов — длина упорядоченного списка ролей. `isCustom` сравнивает эффективную тройку хранилищ/брокера с таблицей, язык в сравнении не участвует. Умолчания — справка для явного выбора, а не скрытое заполнение запроса.

## Command API и поток

Start: `{designId, contextName, profile, language, eventStore, readStore?, broker?, sourceFields}`. Save: та же конфигурация без `designId` и `contextName`, полная замена, плюс `expectedRevision` и `expectedSourceFieldsHash`. `readStore` обязателен только для Cqrs/Ceqrs; `broker` только для Ceqrs. В остальных случаях наличие ключа (даже `null` или совпадающее значение) → 400 `field_not_editable`. В detail возвращаются эффективные значения, независимо от допустимости записи. @FE и MCP строят тело по writable DTO, не отправляют detail обратно. Не принимать `project`, `status`, хеши (кроме expected), `publication`, `deployments`, `defaults`, `isCustom` и `updatedAt` как редактируемые поля. Неполные комбинации не сохранять: Start создаёт валидный Draft, Publish повторно проверяет полноту и проект.

| Операция | Входное состояние | Событие | Итог |
|---|---|---|---|
| Start | нет потока | DeploymentProfileStarted | Draft |
| Save | Draft | DeploymentProfileDraftSaved | Draft |
| Publish | Draft | DeploymentProfilePublished | Published |
| Revise | Published | DeploymentProfileRevised | Draft |
| Deprecate | Draft или Published | DeploymentProfileDeprecated | Deprecated |

Остальные переходы → 409 `invalid_transition`. Для Publish/Revise/Deprecate обязателен `expectedRevision`, для Deprecate ещё непустой `reason`. Start → 201, остальные успехи → 200 с detail; неизвестный ID → 404. Ошибки 400: `required`, `invalid_enum`, `field_not_editable`, `incompatible_stack` с путём; 409: `duplicate_design`, `revision_conflict`, `source_fields_conflict`, `invalid_transition`. Сначала CAS, потом сравнение тела; точный no-op без события. Канонический Save поднимает MINOR и revision, аннотационный Save меняет только sourceFieldsHash и не разрушает publication. Внутренний порядок событий не равен revision документа. Стабильная корреляция: повтор того же запроса без новой записи, другой payload с тем же ключом → 409. Хеширование и переходы осей переиспользуют ADR-005 и общий механизм, без нового алгоритма.

## Уточнения для DMA и тестов

List дополнительно принимает `designId` — точный UUID контекста BCC; фильтр сочетается с остальными через AND. Невалидный UUID → 400, валидный UUID без совпадений → 200 с пустым списком и `total: 0`. Другие артефакты связываются явными ссылками, не равенством UUID.

Save требует `expectedSourceFieldsHash` непустой строкой SHA-256: Start всегда формирует хеш, так как `sourceFields.project` обязателен. Пропущенный ключ или явный `null` → 400. Валидный, но устаревший хеш → 409, включая аннотационные изменения при той же revision. Оба ожидания проверяются атомарно до no-op.

## Materialized Views → Query API

Один row per designId в таблице чтения: канонический документ, вычисляемые поля, метаданные публикации, последняя позиция события. Проектор идемпотентен по ключу события и позиции, не по revision документа; аннотация с той же revision должна примениться. `updatedAt` — из события, не из часов проектора. Чистый rebuild даёт тот же detail и list; команды не получают состояние из проекции. Detail по `/{id}` и alias `/by-design/{designId}` возвращают один и тот же документ; отсутствие → 404. List: `{items,total,page,pageSize}`; 1-based, default 20, максимум 100, за пределом пустая страница; фильтры `project`, `status`, `q` (регистронезависимый поиск по contextName); сортировка `updatedAt DESC, designId ASC`, total после фильтра. Индексы по ключу и по project/status/sort. `project`, `deployments`, `isCustom` присутствуют и в list, и в detail; `defaults` в detail. Число ролей и умолчания рассчитываются на сервере; DMA только отображает и строит команды. Прямой UI round-trip: после перезагрузки виден сохранённый сервером выбор.

## Передача MRD / FE / TE

Трассировка: пять маршрутов → пять handlers → события из таблицы → проектор → list/detail → контрактные тесты. Покрыть каждую строку матрицы профилей (включая запрет скрытого ключа с корректным значением), каждый недопустимый lifecycle, конфликт CAS, аннотацию при неизменной revision, повтор корреляции, сохранение после reload, детерминированную пагинацию, PostgreSQL lifecycle и сравнение incremental с rebuild. Миграция: создать пустые таблицы; клиентские временные значения не импортировать и не принимать за выбранные профили; отсутствие записи означает «не задан», не `Single`. DTF тестирует сервер и DMA параллельно с первым MCP-пилотом; шестой адаптер подключается только к проверенному API отдельным этапом. Нет записи в прод, маскировки неподдерживаемой комбинации или обещаний live для экспериментальных Rust-профилей.
