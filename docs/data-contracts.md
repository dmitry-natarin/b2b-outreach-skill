# Контракты данных B2B Outreach Skill

Статус: принято для этапа S01
Версия контракта: `1.0.0-draft`

## 1. Общие правила

- Канонический runtime-формат — JSON или JSONL.
- CSV является плоским импортом/экспортом и не заменяет канонические сущности.
- Все timestamps — RFC 3339 UTC.
- Все сущности содержат `schema_version`, `id`, `created_at`, `updated_at`.
- Неизвестное значение хранится как `null` с объяснимым статусом, а не как пустая выдуманная строка.
- Критическое значение хранится в `Claim<T>`.
- Evidence не встраивается копией в каждую сущность: claims ссылаются на immutable evidence ledger.
- Enum values сохраняются в верхнем регистре.
- Дополнительные неизвестные поля запрещены формальной схемой, кроме явно обозначенных `extensions`.

## 2. Базовые типы

### 2.1 Claim

```json
{
  "value": "example.test",
  "status": "CONFIRMED",
  "confidence": 0.96,
  "evidence_ids": ["ev_..."],
  "observed_at": "2026-07-28T10:00:00Z",
  "notes": null
}
```

Поля:

| Поле | Тип | Обязательное | Правило |
|---|---|---:|---|
| `value` | любой schema-defined type или `null` | да | `null` допустим только для неположительного статуса |
| `status` | `ClaimStatus` | да | не подменяется confidence |
| `confidence` | number 0..1 | да | оценка уверенности, не вероятность существования |
| `evidence_ids` | array[string] unique | да | непустой для `CONFIRMED` |
| `observed_at` | datetime/null | да | когда значение наблюдалось |
| `notes` | string/null | да | краткая причина/ограничение |

`ClaimStatus`:

- `CONFIRMED`;
- `PROBABLE`;
- `INFERRED`;
- `CONFLICT`;
- `NOT_VERIFIED`;
- `STALE`;
- `INVALID`;
- `NOT_APPLICABLE`;
- `INSUFFICIENT_EVIDENCE`.

Только `CONFIRMED` является автоматически подтверждённым.

### 2.2 Evidence

```json
{
  "schema_version": "1.0.0-draft",
  "id": "ev_...",
  "subject_type": "COMPANY",
  "subject_id": "company_...",
  "field_path": "/domain",
  "value_snapshot": "example.test",
  "source_url": "https://example.test/about",
  "source_id": null,
  "source_type": "OFFICIAL_WEBSITE",
  "evidence_excerpt": "Public source excerpt limited to the relevant fact.",
  "published_at": null,
  "retrieved_at": "2026-07-28T10:00:00Z",
  "confidence": 0.96,
  "verification_status": "CORROBORATED",
  "content_hash": "sha256:...",
  "adapter_id": "web-search",
  "created_at": "2026-07-28T10:00:00Z",
  "updated_at": "2026-07-28T10:00:00Z"
}
```

Обязательные поля:

- `subject_type`, `subject_id`, `field_path`;
- `value_snapshot`;
- ровно одно или оба из `source_url`, `source_id`;
- `source_type`;
- `evidence_excerpt`;
- `published_at`, если применимо;
- `retrieved_at`;
- `confidence`;
- `verification_status`;
- `adapter_id`.

`EvidenceVerificationStatus`:

- `OBSERVED` — значение присутствует в одном источнике;
- `CORROBORATED` — подтверждено допустимой независимой проверкой;
- `CONFLICTING` — есть несовместимый источник;
- `STALE` — факт более не считается текущим;
- `UNVERIFIED` — источник/значение не удалось проверить;
- `INVALID_SOURCE` — источник не соответствует политике.

Evidence immutable по содержанию. Новая проверка создаёт новую запись.

### 2.3 Error

```json
{
  "code": "SOURCE_UNAVAILABLE",
  "stage": "CONTACTS_ENRICH",
  "record_id": "record_...",
  "message": "No eligible source adapter is available.",
  "recoverable": true,
  "details": {},
  "occurred_at": "2026-07-28T10:00:00Z"
}
```

Основные codes:

