
import base64
import os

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

    @patch("repositories.services.github_service.requests.get")
    def test_get_file_metadata(self, mock_get):

        response = Mock()
        response.json.return_value = {
            "type": "file",
            "name": "requirements.txt",
            "path": "requirements.txt",
            "sha": "abc123",
            "size": 100,
            "html_url": "https://github.com/example/project/blob/main/requirements.txt",
        }

        mock_get.return_value = response

        result = GitHubService.get_file_metadata(
            owner="example",
            repo="project",
            path="requirements.txt",
            branch="main",
        )

        self.assertEqual(result["sha"], "abc123")
        self.assertEqual(result["path"], "requirements.txt")
        response.raise_for_status.assert_called_once()

    @patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"})
    @patch("repositories.services.github_service.requests.put")
    def test_update_file(self, mock_put):

        response = Mock()
        response.json.return_value = {
            "content": {
                "path": "requirements.txt",
                "sha": "new-file-sha",
            },
            "commit": {
                "sha": "new-commit-sha",
                "html_url": "https://github.com/example/project/commit/new-commit-sha",
            },
        }

        mock_put.return_value = response

        content = "requests==2.32.5\n"

        result = GitHubService.update_file(
            owner="example",
            repo="project",
            path="requirements.txt",
            branch="main",
            content=content,
            sha="old-file-sha",
            commit_message="Update requests dependency",
        )

        self.assertEqual(result["file_sha"], "new-file-sha")
        self.assertEqual(result["commit_sha"], "new-commit-sha")

        payload = mock_put.call_args.kwargs["json"]

        decoded_content = base64.b64decode(
            payload["content"]
        ).decode("utf-8")

        self.assertEqual(decoded_content, content)
        self.assertEqual(payload["sha"], "old-file-sha")
        self.assertEqual(payload["branch"], "main")

        response.raise_for_status.assert_called_once()

    @patch.dict(os.environ, {}, clear=True)
    @patch("repositories.services.github_service.requests.put")
    def test_update_file_rejects_missing_token(self, mock_put):

        with self.assertRaisesMessage(
            ValueError,
            "GITHUB_TOKEN is required to update GitHub files.",
        ):
            GitHubService.update_file(
                owner="example",
                repo="project",
                path="requirements.txt",
                branch="main",
                content="requests==2.32.5\n",
                sha="old-file-sha",
                commit_message="Update requests",
            )

        mock_put.assert_not_called()

    @patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"})
    @patch("repositories.services.github_service.requests.put")
    def test_update_file_rejects_concurrent_conflict(self, mock_put):
        response = Mock()
        response.status_code = 409

        mock_put.return_value = response

        with self.assertRaisesMessage(
            ValueError,
            "GitHub rejected the update because the file changed concurrently.",
        ):
            GitHubService.update_file(
                owner="example",
                repo="project",
                path="requirements.txt",
                branch="main",
                content="requests==2.32.5\n",
                sha="old-file-sha",
                commit_message="Update requests",
            )

        mock_put.assert_called_once()

    @patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"})
    @patch("repositories.services.github_service.requests.put")
    def test_update_file_rejects_unprocessable_request(self, mock_put):
        response = Mock()
        response.status_code = 422

        mock_put.return_value = response

        with self.assertRaisesMessage(
            ValueError,
            "GitHub rejected the update. The file SHA may be outdated or the request may be invalid.",
        ):
            GitHubService.update_file(
                owner="example",
                repo="project",
                path="requirements.txt",
                branch="main",
                content="requests==2.32.5\n",
                sha="old-file-sha",
                commit_message="Update requests",
            )

        mock_put.assert_called_once()
        
