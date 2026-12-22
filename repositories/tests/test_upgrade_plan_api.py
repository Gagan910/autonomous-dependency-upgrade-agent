from repositories.services.upgrade_planner_service import UpgradePlannerService
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from repositories.models import Repository, DependencyFile, Dependency


class DependencyUpgradePlanAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.repository = Repository.objects.create(
            github_id=987655,
            name="test-project",
            full_name="test-owner/test-project",
            owner="test-owner",
            github_url="https://github.com/test-owner/test-project",
            clone_url="https://github.com/test-owner/test-project.git",
        )

        self.dependency_file = DependencyFile.objects.create(
            repository=self.repository,
            name="requirements.txt",
            path="requirements.txt",
            file_type="requirements.txt",
            download_url="https://example.com/requirements.txt",
        )

        self.dependency = Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            version_specifier=">=4.2",
            declared_version="4.2.10",
            resolved_version="",
            dependency_group="runtime",
        )

        self.url = (
            f"/api/repositories/{self.repository.id}/"
            f"dependencies/{self.dependency.id}/upgrade-plan/"
        )

    @patch("repositories.views.UpgradePlannerService")
    def test_successful_upgrade_plan(self, mock_planner):

        mock_planner.return_value.plan_dependency_upgrade.return_value = {
            "package": "django",
            "current_version": "4.2.10",
            "status": "candidates_found",
            "candidates": [
                {
                    "version": "4.2.11",
                    "upgrade_impact": {
                        "status": "compatible",
                        "total_affected": 0,
                        "total_review_required": 0,
                    },
                }
            ],
        }

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["package"],
            "django",
        )

        self.assertEqual(
            response.data["candidates"][0]["version"],
            "4.2.11",
        )

        self.assertEqual(
            response.data["candidates"][0]["upgrade_impact"]["status"],
            "compatible",
        )

        mock_planner.return_value.plan_dependency_upgrade.assert_called_once()

    def test_nonexistent_repository_returns_404(self):

        response = self.client.post(
            "/api/repositories/999999/"
            f"dependencies/{self.dependency.id}/upgrade-plan/",
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            response.data["error"],
            "Repository not found.",
        )
        
    def test_nonexistent_dependency_returns_404(self):

        response = self.client.post(
            f"/api/repositories/{self.repository.id}/"
            "dependencies/999999/upgrade-plan/",
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            response.data["error"],
            "Dependency not found in this repository.",
        )
        
    def test_dependency_from_another_repository_returns_404(self):

        another_repository = Repository.objects.create(
            github_id=987656,
            name="another-project",
            full_name="another-owner/another-project",
            owner="another-owner",
            github_url="https://github.com/another-owner/another-project",
            clone_url="https://github.com/another-owner/another-project.git",
        )

        response = self.client.post(
            f"/api/repositories/{another_repository.id}/"
            f"dependencies/{self.dependency.id}/upgrade-plan/",
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            response.data["error"],
            "Dependency not found in this repository.",
        )
        
    @patch(
        "repositories.views.UpgradePlannerService.plan_dependency_upgrade"
    )
    def test_dependency_records_use_expected_keys(self, mock_plan):

        mock_plan.return_value = {
            "package": "django",
            "current_version": "4.2.10",
            "status": "candidates_found",
            "candidates": [],
        }

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        mock_plan.assert_called_once()

        call_kwargs = mock_plan.call_args.kwargs
        dependency_records = call_kwargs["dependency_records"]

        self.assertEqual(
            dependency_records[0],
            {
                "name": "django",
                "version_specifier": ">=4.2",
                "group": "runtime",
                "marker": "",
                "is_applicable": True,
            },
        )