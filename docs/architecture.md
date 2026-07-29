# Архитектура B2B Outreach Skill

Статус: принято для этапа S01
Дата решения: 2026-07-28

## 1. Назначение и границы

`b2b-outreach-skill` — переносимый Skill для подготовки проверяемых данных B2B-аутрича: ICP и оффера, списка компаний, ЛПР и email, доказательств, персонализации и цепочки из трёх писем.

Базовая версия:

- работает без обязательного proprietary API;
- не отправляет письма и не изменяет внешние системы;
- не обходит ограничения сайтов и сервисов;
- не превращает предположение в подтверждённый факт;
- сохраняет входные файлы неизменными;
- выдаёт `SEND_READY` только после прохождения всех детерминированных и evidence-gates.

Реальная отправка, запись в CRM и платные API остаются внешними адаптерами и требуют отдельного явного подтверждения.

## 2. Проверенный контракт Skill

Официальная документация на дату решения определяет Skill как папку с обязательным `SKILL.md` и необязательными `scripts/`, `references/`, `assets/` и `agents/openai.yaml`.

Обязательные свойства:

- `SKILL.md` начинается с YAML frontmatter, содержащего `name` и `description`;
- `description` определяет неявную активацию;
- подробный процесс и ограничения находятся в теле `SKILL.md`;
- ресурсы загружаются по необходимости;
- scripts применяются для детерминированной обработки;
- live data, аутентификация и контролируемые действия относятся к MCP/connector-слою, а не к самому Skill.

Standalone-папка подходит для локальной установки и репозиторного использования. Для широкого распространения OpenAI рекомендует plugin-упаковку. Требуемый проектом ZIP остаётся переносимым standalone-артефактом; структура не препятствует последующей упаковке в skills-only plugin.

Официальное текущее название приоритетной среды — **ChatGPT Work**. Упоминание “ChatGPT Works” в исходном ТЗ трактуется как прежнее/неточное название той же целевой среды.

Источники:

