
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from requests.exceptions import HTTPError, Timeout

from repositories.services.pypi_service import PyPIService


class PyPIServiceTests(SimpleTestCase):
    
    @patch("repositories.services.pypi_service.requests.get")
    def test_match_resolution_artifact_successfully(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        resolved_package = {
            "package_name": "example",
            "version": "1.0.0",
            "download_url": "https://files.pythonhosted.org/example.whl",
            "sha256": "a" * 64,
            "requested": True,
        }

        result = service.match_resolution_artifact(resolved_package)

        self.assertEqual(result["package_name"], "example")
        self.assertEqual(result["version"], "1.0.0")
        self.assertEqual(result["filename"], "example-1.0.0-py3-none-any.whl")
        self.assertEqual(result["size"], 1024)
        self.assertEqual(result["sha256"], "a" * 64)

    @patch("repositories.services.pypi_service.requests.get")
    def test_match_resolution_artifact_rejects_unknown_release(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"releases": {}}
        mock_get.return_value = mock_response

        service = PyPIService()

        resolved_package = {
            "package_name": "example",
            "version": "1.0.0",
            "download_url": "https://files.pythonhosted.org/example.whl",
            "sha256": "a" * 64,
        }

        with self.assertRaisesRegex(ValueError, "release was not found"):
            service.match_resolution_artifact(resolved_package)

    @patch("repositories.services.pypi_service.requests.get")
    def test_match_resolution_artifact_rejects_yanked_release(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": True,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        resolved_package = {
            "package_name": "example",
            "version": "1.0.0",
            "download_url": "https://files.pythonhosted.org/example.whl",
            "sha256": "a" * 64,
        }

        with self.assertRaisesRegex(ValueError, "is yanked"):
            service.match_resolution_artifact(resolved_package)

    @patch("repositories.services.pypi_service.requests.get")
    def test_match_resolution_artifact_rejects_hash_mismatch(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "b" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        resolved_package = {
            "package_name": "example",
            "version": "1.0.0",
            "download_url": "https://files.pythonhosted.org/example.whl",
            "sha256": "a" * 64,
        }

        with self.assertRaisesRegex(ValueError, "does not match"):
            service.match_resolution_artifact(resolved_package)

    @patch("repositories.services.pypi_service.requests.get")
    def test_match_resolution_artifact_rejects_source_distribution(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0.tar.gz",
                        "packagetype": "sdist",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.tar.gz",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        resolved_package = {
            "package_name": "example",
            "version": "1.0.0",
            "download_url": "https://files.pythonhosted.org/example.tar.gz",
            "sha256": "a" * 64,
        }

        with self.assertRaisesRegex(ValueError, "does not match"):
            service.match_resolution_artifact(resolved_package)

    @patch("repositories.services.pypi_service.requests.get")
    def test_get_package_metadata(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "info": {
                "name": "Django",
                "version": "6.1.4",
            },
            "releases": {},
        }
        mock_get.return_value = mock_response

        service = PyPIService()
        result = service.get_package_metadata("django")

        self.assertEqual(result["info"]["name"], "Django")
        self.assertEqual(result["info"]["version"], "6.1.4")
        mock_response.raise_for_status.assert_called_once()

    @patch("repositories.services.pypi_service.requests.get")
    def test_package_not_found(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 404
        mock_get.return_value = mock_response

        service = PyPIService()

        with self.assertRaisesMessage(
            ValueError,
            "Package 'unknown-package' was not found on PyPI."
        ):
            service.get_package_metadata("unknown-package")

    @patch("repositories.services.pypi_service.requests.get")
    def test_network_timeout(self, mock_get):
        mock_get.side_effect = Timeout("Connection timed out")

        service = PyPIService()

        with self.assertRaises(Timeout):
            service.get_package_metadata("django")

    @patch("repositories.services.pypi_service.requests.get")
    def test_http_error(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.raise_for_status.side_effect = HTTPError(
            "Internal server error"
        )
        mock_get.return_value = mock_response

        service = PyPIService()

        with self.assertRaises(HTTPError):
            service.get_package_metadata("django")

    def test_empty_package_name(self):
        service = PyPIService()

        with self.assertRaisesMessage(
            ValueError,
            "Package name cannot be empty."
        ):
            service.get_package_metadata("   ")

    @patch("repositories.services.pypi_service.requests.get")
    def test_available_versions_sorted_and_filtered(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "2.10.0": [{"yanked": False}],
                "2.9.0": [{"yanked": False}],
                "3.0.0rc1": [{"yanked": False}],
                "invalid-version": [{"yanked": False}],
                "2.8.0": [],
            }
        }
        mock_get.return_value = mock_response

        service = PyPIService()
        result = service.get_available_versions("example-package")

        self.assertEqual(
            [item["version"] for item in result],
            ["2.9.0", "2.10.0", "3.0.0rc1"],
        )
        self.assertTrue(result[-1]["is_prerelease"])

    @patch("repositories.services.pypi_service.requests.get")
    def test_available_versions_include_artifact_metadata(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example_package-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {
                            "sha256": "a" * 64,
                        },
                        "size": 1024,
                    }
                ]
            }
        }
        mock_get.return_value = mock_response

        service = PyPIService()
        result = service.get_available_versions("example-package")

        artifact = result[0]["distribution_files"][0]

        self.assertEqual(
            artifact["url"],
            "https://files.pythonhosted.org/example.whl",
        )
        self.assertEqual(artifact["sha256"], "a" * 64)
        self.assertEqual(artifact["size"], 1024)
        self.assertEqual(artifact["package_type"], "bdist_wheel")
        
    @patch("repositories.services.pypi_service.requests.get")
    def test_get_compatible_wheel(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-cp312-cp312-win_amd64.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.10",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {
                            "sha256": "a" * 64,
                        },
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = service.get_compatible_wheel(
            "example",
            "1.0.0",
            environment,
        )

        self.assertEqual(
            result["filename"],
            "example-1.0.0-cp312-cp312-win_amd64.whl",
        )
        self.assertEqual(result["sha256"], "a" * 64)
        
    @patch("repositories.services.pypi_service.requests.get")
    def test_get_compatible_wheel_rejects_missing_version(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        with self.assertRaisesRegex(
            ValueError,
            "Version '2.0.0' was not found",
        ):
            service.get_compatible_wheel(
                "example",
                "2.0.0",
                environment,
            )
            
    @patch("repositories.services.pypi_service.requests.get")
    def test_get_compatible_wheel_rejects_yanked_release(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-py3-none-any.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": True,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        with self.assertRaisesRegex(
            ValueError,
            "fully yanked release",
        ):
            service.get_compatible_wheel(
                "example",
                "1.0.0",
                environment,
            )
            
    @patch("repositories.services.pypi_service.requests.get")
    def test_get_compatible_wheel_rejects_incompatible_wheel(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "releases": {
                "1.0.0": [
                    {
                        "filename": "example-1.0.0-cp312-cp312-manylinux_2_17_x86_64.whl",
                        "packagetype": "bdist_wheel",
                        "requires_python": ">=3.9",
                        "yanked": False,
                        "url": "https://files.pythonhosted.org/example.whl",
                        "digests": {"sha256": "a" * 64},
                        "size": 1024,
                    },
                ],
            },
        }
        mock_get.return_value = mock_response

        service = PyPIService()

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        with self.assertRaisesRegex(
            ValueError,
            "No compatible wheel found",
        ):
            service.get_compatible_wheel(
                "example",
                "1.0.0",
                environment,
            )