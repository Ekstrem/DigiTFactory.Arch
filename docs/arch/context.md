# C4 Context — текущий ландшафт и целевая фабрика DTF

- **Дата:** 2026-12-08
- **Статус:** архитектурная карта AR-001, **не ADR**
- **Источники:** [factory-brief](factory-brief.md), [manifest](manifest.md), [inventory](inventory.md), [ADL](ADL/README.md)

> Карта разделяет фактическое текущее состояние и целевой контур владельца. Пунктирные
> связи Вех 2–3 — требуемые направления, а не уже выбранные runtime-зависимости.

## 1. Область и термины

**Фабрика** — система производства и эволюции ПО на основе DDD-артефактов с LeftShift-проверками.
**Сервис артефакта** — отдельный микросервис одной вкладки DMA, как задал владелец.
Такой сервис не следует автоматически отождествлять с ограниченным контекстом производимого продукта.

Пять артефактов: **BCC → Aggregate Design → Command API → Query API → Materialized Views**.
Целевой язык реализации — **Rust**. Начатый .NET BCC переписывается на Rust.

## 2. Текущий контекст (as-is)

```mermaid
C4Context
    title Текущий ландшафт DTF — 2026-12-08

    Person(architect, "Архитектор-человек")
    Person(agent, "Агентные роли / петли")

    System(dma, "DMA", "React/Vite: пять форм, локальные состояния и Markdown")
    System(bcc, "BoundedContextCanvas (.NET)", "Начатый сервис первого артефакта")
    System(fileArtifacts, "Файловые канвасы", "Chat, XDiary, Chat.Go, BCC Discovery")
    System(skills, "edm-skills", "Общие и языковые правила проектирования")
    System(chatRust, "Chat.Rust", "Референсный Rust-микросервис")
    System(rustLibs, "DigiTFactory.Rust.Libraries", "Фактические dtf-* crates")
    System(netLibs, "DigiTFactory.Libraries", ".NET SeedWorks, адаптеры и QG")
    System(goLibs, "DigiTFactory.Go.Libraries", "Go-порт DDD/CEQRS")

    Rel(architect, dma, "Редактирует пять артефактов")
    Rel(dma, fileArtifacts, "Экспортирует Markdown")
    Rel(dma, bcc, "Старый sectional API-клиент", "Контракт несовместим")
    Rel(agent, fileArtifacts, "Читает/изменяет через петли")
    Rel(agent, skills, "Использует требования генерации")
    Rel(bcc, netLibs, "Текущий .NET runtime")
    Rel(chatRust, rustLibs, "Path-зависимости")
    Rel(agent, chatRust, "Референс Rust composition")
```

### Подтверждённые свойства as-is

- DMA и BCC имеют несовместимые API/DTO; общий `designId` пяти форм отсутствует.
- Существующие канвасы хранятся преимущественно в файлах и имеют разные имена/схемы.
- BCC Discovery — нормативное ТЗ переноса, но C# расходится с ним в событиях, hash/no-op,
  HTTP 409, history/rebuild и других частях [inventory §6](inventory.md).
- Rust crates выделены в `DigiTFactory.Rust.Libraries`; `Chat.Rust` использует их по path.
- Внешние ADR XDiary и Gravitee — прецеденты, не компоненты новой фабрики по умолчанию.

## 3. Целевой контекст (to-be)

```mermaid
C4Context
    title Целевая фабрика DDD — вехи 1–3

    Person(architect, "Архитектор-человек")
    Person(agent, "Агент-архитектор / петля")
    System(mcpClient, "MCP-клиенты", "LoopMaker и другие агентные инструменты")
    System(dma, "DMA Frontend", "Единый клиентский путь пяти артефактов")

    System_Boundary(factory, "Веха 1 — сервисы артефактов (Rust)") {
        System(bcc, "BCC Service", "Bounded Context Canvas")
        System(adc, "Aggregate Design Service", "Aggregate Design Canvas")
        System(commandApi, "Command API Service", "Контракт записи")
        System(queryApi, "Query API Service", "Контракт чтения")
        System(mv, "Materialized Views Service", "Проекции событий")
    }

    System(currentBcc, "Начатый .NET BCC", "Исходник поведения, контрактов и данных")
    System(sources, "Существующие канвасы и петли", "Chat, XDiary, Chat.Go, BCC Discovery")
    System(eventStorming, "EventStorming", "Вход Вехи 3")

    Rel(architect, dma, "Проектирует модель и отвечает на вопросы")
    Rel(agent, mcpClient, "Работает через MCP")
    Rel(dma, bcc, "Frontend-контракт")
    Rel(dma, adc, "Frontend-контракт")
    Rel(dma, commandApi, "Frontend-контракт")
    Rel(dma, queryApi, "Frontend-контракт")
    Rel(dma, mv, "Frontend-контракт")
    Rel(mcpClient, bcc, "MCP")
    Rel(mcpClient, adc, "MCP")
    Rel(mcpClient, commandApi, "MCP")
    Rel(mcpClient, queryApi, "MCP")
    Rel(mcpClient, mv, "MCP")
    Rel(currentBcc, bcc, "Переписывание на Rust")
    Rel(sources, bcc, "Миграция и перевод петель")
    Rel(sources, adc, "Миграция и перевод петель")
    Rel(sources, commandApi, "Миграция и перевод петель")
    Rel(sources, queryApi, "Миграция и перевод петель")
    Rel(sources, mv, "Миграция и перевод петель")
    Rel(eventStorming, bcc, "Преобразование — Веха 3")
```

