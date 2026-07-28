# Evidence, review и send-ready

Критический `Claim` имеет value, status, confidence, observed_at и `evidence_ids`. Только `CONFIRMED` с непустыми evidence IDs может считаться автоматически подтверждённым.

Создать blocking manual-review item при `CONFLICT`, `NOT_VERIFIED`, `INSUFFICIENT_EVIDENCE`, `CATCH_ALL`, `UNKNOWN`, ambiguous duplicate, отсутствии suppression check или недоступной обязательной capability.

Автоматический `SEND_READY` требует одновременно: подтверждённые company/domain, отсутствие hard exclusion, `suppression=CLEAR`, `LPR_VERIFIED`, `email=VERIFIED`, валидную персонализацию, валидный template, `QA_PASS` и отсутствие открытых blocking items.

Не отправлять письма, не писать в CRM и не выполнять внешние изменения. `WAIVED` фиксирует решение пользователя, но не меняет claim на `CONFIRMED`.
