# Источники и адаптеры

Ядро принимает результаты через единый логический контракт: `capabilities()`, `healthcheck()`, `search()` и `fetch()`. Конкретный API не импортируется ядром.

Разрешённый выбор источника:

1. Загруженные пользователем файлы.
2. Авторизованный connector или MCP tool.
3. Свободный web search при доступности.
4. Ручное подтверждение пользователя.

Каждый результат обязан сохранить `adapter_id`, retrieval time, source locator, excerpt, status и diagnostics. Timeout, 429 и auth failure не означают, что факт отсутствует.

Не использовать synthetic/mock adapter для реального enrichment. API adapter активируется только из локальной конфигурации вне Git и не должен логировать credentials.