## 4. Границы ответственности пяти сервисов

| Сервис | Владеет | Не владеет |
|---|---|---|
| **BCC** | Границами контекста, inbound/outbound, единым языком, решениями/предположениями и связями | Полем состояния агрегата, деталями Command/Query DTO и колонками MV |
| **Aggregate Design** | VO/root, состояниями, инвариантами, командами, событиями, throughput/size | Маршрутами и физическими колонками Read Store |
| **Command API** | Командами, Request/Response DTO записи, кодами и связью команда → событие | Query DTO и правилами MV |
| **Query API** | Сценариями чтения, Response DTO и потребителями | Командной записью и доменной валидацией |
| **Materialized Views** | Read Model, колонками, индексами и правилами «событие → действие» | Бизнес-командами и самостоятельным источником истины |

Каждый сервис получает собственные frontend- и MCP-контракты. Их точные протоколы,
схемы, авторизация и deployment profile в этой карте не выбраны.

## 5. Сквозной клиентский путь — Веха 2

Корреляции являются частью модели, а не побочной синхронизацией пяти баз:

| Источник | Приёмник | Проецируемые данные и LeftShift-проверка |
|---|---|---|
| BCC | Aggregate Design | Имя контекста, единый язык, границы; запрет противоречивых терминов |
| Aggregate Design | Command API | Handled commands, входные VO, созданные события, state transitions |
| Aggregate Design / Command API | Materialized Views | События и изменённые VO; полнота проекционных правил |
| Materialized Views | Query API | Колонки MV → поля Response DTO; отсутствие полей вне Read Store |
| Любой артефакт | Связанные артефакты | Уточнение через вопросы человека/агента; обратная связь без молчаливой перезаписи |

Направления и алгоритмы преобразований, допустимость обратных проекций, владельцы полей,
конфликты и идентичность общего дизайна требуют отдельных контрактов/ADR. Схема не вводит
дополнительный «projection service»: его наличие не решено владельцем.

## 6. EventStorming → BCC — Веха 3

EventStorming становится входом, предшествующим BCC. Формат входа, правила выделения
контекстов, события/команды/акторы и способ разрешения неоднозначности пока не определены.
До отдельного контракта преобразование не считается автоматическим или обратимым.

## 7. Сквозные контракты и ограничения

1. **Единый вход для frontend и MCP.** Оба используют контракт соответствующего сервиса;
   отдельные ручные копии DTO/маршрутов запрещены.
2. **Миграция + cutover в каждой итерации.** Backend без переноса данных и перевода петель
   не завершает Веху 1.
3. **Идентичность и происхождение.** Связь пяти артефактов и происхождение проекций должны
   быть явными; существующий `designId` BCC — кандидат, а не принятое глобальное решение.
4. **Совместимость событий и данных.** Full-document против diff, версии, ContentHash,
   физическая Event Store схема и timestamps требуют отдельного решения.
5. **Документы дизайнаический Markdown.** Владелец генерации и compatibility policy фиксируются до того,
   как DMA и backend начнут независимо производить «документы дизайнаические» файлы.
6. **Проверки на входе.** Схемная и семантическая валидация, вопросы и разрешение противоречий
   выполняются до генерации реализации — LeftShift.

## 8. Что карта намеренно не решает

- Rust crates/repositories и физические deployment boundaries;
- PostgreSQL/Mongo/Redis/Scylla, Kafka/Outbox/InMemory и профили Single…Ceqrs;
- конкретные MCP tools/resources и авторизацию;
- документы дизайнаические JSON Schema и окончательную нумерацию/схему DMA;
- авторитетный источник Journal и судьбу дополнительных артефактов;
- wire-format событий и стратегию brownfield-миграции.

Эти категории зарегистрированы в [ADL §3](ADL/README.md) и требуют следующих задач и ADR.