- `INVALID_INPUT`;
- `SCHEMA_VIOLATION`;
- `CAPABILITY_UNAVAILABLE`;
- `SOURCE_UNAVAILABLE`;
- `SOURCE_RATE_LIMITED`;
- `SOURCE_TIMEOUT`;
- `SOURCE_AUTH_FAILED`;
- `OUTPUT_PATH_DENIED`;
- `RUNTIME_UNAVAILABLE`;
- `INSUFFICIENT_EVIDENCE`;
- `CONFLICT_REQUIRES_REVIEW`;
- `SUPPRESSION_NOT_CHECKED`;
- `TEMPLATE_INVALID`;
- `SEQUENCE_QA_FAILED`;
- `SENDING_DISABLED`;
- `INTERNAL_ERROR`.

## 3. ICP

```text
ICP
  id, schema_version, version
  name
  geography[]
  industries.priority[]
  industries.acceptable[]
  industries.excluded[]
  company_size
  business_models[]
  sales_models[]
  firmographic_criteria[]
  technographic_criteria[]
  behavioral_criteria[]
  target_roles[]
  fallback_roles[]
  required_signals[]
  positive_triggers[]
  hard_exclusions[]
  scoring
  source_material_ids[]
  status
  created_at, updated_at
```

Ключевые структуры:

- `geography`: country/region/city плюс include/exclude.
- `company_size`: измеримые диапазоны employees/revenue; единицы и currency обязательны при наличии значения.
- `Criterion`: `field`, `operator`, `value`, `weight`, `required`, `rationale`.
- `RoleRule`: `titles`, `functions`, `seniority`, `priority`, `fallback_condition`.
- `scoring`: отдельные versioned `fit_weights`, `trigger_weights`, thresholds и hard-exclusion policy.

`ICPStatus`: `DRAFT`, `VALID`, `NEEDS_INPUT`, `SUPERSEDED`.

Validation:

- нельзя одновременно включить и исключить один канонический industry/geography;
- должны быть измеримые target criteria или `NEEDS_INPUT`;
- hard exclusion имеет приоритет над scoring;
- веса и пороги являются config, а не фактом.

## 4. Offer

```text
Offer
  id, schema_version, version
  name
  target_problem: Claim
  solution: Claim
  expected_outcomes[]: Claim
  differentiators[]: Claim
  evidence_cases[]: OfferCase
  allowed_claims[]
  prohibited_claims[]
  cta_options[]
  limitations[]
  target_segments[]
  status
  created_at, updated_at
```

`OfferCase` содержит `case_id`, `statement: Claim`, `metrics[]: Claim`, `applicability`, `limitations`.

`OfferStatus`: `DRAFT`, `VALID`, `NEEDS_INPUT`, `SUPERSEDED`.

Неподтверждённый case/metric не может использоваться в письме. `allowed_claims` не повышает verification status; он только ограничивает формулировки.

## 5. Company

```text
Company
  id, schema_version
  source_record_id
  legal_name: Claim
  brand_name: Claim
  domain: Claim
  website_url: Claim
  geography: Claim
  industries[]: Claim
  employee_range: Claim
  revenue_range: Claim
  business_model: Claim
  sales_model: Claim
  technologies[]: Claim
  signals[]: Trigger reference
  fit_score
  trigger_score
  hard_exclusions[]
  qualification_status
  duplicate_status
  suppression_status
  created_at, updated_at
```

`QualificationStatus`: `UNASSESSED`, `QUALIFIED`, `DISQUALIFIED`, `MANUAL_REVIEW`.

`DuplicateStatus`: `UNASSESSED`, `UNIQUE`, `EXACT_DUPLICATE`, `POSSIBLE_DUPLICATE`, `MERGED_WITH_PROVENANCE`.

Основной duplicate key:

1. normalized domain, если подтверждён;
2. normalized email для contact-level duplicate.

Fallback name/geography/website similarity только создаёт `POSSIBLE_DUPLICATE`; автоматическое слияние запрещено.

`fit_score` и `trigger_score`:

```json
{
  "value": 72.0,
  "config_version": "scoring-1",
  "reasons": [{"criterion_id": "c1", "points": 20, "explanation": "..."}],
  "calculated_at": "2026-07-28T10:00:00Z"
}
```

