# Режимы и контракты выполнения

## Общий порядок

Перед любым режимом определить доступные capabilities, валидировать входы и создать новый `run_id`. Ошибки возвращать как структурированные записи с `code`, `stage`, `record_id`, `recoverable` и кратким объяснением.

| Режим | Вход | Выход | Ошибка/gate |
|---|---|---|---|
| `run-config intake/defaults/validate` | известный контекст или JSON RunConfig | один intake block, defaults или validation report | `INVALID_RUN_CONFIG` / `CONFIG_NEEDS_INPUT` |
| `icp use/create/update` | JSON, исходные материалы или ответы | versioned ICP | `SCHEMA_VIOLATION` / `NEEDS_INPUT` |
| `offer use/create/update` | JSON, материалы или ответы | versioned offer | `SCHEMA_VIOLATION` / `NEEDS_INPUT` |
| `companies discover` | ICP + source policy | company candidates + evidence | `SOURCE_UNAVAILABLE` |
| `companies deduplicate` | candidates, master, suppression | unique/review/suppressed records | `INVALID_INPUT` |
| `csv audit-and-correct` | input CSV | corrected master + two reports | `SCHEMA_VIOLATION` |
| `contacts enrich` | confirmed companies + role rules | LPR/email candidates | `SOURCE_UNAVAILABLE` |
| `personalization collect/rank/generate` | records, offer, evidence | candidates/ranking/text | `INSUFFICIENT_EVIDENCE` |
| `templates list/load/create/validate` | template or requirements | template/report | `TEMPLATE_INVALID` |
| `sequence generate` | validated record + template | three-email sequence | `SEQUENCE_QA_FAILED` |
| `pipeline full` | RunConfig, including optional pre-discovered `candidate_batches` | `TargetProgress`, JSONL gate/iteration checkpoints, review sidecar | `TARGET_NOT_REACHED` when the verified target cannot be reached |
| `dry-run` | any run plan | plan + diagnostics | invalid configuration |

## Required gates

1. Deduplicate and apply suppression before enrichment.
2. Store evidence before claiming company identity, LPR, email, trigger or personalization fact.
3. Send ambiguous duplicate, conflicting source, unverified email and missing evidence to review.
4. Validate template variables and all three emails before export.
5. Run the central send-ready evaluator only after all prior gates.

`dry-run` never invokes sending or external write adapters. A missing capability is a diagnostic result, not a successful empty search.

## CLI examples

| Mode | Example |
|---|---|
| `run-config intake/defaults/validate` | `python scripts/runtime/outreach.py run-config validate --config run-config.json` |
| `icp use/create/update` | `python scripts/runtime/outreach.py icp use --input icp.json` |
| `offer use/create/update` | `python scripts/runtime/outreach.py offer update --input offer.json` |
| `companies discover` | `python scripts/runtime/outreach.py companies discover --query "synthetic SaaS" --mock-source examples/synthetic/mock-web-source.json` |
| `companies deduplicate` | `python scripts/runtime/outreach.py companies deduplicate --input input.csv --output outputs/dedupe --suppression suppression.csv` |
| `csv audit-and-correct` | `python scripts/runtime/outreach.py csv audit-and-correct --input input.csv --output outputs/audit --suppression suppression.csv` |
| `contacts enrich` | `python scripts/runtime/outreach.py contacts enrich --input company.json` |
| `personalization collect/rank/generate` | `python scripts/runtime/outreach.py personalization rank --company-id company_1 --facts facts.json` |
| `templates list/load/create/validate` | `python scripts/runtime/outreach.py templates validate --input template.json` |
| `sequence generate` | `python scripts/runtime/outreach.py sequence generate --record record.json --template template.json --personalization personalization.json` |
| `pipeline full` | `python scripts/runtime/outreach.py pipeline full --config pipeline.json --output outputs/run-001 --output-root outputs` |
| `dry-run` | `python scripts/runtime/outreach.py dry-run --config pipeline.json` |

`contacts enrich` без подключённого host adapter возвращает `NOT_VERIFIED`; это корректный fallback, а не пустой успешный поиск. В режимах `create/update` агентский слой восстанавливает draft из сырого текста, а Python runtime валидирует полученный JSON и возвращает только критические вопросы.

## Target loop for `FULL_PIPELINE`

Первый плановый пакет равен `ceil(target_verified_companies × initial_overfetch_ratio)`. Каждая запись проходит строгий gate: компания, сайт, country/language, ICP, segment, LPR, личный подтверждённый email, evidence, personalization, QA и suppression. Только все `PASS` увеличивают `verified_count`; role email и статусы `LIKELY`, `CATCH_ALL`, `UNKNOWN`, `PROBABLE`, `CONFLICT`, `MANUAL_REVIEW`, `INSUFFICIENT_EVIDENCE` никогда не засчитываются.

После каждой итерации runtime сохраняет verified/deficit/candidate/rejected/manual-review counts и yield. При дефиците следующий пакет планируется не меньше `ceil(deficit × ratio)` и увеличивается с учётом наблюдаемого отсева. Повторный запуск с тем же config и checkpoint идемпотентен. Если пакеты, разрешённые стратегии или лимиты исчерпаны, статус строго `TARGET_NOT_REACHED`; в отчёте остаются deficit, причина и `manual_review.csv`.
