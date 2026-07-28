# CSV-аудит и дедупликация

## Запуск

```text
python -m outreach_skill csv audit-and-correct --input <input.csv> --output <new-output-dir> [--suppression <suppression.csv>] [--output-root <approved-dir>]
```

`companies deduplicate` использует тот же детерминированный контракт. Вход читается только один раз и не перезаписывается. Output directory создаётся новым; повторный вызов с тем же input и совместимым checkpoint возвращает прежние результаты.

## Вход

- UTF-8 и UTF-8 BOM;
- delimiters: comma, semicolon, tab, pipe;
- исходный порядок строк сохраняется для оставшихся записей;
- пустые или неоднозначные заголовки, лишние ячейки и повреждённая CSV-разметка возвращают явную ошибку;
- распознаваемые поля: `company_name`, `domain`, `website`, `email`, `email_status`, `lpr_name`, `lpr_title` и их документированные aliases.

## Нормализация

Исходные значения остаются в исходных колонках. Нормализованные значения добавляются в новые поля: `normalized_company_name`, `normalized_domain`, `normalized_website_url`, `normalized_email`, `normalized_lpr_name`, `normalized_lpr_title`.

Синтаксически корректный email получает только `UNKNOWN`, если отсутствует реально доступная проверка. Вычисленный pattern не становится `VERIFIED`. Входные `CATCH_ALL`, `UNKNOWN`, `LIKELY`, `INVALID` и `CONFLICT` сохраняются с пометкой.

## Дедупликация и suppression

Приоритет exact duplicate: `normalized_domain + normalized_email`. Запись-дубликат не попадает в `corrected_master.csv`, но остаётся в `verification_report.csv` с ссылкой на canonical record.

Fallbacks не сливают записи автоматически:

- одинаковый domain с разными email — manual review;
- одинаковый бренд с разными domains — manual review;
- одинаковый email с разными domains — manual review.

Suppression сопоставляется по email, domain и company до dedup/master output. Без переданного suppression list запись получает `NOT_CHECKED` и blocking manual-review finding.

## Выходы

Каждый запуск создаёт:

- `corrected_master.csv` — оставшиеся строки в исходном порядке с нормализованными полями и statuses;
- `verification_report.csv` — findings: `record_id`, field, original/corrected value, status, reason, source evidence, confidence и manual-review flag;
- `manual_review.csv` — все blocking findings, без потери исходного значения;
- `.outreach_checkpoint.json` — стабильный run ID, hashes входов и counts.

CSV outputs записываются как UTF-8 BOM для совместимости с Excel и Google Sheets. Все format corrections ссылаются на `input_sha256:<hash>`; это provenance входа, а не подтверждение внешнего факта.