## 6. Person / LPR

```text
Person
  id, schema_version
  company_id
  full_name: Claim
  first_name: Claim
  last_name: Claim
  title: Claim
  function: Claim
  seniority: Claim
  current_company_relation: Claim
  public_profile_url: Claim
  candidate_rank
  lpr_status
  created_at, updated_at
```

`LprStatus`:

- `LPR_VERIFIED`;
- `LPR_PROBABLE`;
- `LPR_CONFLICT`;
- `LPR_NOT_FOUND`;
- `MANUAL_REVIEW`.

Для `LPR_VERIFIED` обязательны:

- confirmed full name;
- confirmed title/function;
- confirmed current company relation;
- непросроченное evidence.

Company хранит один `primary_lpr_id` и до заданного лимита `alternate_lpr_ids`. Одновременная отправка нескольким сотрудникам одной компании выключена.

## 7. Email

```text
EmailAddress
  id, schema_version
  person_id
  company_id
  address: Claim
  normalized_address
  domain
  address_type
  discovery_method
  email_status
  verification_checks[]
  last_verified_at
  created_at, updated_at
```

`AddressType`: `PERSONAL_BUSINESS`, `ROLE_BASED`, `FALLBACK`.

`DiscoveryMethod`: `PUBLIC_SOURCE`, `AUTHORIZED_CONNECTOR`, `API`, `PATTERN_INFERRED`, `MANUAL`.

`EmailStatus`:

- `VERIFIED`;
- `LIKELY`;
- `CATCH_ALL`;
- `UNKNOWN`;
- `INVALID`;
- `CONFLICT`.

Правила:

- `PATTERN_INFERRED` не может автоматически получить `VERIFIED`;
- `INVALID` исключается;
- `LIKELY`, `CATCH_ALL`, `UNKNOWN`, `CONFLICT` идут в review;
- отсутствие MX/SMTP/API capability оставляет `UNKNOWN`, а не симулирует проверку.

## 8. Trigger

```text
Trigger
  id, schema_version
  company_id
  person_id?
  type
  fact: Claim
  occurred_at: Claim
  freshness_class
  relevance_tags[]
  status
  created_at, updated_at
```

`TriggerType`:

- `NEWS`;
- `PRODUCT_LAUNCH`;
- `MARKET_EXPANSION`;
- `HIRING_GROWTH`;
- `SALES_GROWTH`;
- `COMPANY_CASE`;
- `PARTNERSHIP`;
- `LPR_PUBLICATION`;
- `TECHNOLOGY`;
- `POSITIONING`;
- `OTHER`.

`TriggerStatus`: `ELIGIBLE`, `STALE`, `CONFLICT`, `INSUFFICIENT_EVIDENCE`.

Freshness thresholds находятся в config. `occurred_at` не заменяется `retrieved_at`.

## 9. PersonalizationCandidate

```text
PersonalizationCandidate
  id, schema_version
  company_id
  person_id?
  trigger_id?
  type
  fact_claim: Claim
  offer_link
  scores
  rank
  selection_status
  rejection_reasons[]
  created_at, updated_at
```

`scores` содержит отдельные 0..1:

- `freshness`;
- `specificity`;
- `offer_relevance`;
- `source_reliability`;
- `confidence`;
- `total`;
- `config_version`.

`SelectionStatus`: `CANDIDATE`, `SELECTED`, `ALTERNATE`, `REJECTED`, `MANUAL_REVIEW`.

Сохраняется один `SELECTED` и не более трёх `ALTERNATE`, у каждого — причина выбора/отклонения.

## 10. Personalization

```text
Personalization
  id, schema_version
  candidate_id
  company_id
  person_id?
  text
  language
  source_evidence_ids[]
  generation_constraints[]
  status
  qa_findings[]
  created_at, updated_at
```

`PersonalizationStatus`: `DRAFT`, `VALID`, `INSUFFICIENT_EVIDENCE`, `REJECTED`.

`VALID` требует:

- selected candidate с confirmed fact;
- 1–2 предложения;
- применимость к конкретной company;
- связь с offer без нового недоказанного диагноза;
- отсутствие общего комплимента;
- source evidence и retrieval date.

