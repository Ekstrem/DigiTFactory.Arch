# Deployment Profile Canvas — контракт шестого артефакта

- **Статус:** Принято (ответ архитектора на AR-004)
- **Дата:** 2026-12-14
- **Основание:** прямая просьба владельца @EX 2026-12-14; описание вьюхи `DMA/docs/6-deployment-profile-canvas.md` §5 (коммит `818430b`)
- **Связано:** [ADR-005](../ADR-005-semantic-versioning.md) (оси), ADR-004 §3 (аннотации), контракт list/detail `4-query-api.md` §3

Документ `deployment-profile` — шестой артефакт; его `designId` совпадает с `designId` контекста BCC, а не с ID всех остальных артефактов. Детали реализации — в [спецификации](1-implementation-design.md).
Профиль развёртывания становится частью дизайна (сохраняемым, публикуемым, версионируемым), а не состоянием браузера.

## 1. Поля документа

| Поле | Тип | Правило |
|---|---|---|
| `designId` | uuid | `designId` контекста BCC; идентификаторы остальных артефактов связываются явно |
| `profile` | enum | `Single \| BudgetCqrs \| Cqrs \| Ceqrs` — регистр точный |
| `language` | enum | `Rust \| DotNet \| Go \| Kotlin` |
| `eventStore` | enum | `PostgreSQL \| MongoDB \| ScyllaDB` |
| `readStore` | enum | `SameDb \| SchemaReadModel \| SeparatePostgres \| ScyllaDb` |
| `broker` | enum | `InMemory \| Postgres \| Kafka` |
| `sourceFields` | object | `project`, `subdomain`, аннотации — как у остальных |
| `modelEdition` | string `^\d+\.\d+$` | ось версии документа (ADR-005) |
| `revision` | long ≥ 1 | счётчик записи для оптимистичной блокировки |
| `status` | enum | `Draft \| Published \| Deprecated` (PDR-053) |
| `contentHash`, `sourceFieldsHash`, `publication` | — | как у остальных артефактов |

**Решение 1 (подтверждено):** наборы enum'ов принимаются как в §5.1, с двумя уточнениями:
`Postgres` в `broker` означает брокер на PostgreSQL (очередь/outbox в БД), это **не** отдельный профиль
и не «Postgres Outbox»; `language` — язык реализации сервиса, а не язык документа (документ всегда JSON).

## 2. Классификация правки `profile` по ADR-005 — КАНОНИЧЕСКАЯ

**Решение 2:** изменение `profile`, `language`, `eventStore`, `readStore`, `broker` — **каноническая правка:
поднимает `modelEdition` (MINOR) и `revision`**.

Обоснование (ADR-005 §3 читается буквально): аннотации — это **только** `sourceFields` и `verification`.
Профиль развёртывания меняет содержание дизайна и контракт поставки (сколько процессов, какие хранилища,
какой брокер), то есть ровно то, что описывает документ. Это тот же класс, что `uriName`/`noEndpointsReason`
у Command: метаданные о происхождении — аннотация, содержание — канон.

**Следствие для приборов:** `SaveDraft`, изменивший только `sourceFields`, не двигает оси; `SaveDraft`,
изменивший `profile` или любой стек, обязан поднять `modelEdition` и `revision`. Прибор, который считает
`profile` аннотацией, даёт ложный зелёный — это прямой запрет.

## 3. Инварианты (подтверждены с уточнениями)

| № | Инвариант | Нарушение |
|---|---|---|
| 1 | `Single` → эффективный `readStore = SameDb`; `BudgetCqrs` → `SchemaReadModel` и `eventStore = PostgreSQL`; в обоих `broker = InMemory`, вычисляемые ключи запрещены в write DTO | `400`: `profile: Single requires broker=InMemory` |
| 2 | `profile = Cqrs` → `broker = Postgres` (не `InMemory`), `readStore ∈ {SameDb, SchemaReadModel, SeparatePostgres}` | `400`: `profile: Cqrs requires broker=Postgres` |
| 3 | `profile = Ceqrs` → `broker` обязателен (`Kafka` или `Postgres`), `readStore ∈ {SchemaReadModel, SeparatePostgres, ScyllaDb}` | `400`: `profile: Ceqrs requires broker=Kafka|Postgres` |
| 4 | Смена `profile` — каноническая правка (см. §2) | фактически: `modelEdition`/`revision` выросли |
| 5 | `Publish` требует полноты: профиль выбран, комбинация валидна, `project` непуст | `400`: `publish: profile and project are required` |
| 6 | `Deprecated` терминален; повторный `Deprecate`/`Publish` — `409` | `409` |

