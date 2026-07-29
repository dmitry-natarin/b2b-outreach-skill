# B2B Outreach Skill

Skill для подготовки проверяемых B2B outreach-данных: ICP и оффер, CSV-аудит и дедупликация, обогащение компаний и ЛПР, evidence-first персонализация и цепочка из трёх писем.

## Ограничения

Skill не отправляет письма, не пишет в CRM и не обходит ограничения сайтов. Он не выдумывает компании, контакты, email, кейсы, новости, метрики или источники. Любая неподтверждённая информация уходит в ручную проверку.

## Установка

Для локального использования откройте папку Skill в совместимом ChatGPT Work или Codex окружении. Для разработки Python-части используйте Python 3.10+:

```text
python -m pip install -e ".[test]"
```

Переносимый ZIP собирается из runtime allowlist; он не включает tests, документацию разработки, логи, входные данные или секреты. Инструкция и команда сборки: [docs/development.md](docs/development.md).

## Быстрый старт

1. Скопируйте `config.example.json` в локальный runtime-config вне Git и включите только доступные источники.
2. Сформируйте полный безопасный `RunConfig` со значениями по умолчанию:

```text
python -m outreach_skill run-config defaults
```

3. Сохраните вывод вне Git как `run-config.json` и проверьте его без внешних действий:

```text
python -m outreach_skill run-config validate --config run-config.json
python -m outreach_skill dry-run --config run-config.json
```

Defaults используют `FULL_PIPELINE`, target 50, запас 1.20, `RU`/`ru`, доступные источники, стандартный шаблон и встроенные нормализованные профили Polza Agency. Валидный загруженный ICP или offer имеет приоритет над встроенным.

4. Проверьте контракты:

```text
python -m unittest discover -s tests -v
```

5. Проверьте и дедуплицируйте CSV в новую output-папку:

```text
python -m outreach_skill csv audit-and-correct --input input.csv --output outputs/audit-001 --suppression suppression.csv
```

Команда создаёт `corrected_master.csv`, `verification_report.csv`, `manual_review.csv` и checkpoint. Она не изменяет входной CSV и не выполняет внешних действий.

## Режимы

Предусмотрены: `run-config intake/defaults/validate`, `icp use/create/update`, `offer use/create/update`, `companies discover/deduplicate`, `csv audit-and-correct`, `contacts enrich`, `personalization collect/rank/generate`, `templates list/load/create/validate`, `sequence generate`, `pipeline full` и `dry-run`.

Входы, выходы и ошибки определены в [references/workflows.md](references/workflows.md). Канонический обменный формат — JSON/JSONL; CSV используется для импорта и экспорта.

## Источники и адаптеры

Ядро не требует конкретного API. Разрешённый приоритет: пользовательские файлы, авторизованный connector/MCP, web search, ручное подтверждение. Адаптеры и fallback описаны в [references/source-adapters.md](references/source-adapters.md).

```text
python scripts/runtime/outreach.py capabilities inspect
python scripts/runtime/outreach.py companies discover --query "synthetic SaaS" --mock-source examples/synthetic/mock-web-source.json
```

В пустом окружении web search, connector, MCP и API честно отображаются как недоступные. Вторая команда использует только синтетическую локальную фикстуру и не выполняет сетевой запрос; она показывает формат evidence-first discovery.

## Персонализация и цепочка

Перед персонализацией нужен факт с evidence ID, источником и датой. При отсутствии такого факта режим возвращает `INSUFFICIENT_EVIDENCE`. Стандартный шаблон содержит буквальную переменную `{{персонализация}}`, которую runtime не подставляет автоматически.

```text
python scripts/runtime/outreach.py personalization rank --company-id company_1 --facts facts.json
python scripts/runtime/outreach.py icp check --input icp-draft.json
python scripts/runtime/outreach.py offer check --input offer-draft.json
python scripts/runtime/outreach.py templates validate --input template.json
python scripts/runtime/outreach.py sequence generate --record record.json --template template.json --personalization personalization.json
```

Правила ICP/offer, ranking, шаблонов и трёх писем собраны в [references/personalization-and-templates.md](references/personalization-and-templates.md).

## Безопасная настройка и dry-run

Не сохраняйте ключи, cookies или реальные базы в репозитории. `dry-run` не вызывает sending/write adapters и не меняет внешние системы. Правила evidence, suppression и `SEND_READY` находятся в [references/safety-and-review.md](references/safety-and-review.md).

## Единый intake и RunConfig

В агентском режиме без `RunConfig` Skill задаёт один общий блок вопросов о режиме, target, стране и языках, сегментах, источниках, ICP/оффере, input CSV, suppression list и шаблонах. Значения, уже переданные пользователем или в файлах, повторно не запрашиваются. Ответ `использовать значения по умолчанию` создаёт полный конфигурационный объект без второго раунда вопросов.

Runtime остаётся неинтерактивным:

```text
python -m outreach_skill run-config intake
python -m outreach_skill run-config intake --known known-values.json
python -m outreach_skill run-config defaults
python -m outreach_skill run-config validate --config run-config.json
python -m outreach_skill dry-run --config run-config.json
```

`RunConfig` проверяется до внешних запросов и записи пользовательских результатов. Country и language являются параметрами конкретного запуска и не изменяют сохранённый ICP. Для `FULL_PIPELINE` runtime планирует первый пакет не меньше `ceil(target × 1.20)`, считает только записи, прошедшие все 11 проверок target gate, и при дефиците запускает следующий пакет с учётом наблюдаемого отсева. Уже обнаруженные пакеты передаются через необязательное поле `candidate_batches`; при их исчерпании результат остаётся `TARGET_NOT_REACHED` с точным deficit и sidecar ручной проверки. Legacy contract одной записи сохранён отдельно.

Успешный `FULL_PIPELINE` создаёт один пользовательский файл: `target_companies.csv` в UTF-8 BOM или `target_companies.xlsx`, если в `output.format` явно выбран `XLSX`. В XLSX есть ровно один лист `Целевые компании`. Заголовки и статусы в обоих форматах русскоязычные; непрошедшие gate записи, checkpoints и `manual_review.csv` остаются отдельными техническими файлами.

## Форматы и тесты

Контракты данных находятся в [schemas/outreach-contracts.schema.json](schemas/outreach-contracts.schema.json); канонические CSV-поля — в [assets/csv-templates/canonical-columns.json](assets/csv-templates/canonical-columns.json). Одна команда тестов приведена выше.

Для совместимого legacy сквозного запуска создайте JSON с `icp`, `offer`, `record`, `facts` и опциональным `template`; затем используйте `dry-run` или `pipeline full`. Pipeline создаёт `outreach_sequences.csv`, `manual_review.csv`, отчёт и безопасный checkpoint, но никогда не отправляет письма.

## Известные ограничения

- доступные web/connectors/MCP/API определяются в момент запуска;
- преобразование сырого ICP/offer и формулировка текста выполняются агентским слоем; локальный runtime валидирует структурированный draft;
- встроенные Polza Agency профили сформированы только из предоставленного профиля и не содержат кейсов, метрик или гарантий;
- вычисленный email pattern не подтверждает существование ящика;
- `CATCH_ALL` и `UNKNOWN` не становятся автоматически send-ready;
- стандартная последовательность сохраняет `{{персонализация}}` отдельной переменной до ручной проверки;
- отправка — вне первой версии.