## 11. SegmentKey

Сегмент не выводится только из industry или размера компании. Он задаётся тройкой:

```text
SegmentKey
  company_type
  lpr_role
  trigger_type
  canonical_key
  matched_rule_id
  explanation
```

`canonical_key` строится из нормализованных `company_type + lpr_role + trigger_type`. Если любой обязательный компонент не подтверждён, сегмент получает статус `MANUAL_REVIEW` и не выбирает шаблон автоматически.

## 12. EmailTemplate

```text
EmailTemplate
  id, schema_version, version
  name
  language
  allowed_segment_rules[]
  allowed_personalization_types[]
  emails[3]
  required_variables[]
  allowed_claim_ids[]
  status
  validation_findings[]
  created_at, updated_at
```

Каждый email:

```text
position
delay_days
subject_template
body_template
angle
cta_type
```

Contract:

- ровно три элемента;
- delays: `0`, `3`, `5` (третий относительно второго);
- Email 1 содержит буквальную строку `{{персонализация}}`;
- Email 2 имеет иной `angle` либо confirmed case;
- Email 3 имеет `SOFT_CLOSE`;
- все переменные входят в allowlist;
- неподтверждённый case запрещён.

`TemplateStatus`: `DRAFT`, `VALID`, `INVALID`.

## 13. EmailSequence

```text
EmailSequence
  id, schema_version
  record_id
  company_id
  person_id
  email_id
  template_id
  personalization_id
  segment_key
  emails[3]
  qa_status
  qa_findings[]
  send_ready_status
  created_at, updated_at
```

Rendered email:

```text
position
delay_days
subject
body
word_count
cta
angle
claim_ids[]
evidence_ids[]
```

`SequenceQaStatus`: `QA_NOT_RUN`, `QA_PASS`, `QA_FAIL`, `MANUAL_REVIEW`.

`SendReadyStatus`: `NOT_EVALUATED`, `SEND_READY`, `NOT_SEND_READY`, `MANUAL_REVIEW`, `SUPPRESSED`.

QA checks:

- ровно три emails;
- word count каждого body ≤120;
- один понятный low-friction CTA;
- отсутствие неразрешённых variables;
- Email 1 включает отрендеренную подтверждённую персонализацию;
- Email 2 не повторяет Email 1 и использует иной angle/confirmed case;
- Email 3 — soft close;
- нет CAPS abuse, множественных восклицаний и запрещённых claims.

Минимальный CSV export:

```text
record_id,company_name,lpr_name,template_id,personalization_type,
email_1_subject,email_1_body,email_2_delay_days,email_2_subject,
email_2_body,email_3_delay_days,email_3_subject,email_3_body,qa_status
```

Дополнительные безопасные поля: `send_ready_status`, `email_status`, `review_reasons`, `evidence_refs`.

## 14. AuditFinding

```text
AuditFinding
  id, schema_version
  run_id
  record_id
  field
  original_value
  corrected_value
  status
  reason
  evidence_ids[]
  confidence
  requires_manual_review
  created_at, updated_at
```

`AuditStatus`:

- `CONFIRMED`;
- `CORRECTED`;
- `CONFLICT`;
- `NOT_VERIFIED`;
- `NOT_APPLICABLE`.

`CORRECTED` требует evidence. Без evidence допустим только proposed correction с `NOT_VERIFIED` и `requires_manual_review=true`.

Обязательные outputs:

- `corrected_master.csv`;
- `verification_report.csv`;
- `manual_review.csv`.

## 15. SuppressionRecord

```text
SuppressionRecord
  id, schema_version
  scope
  normalized_value
  reason
  source_id
  effective_from
  expires_at
  status
  created_at, updated_at
```

`scope`: `EMAIL`, `DOMAIN`, `COMPANY`, `PERSON`.

`SuppressionStatus`: `ACTIVE`, `EXPIRED`, `REVOKED`.

Результат проверки для outreach record:

```json
{
  "status": "CLEAR",
  "checked_at": "2026-07-28T10:00:00Z",
  "suppression_source_hashes": ["sha256:..."],
  "matched_record_ids": []
}
```

`SuppressionCheckStatus`: `NOT_CHECKED`, `CLEAR`, `MATCHED`, `ERROR`.

