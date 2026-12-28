from django.test import TestCase

from repositories.models import DependencyAnalysisRun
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

    def test_save_proposals_associates_analysis_run(self):
        analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        proposals = [
            {
                "package": "Sphinx",
                "version": "9.2.0",
                "proposal": {
                    "current_constraint": "==7.2.6",
                    "proposed_constraint": "==9.2.0",
                },
            }
        ]

        result = self.service.save_proposals(
            repository_id=self.repository.id,
            proposals=proposals,
            source_content=self.source_content,
            analysis_run_id=analysis_run.id,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].analysis_run, analysis_run)

    def test_same_proposal_can_be_associated_with_multiple_runs(self):
        first_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        second_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        proposals = [
            {
                "package": "Django",
                "version": "5.2.8",
                "proposal": {
                    "current_constraint": "==5.2.0",
                    "proposed_constraint": "==5.2.8",
                },
            }
        ]

        first_result = self.service.save_proposals(
            repository_id=self.repository.id,
            proposals=proposals,
            source_content=self.source_content,
            analysis_run_id=first_run.id,
        )

        second_result = self.service.save_proposals(
            repository_id=self.repository.id,
            proposals=proposals,
            source_content=self.source_content,
            analysis_run_id=second_run.id,
        )

        self.assertNotEqual(
            first_result[0].id,
            second_result[0].id,
        )

        self.assertEqual(
            first_result[0].analysis_run,
            first_run,
        )

        self.assertEqual(
            second_result[0].analysis_run,
            second_run,
        )
