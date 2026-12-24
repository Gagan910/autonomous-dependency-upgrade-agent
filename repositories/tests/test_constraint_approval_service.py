from django.test import TestCase

from repositories.models import Repository, ConstraintChangeApproval
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)


class ConstraintApprovalServiceTests(TestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654321,
            name="test-repo",
            full_name="test-owner/test-repo",
            owner="test-owner",
            github_url="https://github.com/test-owner/test-repo",
            clone_url="https://github.com/test-owner/test-repo.git",
        )

        self.approval = ConstraintChangeApproval.objects.create(
            repository=self.repository,
            package_name="Sphinx",
            current_constraint="==7.2.6",
            proposed_constraint="==9.2.0",
            proposed_version="9.2.0",
        )

        self.service = ConstraintApprovalService()

    def test_approve_proposal(self):
        result = self.service.review_proposal(
            approval_id=self.approval.id,
            repository_id=self.repository.id,
            decision="approved",
            reviewed_by="admin",
            review_comment="Approved after review.",
        )

        self.assertEqual(result.status, "approved")
        self.assertEqual(result.reviewed_by, "admin")
        self.assertIsNotNone(result.reviewed_at)

    def test_reject_proposal(self):
        result = self.service.review_proposal(
            approval_id=self.approval.id,
            repository_id=self.repository.id,
            decision="rejected",
            reviewed_by="admin",
        )

        self.assertEqual(result.status, "rejected")

    def test_invalid_decision(self):
        with self.assertRaises(ValueError):
            self.service.review_proposal(
                repository_id=self.repository.id,
                approval_id=self.approval.id,
                decision="pending",
            )

    def test_prevent_duplicate_review(self):
        self.service.review_proposal(
            repository_id=self.repository.id,
            approval_id=self.approval.id,
            decision="approved",
        )

        with self.assertRaises(ValueError):
            self.service.review_proposal(
                repository_id=self.repository.id,
                approval_id=self.approval.id,
                decision="rejected",
            )