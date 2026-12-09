# Gravitee contract для BCC Service — DO-002

- **Статус:** проектный контракт публикации, не фактический deploy
- **Среда:** существующий VPS XDiary и существующий APIM по решению владельца
- **Базовая практика:** [apim-dtf.md](../../7-deploy/runbooks/apim-dtf.md) (@DO)

> Публикация выполняется только после фактического BCC image и OpenAPI из MRD-001.
> Фиктивная спецификация не публикуется.

## 1. Источник спецификации

- OpenAPI генерируется из фактических BCC routes/DTO и фиксируется в Git вместе с исходником.
- В спецификации присутствуют все 5 commands и 5 queries, `X-Correlation-Id`, `401/403`,
  `400/404/409/5xx`, границы `page ≥ 1`, `1 ≤ pageSize ≤ 100` и exact DTO.
- `info.version` соответствует версии сервиса/API; Draft не считается production-контрактом.
- APIM импортирует спецификацию, но не редактирует её как источник истины.

## 2. Последовательность публикации Gravitee

По проверенному XDiary/DO runbook:

1. `POST …/management/v2/organizations/DEFAULT/environments/DEFAULT/apis/_import/swagger`
   с OpenAPI payload и `withDocumentation=true`.
2. Создать обязательный KEY_LESS plan с `security={"type":"KEY_LESS"}`, `mode=STANDARD`.
3. `POST …/apis/{id}/plans/{planId}/_publish`.
4. `POST …/apis/{id}/_start` → 204.
5. Проверить список API и фактический запуск через gateway.

Никаких ручных вставок в Mongo, standalone/чистой базы или запросов без org/env context.
Секреты и токены берутся только из защищённого хранилища @DO и не попадают в Git/чат.

## 3. Публичный маршрут

```text
DMA / MCP → публичный вход → Caddy → Gravitee → BCC Service
```

- Публичный Base URL назначает @DO и передаёт @FE только после проверки.
- Внешний prefix: `/api/v1/bounded-contexts`; внутренний адрес сервиса не зашивается в клиент.
- `/health` маршрутизируется явно; бизнес-запрос списка не используется как health check.
- JWT валидируется на краю и сервисом; `sub` доходит до приложения без подмены.
- `X-Correlation-Id` и тела ошибок проходят без потерь; `5xx` не превращается в безразличный 502.
- Прямой доступ к внутреннему BCC Service мимо Gravitee запрещён и проверяется negative test.

## 4. Drift и probes

- `specs-only rc=0` означает только согласованность index ↔ specs, **не отсутствие drift APIM**.
- Без токена/доступа результат `rc=2` = **НЕ ИЗМЕРЕНО**, не PASS.
- С реальным APIM `rc=0` = совпадение, `rc=1` = расхождение; оба фиксируются с timestamp.
- Probe различает OK/failure/UNKNOWN; отсутствие последней успешной пробы не считается OK.
- Падение Gravitee запускает alert и проверенный runbook, а не скрытое переключение мимо APIM.

## 5. Immutable release и rollback

- Image фиксируется как `sha-<short>` + digest из lock; `latest/single` не доказательство.
- OCI labels: revision/source/created; digest соответствует исходному SHA и OpenAPI.
- Deploy и rollback выполняются по lock/digest; текущий и предыдущий образы сохраняются.
- Откат не переписывает append-only события и не удаляет исходные канвасы.

## 6. Обязательная приёмка

| Проверка | Доказательство |
|---|---|
| OpenAPI | Все 5 commands + 5 queries, DTO, headers, коды и bounds присутствуют |
| APIM import | API создан, plan published, API started; повторный import не дублирует/не ломает |
| Routes | 200/400/401/403/404/409/5xx через Gravitee соответствуют сервису |
| Identity | `sub`, correlation и JWT policy не теряются |
| Direct deny | Внутренний сервис недоступен для DMA мимо APIM |
| Health/probes | `/health` работает; failure и UNKNOWN различимы |
| Release | Digest == lock == фактический запущенный image; rollback проверен |
| FE handoff | @FE получил Base URL, OpenAPI и runbook для перехода |

До выполнения этих проверок DO-002 не закрывается и API не считается опубликованным.
