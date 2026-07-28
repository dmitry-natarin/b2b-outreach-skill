from __future__ import annotations

import unittest

from outreach_skill.intake import DEFAULTS_REPLY, INTAKE_FIELDS, startup_intake


class IntakeTests(unittest.TestCase):
    def test_single_startup_block_covers_every_critical_field(self) -> None:
        prompt = startup_intake()
        self.assertIn(DEFAULTS_REPLY, prompt)
        self.assertEqual(prompt.count("Чтобы подготовить один RunConfig"), 1)
        for _, question in INTAKE_FIELDS:
            self.assertIn(question, prompt)

    def test_known_values_are_not_requested_again(self) -> None:
        prompt = startup_intake({"country": "RU", "segments": ["B2B SaaS"]})
        self.assertNotIn("Страна кампании?", prompt)
        self.assertNotIn("Какие сегменты или ограничения ICP приоритетны?", prompt)
        self.assertIn("Сколько полностью подтверждённых компаний требуется?", prompt)

    def test_complete_context_needs_no_second_round(self) -> None:
        prompt = startup_intake({field: "known" for field, _ in INTAKE_FIELDS})
        self.assertIn("без повторных вопросов", prompt)


if __name__ == "__main__":
    unittest.main()