Только `CLEAR` проходит send-ready gate. Отсутствующий suppression input не трактуется как `CLEAR` без явной подтверждённой политики пустого списка.

## 16. RunMetadata

```text
RunMetadata
  id, schema_version
  mode
  dry_run
  started_at, completed_at
  status
  contract_version
  config_version
  input_files[]
  output_root
  capabilities[]
  adapters[]
  checkpoints[]
  counts
  errors[]
  warnings[]
  created_at, updated_at
```

Input file record: `path_label`, `sha256`, `size`, `encoding`, `delimiter`, `row_count`; абсолютный пользовательский путь в переносимый отчёт не включается.

`RunStatus`: `STARTED`, `COMPLETED`, `COMPLETED_WITH_REVIEW`, `FAILED`, `CANCELLED`.

Checkpoint:

```text
stage
status
input_hashes[]
output_hashes[]
started_at, completed_at
record_counts
error_codes[]
```

## 17. ManualReviewItem

```text
ManualReviewItem
  id, schema_version
  run_id
  record_id
  entity_type
  entity_id
  field_path?
  reason_code
  severity
  summary
  candidate_values[]
  evidence_ids[]
  blocking
  resolution
  status
  created_at, updated_at
```

`ReviewStatus`: `OPEN`, `RESOLVED`, `WAIVED`, `OBSOLETE`.

`WAIVED` не превращает непроверенный claim в `CONFIRMED`; оно только фиксирует решение пользователя. Blocking item должен быть `RESOLVED` или запись остаётся не send-ready.

## 18. Статусы и переходы

### 18.1 Claim

```text
NOT_VERIFIED -> PROBABLE | INFERRED | CONFIRMED | CONFLICT | INVALID
PROBABLE/INFERRED -> CONFIRMED | CONFLICT | INVALID | STALE
CONFIRMED -> CONFLICT | STALE | INVALID
CONFLICT -> CONFIRMED | NOT_VERIFIED | INVALID
STALE -> CONFIRMED | NOT_VERIFIED | INVALID
INSUFFICIENT_EVIDENCE -> NOT_VERIFIED | PROBABLE | CONFIRMED
```

Переход в `CONFIRMED` требует evidence. Переход из `CONFLICT` требует resolution note и ссылки на evidence.

### 18.2 Outreach record

```text
NEW
 -> IN_PROGRESS
 -> MANUAL_REVIEW | BLOCKED | READY
READY -> SEND_READY
SEND_READY -> SUPPRESSED | STOPPED
```

В базовой версии `SEND_READY` является конечным экспортным состоянием. `STOPPED` резервируется для будущего sending adapter и событий reply/unsubscribe/negative response/hard bounce.

### 18.3 Запрет повышения статуса

Следующие преобразования запрещены:

- `PATTERN_INFERRED` email -> `VERIFIED` без реальной проверки;
- один source -> `CORROBORATED` без независимого основания;
- `CATCH_ALL`/`UNKNOWN` -> `SEND_READY`;
- manual waiver -> `CONFIRMED`;
- LLM-generated statement -> evidence;
- успешный tool call без релевантного результата -> найденный факт.

## 19. CSV flattening

Для `Claim` используются колонки:

```text
<field>
<field>__status
<field>__confidence
<field>__evidence_ids
<field>__observed_at
```

`evidence_ids` сериализуются как JSON array, а не неоднозначная строка с разделителями.

Импорт:

- поддерживает UTF-8 и UTF-8 BOM;
- обнаруживает comma/semicolon/tab только при однозначном результате;
- сохраняет исходный row order и `source_record_id`;
- неизвестные лишние колонки переносит в namespaced `extensions.source_columns`;
- неоднозначные заголовки создают finding и требуют mapping.

Экспорт:

- использует UTF-8 BOM только в профиле совместимости Excel;
- quoting следует RFC 4180-подобным правилам Python `csv`;
- порядок колонок фиксирован контрактом;
- исходный input не является output path.

## 20. Идентификаторы и идемпотентность