- [Build skills — ChatGPT](https://learn.chatgpt.com/docs/build-skills), доступ 2026-07-28.
- [Build skills — OpenAI Developers](https://developers.openai.com/plugins/build/skills), доступ 2026-07-28.
- [Skills concept](https://developers.openai.com/plugins/concepts/skills), доступ 2026-07-28.
- [Get started with ChatGPT Work](https://learn.chatgpt.com/docs/get-started-with-work), доступ 2026-07-28.

## 3. Архитектурный стиль

Используется гибридная архитектура из двух слоёв.

1. **Agent workflow layer**
   - активирует нужный режим;
   - проверяет доступные host tools;
   - задаёт только блокирующие вопросы;
   - выбирает встроенный, web, connector, MCP, API или manual-адаптер;
   - выполняет смысловую работу: извлечение требований, анализ конфликтов, формулировку персонализации и писем;
   - не объявляет внешнее действие выполненным без результата инструмента.

2. **Deterministic runtime layer**
   - Python CLI и модули без обязательного сетевого доступа;
   - валидирует контракты;
   - читает и пишет CSV/JSON;
   - нормализует и дедуплицирует;
   - применяет suppression;
   - вычисляет настраиваемые оценки;
   - проверяет шаблоны, лимиты, статусы и send-ready gates;
   - формирует отчёты и run manifest.

Это разделение позволяет использовать сильные стороны LLM для неоднозначных решений, но оставляет сохранность данных, валидацию и выпуск файлов детерминированными.

## 4. Компоненты

```text
Host (ChatGPT Work / Codex / compatible agent)
│
├── SKILL.md: router, safety rules, mandatory checks
├── references/: workflows, contracts, adapter guide
├── assets/: templates and safe examples
└── scripts/: thin launchers
    │
    └── Python package
        ├── cli                 command parsing and errors
        ├── contracts           schema validation and enums
        ├── io                  safe CSV/JSON read/write
        ├── normalize           domains, email, text, identifiers
        ├── deduplicate         exact and review-only fuzzy matches
        ├── suppression         mandatory exclusion checks
        ├── scoring             configurable fit/trigger scoring
        ├── evidence            evidence ledger and conflict handling
        ├── adapters            source protocol and registry
        ├── pipeline            stage orchestration and checkpoints
        ├── personalization     ranking and evidence gates
        ├── templates           loading and validation
        ├── sequences           three-email generation contract
        ├── audit               corrections and manual-review findings
        └── reporting           CSV/JSON outputs and run manifest
```

### 4.1 Универсальное ядро

Ядро принимает только нормализованные сущности из `data-contracts.md`. Оно не импортирует конкретный connector, MCP server или API как обязательную зависимость.

### 4.2 Адаптер источника

Любой источник реализует логический протокол:

```text
id
capabilities() -> CapabilitySet
healthcheck() -> AVAILABLE | DEGRADED | UNAVAILABLE
search(query, context) -> SourceResult[]
fetch(locator, context) -> SourceDocument
```

Каждый результат содержит идентификатор источника, время получения, статус, provenance и диагностическую информацию. Адаптер не возвращает “пустой успех”: отсутствие данных маркируется явно.

Встроенные категории адаптеров:

- `provided-file`: пользовательские файлы;
- `web-search`: свободный веб-поиск, если host его предоставляет;
- `connector`: авторизованный connector/app;
- `mcp`: MCP tool с заявленным контрактом;
- `external-api`: опциональный пользовательский API;
- `manual`: ввод или подтверждение пользователем;
- `synthetic`: только тестовые фикстуры, никогда production enrichment.

### 4.3 Evidence ledger

Evidence хранится отдельно и связывается с каждым критическим `Claim` по `evidence_ids`. Обновление claim не удаляет старое доказательство. Конфликт создаёт отдельные claims/evidence и состояние `CONFLICT`; автоматическое “усреднение” запрещено.

### 4.4 Review queue

Любой из случаев создаёт `ManualReviewItem`:

- доказательства отсутствуют или противоречат друг другу;
- identity/LPR/email не подтверждены;
- email имеет `CATCH_ALL`, `UNKNOWN`, `LIKELY` или `CONFLICT`;
- fuzzy duplicate неоднозначен;
- источник устарел;
- шаблон или письмо не проходит QA;
- suppression check не выполнен;
- запрошенная capability недоступна.

## 5. Capability detection

Capability detection выполняется перед режимом и повторяется после диагностируемого отказа источника.

| Capability | Как обнаружить в agent-host | Как обнаружить в CLI | Безопасный fallback | Если fallback невозможен |
|---|---|---|---|---|
| Read files | наличие file/document tool | проверка читаемости пути | попросить загрузить содержимое | `CAPABILITY_UNAVAILABLE` |
| Write files | наличие file tool и разрешённой папки | пробная безопасная проверка родителя без перезаписи | вернуть структурированный текст | `OUTPUT_PATH_DENIED` |
| Python runtime | terminal/runtime tool | `sys.version_info >= 3.10` | agent-native обработка малого объёма | `RUNTIME_UNAVAILABLE` |
| Web search | наличие web/browser search | не предполагается | provided files, connector, manual | `SOURCE_UNAVAILABLE` |
| Browser fetch | наличие browser/open tool | пользовательский адаптер | web search snippets, manual | `SOURCE_UNAVAILABLE` |
| Connector/app | перечисленные host tools | запись в runtime config | web/provided/manual | `CONNECTOR_UNAVAILABLE` |
| MCP | перечисленные MCP tools и schema | адаптер, объявленный config | connector/web/manual | `MCP_UNAVAILABLE` |
| External API | адаптер + healthcheck + credentials вне repo | healthcheck адаптера | другой источник/manual | `API_UNAVAILABLE` |
| DNS/MX/SMTP | реальный специализированный tool | явно включённый адаптер | `UNKNOWN` + review | не имитировать проверку |
| Sending | отдельный tool/adapter и approval | выключено по умолчанию | только send-ready export | `SENDING_DISABLED` |

Правила:

- наличие capability не выводится из текста пользователя;
- успешность подтверждается реальным результатом инструмента;
- 429, timeout и auth failure сохраняются как диагностика, а не как “данных нет”;
- fallback не повышает verification status;
- mock/synthetic никогда не используется для реальных записей.

## 6. Режимы

Общий CLI-контракт:

```text
python -m outreach_skill <group> <action> [options]
```

Agent-host может выполнять те же режимы без CLI, но обязан сохранить эквивалентные входы, выходы, ошибки и gates.

| Режим | Минимальный вход | Основной выход | Критерий ошибки | Пример |
|---|---|---|---|---|
| `icp use` | нормализованный ICP | validated ICP | schema/claim error | `icp use --input icp.json` |
| `icp create` | raw materials или ответы | draft/validated ICP | блокирующие критерии неизвестны | `icp create --input brief.md` |
| `icp update` | ICP + patch | новая версия ICP | invalid patch/version | `icp update --input icp.json --patch patch.json` |
| `offer use` | normalized offer | validated offer | schema/claim error | `offer use --input offer.json` |
| `offer create` | raw materials или ответы | draft/validated offer | claims/limits неизвестны | `offer create --input offer-notes.md` |
| `offer update` | offer + patch | новая версия offer | invalid patch/version | `offer update --input offer.json --patch patch.json` |
| `companies discover` | ICP + source policy | candidates + evidence | нет доступного источника | `companies discover --icp icp.json` |
| `companies deduplicate` | candidates + master + suppression | unique/review/suppressed | unreadable input/schema | `companies deduplicate --input companies.csv --master master.csv --suppression suppression.csv` |
| `csv audit-and-correct` | source CSV | corrected master + two reports | malformed/unmappable CSV | `csv audit-and-correct --input source.csv` |
| `contacts enrich` | confirmed companies + role rules | person/email candidates | identity/source unavailable | `contacts enrich --input companies.jsonl` |
| `personalization collect` | company/person/offer + sources | candidates | insufficient evidence | `personalization collect --input records.jsonl` |
| `personalization rank` | candidates + weights | ranked candidates | no eligible candidate | `personalization rank --input candidates.jsonl` |
| `personalization generate` | selected candidate + offer | 1–2 sentence text | evidence/claim gate failed | `personalization generate --input selected.jsonl` |
| `templates list` | optional filter | template inventory | invalid template store | `templates list` |
| `templates load` | template file | validated template | missing/broken variable | `templates load --input template.json` |
| `templates create` | requirements | draft template | unsafe/unverifiable claim | `templates create --input requirements.md` |
| `templates validate` | template | validation report | contract violation | `templates validate --input template.json` |
| `sequence generate` | validated record + template | exactly three emails + QA | any sequence gate failed | `sequence generate --input records.jsonl --template default.json` |
| `pipeline full` | ICP/offer + source/input policy | all stage outputs | failed required stage | `pipeline full --config run.json` |
| `dry-run` | любой mutable/export plan | plan + diagnostics | invalid plan | `dry-run --config run.json` |

`dry-run` является режимом и общим флагом `--dry-run`. Он не вызывает sending/write adapters и не изменяет внешние системы. Локальные результаты dry-run пишутся только в новую output-папку при явном пути.

## 7. Pipeline и checkpoints

```text
INPUT_VALIDATED
  -> ICP_OFFER_READY
  -> CANDIDATES_FOUND
  -> DEDUPLICATED
  -> SUPPRESSION_CHECKED
  -> COMPANY_VERIFIED
  -> CONTACTS_VERIFIED
  -> PERSONALIZATION_READY
  -> TEMPLATE_VALIDATED
  -> SEQUENCE_QA_PASSED
  -> SEND_READY_EXPORTED
```

На каждом переходе создаётся checkpoint с входными hashes, contract version, adapter results, counts и errors. Повторный запуск с теми же входами может переиспользовать только совместимый успешный checkpoint. Отказ на записи не откатывает и не перезаписывает исходные файлы.

`SEND_READY_EXPORTED` означает только готовность данных. Он не означает отправку.

## 8. Граница LLM и детерминированного кода

| Задача | LLM/agent | Детерминированный код |
|---|---|---|
| Извлечение ICP/offer из текста | предлагает структурированный draft | валидирует схему и обязательные поля |
| Критические вопросы | выбирает минимальный набор | проверяет, какие поля блокируют режим |
| Поиск и чтение источников | формирует запросы, вызывает tools | сохраняет results, hashes и diagnostics |
| Извлечение факта | формирует candidate claim | проверяет наличие evidence и статусы |
| Нормализация домена/email | не является источником истины | выполняет канонизацию |
| Дедупликация | объясняет неоднозначные случаи | exact rules; fuzzy только в review |
| Fit/Trigger scoring | может предложить объяснение | считает по сохранённым весам |
| Ранжирование персонализации | оценивает смысловую релевантность | проверяет диапазоны, evidence и сортировку |
| Текст персонализации/писем | генерирует только из разрешённых claims | проверяет переменные, слова, CTA и статусы |
| Send-ready | не присваивает самостоятельно | единый gate evaluator |
| Отправка/CRM write | только после явного approval и tool result | в базовой версии отсутствует |

## 9. Safety и файловая модель

- Входные файлы открываются только для чтения.
- Каждый запуск получает новый `run_id` и новую output-папку.
- Выходной путь разрешается относительно явно заданного output root.
- Выход за root через `..`, symlink или абсолютный чужой путь запрещён.
- Запись выполняется во временный соседний файл и затем атомарно заменяет только новый целевой output.
- Существующий output не перезаписывается без отдельного `--overwrite-output`, который не применяется к input.
- Логи маскируют email, tokens, cookies и credential-like values.
- Config example не содержит правдоподобных ключей.

## 10. Структура репозитория

```text
b2b-outreach-skill/
├── .gitignore
├── README.md
├── SKILL.md
├── agents/
│   └── openai.yaml
├── pyproject.toml
├── docs/
│   ├── architecture.md
│   └── data-contracts.md
├── references/
│   ├── workflows.md
│   ├── contracts.md
│   ├── source-adapters.md
│   └── safety-and-review.md
├── schemas/
│   └── *.schema.json
├── scripts/
│   └── outreach.py
├── src/
│   └── outreach_skill/
├── assets/
│   └── templates/
├── examples/
│   └── synthetic/
└── tests/
```

Только этот каталог является Git root. Управляющие файлы проекта, пользовательские sources, work и deliverables находятся выше и не отслеживаются.

## 11. Runtime allowlist ZIP

Архив имеет один корневой каталог `b2b-outreach-skill/` и строится из staging только по allowlist:

```text
b2b-outreach-skill/
├── SKILL.md
├── agents/openai.yaml
├── pyproject.toml
├── references/*.md
├── schemas/*.schema.json
├── scripts/outreach.py
├── src/outreach_skill/**/*.py
├── assets/templates/**/*
├── examples/synthetic/**/*
├── config.example.json
└── PACKAGE_MANIFEST.json
```

Не входят: `.git`, `.github`, `README.md`, `docs/`, `tests/`, dev/build scripts, coverage, logs, caches, source data, output data, `.env*`, credentials и ZIP.

`PACKAGE_MANIFEST.json` создаётся при сборке и содержит путь, размер и SHA-256 каждого runtime-файла.

## 12. Политика статусов и send-ready gate

Значение считается подтверждённым только когда его `Claim.status=CONFIRMED`, `evidence_ids` непусты, а evidence имеет допустимый verification status.

Автоматический `SEND_READY` требует одновременно:

1. company identity и domain подтверждены;
2. hard exclusions не сработали;
3. suppression check выполнен и имеет `CLEAR`;
4. текущий ЛПР имеет `LPR_VERIFIED`;
5. email имеет `VERIFIED`;
6. personalization основана на подтверждённом и неустаревшем evidence;
7. template имеет `VALID`;
8. sequence состоит ровно из трёх писем и имеет `QA_PASS`;
9. нет открытого blocking manual-review item;
10. run не содержит неразрешённой critical error.

`LIKELY`, `PROBABLE`, `CATCH_ALL`, `UNKNOWN`, `CONFLICT`, `STALE`, `NOT_VERIFIED` и `INSUFFICIENT_EVIDENCE` не проходят автоматический gate.

## 13. Ручная трассировка

### 13.1 Полный сценарий

1. Валидный ICP и offer получают версии и hashes.
2. `companies discover` вызывает только доступные source adapters и создаёт company candidates с evidence.
3. `companies deduplicate` сначала сравнивает master/suppression, до enrichment.
4. Company identity подтверждается отдельным evidence.
5. `contacts enrich` создаёт primary/alternate LPR и email claims.
6. Неподтверждённые email уходят в review; pipeline продолжает сохранять запись, но не делает её send-ready.
7. Personalization candidates собираются и ранжируются; текст создаётся только для подтверждённого факта.
8. Template проходит validation.
9. Sequence generator создаёт day 0, +3, +5; QA проверяет 120 слов и обязательные свойства.
10. Gate evaluator экспортирует send-ready только для полностью подтверждённых записей, остальные — в manual review.

Ручная проверка: схема едина между этапами; доказательство связано с конкретным claim; внешняя отправка отсутствует.

### 13.2 Аудит CSV

1. Input читается без изменения с обнаружением UTF-8/BOM/разделителя.
2. Строкам назначается стабильный `record_id`.
3. Заголовки сопоставляются с каноническими полями; неоднозначные сопоставления не применяются молча.
4. Каждое исправление создаёт `AuditFinding`.
5. Exact duplicate обрабатывается по правилам; fuzzy match отправляется в review.
6. Выпускаются `corrected_master.csv`, `verification_report.csv`, `manual_review.csv`.
7. Повторный запуск над тем же input даёт те же record IDs и логически идентичный результат.

Ручная проверка: input не перезаписан; каждое изменение объяснимо; неподтверждённое исправление не становится подтверждённым.

## 14. Принятые технические решения

- Минимальный runtime: Python 3.10+ и стандартная библиотека.
- Канонический обмен между стадиями: JSON/JSONL; CSV — импорт/экспорт.
- Формальные контракты: JSON Schema 2020-12 плюс зеркальные runtime validators.
- Время: RFC 3339 UTC.
- Идентификаторы: стабильные UUIDv5 для импортированных records, UUIDv4 для новых run/evidence events.
- Hash: SHA-256.
- Настройки scoring/freshness хранятся в versioned config и не считаются универсальными истинами.
- Fuzzy matching никогда не выполняет автоматическое destructive merge.

## 15. Известные ограничения

- Host может не предоставлять terminal/Python; тогда детерминированные массовые режимы должны явно остановиться или перейти в ограниченный agent-native режим.
- Свободный web search и connectors зависят от доступности host tools.
- Вычисленный email pattern не подтверждает существование ящика.
- Catch-all не позволяет подтвердить конкретный mailbox.
- Plugin manifest и публичная публикация не входят в первую версию.
- Реальная отправка отсутствует.

## 16. Delta-аудит S09

### 16.1 Фактический baseline

- Текущий `pipeline full` принимает один JSON с `record` и `facts`, обрабатывает одну запись и создаёт `pipeline_report.json`, `outreach_sequences.csv` и `manual_review.csv`.
- Формального единого intake и runtime-валидатора `RunConfig` нет; `config.example.json` описывает только source/scoring/freshness policy.
- Target сейчас не является контрактом: нет первоначального `ceil(x × 1.20)`, повторных итераций, `verified_count`, дефицита и `TARGET_NOT_REACHED`.
- Действующий `SEND_READY` gate безопасен для одной записи, но не проверяет полный набор target-условий: country/language, segment и обязательную полноту evidence.
- Пользовательского `target_companies.csv` с русскими заголовками нет; существующие CSV являются sequence/audit output.
- S10 добавил встроенные нормализованные ICP и offer Polza Agency в package data. Они сформированы только из предоставленного профиля и не содержат case/metric claims или количественных гарантий.
- Текущий release ZIP остаётся корректным release предыдущего цикла, но не считается подтверждением требований S09–S13.

### 16.2 Целевая схема компонентов

```text
agent intake / run-config file
  -> RunConfig validation and default resolution
  -> immutable campaign context (country/languages/segments)
  -> iterative candidate planner
  -> discover -> deduplicate -> suppress -> enrich -> personalize -> QA
  -> VerificationGateResult per record
  -> TargetProgress + IterationResult checkpoint
  -> target reached?
       yes -> target_companies.csv
       no, strategies remain -> next iteration
       no, exhausted/limited -> TARGET_NOT_REACHED
  -> technical reports and review remain sidecars
```

Страна и языки принадлежат `RunConfig` и передаются стадиям как immutable campaign context. Они не записываются обратно в сохранённый ICP без отдельной команды обновления профиля.

### 16.3 Requirement-to-file traceability

| Требование | Текущий компонент | Изменение | Проверка | Этап |
|---|---|---|---|---|
| Единый intake одним сообщением | `SKILL.md`, `profiles.py` | `SKILL.md`, `references/workflows.md`, `src/outreach_skill/intake.py` | `tests/test_intake.py`: один блок, отсутствие повторных вопросов | S10 — выполнен |
| Defaults и приоритет загруженных профилей | `config.example.json`, `profiles.py` | `src/outreach_skill/run_config.py`, `src/outreach_skill/data/polza-agency-*.json`, `config.example.json` | `tests/test_run_config.py`: defaults, uploaded-first, invalid profile | S10 — выполнен |
| Формальный `RunConfig` и non-interactive CLI | общая schema, `cli.py` | `$defs.RunConfig`, `run_config.py`, `cli.py` | schema examples; CLI config validation до записи/внешних вызовов | S10 — выполнен |
| Target `x` и первоначальный запас | отсутствует | `pipeline.py`, новый planner в `src/outreach_skill/targeting.py` | новый `tests/test_target_loop.py`: `x=1`, `x=50`, custom, `ceil(x×1.20)` | S11 |
| Повторные итерации и честный дефицит | отсутствует | `targeting.py`, `pipeline.py`, `enrichment.py` | второй проход, over-target, exhausted strategies, stop limits | S11 |
| Строгий target verification gate | `safety.py` проверяет send-ready subset | `safety.py` + `$defs.VerificationGateResult` | каждый gate отдельно; `LIKELY`/`CATCH_ALL`/`PROBABLE`/review исключены | S11 |
| Один русский пользовательский export | `pipeline.py` пишет sequence CSV | новый `src/outreach_skill/reporting.py`, `canonical-columns.json`, `pipeline.py` | новый `tests/test_reporting.py`: один CSV/лист, русский header, только eligible rows | S12 |
| Audit outputs остаются отдельными | `csv_audit.py` | сохранить без изменения; отделить от full-pipeline export | регрессия трёх audit-файлов | S12 |
| Документация и package | `README.md`, `SKILL.md`, builder | обновить runtime docs/refs; allowlist автоматически включает schema/assets/src | doc command tests, package manifest, clean-install | S12–S13 |

### 16.4 Границы этапов

S09 добавил формальные schema-контракты и traceability. S10 реализовал intake/default resolution, встроенные package-data profiles, неинтерактивный `run-config` CLI и no-write validation via `dry-run`. S11 реализовал target loop/gate и технические checkpoints. Пользовательский экспорт и полная регрессия относятся к S12. Новый ZIP выпускается только после S13.

### 16.5 Ручная трассировка новых сценариев

Default run:

1. `run_config` отсутствует, поэтому агент формирует один объединённый intake.
2. Ответ «использовать значения по умолчанию» разрешается в `run-config-defaults.json`.
3. Schema, пути, capabilities, ICP, offer и template валидируются до поиска и записи.
4. При target 50 planner назначает первой итерации минимум `ceil(50 × 1.20) = 60` новых кандидатов после дедупликации.
5. Каждая строка получает `VerificationGateResult`; только `eligible_for_target=true` увеличивает `verified_count`.
6. При `verified_count < 50` запускается следующая разрешённая стратегия. Успех возможен только при 50 или более строках.

Пользовательский `x=7`:

1. Первая итерация планирует минимум `ceil(7 × 1.20) = 9` новых кандидатов.
2. Если gate прошли 5, `deficit=2`; следующая итерация планирует минимум `ceil(2 × 1.20) = 3` новых кандидата.
3. Если две дополнительные строки прошли gate, статус становится `TARGET_REACHED`.
4. Если стратегии или разрешённые limits исчерпаны при 6 строках, результат — `TARGET_NOT_REACHED`, `deficit=1`, с причиной остановки; `target_companies.csv` не маскирует дефицит как успешный run.

### 16.6 Реализация S11

- `pipeline.py` исполняет `RunConfig` как batch loop с UUIDv5 run ID, checkpoint и идемпотентным resume. Опциональные `candidate_batches` представляют уже обнаруженные разрешённые пакеты; в production их заполняют source adapters следующих этапов.
- Первый пакет планируется как `ceil(target × ratio)`. Для следующих пакетов planner берёт максимум из `ceil(deficit × ratio)` и объёма, который компенсирует наблюдаемый yield.
- `safety.evaluate_target_gate` — едиственная функция, увеличивающая verified count. Она требует 11 `PASS` и исключает role email и все неопределённые/конфликтные статусы email.
- Runtime сохраняет `target_progress.json`, `iteration_results.jsonl`, `verification_gate_results.jsonl`, `manual_review.csv` и `pipeline_report.json`. При нехватке кандидатов или возможностей он возвращает `TARGET_NOT_REACHED` с точным дефицитом, а не успешный статус.

### 16.7 Реализация S12

- `reporting.py` формирует один user-facing export из записей, прошедших `VerificationGateResult`. Внутренние key/status не попадают в заголовки: их заменяет фиксированный русскоязычный контракт `target_export_columns_ru`.
- `CSV` записывается с UTF-8 BOM. Для `XLSX` создаётся ровно один worksheet `Целевые компании` с закреплённой шапкой; sidecars и manual-review не становятся листами.
- Технические JSON/JSONL/checkpoint и `verified_target_records.jsonl` сохраняются только для resume и трассировки и не смешиваются с пользовательским файлом.

## 17. Git и release-аудит S09

- `git status --short`: чисто до начала S09.
- `git ls-files`: build/cache/ZIP/управляющие файлы не отслеживаются.
- `git log --all --name-only`: `build/`, `__pycache__/`, `*.pyc`, `*.egg-info`, ZIP и управляющие файлы в истории отсутствуют.
- Текущий ZIP: одна папка `b2b-outreach-skill/`, 36 entries, forbidden entries — 0.
- SHA-256 текущего ZIP: `aaf99848f908089f6094477af4c2710479f6ba86d2866f150301b34005128ec2`.
- ZIP предыдущего цикла не заменяется до прохождения S13.
