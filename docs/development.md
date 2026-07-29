# Разработка и проверка

## Одна команда тестов

```text
python scripts/dev/run_tests.py
```

Тесты используют только синтетические `.test`/`.invalid` данные и временную папку `work` вне Git root. Они включают unit, schema, integration и end-to-end запуск pipeline с checkpoint/resume.

## Локальный pipeline

`dry-run` не создаёт файлов и не вызывает источники или send adapters:

```text
python scripts/runtime/outreach.py dry-run --config pipeline.json
python scripts/runtime/outreach.py pipeline full --config pipeline.json --output outputs/run-001 --output-root outputs
```

`pipeline full` с legacy one-record config создаёт `pipeline_report.json`, `outreach_sequences.csv`, `manual_review.csv` и checkpoint. С `RunConfig` он создаёт один пользовательский `target_companies.csv` (UTF-8 BOM) либо `target_companies.xlsx` с единственным листом `Целевые компании`, а также отдельные target/iteration/gate checkpoints и `manual_review.csv`. Отправка всегда выключена.

## Переносимый ZIP

Собирайте ZIP только вне Git root по allowlist:

```text
python scripts/dev/build_package.py --output ..\..\work\b2b-outreach-skill-preflight.zip
```

В архив входят одна корневая папка `b2b-outreach-skill/`, runtime, формальные схемы, references, безопасные examples, конфигурация и `PACKAGE_MANIFEST.json`. Рядом создаётся `.sha256`. Тесты, dev-документация, `.git`, кэши, служебные инструкции агента, реальные данные и логи исключены.
