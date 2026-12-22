
from django.test import SimpleTestCase

from repositories.services.upgrade_approval_service import (
    UpgradeApprovalService,
)


class UpgradeApprovalServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = UpgradeApprovalService()

    def test_ready_candidate_is_eligible(self):

        candidate = {
            "upgrade_status": "ready",
            "requires_manual_review": False,
            "block_reasons": [],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertTrue(result["eligible"])
        self.assertEqual(result["status"], "eligible")

    def test_blocked_candidate_is_rejected(self):

        candidate = {
            "upgrade_status": "blocked",
            "requires_manual_review": True,
            "block_reasons": ["Version conflict."],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])
        self.assertEqual(result["status"], "rejected")

    def test_review_required_candidate_is_rejected(self):

        candidate = {
            "upgrade_status": "review_required",
            "requires_manual_review": True,
            "block_reasons": ["Marker could not be evaluated."],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])

    def test_unverified_candidate_is_rejected(self):

        candidate = {
            "upgrade_status": "unverified",
            "requires_manual_review": True,
            "block_reasons": [],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])

    def test_missing_status_is_rejected(self):

        candidate = {
            "requires_manual_review": False,
            "block_reasons": [],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])

    def test_invalid_candidate_is_rejected(self):

        result = self.service.evaluate_candidate(None)

        self.assertFalse(result["eligible"])

    def test_ready_candidate_with_block_reasons_is_rejected(self):

        candidate = {
            "upgrade_status": "ready",
            "requires_manual_review": False,
            "block_reasons": ["Unresolved issue."],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])

    def test_ready_candidate_without_review_field_is_rejected(self):

        candidate = {
            "upgrade_status": "ready",
            "block_reasons": [],
        }

        result = self.service.evaluate_candidate(candidate)

        self.assertFalse(result["eligible"])
