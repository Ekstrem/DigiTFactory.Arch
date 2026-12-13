# Документы дизайнаические JSON Schema артефактов DTF

- **Статус:** документы дизайнаические контракты для backend, frontend, MCP и миграции
- **Проверка:** все 5 примеров прошли структурную валидацию подмножества JSON Schema и доменные проверки

> Это единый источник машинных схем. Параллельные ручные схемы в коде сервисов и DMA не создаются.

## Схемы и примеры

| Артефакт | JSON Schema | Проверенный пример |
|---|---|---|
| Bounded Context Canvas | [bounded-context-canvas.schema.json](bounded-context-canvas.schema.json) | [bounded-context-canvas.example.json](examples/bounded-context-canvas.example.json) |
| Aggregate Design Canvas | [aggregate-design-canvas.schema.json](aggregate-design-canvas.schema.json) | [aggregate-design-canvas.example.json](examples/aggregate-design-canvas.example.json) |
| Command API | [command-api.schema.json](command-api.schema.json) | [command-api.example.json](examples/command-api.example.json) |
| Query API | [query-api.schema.json](query-api.schema.json) | [query-api.example.json](examples/query-api.example.json) |
| Materialized Views | [materialized-views.schema.json](materialized-views.schema.json) | [materialized-views.example.json](examples/materialized-views.example.json) |

## Общие правила

1. `additionalProperties: false` в документы дизайнаической части; неизвестные поля отклоняются.
2. `sourceFields` используется для исходных неразобранных legacy-полей и не влияет на документы дизайнаический
   документ до подтверждения типов/маппинга.
3. Нет default substitutions: неизвестные enum, типы, источники и действия отклоняются.
4. Идентичность стабильна:
   - BCC: `designId = aggregateId`;
   - Aggregate Design: `designId + aggregateKey`;
   - Command/Query API: `designId + apiVersion`;
   - Materialized Views: `designId + viewKey` и `tableName`.
5. `version` и `updatedAt/changedAt` имеют детерминированное происхождение; projector не использует `now()`.
6. Authoring events содержат полный документы дизайнаический документ, а не неявный diff.
7. `incremental == clean Rebuild` для текущей MV и append-only history.
8. Публикация и Draft различаются: неполный Draft допустим, публикация требует всех инвариантов.

## Проверка примеров

Подтверждено структурным валидатором подмножества JSON Schema:

- обязательные поля и типы;
- enum, pattern, minLength/maxLength, minimum/maximum, minItems;
- вложенные объекты и `$defs/$ref`;
- запрет дополнительных свойств;
- дополнительные доменные правила: ровно один Root, MV-источник, `pageSize ≤ 100`, уникальность `viewKey`.

Примеры можно использовать как fixtures для domain/API/migration tests, но не как вторую
спецификацию: при изменении документы дизайнаической схемы примеры обновляются в той же ревизии.
