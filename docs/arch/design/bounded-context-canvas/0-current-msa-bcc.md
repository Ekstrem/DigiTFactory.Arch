# Текущий MSA BCC — исходный комплект для @MRD

- **Состояние:** as-is, без дельты
- **Источник:** `DigiTFactory.BoundedContextCanvas`, HEAD `3a6f349a`
- **Назначение:** единая точка входа @MRD в текущие пять Discovery-канвасов

> Это индекс исходников, а не их копия и не второй источник правды. Нормативные файлы
> остаются в репозитории сервиса. Дельта проектируется отдельными ревизиями рядом.

## Пять артефактов как есть

1. [Bounded Context Canvas](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/1-bounded-context-canvas.md)
2. [Aggregate Design Canvas](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/2-aggregate-design-canvas.md)
3. [Command API](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/3-command-api.md)
4. [Query API](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/4-query-api.md)
5. [Materialized Views](../../../../../DigiTFactory.AggregateDesignCanvas/services/bounded-context-canvas/Docs/Discovery/5-materialized-views.md)

## Что важно при чтении

- Текущая реализация — **.NET**; целевое направление владельца — **переписать на Rust**.
- Пять документов — исходное нормативное ТЗ, но расхождения с фактическим C# обязательны
  к анализу, а не к bug-for-bug переносу. Реестр: [inventory §6](../../inventory.md).
- В документах уже описаны `designId`, атомарный `SaveCanvasDraft`, lifecycle,
  `ExpectedVersion`, `ContentHash`, основная и историческая проекции.
- Открытые противоречия full-document/diff, no-op, HTTP 409, timestamps и clean Rebuild
  не считаются решёнными исходным комплектом.

## Старт @MRD

@MRD может начать **MRD-001 с проектирования плана и анализа реализации** на основании
этих пяти файлов. Реализация выполняется по DoR после согласования дельты @AR:
исходный комплект не отменяет необходимость актуализировать пять канвасов Rust-сервиса.