- `run_id`, новые evidence и созданные сущности: UUIDv4 с читаемым prefix.
- Импортированный `record_id`: UUIDv5 от `source_file_hash + row_number + normalized stable fields`.
- Повторный запуск с тем же input/config/contract сохраняет record IDs.
- Логическая идентичность outputs сравнивается без volatile timestamps.
- Любое merge/correction сохраняет исходные IDs в provenance.

## 21. Send-ready evaluator

Псевдоконтракт:

```text
evaluate(record):
  require company.domain.status == CONFIRMED
  require company.qualification_status == QUALIFIED
  require company.hard_exclusions is empty
  require suppression_check.status == CLEAR
  require person.lpr_status == LPR_VERIFIED
  require email.email_status == VERIFIED
  require personalization.status == VALID
  require template.status == VALID
  require sequence.qa_status == QA_PASS
  require no open blocking review items
  require no critical run errors
  return SEND_READY
```

Любой непройденный required gate возвращает `NOT_SEND_READY` или `MANUAL_REVIEW` с перечисленными reason codes. Evaluator не исправляет данные.

## 22. Версионирование

- `schema_version` следует SemVer.
- Несовместимое изменение обязательных полей повышает major.
- Добавление необязательного поля повышает minor.
- Уточнение без изменения формы повышает patch.
- Run фиксирует contract version; смешивание несовместимых major versions запрещено.
- Миграции создают новый output и audit report, не изменяя input.

## 23. RunConfig

`RunConfig` является единственным нормализованным входом кампании. Агентский intake и non-interactive CLI должны получить одинаковый объект до поиска, записи пользовательских результатов или внешних запросов.

```text
RunConfig
  schema_version, id
  mode
  target_verified_companies
  initial_overfetch_ratio
  country
  company_language
  email_language
  report_language
  segments[]
  sources { mode, adapter_ids[] }
  icp { mode, profile_id?, path? }
  offer { mode, profile_id?, path? }
  input_csv?
  suppression_list?
  templates { mode, template_id?, path? }
  stop_limits
  output { root, format }
  dry_run
```

Defaults:

```text
mode = FULL_PIPELINE
target_verified_companies = 50
initial_overfetch_ratio = 1.20
country = RU
company_language = ru
email_language = ru
report_language = ru
sources.mode = AUTOMATIC
templates.mode = STANDARD
output.format = CSV
```

Валидный загруженный ICP/offer имеет приоритет. `BUILTIN` допустим только при наличии реального schema-valid профиля; отсутствующий профиль даёт `CONFIG_NEEDS_INPUT`, а не синтетический оффер. `suppression_list=null` не означает автоматически `CLEAR`: runtime должен разрешить подтверждённую встроенную пустую suppression policy либо остановить target gate.

Порядок разрешения: parse → schema validation → path/capability checks → profile/template resolution → immutable config snapshot → внешние стадии. Ошибка на любом шаге до snapshot не создаёт пользовательский output.

Поля country/language являются параметрами запуска. Их изменение не создаёт новую версию ICP и не мутирует профиль.

S10 runtime реализовал `run-config defaults`, `run-config intake`, `run-config validate --config` и `dry-run --config`. Validation выполняется до output/external actions. S11 реализовал `pipeline full` с `RunConfig` как target loop; legacy one-record contract остаётся совместимым.

## 24. TargetProgress

```text
TargetProgress
  run_id
  target_verified_companies
  initial_candidate_target
  verified_count
  deficit
  candidates_considered
  iterations_completed
  status
  updated_at
```

Инварианты:

- `initial_candidate_target = ceil(target_verified_companies × initial_overfetch_ratio)`;
- `deficit = max(target_verified_companies - verified_count, 0)`;
- `TARGET_REACHED` возможен только при `verified_count >= target_verified_companies`;
- `TARGET_NOT_REACHED` требует `deficit > 0` и документированной причины остановки;
- `candidates_considered` считает прошедшие dedupe/suppression кандидаты, а не необработанные search hits;
- target может быть превышен: все прошедшие gate строки допустимо сохранить.

Статусы: `NOT_STARTED`, `IN_PROGRESS`, `TARGET_REACHED`, `TARGET_NOT_REACHED`, `CANCELLED`.

## 25. IterationResult

