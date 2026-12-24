
from django.test import SimpleTestCase

from repositories.services.python_version_service import (
    PythonVersionService,
)


class PythonVersionServiceTests(SimpleTestCase):

    def test_detects_python_version_file(self):
        files = {
            ".python-version": "3.12.3"
        }

        result = PythonVersionService.detect_version(files)

        self.assertEqual(result["python_version"], "3.12.3")
        self.assertEqual(result["source"], ".python-version")

    def test_detects_version_from_pyproject(self):
        files = {
            "pyproject.toml": """
[project]
requires-python = ">=3.11"
"""
        }

        result = PythonVersionService.detect_version(files)

        self.assertIsNone(result["python_version"])
        self.assertEqual(
            result["requires_python"],
            ">=3.11",
        )
        self.assertEqual(
            result["source"],
            "pyproject.toml",
        )
        self.assertEqual(
            result["detection_type"],
            "range",
        )

    def test_detects_version_from_pipfile(self):
        files = {
            "Pipfile": """
[requires]
python_version = "3.10"
"""
        }

        result = PythonVersionService.detect_version(files)

        self.assertEqual(result["python_version"], "3.10")
        self.assertEqual(result["source"], "Pipfile")

    def test_detects_version_from_runtime_txt(self):
        files = {
            "runtime.txt": "python-3.9.18"
        }

        result = PythonVersionService.detect_version(files)

        self.assertEqual(result["python_version"], "3.9.18")
        self.assertEqual(result["source"], "runtime.txt")

    def test_python_version_file_has_highest_priority(self):
        files = {
            ".python-version": "3.12.3",
            "pyproject.toml": """
[project]
requires-python = ">=3.11"
""",
        }

        result = PythonVersionService.detect_version(files)

        self.assertEqual(result["python_version"], "3.12.3")
        self.assertEqual(result["source"], ".python-version")

    def test_returns_none_when_version_is_not_declared(self):
        files = {
            "README.md": "A Python project"
        }

        result = PythonVersionService.detect_version(files)

        self.assertIsNone(result["python_version"])
        self.assertIsNone(result["source"])

    def test_ignores_invalid_python_version_file(self):
        files = {
            ".python-version": "latest",
            "runtime.txt": "python-3.11.8",
        }

        result = PythonVersionService.detect_version(files)

        self.assertEqual(result["python_version"], "3.11.8")
        self.assertEqual(result["source"], "runtime.txt")


    def test_detect_repository_version_uses_github_service(self):
        from unittest.mock import patch

        repository_files = {
            "pyproject.toml": """
[project]
requires-python = ">=3.11"
"""
        }

        with patch(
            "repositories.services.github_service.GitHubService.get_python_version_files",
            return_value=repository_files,
        ) as mock_get_files:

            result = PythonVersionService.detect_repository_version(
                "psf",
                "requests",
            )

        mock_get_files.assert_called_once_with(
            owner="psf",
            repo="requests",
        )

        self.assertIsNone(result["python_version"])
        self.assertEqual(
            result["requires_python"],
            ">=3.11",
        )
        self.assertEqual(
            result["source"],
            "pyproject.toml",
        )
        self.assertEqual(
            result["detection_type"],
            "range",
        )
