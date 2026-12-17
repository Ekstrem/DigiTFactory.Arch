# ADL — Architecture Decision Log DigiTFactory

- **Владелец реестра:** @AR
- **Создан:** 2026-12-08 в рамках AR-001
- **Шаблон:** [adr.md](../../../templates/adr.md)
- **Регламент:** [RULES.AR.md](../../roles/RULES.AR.md)

## 1. Решения петли DTF

[factory-brief](../factory-brief.md) — входная постановка владельца, **не ADR**;
[manifest](../manifest.md) и [roadmap](../roadmap.md) — целевое направление и порядок работ;
[inventory](../inventory.md) и [context](../context.md) — доказательная база и карта.

| ID | Тема | Статус | Файл |
|---|---|---|---|
| ADR-001 | Декомпозиция по заранее заданному числу микросервисов | **Отклонено** владельцем 2026-12-08; форма заменена [roadmap](../roadmap.md), номер не переиспользовать | история в git `e65749d`; действующего файла нет |
| ADR-007 | Авторизация Registry MCP без остановки проектирования | **Предложено**; кворум и финальный вердикт @EX не получены | [adr-007](proposed/adr-007.md) |
| ADR-008 | Версия в URL, разделение queries / commands / events, чтение через GET и POST | **Принято** C 2026-12-16: новая редакция `359df5a`, кворум 3/5, затем @EX | [adr-008](accepted/adr-008.md) |
| ADR-009 | Штатное проектирование через Registry MCP в production, без пробных записей | **Принято** C 2026-12-15: кворум 3/4, затем @EX; аудит после релиза | [adr-009](accepted/adr-009.md) |

**Уточнение 17.12.2026, [проверка AR-010](../design/reviews/AR-010.md).** [D9](../design/auth-contract.md) — проект, не утверждён как ADR. Ссылка в ADR-009 ограничена внутренним Registry MCP; сохранение проверки там, где она есть, не обязывает внедрять её в пяти сервисах. Ни вариант ADR-007, ни перечень его возможных работ не являются заданием на реализацию. Принятые тексты не менялись.

### Ранее оформленные решения в `design/`

Сверка с регламентом `c7fc965` от 2026-12-15. У перечисленных решений исторический формат: нет полного набора полей, сравнения трёх вариантов с оценками, протокола по ролям и реестра работ по новому шаблону. Это не основание дописать за участников голосование или поменять принятое решение. Тексты заморожены; для пересмотра нужен новый ADR.

| Документ | Граница действия по исходному тексту |
|---|---|
| [design/ADR-001](../design/ADR-001-borrow-xdiary-work.md) | Принят @EX: использование наработок XDiary как основы. Историческая коллизия номера с отклонённым ADR-001 выше; ссылаться по пути и названию, не считать их одним решением. |
| [ADR-002](../design/ADR-002-drift-verification.md) | Принят: публикация не свидетельствует о соответствии реализации. |
| [ADR-003](../design/ADR-003-verification-writer.md) | Принят: `verification` пишет проверка, не автор и не DMA. |
| [ADR-004](../design/ADR-004-version-invariant.md) | Заменён частично; сохраняются §3–4 об аннотациях и проверке чтением. |
| [ADR-005](../design/ADR-005-semantic-versioning.md) | Принят: различать `modelEdition`, `revision`, `apiVersion` и EDM `Version`. |
| [ADR-006](../design/ADR-006-gates-ownership.md) | Пересмотрен частично [ADR-009](accepted/adr-009.md) 2026-12-15: исключение в §4 для штатной записи. Пробы в production запрещены; проверки только чтением с флагом и журналированием. |

Перед созданием ADR обязательны три проверки:

1. нет ли уже принятого решения той же **категории** в этом реестре;
2. не является ли отклонение уже описанным техдолгом/аудитом — тогда нужна задача исполнителю;
3. есть ли источник решения — карточка или прямой вопрос/ответ владельца.

Для принятого ADR содержание заморожено. Пересмотр — новый ADR и изменение статуса прежнего
по правилам роли. Платформенное решение требует кворум команды и финальное согласование владельца.

## 2. Внешние решения — не ADR петли DTF

Ниже — инвентарные ссылки на решения XDiary. Их статус и содержание принадлежат XDiary;
они не переносятся в DTF автоматически и не заменяют кворум DTF.

