import unittest

from outreach_skill.safety import evaluate_send_ready


def ready_record() -> dict[str, object]:
    return {"company_status": "CONFIRMED", "domain_status": "CONFIRMED", "hard_exclusion": False,
            "suppression_status": "CLEAR", "lpr_status": "LPR_VERIFIED", "email_status": "VERIFIED"}


class SafetyTests(unittest.TestCase):
    def test_send_ready_requires_every_gate(self) -> None:
        result = evaluate_send_ready(ready_record(), personalization_status="VALID", template_valid=True, qa_status="QA_PASS")
        self.assertEqual(result.status, "SEND_READY")
        blocked = evaluate_send_ready({**ready_record(), "email_status": "CATCH_ALL"}, personalization_status="VALID", template_valid=True, qa_status="QA_PASS")
        self.assertEqual(blocked.status, "NOT_SEND_READY")
        self.assertIn("EMAIL_NOT_VERIFIED", blocked.reasons)

    def test_suppression_match_has_explicit_terminal_status(self) -> None:
        result = evaluate_send_ready({**ready_record(), "suppression_status": "MATCHED"}, personalization_status="VALID", template_valid=True, qa_status="QA_PASS")
        self.assertEqual(result.status, "SUPPRESSED")