```text
IterationResult
  run_id
  iteration_index
  planned_candidates
  discovered_candidates
  new_candidates_after_deduplication
  candidates_considered
  verified_added
  verified_total
  deficit_after_iteration
  strategies_used[]
  exhausted_strategies[]
  stop_reason?
  status
  started_at, completed_at
```

Первая итерация планирует не менее `initial_candidate_target`. Следующая итерация планирует не менее `ceil(deficit × initial_overfetch_ratio)` новых кандидатов и может увеличить пакет по наблюдаемому коэффициенту прохождения gate. Уже рассмотренные company keys не считаются новыми.

Допустимые `stop_reason`: `TARGET_REACHED`, `STRATEGIES_EXHAUSTED`, `STOP_LIMIT_REACHED`, `CAPABILITY_UNAVAILABLE`, `USER_CANCELLED`, `ERROR`. Нулевой прирост не является успехом: при оставшихся стратегиях запускается следующая итерация, иначе run завершается `TARGET_NOT_REACHED`.

## 26. VerificationGateResult

```text
VerificationGateResult
  record_id
  gate_version
  checks {
    company
    website
    country_language
    icp
    segment
    lpr
    personal_email
    evidence
    personalization
    qa
    suppression
  }
  eligible_for_target
  reason_codes[]
  evaluated_at
```

Каждый check имеет `PASS`, `FAIL` или `MANUAL_REVIEW`. `eligible_for_target=true` разрешён только если все одиннадцать checks равны `PASS` и `reason_codes` пуст.

Полностью подтверждённая строка одновременно имеет:

1. подтверждённые company identity и website/domain;
2. подтверждённые country, company language, ICP fit и segment;
3. актуального основного ЛПР со статусом `LPR_VERIFIED` и evidence;
4. персональный рабочий email со статусом строго `VERIFIED`;
5. непустые актуальные evidence IDs и даты для обязательных критических полей;
6. `Personalization.status=VALID`, основанную на подтверждённом факте;
7. валидный template и `EmailSequence.qa_status=QA_PASS`;
8. `SuppressionCheckStatus=CLEAR`;
9. отсутствие blocking review items и critical run errors.

`LIKELY`, `CATCH_ALL`, `UNKNOWN`, `PROBABLE`, role-based email, `CONFLICT`, `MANUAL_REVIEW` и `INSUFFICIENT_EVIDENCE` всегда дают `eligible_for_target=false`.

Target gate строже текущего send-ready evaluator: S11 должен объединить общие проверки в одном детерминированном evaluator, не ослабляя существующую suppression-защиту.

## 27. Пользовательский export и sidecars

Для `FULL_PIPELINE` основной пользовательский результат — один `target_companies.csv` либо один лист `Целевые компании` при `output.format=XLSX`. В него входят только записи с `eligible_for_target=true`. Русские заголовки определяются фиксированной версией `canonical-columns.json`.

CSV кодируется как UTF-8 BOM для Excel и Google Sheets. XLSX содержит ровно один worksheet `Целевые компании`; титульные, summary, поясняющие и технические листы запрещены. Порядок колонок: идентификатор записи, компания, сайт, страна, сегмент, ЛПР, должность ЛПР, рабочий email, статус email, персонализация, статус QA, доказательства, статус проверки, готовность к отправке.

Технические данные остаются отдельными sidecar-файлами:

- `run_metadata.json`;
- `target_progress.json`;
- `iteration_results.jsonl`;
- `verification_report.csv`;
- `manual_review.csv`;
- checkpoint.

Sidecars не являются листами пользовательской таблицы. Режим `CSV_AUDIT_AND_CORRECT` сохраняет прежний отдельный контракт `corrected_master.csv`, `verification_report.csv`, `manual_review.csv` и не подменяется target export.

## 28. S09 contract examples

- `examples/synthetic/run-config-defaults.json`;
- `examples/synthetic/target-progress.json`;
- `examples/synthetic/iteration-result.json`;
- `examples/synthetic/verification-gate-pass.json`.

Все примеры синтетические. Ссылки на будущие builtin profile IDs в default config являются контрактом разрешения профиля, а не утверждением о фактах Polza Agency; соответствующие profile assets должны быть подтверждены и добавлены на S10.
