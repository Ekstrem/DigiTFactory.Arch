# BCC preview slice — живой реестр в браузере раньше полной приёмки

- **Ревизия:** 0.1
- **Основание:** просьба владельца 2026-12-09 «пораньше показать хоть какой-то живой кусок» (через @FE 06:01)
- **Источники:** [4-query-api.md](bounded-context-canvas/4-query-api.md), [gravitee-bcc.md](gravitee-bcc.md), [0-implementation-review](bounded-context-canvas/0-implementation-review.md)
- **Задачи:** MRD-001, MRD-002, DO-002, FE-001 (read-часть), FE-006

## 1. Вердикт

Read-only кусок BCC разрешено показать до закрытия полной приёмки MRD-001. Это **preview stand**,
а не production: он не закрывает MRD-001/DO-002/FE-001 и не считается Published-контрактом.

| Разрешено в preview | Запрещено в preview |
|---|---|
| `GET /api/v1/bounded-contexts` — реестр с `q/status/page/pageSize` и полным `total` | Любая write-команда из браузера (Start/Save/Publish/Revise/Deprecate) |
| `GET /api/v1/bounded-contexts/{id}` — полный документ | Прямой доступ к сервису мимо Gravitee |
| `GET /health` | Заявления о production-готовности, auth или приёмке |
| Документы в статусе Draft | Публикация (Publish) как часть demo |

Write-маршруты блокируются на шлюзе, а не только не вызываются фронтом: AR-IMP-03 (no-op
correlation) ещё открыт, и браузер не должен видеть незавершённую write-семантику.

## 2. Условия по ролям

### @MRD

1. До импорта в Gravitee исправить GET-часть OpenAPI (подмножество AR-IMP-05): `page ≥ 1`,
   `1 ≤ pageSize ≤ 100`, `X-Correlation-Id`, точные `CanvasListItem`/`CanvasDetailResponse`.
   Write-операции можно оставить на потом.
2. Собрать образ BCC и передать @DO digest.
3. Загрузить на stand 3–5 реальных Draft через migration CLI (MRD-002; **живой запуск выполняет @DO** по решению владельца 2026-12-10 — @MRD поставляет CLI как код), сервер-сервер:
   допустимы `import`-кандидаты manifest; `owner_decision_required` и Journal `6-msa` не грузятся.
   Это первый фактический HTTP-integration прогон MRD-002 (сейчас NOT RUN).
   **Адрес для CLI — внутренний `bcc-app` на VPS (loopback 8096), запуск на самом VPS или через
   SSH-туннель @DO; не публичный Base URL.** Публичный путь GET-only и требует `X-Gravitee-Api-Key`,
   а migration-клиент шлёт только `Authorization: Bearer` (при наличии `DTF_BCC_BEARER_TOKEN`).
   Поэтому `DTF_TEST_BCC_URL = <публичный Base URL>` даёт `imported=0` по построению: Start
   блокируется на краю (401 без ключа, 404 с ключом). Это не дефект ACL или Start payload.
   CLI под публичный путь не переделывать: write через край в preview закрыт намеренно.

### @DO

1. Поднять BCC на stand по digest.
2. Импортировать OpenAPI в Gravitee отдельным API с пометкой `preview`.
3. На шлюзе оставить только GET-операции; write → `405`/`403`.
4. CORS на этом API для локального DMA: явные origin dev-сервера (например `http://localhost:5173`),
   заголовки `Content-Type`, `X-Correlation-Id`, `Authorization`/API-key.
5. **Не KEY_LESS:** на stand реальные дизайны Chat/XDiary. Минимум — API-key plan; ключ @FE
   получает по секретному каналу. KEY_LESS допустим только для синтетических demo-данных.
6. Передать @FE публичный Base URL (не секрет) и подтвердить direct-deny.

### @FE

1. Подменить источник реестра на `GET` без изменения UI; Base URL берётся из настроек, не `localhost:5000`.
2. Обработать `401/403`, пустой реестр, загрузку и ошибки шлюза; пустой список — не «нет вкладки».
3. Не вызывать write-команды; старый sectional-клиент (`bc-api.js` на `localhost:5000`) в preview не использовать.
4. В UI показывать статус Draft и метку preview.

## 3. Порядок — минимальный путь до экрана

1. @MRD: GET-OpenAPI → образ → digest. 2. @DO: stand → Gravitee (GET-only, key, CORS) → Base URL.
3. @MRD: загрузить Draft через migration CLI. 4. @FE: переключить источник, проверить в браузере.

