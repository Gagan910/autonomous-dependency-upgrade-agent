from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.repository_agent import RepositoryAgent


class RepositoryAgentTests(SimpleTestCase):

    @patch("repositories.agents.repository_agent.load_repository")
    def test_load_repository_metadata(self, mock_load):
        expected = {
            "repository_name": "psf/requests",
            "analysis_status": "repository_loaded",
        }
        mock_load.return_value = expected

        result = RepositoryAgent.load_repository_metadata(
            {"repository_id": 1}
        )

        self.assertEqual(result, expected)
        mock_load.assert_called_once_with({"repository_id": 1})

    @patch("repositories.agents.repository_agent.load_repository_dependencies")
    def test_discover_dependencies(self, mock_load):
        expected = {
            "dependencies": [
                {"package_name": "requests"}
            ],
            "analysis_status": "dependencies_loaded",
        }
        mock_load.return_value = expected

        result = RepositoryAgent.discover_dependencies(
            {"repository_id": 1}
        )

        self.assertEqual(result, expected)
        mock_load.assert_called_once_with({"repository_id": 1})