| Категория | Внешние решения | Источник | Что учитывать при проектировании DTF |
|---|---|---|---|
| Границы контекстов и сервисов | ADR-001 | [accepted/adr-001](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-001.md) | Прецедент `1 BC = 1 сервис` относится к XDiary; не является доказательством универсального `1:1:1`. |
| Профиль развёртывания | ADR-002 | [accepted/adr-002](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-002.md) | Single как начальный профиль XDiary; профиль Rust BCC ещё не выбран. |
| Event Store / Event Bus | ADR-003, ADR-005, ADR-034 | [ADL index](../../../../../GitHub/XDiary/04-architecture/ADL/README.md) | PostgreSQL Full ES и InMemory — решения XDiary; не подменяют схему и wire-контракт фабрики. |
| Frontend/API | ADR-006, ADR-013 | [ADL index](../../../../../GitHub/XDiary/04-architecture/ADL/README.md) | REST/JSON и `/api/v1` — существующий прецедент; целевые frontend/MCP-контракты требуют отдельной фиксации. |
| APIM / contract-first | ADR-023, ADR-025, ADR-030 | [ADR-023](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-023.md), [ADR-025 (superseded)](../../../../../GitHub/XDiary/04-architecture/ADL/superseded/adr-025.md), [ADR-030](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-030.md) | Полезен механизм LeftShift: OpenAPI, operationId, реестр, breaking-change/drift gates. Gravitee и gateway-топология не копируются молча. |
| Auth / периметр | ADR-008, ADR-026 | [ADL index](../../../../../GitHub/XDiary/04-architecture/ADL/README.md) | Авторизация MCP/frontend — новая категория решения для фабрики. |
| Миграция данных | ADR-011 | [accepted/adr-011](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-011.md) | CSV/upsert — частный мост XDiary; источники и правила миграции канвасов другие. |
| Изолированный lifecycle и тесты | ADR-028 | [accepted/adr-028](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-028.md) | Тесты рядом с компонентом; межсервисные сценарии отдельно. На эту тему ссылаются EDM domain/integration guides. |
| Immutable release | ADR-027 | [accepted/adr-027](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-027.md) | Digest/provenance полезны для контейнерной фабрики; конкретный release process ещё не выбран. |
| Инфраструктура и GitOps | ADR-038 | [adr-038](../../../../../GitHub/XDiary/04-architecture/ADL/proposed/adr-038.md) | Файл имеет статус «Принято», хотя физически лежит в `proposed/`; ссылка дана на фактический файл. Не переносить Ansible/k3s/ArgoCD без отдельного решения. |
| Наблюдаемость | ADR-014, ADR-037 | [ADR-014](../../../../../GitHub/XDiary/04-architecture/ADL/accepted/adr-014.md), [ADR-037](../../../../../GitHub/XDiary/04-architecture/ADL/proposed/adr-037.md) | ADR-037 также принят по содержимому при пути `proposed/`; статус папки не используется как источник истины. |

Полный внешний реестр: [XDiary ADL](../../../../../GitHub/XDiary/04-architecture/ADL/README.md).
Приоритизированная очередь переноса инфраструктуры, развёртывания и Gravitee —
[platform-adr-backlog](../platform-adr-backlog.md).
В `GitHub/Chat` отдельный ADL не найден; действующие предметные источники — его `03-ddd` канвасы.

## 3. Категории ожидаемых решений фабрики

Это **не ADR и не решения**, а очередь категорий из [factory-brief §8](../factory-brief.md)
и [inventory §6](../inventory.md):

1. канонические JSON-схемы пяти артефактов и нумерация Query API/MV;
2. идентичность общего дизайна, версии и lifecycle;
3. BCC event/full-document/change-set и физическая Event Store схема;
4. `ExpectedVersion`, HTTP 409, `ContentHash` и no-op;
5. канонический Markdown и compatibility policy;
6. frontend API и MCP tools/resources/auth;
7. источники миграции, авторитетность Journal и правила незавершённых входов;
8. сквозные проекции между артефактами и владельцы изменений;
9. EventStorming → BCC;
10. Rust storage/deployment profiles и межъязыковой wire-format.

Для каждой категории сначала определяется источник и проверяется отсутствие решения выше;
только затем создаётся отдельный ADR с вариантами и согласованием.
