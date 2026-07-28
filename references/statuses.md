# Статусы и допустимые переходы

| Объект | Статусы | Ограничение перехода |
|---|---|---|
| Claim | `NOT_VERIFIED`, `PROBABLE`, `INFERRED`, `CONFIRMED`, `CONFLICT`, `STALE`, `INVALID`, `NOT_APPLICABLE`, `INSUFFICIENT_EVIDENCE` | Переход в `CONFIRMED` требует evidence; из `CONFLICT` — evidence и resolution note. |
| LPR | `LPR_VERIFIED`, `LPR_PROBABLE`, `LPR_CONFLICT`, `LPR_NOT_FOUND`, `MANUAL_REVIEW` | `LPR_VERIFIED` требует подтверждённые имя, должность и текущую связь с компанией. |
| Email | `VERIFIED`, `LIKELY`, `CATCH_ALL`, `UNKNOWN`, `INVALID`, `CONFLICT` | Pattern-inferred email не становится `VERIFIED` без реальной проверки. |
| Template | `DRAFT`, `VALID`, `INVALID` | `VALID` требует валидные variables и трёхписьменный контракт. |
| Sequence QA | `QA_NOT_RUN`, `QA_PASS`, `QA_FAIL`, `MANUAL_REVIEW` | `QA_PASS` требует три письма, лимит 120 слов и все обязательные свойства. |
| Send-ready | `NOT_EVALUATED`, `SEND_READY`, `NOT_SEND_READY`, `MANUAL_REVIEW`, `SUPPRESSED` | Только central evaluator может установить `SEND_READY`. |
| Review item | `OPEN`, `RESOLVED`, `WAIVED`, `OBSOLETE` | `WAIVED` не повышает status claim. |

```text
NOT_VERIFIED -> PROBABLE | INFERRED | CONFIRMED | CONFLICT | INVALID
PROBABLE/INFERRED -> CONFIRMED | CONFLICT | INVALID | STALE
CONFIRMED -> CONFLICT | STALE | INVALID
CONFLICT -> CONFIRMED | NOT_VERIFIED | INVALID
STALE -> CONFIRMED | NOT_VERIFIED | INVALID

NEW -> IN_PROGRESS -> MANUAL_REVIEW | BLOCKED | READY -> SEND_READY
SEND_READY -> SUPPRESSED | STOPPED
```

`STOPPED` зарезервирован для будущего sending adapter. В текущей версии `SEND_READY` означает только экспорт подготовленных данных.
