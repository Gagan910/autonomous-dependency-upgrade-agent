
from unittest.mock import patch

from django.test import TestCase

from repositories.models import DependencyAnalysisRun, Repository
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)
from repositories.services.repair_orchestrator import RepairOrchestrator


class RepairWorkflowIntegrationTests(TestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654321,
            name="test-repo",
            full_name="test-owner/test-repo",
            owner="test-owner",
            github_url="https://github.com/test-owner/test-repo",
            clone_url="https://github.com/test-owner/test-repo.git",
            default_branch="main",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        self.original_content = "requests>=2.0\n"

        proposals = [
            {
                "package": "requests",
                "version": "2.32.5",
                "proposal": {
                    "current_constraint": ">=2.0",
                    "proposed_constraint": "==2.32.5",
                },
            }
        ]

        approvals = ConstraintApprovalService.save_proposals(
            repository_id=self.repository.id,
            proposals=proposals,
            source_content=self.original_content,
            analysis_run_id=self.analysis_run.id,
        )

        self.approval = ConstraintApprovalService.review_proposal(
            approval_id=approvals[0].id,
            repository_id=self.repository.id,
            decision="approved",
            reviewed_by="integration-test",
        )

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_prepared_repair"
    )
    def test_approved_repair_workflow(
        self,
        mock_validate,
        mock_download,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "original-sha"}
        mock_download.return_value = self.original_content

        def mock_validation(repair_result, python_version=None):
            validated_repair = {
                **repair_result,
                "status": "validated",
            }

            return {
                "repair": validated_repair,
                "validation": {
                    "success": True,
                    "stage": "completed",
                    "repair_status": "validated",
                },
            }

        mock_validate.side_effect = mock_validation

        mock_update.return_value = {
            "commit_sha": "test-commit-sha",
            "commit_url": (
                "https://github.com/test-owner/test-repo/commit/"
                "test-commit-sha"
            ),
        }

        result = RepairOrchestrator.execute_repair(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
            python_version="3.11",
        )

        self.assertEqual(result["status"], "committed")
        self.assertTrue(result["repository_modified"])

        self.assertEqual(
            result["repair"]["updated_content"],
            "requests==2.32.5\n",
        )

        self.assertEqual(
            result["commit"]["commit_sha"],
            "test-commit-sha",
        )

        self.assertEqual(self.approval.status, "approved")

        mock_download.assert_called_once()
        mock_validate.assert_called_once()
        mock_update.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_prepared_repair"
    )
    def test_failed_validation_prevents_github_update(
        self,
        mock_validate,
        mock_download,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "original-sha"}
        mock_download.return_value = self.original_content

        def mock_validation(repair_result, python_version=None):
            failed_repair = {
                **repair_result,
                "status": "validation_failed",
            }

            return {
                "repair": failed_repair,
                "validation": {
                    "success": False,
                    "stage": "dependency_check",
                    "repair_status": "validation_failed",
                },
            }

        mock_validate.side_effect = mock_validation

        result = RepairOrchestrator.execute_repair(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
            python_version="3.11",
        )

        self.assertEqual(result["status"], "validation_failed")
        self.assertFalse(result["repository_modified"])

        mock_download.assert_called_once()
        mock_validate.assert_called_once()
        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    def test_changed_dependency_file_rejects_stale_approval(
        self,
        mock_download,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "new-file-sha"}

        mock_download.return_value = (
            "# changed after approval\n"
            "requests>=2.0\n"
        )

        with self.assertRaisesMessage(
            ValueError,
            "Dependency file changed after approval.",
        ):
            RepairOrchestrator.prepare_repair(
                owner="test-owner",
                repo="test-repo",
                branch="main",
                file_path="requirements.txt",
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )

        mock_download.assert_called_once()
        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_github_sha_conflict_prevents_commit(
        self,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {
            "sha": "changed-by-another-developer"
        }

        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "original-sha",
            "package": "requests",
            "new_requirement": "requests==2.32.5",
            "updated_content": "requests==2.32.5\n",
            "status": "validated",
            "repository_modified": False,
        }

        validation_result = {"success": True}

        with self.assertRaisesMessage(
            ValueError,
            "Dependency file changed after repair preparation.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                validation_result,
            )

        self.assertEqual(repair_result["status"], "validated")
        self.assertFalse(repair_result["repository_modified"])

        mock_metadata.assert_called_once()
        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    def test_rejected_approval_prevents_repair(
        self,
        mock_download,
        mock_metadata,
        mock_update,
    ):
        rejected_content = (
            "requests>=2.0\n"
            "urllib3>=2.0\n"
        )

        pending_approvals = ConstraintApprovalService.save_proposals(
            repository_id=self.repository.id,
            analysis_run_id=self.analysis_run.id,
            proposals=[
                {
                    "package": "urllib3",
                    "version": "2.3.0",
                    "proposal": {
                        "current_constraint": ">=2.0",
                        "proposed_constraint": "==2.3.0",
                    },
                }
            ],
            source_content=rejected_content,
        )

        rejected_approval = ConstraintApprovalService.review_proposal(
            approval_id=pending_approvals[0].id,
            repository_id=self.repository.id,
            decision="rejected",
            reviewed_by="integration-test",
            review_comment="Upgrade not authorized.",
        )

        mock_metadata.return_value = {"sha": "original-sha"}
        mock_download.return_value = rejected_content

        with self.assertRaisesMessage(
            ValueError,
            "Constraint change has not been approved.",
        ):
            RepairOrchestrator.prepare_repair(
                owner="test-owner",
                repo="test-repo",
                branch="main",
                file_path="requirements.txt",
                package_name="urllib3",
                proposed_version="2.3.0",
                repository_id=self.repository.id,
            )

        self.assertEqual(rejected_approval.status, "rejected")

        mock_download.assert_called_once()
        mock_update.assert_not_called()
        mock_metadata.assert_called_once()

    def test_real_docker_validation_for_repair(self):
        result = RepairOrchestrator.validate_repair(
            updated_content="six==1.17.0\n",
            python_version="3.11",
        )

        self.assertTrue(result["success"], msg=str(result))
        self.assertEqual(result["repair_status"], "validated")
        self.assertEqual(result["stage"], "completed")
        self.assertTrue(result["resolution"]["success"])
        self.assertTrue(result["validation"]["success"])