# Источники и адаптеры

Ядро использует единый контракт адаптера: `id`, `capabilities()`, `healthcheck()`, `search(query, context)` и `fetch(locator, context)`. Оно не импортирует API-клиент и не предполагает, что веб-поиск, connector, MCP или внешний API существуют.

## Реестр и capability detection

Для каждой записи `source_registry` фиксируются `id`, capability, enabled, auth_mode, priority, cost_per_call, max_calls, reliability и fallback_ids. Доступным считается только включённый адаптер, чья capability явно передана хостом. Пустая среда умеет лишь `provided_file` и `manual`; это намеренно не имитирует web search.

Допустимые capability: `provided_file`, `manual`, `web_search`, `connector`, `mcp`, `external_api`. Внешний API остаётся выключенным в примере конфигурации. Адаптер web search получает доступ через host bridge, а не из самого runtime.

## Waterfall и статусы

Для каждой стратегии запускается независимый waterfall по priority: discovery компании, identity, qualification, LPR, email discovery, email verification и trigger facts. Обогащение начинается только после точной дедупликации и suppression: записи без `UNIQUE` и `CLEAR` не передаются источникам.

`401` → `AUTH_REQUIRED`, `403` → `FORBIDDEN`, `404` → `NOT_FOUND`, `429` → `RATE_LIMITED`, timeout → `TIMEOUT`, лимит → `QUOTA_EXHAUSTED`, пустой корректный ответ → `EMPTY`. Эти результаты не доказывают отсутствия факта: pipeline возвращает `NOT_VERIFIED` или manual review. `UNAVAILABLE`, `RATE_LIMITED` и `TIMEOUT` повторяются ограниченно с backoff; успешные и пустые ответы кэшируются. Квота ограничивает число вызовов ещё до обращения к адаптеру.

## Evidence и разрешение конфликтов

Каждый принятый факт добавляется в ledger с value snapshot, URL или source ID, source type, excerpt, published/retrieved timestamps, confidence, verification status и adapter ID. Два разных значения одного поля сохраняются как `CONFLICT`; они не выбираются молча. Расчётный email-паттерн имеет максимум `LIKELY`; `VERIFIED` возможен только из результата реальной проверки источником.

Выбирается основной ЛПР и альтернативы. `allow_multiple_lpr_sends` по умолчанию `false`, поэтому даже при нескольких кандидатах перечень отправки содержит только основного.

`MockAdapter` существует только для локальных тестов и команды `companies discover --mock-source`; он не делает сетевых запросов. Реальный адаптер включается только локальной конфигурацией вне Git и не должен хранить или логировать credentials.