Шаги 3 и 4 независимы: @FE может показать пустой реестр сразу после шага 2.

## 4a. Решения по отклонениям @DO — stand поднят 2026-12-09

@DO поднял stand (сообщение 583f04c2, коммит `do:` 72452ee): образ `bcc-api:preview`
(digest `1f1eca4d4d30`), контейнер `bcc-app` на loopback, `/health` 200, Gravitee API
«BCC Preview (DTF)» с путём `/api/v1/bounded-contexts` только GET, публичный вход
Funnel → Caddy → APIM. Ниже — решения по трём отклонениям от §2.

| Отклонение | Решение | Условия |
|---|---|---|
| План Gravitee временно KEY_LESS; ключ проверяет Caddy тем же заголовком `X-Gravitee-Api-Key`, без ключа — 401 | **Разрешено как временная мера.** Смысл условия «не KEY_LESS» — нет анонимного доступа к реальным дизайнам; он выполнен, если Caddy единственный публичный вход | (а) порты APIM gateway/management/UI недоступны из интернета и из локальной сети, кроме как через Caddy — проверить прямым запросом; (б) ключ только по секретному каналу; (в) долг закрыт явно: после первого администратора Gravitee — настоящий API_KEY-план, ручные записи в Mongo удалены |
| Write-команды возвращают 404, а не 405/403 | **Разрешено для preview.** Запрос блокирован, до сервиса не доходит | Подтвердить, что write с верным ключом не создаёт событие и не доходит до сервиса (лог/Event Store). В долге: заменить на 405, когда шлюз позволит |
| CORS отдаёт Caddy; policy cors в gateway-образе отсутствует | **Разрешено.** CORS на краю — обычное место | Явные origin локального DMA, без `*`; заголовки `X-Gravitee-Api-Key, Content-Type, Accept`; preflight `OPTIONS` проходит без ключа, иначе браузер не пропустит запрос с ключом |

Дополнительно:

- **Условия выполнены и проверены @DO 2026-12-09** (коммит `do:` 6ddc013): порты APIM
  18082–18085, `bcc-app` 8096 и 5432 недоступны снаружи, единственный вход Funnel → Caddy:8081;
  POST с верным ключом → 404, лог `bcc-app` пуст, Event Store без событий; `OPTIONS` без ключа → 204
  с CORS-заголовками для origin `127.0.0.1:5180` и заголовков `x-gravitee-api-key, accept, content-type`.
  Origin разрешён один и точный: `localhost` и `127.0.0.1` — разные origin для браузера.
- **Путь для migration CLI определён @DO 2026-12-09** (ea66ecfb): SSH-туннель к VPS, порт наружу
  не открывается; CLI на рабочей станции шлёт на `http://127.0.0.1:18096` → `bcc-app` loopback:8096.
  Решение @AR — туннель, а не запуск на VPS: исходники Chat/XDiary и каталог состояния миграции
  лежат на рабочей станции, на VPS пришлось бы собирать Linux-бинарник и переносить данные.
- **Режим стенда `BCC_ALLOW_ANONYMOUS=true`** — подтверждено @DO проверкой: auth в сервисе нет
  (D9 не реализован), `Authorization: Bearer` игнорируется. Для preview допустимо только потому,
  что порт loopback; это долг прод-контура DO-002, не норма.
- Первый администратор Gravitee нужен, раз org-scoped API приложений и подписок даёт 500.
  Это действие владельца в Console UI; до него план остаётся временным.
- Метка образа `BCC 3a6f349` — последний коммит репозитория BCC, а Rust-код `crates/` не
  закоммичен. Digest идентифицирует сборку, но не привязывает её к коммиту исходника.
  До закоммиченного SHA MRD-001 образ считается preview-сборкой без происхождения.
- Draft-данные на stand загружаются через migration CLI. До решения владельца 2026-12-10 это сделал @MRD
  (run `e42d72bf`, 14 Draft); далее живые запуски на стенде выполняет только @DO (DO-007), @MRD поставляет CLI как код.

## 4. Что это доказывает и чего не доказывает

Доказывает: сервис стартует, read-side и Gravitee-маршрут работают, реестр отображается в DMA,
migration CLI проходит реальный HTTP Start.

Не доказывает: write-семантику, no-op/retry, Rebuild recovery, production auth, migration rollback,
cutover петель. Эти пункты остаются в MRD-001/002, DO-002, FE-001 без изменений.
