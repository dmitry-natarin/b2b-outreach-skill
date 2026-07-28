"""Single-message campaign intake for the agent-facing Skill workflow."""

from __future__ import annotations

from collections.abc import Mapping


DEFAULTS_REPLY = "использовать значения по умолчанию"
INTAKE_FIELDS = (
    ("mode", "Режим: полный pipeline, аудит CSV или другой поддерживаемый режим?"),
    ("target_verified_companies", "Сколько полностью подтверждённых компаний требуется?"),
    ("country", "Страна кампании?"),
    ("company_language", "Язык компаний и писем?"),
    ("segments", "Какие сегменты или ограничения ICP приоритетны?"),
    ("sources", "Какие источники разрешены или запрещены?"),
    ("icp", "Использовать загруженный ICP, предоставить сырой материал или встроенный профиль Polza Agency?"),
    ("offer", "Использовать загруженный оффер, предоставить сырой материал или встроенный оффер Polza Agency?"),
    ("input_csv", "Есть ли исходная база CSV для проверки и дедупликации?"),
    ("suppression_list", "Где находится suppression list или подтверждённая пустая политика?"),
    ("templates", "Использовать стандартные шаблоны или загрузить свои?"),
)


def startup_intake(known: Mapping[str, object] | None = None) -> str:
    """Return one consolidated block and omit data already supplied by the user."""
    known = known or {}
    questions = [question for field, question in INTAKE_FIELDS if known.get(field) in (None, "", [], {})]
    if not questions:
        return "Все критические параметры уже получены; формирую RunConfig без повторных вопросов."
    numbered = "\n".join(f"{index}. {question}" for index, question in enumerate(questions, start=1))
    return f"Чтобы подготовить один RunConfig, ответьте одним сообщением:\n{numbered}\n\nИли напишите: «{DEFAULTS_REPLY}»."
