
import requests
from repositories.models import ConstraintChangeApproval
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from repositories.services.repair_orchestrator import RepairOrchestrator
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)

class RepairOrchestratorTests(SimpleTestCase):

    @patch(
        "repositories.services.repair_orchestrator.UpgradeValidationService"
    )
    def test_validate_repair_successfully(self, mock_service_class):
        mock_service = mock_service_class.return_value

        with TemporaryDirectory() as temp_dir:
            workspace_path = Path(temp_dir) / "workspace"
            wheelhouse_path = workspace_path / "wheelhouse"

            wheelhouse_path.mkdir(parents=True)

            mock_service.create_workspace.return_value = {
                "workspace_path": workspace_path,
                "wheelhouse_path": wheelhouse_path,
            }

            mock_service.dependency_resolution_service.resolve_requirements_file.return_value = {
                "success": True,
                "resolved_packages": [
                    {"package_name": "six", "version": "1.17.0"},
                ],
            }

            mock_service.validate_resolved_dependency_set.return_value = {
                "success": True,
                "stage": "completed",
                "resolved_package_count": 1,
            }

            result = RepairOrchestrator.validate_repair(
                "six==1.17.0\n",
                python_version="3.11",
            )

            self.assertTrue(result["success"])
            self.assertEqual(result["stage"], "completed")
            self.assertEqual(result["repair_status"], "validated")

            requirements_path = workspace_path / "requirements.txt"

            self.assertTrue(requirements_path.exists())

            self.assertEqual(
                requirements_path.read_text(encoding="utf-8"),
                "six==1.17.0\n",
            )

            mock_service.validate_resolved_dependency_set.assert_called_once()

            mock_service.cleanup_workspace.assert_called_once_with(
                workspace_path
            )

    @patch(
        "repositories.services.repair_orchestrator.UpgradeValidationService"
    )
    def test_validate_repair_stops_on_resolution_failure(
        self,
        mock_service_class,
    ):
        mock_service = mock_service_class.return_value

        with TemporaryDirectory() as temp_dir:
            workspace_path = Path(temp_dir) / "workspace"
            wheelhouse_path = workspace_path / "wheelhouse"

            wheelhouse_path.mkdir(parents=True)

            mock_service.create_workspace.return_value = {
                "workspace_path": workspace_path,
                "wheelhouse_path": wheelhouse_path,
            }

            mock_service.dependency_resolution_service.resolve_requirements_file.return_value = {
                "success": False,
                "stderr": "Resolution failed.",
            }

            result = RepairOrchestrator.validate_repair(
                "six==1.17.0\n"
            )

            self.assertFalse(result["success"])
            self.assertEqual(result["stage"], "resolution")
            self.assertIsNone(result["validation"])
            self.assertEqual(result["repair_status"], "validation_failed")

            mock_service.validate_resolved_dependency_set.assert_not_called()

            mock_service.cleanup_workspace.assert_called_once_with(
                workspace_path
            )

    @patch(
        "repositories.services.repair_orchestrator.UpgradeValidationService"
    )
    def test_validate_repair_reports_validation_failure(
        self,
        mock_service_class,
    ):
        mock_service = mock_service_class.return_value

        with TemporaryDirectory() as temp_dir:
            workspace_path = Path(temp_dir) / "workspace"
            wheelhouse_path = workspace_path / "wheelhouse"

            wheelhouse_path.mkdir(parents=True)

            mock_service.create_workspace.return_value = {
                "workspace_path": workspace_path,
                "wheelhouse_path": wheelhouse_path,
            }

            mock_service.dependency_resolution_service.resolve_requirements_file.return_value = {
                "success": True,
                "resolved_packages": [
                    {"package_name": "six", "version": "1.17.0"},
                ],
            }

            mock_service.validate_resolved_dependency_set.return_value = {
                "success": False,
                "stage": "dependency_check",
                "resolved_package_count": 1,
            }

            result = RepairOrchestrator.validate_repair(
                "six==1.17.0\n"
            )

            self.assertFalse(result["success"])
            self.assertEqual(result["stage"], "dependency_check")
            self.assertEqual(result["repair_status"], "validation_failed")

            mock_service.cleanup_workspace.assert_called_once_with(
                workspace_path
            )

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_repair"
    )
    def test_validate_prepared_repair_success(self, mock_validate):
        repair_result = {
            "status": "prepared",
            "updated_content": "requests==2.32.0\n",
        }

        mock_validate.return_value = {
            "success": True,
            "repair_status": "validated",
            "stage": "completed",
        }

        result = RepairOrchestrator.validate_prepared_repair(
            repair_result,
            python_version="3.11",
        )

        self.assertEqual(result["repair"]["status"], "validated")
        self.assertTrue(result["validation"]["success"])

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_repair"
    )
    def test_validate_prepared_repair_failure(self, mock_validate):
        repair_result = {
            "status": "prepared",
            "updated_content": "requests==2.32.0\n",
        }

        mock_validate.return_value = {
            "success": False,
            "repair_status": "validation_failed",
            "stage": "resolution",
        }

        result = RepairOrchestrator.validate_prepared_repair(
            repair_result,
        )

        self.assertEqual(
            result["repair"]["status"],
            "validation_failed",
        )
        self.assertFalse(result["validation"]["success"])

    def test_validate_prepared_repair_rejects_invalid_status(self):
        repair_result = {
            "status": "committed",
            "updated_content": "requests==2.32.0\n",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Only prepared repairs can be validated.",
        ):
            RepairOrchestrator.validate_prepared_repair(
                repair_result,
            )

    def test_validate_prepared_repair_rejects_failed_repair(self):
        repair_result = {
            "status": "validation_failed",
            "updated_content": "requests==2.32.0\n",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Only prepared repairs can be validated.",
        ):
            RepairOrchestrator.validate_prepared_repair(
                repair_result,
            )

    @patch(
        "repositories.services.repair_orchestrator.ConstraintApprovalService.verify_approved_proposal"
    )
    def test_verify_repair_approval_success(self, mock_verify):
        mock_verify.return_value = Mock(
            id=12,
            package_name="requests",
            proposed_version="2.32.5",
        )

        result = RepairOrchestrator.verify_repair_approval(
            repository_id=1,
            package_name="requests",
            current_constraint=">=2.0",
            proposed_version="2.32.5",
            source_content="requests>=2.0\n",
        )

        self.assertTrue(result["approved"])
        self.assertEqual(result["approval_id"], 12)
        mock_verify.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.ConstraintApprovalService.verify_approved_proposal"
    )
    def test_verify_repair_approval_rejects_unapproved(self, mock_verify):
        mock_verify.side_effect = ValueError(
            "Constraint change has not been approved."
        )

        with self.assertRaisesMessage(
            ValueError,
            "Constraint change has not been approved.",
        ):
            RepairOrchestrator.verify_repair_approval(
                repository_id=1,
                package_name="requests",
                current_constraint=">=2.0",
                proposed_version="2.32.5",
                source_content="requests>=2.0\n",
            )

    @patch(
        "repositories.services.repair_orchestrator.DependencyFileRepairService.update_requirements_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_prepare_repair_returns_approved_repair(
        self,
        mock_metadata,
        mock_download,
        mock_repair,
    ):
        mock_metadata.return_value = {"sha": "abc123"}
        mock_download.return_value = "requests>=2.0\n"

        mock_repair.return_value = {
            "package": "requests",
            "old_requirement": "requests>=2.0",
            "new_requirement": "requests==2.32.5",
            "updated_content": "requests==2.32.5\n",
            "repository_modified": False,
        }

        result = RepairOrchestrator.prepare_repair(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=1,
        )

        self.assertEqual(result["status"], "prepared")
        self.assertEqual(result["original_sha"], "abc123")
        self.assertTrue(result["approval"]["approved"])
        self.assertEqual(result["approval"]["package"], "requests")
        self.assertFalse(result["repository_modified"])

        mock_repair.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_verify_file_unchanged_success(self, mock_metadata):
        mock_metadata.return_value = {"sha": "abc123"}

        result = RepairOrchestrator.verify_file_unchanged(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            original_sha="abc123",
        )

        self.assertTrue(result)
        mock_metadata.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_verify_file_unchanged_rejects_changed_file(self, mock_metadata):
        mock_metadata.return_value = {"sha": "new-sha"}

        with self.assertRaisesMessage(
            ValueError,
            "Dependency file changed after repair preparation.",
        ):
            RepairOrchestrator.verify_file_unchanged(
                owner="test-owner",
                repo="test-repo",
                branch="main",
                file_path="requirements.txt",
                original_sha="old-sha",
            )

    def test_verify_file_unchanged_rejects_missing_original_sha(self):
        with self.assertRaisesMessage(
            ValueError,
            "Original file SHA is required.",
        ):
            RepairOrchestrator.verify_file_unchanged(
                owner="test-owner",
                repo="test-repo",
                branch="main",
                file_path="requirements.txt",
                original_sha="",
            )

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_commit_repair_success(
        self,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "abc123"}
        mock_update.return_value = {
            "commit_sha": "commit123",
            "commit_url": "https://github.com/test-owner/test-repo/commit/commit123",
        }

        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        validation_result = {"success": True}

        result = RepairOrchestrator.commit_repair(
            repair_result,
            validation_result,
        )

        self.assertEqual(result["status"], "committed")
        self.assertTrue(result["repository_modified"])
        self.assertEqual(result["commit_sha"], "commit123")
        self.assertEqual(repair_result["status"], "committed")
        self.assertTrue(repair_result["repository_modified"])
        mock_update.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    def test_commit_repair_rejects_failed_validation(self, mock_update):
        with self.assertRaisesMessage(
            ValueError,
            "Repair cannot be committed because validation failed.",
        ):
            RepairOrchestrator.commit_repair(
                {},
                {"success": False},
            )

        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_commit_repair_rejects_changed_file(
        self,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "new-sha"}

        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "old-sha",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Dependency file changed after repair preparation.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_commit_repair_handles_github_conflict(
        self,
        mock_metadata,
        mock_update,
    ):
        mock_metadata.return_value = {"sha": "abc123"}

        mock_update.side_effect = ValueError(
            "GitHub rejected the update because the file changed concurrently."
        )

        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "status": "validated",
        }

        with self.assertRaisesMessage(
            ValueError,
            "GitHub rejected the update because the file changed concurrently.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        self.assertEqual(repair_result["status"], "validated")
        self.assertFalse(repair_result.get("repository_modified", False))
        mock_update.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    def test_commit_repair_rejects_missing_fields(self, mock_update):
        repair_result = {
            "repository": "test-owner/test-repo",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Repair result is missing required information.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    def test_commit_repair_rejects_unvalidated_status(self, mock_update):
        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "prepared",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Only validated repairs can be committed.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.verify_file_unchanged"
    )
    def test_commit_repair_handles_github_write_failure(
        self,
        mock_verify,
        mock_update,
    ):
        repair_result = {
            "repository": "test-owner/test-repo",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        mock_update.side_effect = RuntimeError("GitHub write failed")

        with self.assertRaisesMessage(
            RuntimeError,
            "GitHub write failed",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_verify.assert_called_once()
        mock_update.assert_called_once()
        self.assertEqual(repair_result["status"], "validated")
        self.assertNotIn("repository_modified", repair_result)

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    def test_commit_repair_rejects_already_committed_repair(
        self,
        mock_update,
    ):
        repair_result = {
            "repository": "test-owner/test-repo",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "committed",
        }

        with self.assertRaisesMessage(
            ValueError,
            "Only validated repairs can be committed.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_update.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.commit_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_prepared_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.prepare_repair"
    )
    def test_execute_repair_success(
        self,
        mock_prepare,
        mock_validate,
        mock_commit,
    ):
        repair = {
            "status": "prepared",
            "updated_content": "requests==2.32.5\n",
        }

        validated_repair = {
            "status": "validated",
            "updated_content": "requests==2.32.5\n",
        }

        validation = {
            "success": True,
            "repair_status": "validated",
        }

        mock_prepare.return_value = repair
        mock_validate.return_value = {
            "repair": validated_repair,
            "validation": validation,
        }
        mock_commit.return_value = {
            "status": "committed",
            "repository_modified": True,
            "commit_sha": "commit123",
        }

        result = RepairOrchestrator.execute_repair(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=1,
            python_version="3.11",
        )

        self.assertEqual(result["status"], "committed")
        self.assertTrue(result["repository_modified"])
        self.assertEqual(result["commit"]["commit_sha"], "commit123")

        mock_prepare.assert_called_once()
        mock_validate.assert_called_once()
        mock_commit.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.commit_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_prepared_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.prepare_repair"
    )
    def test_execute_repair_stops_on_validation_failure(
        self,
        mock_prepare,
        mock_validate,
        mock_commit,
    ):
        mock_prepare.return_value = {
            "status": "prepared",
            "updated_content": "requests==2.32.5\n",
        }

        mock_validate.return_value = {
            "repair": {
                "status": "validation_failed",
            },
            "validation": {
                "success": False,
                "repair_status": "validation_failed",
            },
        }

        result = RepairOrchestrator.execute_repair(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=1,
        )

        self.assertEqual(result["status"], "validation_failed")
        self.assertFalse(result["repository_modified"])
        mock_commit.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.commit_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.validate_prepared_repair"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.prepare_repair"
    )
    def test_execute_repair_stops_on_approval_failure(
        self,
        mock_prepare,
        mock_validate,
        mock_commit,
    ):
        mock_prepare.side_effect = ValueError(
            "Constraint change has not been approved."
        )

        with self.assertRaisesMessage(
            ValueError,
            "Constraint change has not been approved.",
        ):
            RepairOrchestrator.execute_repair(
                owner="test-owner",
                repo="test-repo",
                branch="main",
                file_path="requirements.txt",
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=1,
            )

        mock_validate.assert_not_called()
        mock_commit.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.reconcile_github_write",
        return_value=False,
    )

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.verify_file_unchanged"
    )
    def test_commit_repair_does_not_retry_after_timeout(
        self,
        mock_verify,
        mock_update,
        mock_reconcile,
    ):
        repair_result = {
            "repository": "test-owner/test-repo",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        mock_update.side_effect = requests.exceptions.Timeout(
            "GitHub response timed out"
        )

        with self.assertRaisesMessage(
            RuntimeError,
            "GitHub write outcome is uncertain.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_update.assert_called_once()
        self.assertEqual(repair_result["status"], "validated")
        self.assertNotIn("repository_modified", repair_result)

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.verify_file_unchanged"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.reconcile_github_write",
        return_value={
            "commit_sha": "abc123commit",
            "commit_url": "https://github.com/test-owner/test-repo/commit/abc123commit",
        },
    )
    def test_commit_repair_marks_successful_reconciliation_as_committed(
        self,
        mock_reconcile,
        mock_verify,
        mock_update,
    ):
        repair_result = {
            "repository": "test-owner/test-repo",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        mock_update.side_effect = requests.exceptions.Timeout(
            "GitHub response timed out"
        )

        result = RepairOrchestrator.commit_repair(
            repair_result,
            {"success": True},
        )

        self.assertEqual(result["status"], "committed")
        self.assertTrue(result["repository_modified"])
        self.assertEqual(result["commit_sha"], "abc123commit")
        self.assertEqual(
            result["commit_url"],
            "https://github.com/test-owner/test-repo/commit/abc123commit",
        )

        self.assertEqual(repair_result["status"], "committed")
        self.assertTrue(repair_result["repository_modified"])

        mock_verify.assert_called_once()
        mock_update.assert_called_once()
        mock_reconcile.assert_called_once()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.update_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.verify_file_unchanged"
    )
    @patch(
        "repositories.services.repair_orchestrator.RepairOrchestrator.reconcile_github_write"
    )
    def test_commit_repair_handles_reconciliation_failure(
        self,
        mock_reconcile,
        mock_verify,
        mock_update,
    ):
        repair_result = {
            "repository": "test-owner/test-repo",
            "package": "requests",
            "new_requirement": "requests==2.32.0",
            "branch": "main",
            "file_path": "requirements.txt",
            "original_sha": "abc123",
            "updated_content": "requests==2.32.0\n",
            "status": "validated",
        }

        mock_update.side_effect = requests.exceptions.Timeout(
            "GitHub response timed out"
        )

        mock_reconcile.side_effect = requests.exceptions.ConnectionError(
            "GitHub verification unavailable"
        )

        with self.assertRaisesMessage(
            RuntimeError,
            "GitHub write outcome is uncertain.",
        ):
            RepairOrchestrator.commit_repair(
                repair_result,
                {"success": True},
            )

        mock_verify.assert_called_once()
        mock_update.assert_called_once()
        mock_reconcile.assert_called_once()

        self.assertEqual(repair_result["status"], "validated")
        self.assertNotIn("repository_modified", repair_result)

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.download_dependency_file"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_reconcile_github_write_returns_false_when_sha_unchanged(
        self,
        mock_metadata,
        mock_download,
    ):
        mock_metadata.return_value = {"sha": "abc123"}

        result = RepairOrchestrator.reconcile_github_write(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            original_sha="abc123",
            updated_content="requests==2.32.0\n",
        )

        self.assertFalse(result)
        mock_metadata.assert_called_once()
        mock_download.assert_not_called()

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_latest_file_commit",
        return_value={
            "commit_sha": "abc123commit",
            "commit_url": "https://github.com/test-owner/test-repo/commit/abc123commit",
        },
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_content",
        return_value="requests==2.32.0\n",
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata",
        return_value={"sha": "new-file-sha"},
    )
    def test_reconcile_github_write_returns_true_when_content_matches(
        self,
        mock_metadata,
        mock_content,
        mock_commit,
    ):
        result = RepairOrchestrator.reconcile_github_write(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            original_sha="old-file-sha",
            updated_content="requests==2.32.0\n",
        )

        self.assertEqual(
            result,
            {
                "commit_sha": "abc123commit",
                "commit_url": "https://github.com/test-owner/test-repo/commit/abc123commit",
            },
        )

        mock_metadata.assert_called_once()
        mock_content.assert_called_once()
        mock_commit.assert_called_once_with(
            owner="test-owner",
            repo="test-repo",
            path="requirements.txt",
            branch="main",
            expected_file_sha="new-file-sha",
        )

    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_content"
    )
    @patch(
        "repositories.services.repair_orchestrator.GitHubService.get_file_metadata"
    )
    def test_reconcile_github_write_returns_false_when_content_differs(
        self,
        mock_metadata,
        mock_download,
    ):
        mock_metadata.return_value = {"sha": "new-sha"}
        mock_download.return_value = "requests==2.31.0\n"

        result = RepairOrchestrator.reconcile_github_write(
            owner="test-owner",
            repo="test-repo",
            branch="main",
            file_path="requirements.txt",
            original_sha="abc123",
            updated_content="requests==2.32.0\n",
        )

        self.assertFalse(result)
        mock_metadata.assert_called_once()
        mock_download.assert_called_once()