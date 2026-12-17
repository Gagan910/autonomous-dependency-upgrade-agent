
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from repositories.services.github_service import GitHubService


class GitHubServiceTests(SimpleTestCase):

    @patch("repositories.services.github_service.requests.get")
    def test_discovers_root_and_nested_dependency_files(self, mock_get):

        repository_response = Mock()
        repository_response.json.return_value = {
            "default_branch": "main"
        }

        tree_response = Mock()
        tree_response.json.return_value = {
            "truncated": False,
            "tree": [
                {"path": "requirements.txt", "type": "blob", "size": 100},
                {"path": "backend/pyproject.toml", "type": "blob", "size": 200},
                {"path": "src/main.py", "type": "blob", "size": 300},
                {"path": "docs", "type": "tree"},
            ],
        }

        mock_get.side_effect = [
            repository_response,
            tree_response,
        ]

        result = GitHubService.find_dependency_files(
            "example",
            "project",
        )

        self.assertEqual(len(result), 2)

        paths = [item["path"] for item in result]

        self.assertIn("requirements.txt", paths)
        self.assertIn("backend/pyproject.toml", paths)

    @patch("repositories.services.github_service.requests.get")
    def test_ignores_unsupported_files(self, mock_get):

        repository_response = Mock()
        repository_response.json.return_value = {
            "default_branch": "main"
        }

        tree_response = Mock()
        tree_response.json.return_value = {
            "truncated": False,
            "tree": [
                {"path": "main.py", "type": "blob", "size": 100},
                {"path": "README.md", "type": "blob", "size": 200},
            ],
        }

        mock_get.side_effect = [
            repository_response,
            tree_response,
        ]

        result = GitHubService.find_dependency_files(
            "example",
            "project",
        )

        self.assertEqual(result, [])

    @patch("repositories.services.github_service.requests.get")
    def test_detects_truncated_tree(self, mock_get):

        repository_response = Mock()
        repository_response.json.return_value = {
            "default_branch": "main"
        }

        tree_response = Mock()
        tree_response.json.return_value = {
            "truncated": True,
            "tree": [],
        }

        mock_get.side_effect = [
            repository_response,
            tree_response,
        ]

        with self.assertRaises(RuntimeError):
            GitHubService.find_dependency_files(
                "example",
                "project",
            )

    @patch("repositories.services.github_service.requests.get")
    def test_generates_correct_nested_download_url(self, mock_get):

        repository_response = Mock()
        repository_response.json.return_value = {
            "default_branch": "main"
        }

        tree_response = Mock()
        tree_response.json.return_value = {
            "truncated": False,
            "tree": [
                {
                    "path": "backend/requirements.txt",
                    "type": "blob",
                    "size": 150,
                },
            ],
        }

        mock_get.side_effect = [
            repository_response,
            tree_response,
        ]

        result = GitHubService.find_dependency_files(
            "example",
            "project",
        )

        self.assertEqual(
            result[0]["download_url"],
            "https://raw.githubusercontent.com/"
            "example/project/main/backend/requirements.txt",
        )


    @patch("repositories.services.github_service.requests.get")
    def test_discovers_uv_lock_file(self, mock_get):

        repository_response = Mock()
        repository_response.json.return_value = {
            "default_branch": "main"
        }

        tree_response = Mock()
        tree_response.json.return_value = {
            "truncated": False,
            "tree": [
                {
                    "path": "uv.lock",
                    "type": "blob",
                    "size": 500,
                },
                {
                    "path": "backend/uv.lock",
                    "type": "blob",
                    "size": 600,
                },
            ],
        }

        mock_get.side_effect = [
            repository_response,
            tree_response,
        ]

        result = GitHubService.find_dependency_files(
            "example",
            "project",
        )

        self.assertEqual(len(result), 2)

        paths = [item["path"] for item in result]

        self.assertIn("uv.lock", paths)
        self.assertIn("backend/uv.lock", paths)

        root_file = next(
            item for item in result
            if item["path"] == "uv.lock"
        )

        self.assertEqual(root_file["name"], "uv.lock")
        self.assertEqual(
            root_file["download_url"],
            "https://raw.githubusercontent.com/"
            "example/project/main/uv.lock",
        )
