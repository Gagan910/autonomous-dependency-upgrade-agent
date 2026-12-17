
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from requests.exceptions import RequestException

from repositories.models import Repository


class RepositoryScanAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.repository = Repository.objects.create(
            github_id=123456,
            name="requests",
            full_name="psf/requests",
            owner="psf",
            github_url="https://github.com/psf/requests",
            clone_url="https://github.com/psf/requests.git",
            default_branch="main",
        )

        self.url = f"/api/repositories/{self.repository.id}/scan/"

    @patch("repositories.views.DependencyService.parse_and_save")
    @patch("repositories.views.DependencyFileService.scan_repository")
    def test_successful_repository_scan(
        self,
        mock_scan_repository,
        mock_parse_and_save,
    ):
        dependency_file = SimpleNamespace(
            path="requirements.txt"
        )

        mock_scan_repository.return_value = [
            {
                "file": dependency_file,
                "status": "new",
                "content": "requests==2.31.0",
            }
        ]

        mock_parse_and_save.return_value = [
            object(),
            object(),
        ]

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["repository"], "psf/requests")
        self.assertEqual(response.data["files_scanned"], 1)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["dependencies_found"],
            2,
        )

        mock_scan_repository.assert_called_once_with(self.repository)
        mock_parse_and_save.assert_called_once_with(
            dependency_file,
            content="requests==2.31.0",
        )

    def test_nonexistent_repository_returns_404(self):
        response = self.client.post(
            "/api/repositories/999999/scan/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            response.data["error"],
            "Repository not found.",
        )

    @patch("repositories.views.DependencyFileService.scan_repository")
    def test_scan_with_no_dependency_files(
        self,
        mock_scan_repository,
    ):
        mock_scan_repository.return_value = []

        response = self.client.post(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(response.data["files_scanned"], 0)
        self.assertEqual(response.data["results"], [])

    @patch("repositories.views.DependencyFileService.scan_repository")
    def test_scan_returns_503_when_download_fails(
        self,
        mock_scan_repository,
    ):
        mock_scan_repository.side_effect = RequestException(
            "GitHub download failed"
        )

        response = self.client.post(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        self.assertIn("error", response.data)

    @patch("repositories.views.DependencyService.parse_and_save")
    @patch("repositories.views.DependencyFileService.scan_repository")
    def test_scan_returns_400_when_parsing_fails(
        self,
        mock_scan_repository,
        mock_parse_and_save,
    ):
        dependency_file = SimpleNamespace(
            path="requirements.txt"
        )

        mock_scan_repository.return_value = [
            {
                "file": dependency_file,
                "status": "new",
                "content": "invalid dependency",
            }
        ]

        mock_parse_and_save.side_effect = ValueError(
            "Dependency parsing failed."
        )

        response = self.client.post(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.data["error"],
            "Dependency parsing failed.",
        )
