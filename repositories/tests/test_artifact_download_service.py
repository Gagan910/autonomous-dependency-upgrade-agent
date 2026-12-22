import hashlib
import tempfile

from pathlib import Path
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from repositories.services.artifact_download_service import (
    ArtifactDownloadService,
)


class ArtifactDownloadServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = ArtifactDownloadService()

        self.content = b"Test wheel package content"

        self.artifact = {
            "filename": "example_package-1.0.0-py3-none-any.whl",
            "url": "https://files.pythonhosted.org/example.whl",
            "sha256": hashlib.sha256(self.content).hexdigest(),
            "size": len(self.content),
        }

    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_successful_wheel_download(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            "Content-Length": str(len(self.content))
        }
        mock_response.iter_content.return_value = [
            self.content
        ]

        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            result = self.service.download_wheel(
                self.artifact,
                temp_dir,
            )

            downloaded_file = (
                Path(temp_dir) / self.artifact["filename"]
            )

            self.assertTrue(result["success"])
            self.assertTrue(downloaded_file.exists())
            self.assertEqual(
                downloaded_file.read_bytes(),
                self.content,
            )
            self.assertEqual(
                result["sha256"],
                self.artifact["sha256"],
            )

        mock_response.close.assert_called_once()

    @patch(
        "repositories.services.artifact_download_service.os.link"
    )
    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_concurrent_download_does_not_overwrite_existing_file(
        self,
        mock_get,
        mock_link,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.iter_content.return_value = [
            self.content
        ]
        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = (
                Path(temp_dir) / self.artifact["filename"]
            )

            def simulate_concurrent_creation(source, target):
                Path(target).write_bytes(b"Existing artifact")
                raise FileExistsError

            mock_link.side_effect = simulate_concurrent_creation

            with self.assertRaisesRegex(
                ValueError,
                "Artifact already exists in wheelhouse",
            ):
                self.service.download_wheel(
                    self.artifact,
                    temp_dir,
                )

            self.assertEqual(
                destination.read_bytes(),
                b"Existing artifact",
            )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [destination],
            )

        mock_response.close.assert_called_once()

    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_checksum_mismatch_rejects_download(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.iter_content.return_value = [
            self.content
        ]

        mock_get.return_value = mock_response

        artifact = self.artifact.copy()
        artifact["sha256"] = "a" * 64

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "SHA-256 checksum verification failed",
            ):
                self.service.download_wheel(
                    artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )

    def test_untrusted_download_url_is_rejected(self):
        artifact = self.artifact.copy()
        artifact["url"] = "https://example.com/malicious.whl"

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Untrusted artifact download URL",
            ):
                self.service.download_wheel(
                    artifact,
                    temp_dir,
                )

    def test_path_traversal_filename_is_rejected(self):
        artifact = self.artifact.copy()
        artifact["filename"] = "../malicious.whl"

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Invalid artifact filename",
            ):
                self.service.download_wheel(
                    artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )
            
    def test_windows_path_traversal_filename_is_rejected(self):
        artifact = self.artifact.copy()
        artifact["filename"] = r"..\malicious.whl"

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Invalid artifact filename",
            ):
                self.service.download_wheel(
                    artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )

    def test_oversized_artifact_metadata_is_rejected(self):
        artifact = self.artifact.copy()
        artifact["size"] = (
            self.service.MAX_FILE_SIZE + 1
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Invalid artifact file size",
            ):
                self.service.download_wheel(
                    artifact,
                    temp_dir,
                )

    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_incomplete_download_is_removed(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.iter_content.return_value = [
            self.content[:-5]
        ]

        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Downloaded artifact size does not match metadata",
            ):
                self.service.download_wheel(
                    self.artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )

        mock_response.close.assert_called_once()
        
    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_invalid_content_length_header_is_rejected(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            "Content-Length": "invalid"
        }

        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Invalid Content-Length header",
            ):
                self.service.download_wheel(
                    self.artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )

        mock_response.close.assert_called_once()
        
    @patch(
        "repositories.services.artifact_download_service.requests.get"
    )
    def test_download_redirect_is_rejected(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 302
        mock_response.headers = {
            "Location": "https://example.com/malicious.whl"
        }

        mock_get.return_value = mock_response

        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(
                ValueError,
                "Artifact download failed with HTTP status 302",
            ):
                self.service.download_wheel(
                    self.artifact,
                    temp_dir,
                )

            self.assertEqual(
                list(Path(temp_dir).iterdir()),
                [],
            )

        mock_get.assert_called_once()
        mock_get.assert_called_once_with(
            self.artifact["url"],
            stream=True,
            timeout=self.service.timeout,
            allow_redirects=False,
        )
        mock_response.close.assert_called_once()