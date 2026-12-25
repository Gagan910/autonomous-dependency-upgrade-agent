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

        self.service = ConstraintApprovalService()

        self.source_content = "Sphinx==7.2.6\n"
        self.source_hash = self.service.calculate_content_hash(
            self.source_content
        )

        self.approval = ConstraintChangeApproval.objects.create(
            repository=self.repository,
            package_name="Sphinx",
            current_constraint="==7.2.6",
            proposed_constraint="==9.2.0",
            proposed_version="9.2.0",
            source_content_hash=self.source_hash,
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
            
    def test_verify_approved_proposal(self):
        self.approval.status = "approved"
        self.approval.save(update_fields=["status"])

        result = self.service.verify_approved_proposal(
            repository_id=self.repository.id,
            package_name="Sphinx",
            current_constraint="==7.2.6",
            proposed_version="9.2.0",
            source_content=self.source_content,
        )

        self.assertEqual(result.id, self.approval.id)
        self.assertEqual(result.status, "approved")

    def test_reject_pending_proposal(self):
        with self.assertRaisesMessage(
            ValueError,
            "Constraint change has not been approved.",
        ):
            self.service.verify_approved_proposal(
                repository_id=self.repository.id,
                package_name="Sphinx",
                current_constraint="==7.2.6",
                proposed_version="9.2.0",
                source_content=self.source_content,
            )

    def test_reject_missing_proposal(self):
        with self.assertRaisesMessage(
            ValueError,
            "No matching approved constraint change was found.",
        ):
            self.service.verify_approved_proposal(
                repository_id=self.repository.id,
                package_name="Django",
                current_constraint="==5.2.0",
                proposed_version="5.2.8",
                source_content=self.source_content,
            )

    def test_reject_mismatched_current_constraint(self):
        self.approval.status = "approved"
        self.approval.save(update_fields=["status"])

        with self.assertRaises(ValueError):
            self.service.verify_approved_proposal(
                repository_id=self.repository.id,
                package_name="Sphinx",
                current_constraint="==8.0.0",
                proposed_version="9.2.0",
                source_content=self.source_content,
            )

    def test_reject_missing_package_name(self):
        with self.assertRaises(ValueError):
            self.service.verify_approved_proposal(
                repository_id=self.repository.id,
                package_name="",
                current_constraint="==7.2.6",
                proposed_version="9.2.0",
                source_content=self.source_content,
            )