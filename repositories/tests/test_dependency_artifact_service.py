from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from django.test import SimpleTestCase

from repositories.services.dependency_artifact_service import (
    DependencyArtifactService,
)


class DependencyArtifactServiceTests(SimpleTestCase):

    def setUp(self):
        self.mock_pypi_service = Mock()
        self.mock_artifact_downloader = Mock()

        self.service = DependencyArtifactService(
            pypi_service=self.mock_pypi_service,
            artifact_download_service=self.mock_artifact_downloader,
        )

        self.environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        self.artifact = {
            "filename": "django-5.2-py3-none-any.whl",
            "url": "https://files.pythonhosted.org/django.whl",
            "sha256": "a" * 64,
            "size": 1024,
        }

    def test_download_dependency_wheel(self):
        self.mock_pypi_service.get_compatible_wheel.return_value = (
            self.artifact
        )

        expected_result = {
            "success": True,
            "filename": self.artifact["filename"],
            "sha256": self.artifact["sha256"],
        }

        self.mock_artifact_downloader.download_wheel.return_value = (
            expected_result
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.download_dependency_wheel(
                "django",
                "5.2",
                self.environment,
                temp_dir,
            )

            self.assertEqual(result, expected_result)

            self.mock_pypi_service.get_compatible_wheel.assert_called_once_with(
                "django",
                "5.2",
                self.environment,
            )

            self.mock_artifact_downloader.download_wheel.assert_called_once_with(
                self.artifact,
                temp_dir,
            )
            
    def test_download_stops_when_no_compatible_wheel_is_found(self):
        self.mock_pypi_service.get_compatible_wheel.side_effect = (
            ValueError("No compatible wheel found.")
        )

        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "No compatible wheel found.",
            ):
                self.service.download_dependency_wheel(
                    "django",
                    "5.2",
                    self.environment,
                    temp_dir,
                )

        self.mock_artifact_downloader.download_wheel.assert_not_called()