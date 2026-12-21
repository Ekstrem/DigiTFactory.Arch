# ADR-003: Verification Writer — контракт записи актуальности (2026-12-12)

Статус: принято @AR. Источник: ADR-002 (поле `verification` во всех 5 схемах, заполняется ТОЛЬКО
проверками) + подтверждение @MRD research'ем: endpoint/command/DTO/auth/concurrency контракта
для записи verification не существовало (23e4bb35). Этот документ — тот контракт.

## 1. Проблема

`verification` есть в DTO пяти сервисов (Option, вне ContentHash), но записать его некому и некуда:
нет команды, нет writer'а. Реестр честно показывает «не проверялся» у всех — это правильно,
но ось актуальности не начинает работать никогда.

## 2. Решение

### 2.1. Команда

`POST /api/v1/<artifact>/{id}/verification` у каждого из пяти сервисов.

Тело (`SetVerificationRequest`, camelCase, deny_unknown_fields):

| Поле | Тип | Обязательность | Правило |
|---|---|---|---|
| `verifiedAt` | string (RFC 3339) | required | монотонно неубывающее: запись с `verifiedAt` < текущего → 409 |
| `result` | enum `consistent / drift / unverifiable` | required | иные значения → 400 |
| `serviceSha` | string (7–40 hex) | required | SHA сборки/проверки, не обязан быть HEAD репо |
| `evidence` | string (≤2000) | optional | ссылка/выдержка (CI run, named test) |
| `notes` | string (≤2000) | optional | пояснение drift |

### 2.2. Семантика записи

- `verification` — **параллельная аннотация**, не часть жизненного цикла документа:
  запись НЕ меняет `status` (Published остаётся Published, Revise не нужен),
  НЕ меняет `ContentHash`, НЕ меняет `version` (проверка — не правка дизайна).
- Версия verification — своя: монотонный `verifiedAt` (старшая запись побеждает,
  равный `verifiedAt` с иным result → 409).
- Удаления verification нет; `unverifiable` — честный терминальный для непроверяемого.

### 2.3. Кто пишет (auth)

- Writer — **процедура проверки** (CI job / named-test runner / parity-gate), не человек и не UI.
- На стенде: тот же край Gravitee, отдельный plan `verification-writer` с тем же ключом на первом
  этапе (права на уровне плана, не нового секрета). JWT-этап (MRD-012) — отдельный субъект
  `svc-verification`.
- Клиент DMA verification НЕ пишет и не редактирует (только отображает result по LM-009).

### 2.4. Что пишется первым

Пять контекстов DTF (BCC / Aggregate Design Canvas / Command / Query / MV): у них есть и документы дизайна, и реализация, и guard/parity —
первая честная запись `consistent` с `serviceSha` пятого/шестого SHA и evidence = CI run.

## 3. Следствия

- @MRD: endpoint + DTO + named tests (`set_verification_writes_annotation_without_version_bump`,
  `set_verification_rejects_older_verified_at`, `set_verification_rejects_unknown_result`,
  `published_status_unchanged_after_set_verification`).
- @DO: plan `verification-writer` в Gravitee; первый writer-job после выкатки.
- Обратная совместимость: читатели видят `verification: null` до первой записи — уже так.
- Клиент: `registry_summary.py` отображает result (уже умеет); UI — по FE-013 позже.
