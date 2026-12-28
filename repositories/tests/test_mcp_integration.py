import asyncio
import os
import sys

from pathlib import Path

from django.db import connection
from django.test import TransactionTestCase

from mcp import ClientSession
from mcp.client.stdio import (
    StdioServerParameters,
    stdio_client,
)

from repositories.models import Repository


PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_TOOLS = {
    "health_check",
    "get_repository_metadata",
    "discover_repository_dependencies",
    "analyze_repository_security",
    "query_osv_package_vulnerabilities",
    "scan_repository_vulnerabilities",
    "plan_repository_upgrades",
    "analyze_repository_conflicts",
    "evaluate_repository_upgrade_approvals",
    "validate_approved_repository_upgrades",
}


class MCPExternalIntegrationTests(TransactionTestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654321,
            name="test-repo",
            full_name="test-owner/test-repo",
            owner="test-owner",
            github_url="https://github.com/test-owner/test-repo",
            clone_url="https://github.com/test-owner/test-repo.git",
            default_branch="main",
        )

    def test_real_mcp_server_connection_and_tool_execution(self):
        asyncio.run(self._run_mcp_integration())

    async def _run_mcp_integration(self):
        # Pass the temporary pytest database configuration
        # to the separate MCP server process.
        child_env = os.environ.copy()

        child_env["DJANGO_SETTINGS_MODULE"] = "config.settings"
        child_env["DB_NAME"] = str(connection.settings_dict["NAME"])
        child_env["DB_USER"] = str(connection.settings_dict["USER"])
        child_env["DB_PASSWORD"] = str(
            connection.settings_dict["PASSWORD"]
        )
        child_env["DB_HOST"] = str(connection.settings_dict["HOST"])
        child_env["DB_PORT"] = str(connection.settings_dict["PORT"])

        server_parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            cwd=str(PROJECT_ROOT),
            env=child_env,
        )

        async with stdio_client(server_parameters) as (
            read_stream,
            write_stream,
        ):
            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                initialization = await session.initialize()

                self.assertIsNotNone(initialization.server_info)

                tools_response = await session.list_tools()

                discovered_tools = {
                    tool.name for tool in tools_response.tools
                }

                self.assertEqual(
                    discovered_tools,
                    EXPECTED_TOOLS,
                )

                # Test 1: Health check
                health_result = await session.call_tool(
                    "health_check",
                    arguments={},
                )

                self.assertFalse(
                    health_result.is_error,
                    "MCP health_check returned an error.",
                )

                health_text = " ".join(
                    item.text
                    for item in health_result.content
                    if hasattr(item, "text")
                )

                self.assertIn("healthy", health_text.lower())
                self.assertIn(
                    "dependency-upgrade-agent",
                    health_text,
                )

                # Test 2: Retrieve an actual repository
                metadata_result = await session.call_tool(
                    "get_repository_metadata",
                    arguments={
                        "repository_id": self.repository.id,
                    },
                )

                self.assertFalse(
                    metadata_result.is_error,
                    "Repository metadata retrieval returned an error.",
                )

                metadata_text = " ".join(
                    item.text
                    for item in metadata_result.content
                    if hasattr(item, "text")
                )

                self.assertIn(
                    "test-owner/test-repo",
                    metadata_text,
                )
                self.assertIn(
                    "repository_loaded",
                    metadata_text,
                )

                # Test 3: Nonexistent repository
                missing_result = await session.call_tool(
                    "get_repository_metadata",
                    arguments={
                        "repository_id": 2147483647,
                    },
                )

                self.assertFalse(
                    missing_result.is_error,
                    "Expected a structured repository error.",
                )

                missing_text = " ".join(
                    item.text
                    for item in missing_result.content
                    if hasattr(item, "text")
                )

                self.assertIn("failed", missing_text.lower())
                self.assertIn("not found", missing_text.lower())