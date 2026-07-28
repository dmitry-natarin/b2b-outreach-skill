# Режимы и контракты выполнения

## Общий порядок

Перед любым режимом определить доступные capabilities, валидировать входы и создать новый `run_id`. Ошибки возвращать как структурированные записи с `code`, `stage`, `record_id`, `recoverable` и кратким объяснением.

| Режим | Вход | Выход | Ошибка/gate |
|---|---|---|---|
| `icp use/create/update` | JSON, исходные материалы или ответы | versioned ICP | `SCHEMA_VIOLATION` / `NEEDS_INPUT` |
| `offer use/create/update` | JSON, материалы или ответы | versioned offer | `SCHEMA_VIOLATION` / `NEEDS_INPUT` |
| `companies discover` | ICP + source policy | company candidates + evidence | `SOURCE_UNAVAILABLE` |
| `companies deduplicate` | candidates, master, suppression | unique/review/suppressed records | `INVALID_INPUT` |
| `csv audit-and-correct` | input CSV | corrected master + two reports | `SCHEMA_VIOLATION` |
| `contacts enrich` | confirmed companies + role rules | LPR/email candidates | `SOURCE_UNAVAILABLE` |
| `personalization collect/rank/generate` | records, offer, evidence | candidates/ranking/text | `INSUFFICIENT_EVIDENCE` |
| `templates list/load/create/validate` | template or requirements | template/report | `TEMPLATE_INVALID` |
| `sequence generate` | validated record + template | three-email sequence | `SEQUENCE_QA_FAILED` |
| `pipeline full` | run config | stage checkpoints + exports | required stage failure |
| `dry-run` | any run plan | plan + diagnostics | invalid configuration |

## Required gates

1. Deduplicate and apply suppression before enrichment.
2. Store evidence before claiming company identity, LPR, email, trigger or personalization fact.
3. Send ambiguous duplicate, conflicting source, unverified email and missing evidence to review.
4. Validate template variables and all three emails before export.
5. Run the central send-ready evaluator only after all prior gates.

`dry-run` never invokes sending or external write adapters. A missing capability is a diagnostic result, not a successful empty search.