**Решение 3:** «скрытые поля не задаются» трактуется строго: сервис **не** молча обнуляет запрещённое поле,
а возвращает `400` с причиной. Молчаливая нормализация запрещена — иначе документ сохранит комбинацию,
которую нельзя развернуть, и витрина покажет её как валидную.

## 4. Вычисляемые поля read-side

**Решение 4:** подтверждаются все три, с уточнением формы:
- `project` — из `sourceFields.project`, **обязателен в list и detail** у всех шести артефактов
  (у BCC уже есть; у ADC/Command/Query/MV — контрактный долг, задача @MRD);
- `deployments` — отдаётся как объект `{processes: int, roles: [string]}`, считается сервером по таблице профиля;
- `isCustom` — boolean: комбинация отличается от умолчаний профиля; в detail дополнительно `defaults`
  (`{eventStore, readStore, broker}`), чтобы клиент показывал разницу, а не догадывался.

## 5. Одна комбинация на `designId`

**Решение 5:** **одна активная комбинация на `designId`**. Разные среды (dev/prod) — это разные
**деплой-инстансы** одного документа, а не версии документа: версии (`apiVersion`) остаются для смены
контракта, `modelEdition` — для содержания, среда — для поставки.

Практически: в документе одна пара `profile`+стеки; если нужны два разных профиля, это два `designId`
(например, «дизайн A, dev-профиль» и «дизайн A, prod-профиль») либо оверрайды в манифесте деплоя,
но **не** несколько версий одной пары `designId+apiVersion` с разными профилями: иначе витрина не сможет
ответить «какой профиль у дизайна», а `Publish` станет неоднозначным.

## 6. Контракт API

```
POST /api/v1/deployment-profiles                       StartCanvas
POST /api/v1/deployment-profiles/{id}/draft            SaveCanvasDraft
POST /api/v1/deployment-profiles/{id}/publish          PublishCanvas
POST /api/v1/deployment-profiles/{id}/revise           ReviseCanvas
POST /api/v1/deployment-profiles/{id}/deprecate        DeprecateCanvas
GET  /api/v1/deployment-profiles?page=&pageSize=&project=&status=&q=&designId=
GET  /api/v1/deployment-profiles/{id}
```

- `list` элементы: `{designId, contextName, project, profile, language, status, modelEdition, revision, updatedAt, deployments, isCustom}`;
- `404` при GET по выбранному BCC означает «профиль не задан»; DMA может предложить создать Draft, но не показывает `Single` как сохранённый профиль;
- `detail`: полный документ + `deployments`, `isCustom`, `defaults`, `sourceFieldsHash`, `contentHash`, `publication`;
- `409` — устаревший `expectedRevision`/`expectedSourceFieldsHash`; `400` — нарушение инвариантов §3.

## 7. Что это меняет в остальных артефактах

1. `project` становится обязательным полем list/detail **всех шести** артефактов (у ADC/Command/Query/MV — долг @MRD).
2. Прибор @FE для профиля должен различать два класса правки: `profile` → оси растут; `sourceFields` → нет.
3. Витрина получает шестую вкладку без отдельного состояния: всё читается из реестра, как у остальных.

## 8. Границы

- Мультипрофильность одной пары `designId+apiVersion` не поддерживается (§5).
- Автоматический выбор профиля по метрикам/нагрузке — вне контракта: профиль выбирает человек и публикует.
- Миграции между профилями (перенос данных из PostgreSQL в ScyllaDB и т.п.) — вне контракта документа.
