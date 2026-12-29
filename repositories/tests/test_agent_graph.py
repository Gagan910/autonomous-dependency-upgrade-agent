from django.test import TestCase
from unittest.mock import patch

from repositories.agents.repository_agent import RepositoryAgent

from repositories.agents.graph import build_dependency_graph
from repositories.agents.graph import route_after_agent_execution
from repositories.agents.nodes import validate_approved_upgrades
from repositories.agents.security_agent import SecurityAgent
from repositories.agents.conflict_agent import ConflictAgent
from repositories.agents.upgrade_agent import UpgradeAgent
from repositories.agents.approval_agent import ApprovalAgent
from repositories.agents.validation_agent import ValidationAgent


class DependencyGraphTests(TestCase):

    def test_graph_compiles_successfully(self):
        graph = build_dependency_graph()

        self.assertIsNotNone(graph)

    def test_graph_contains_expected_nodes(self):
        graph = build_dependency_graph()

        expected_nodes = {
            "validate_repository",
            "load_repository",
            "load_dependencies",
            "load_vulnerabilities",
            "analyze_conflicts",
            "plan_upgrades",
            "evaluate_approvals",
            "propose_constraint_changes",
            "load_constraint_decisions",
            "validate_upgrades",
            "continue_analysis",
            "handle_error",
        }

        actual_nodes = set(graph.get_graph().nodes.keys())

        self.assertTrue(
            expected_nodes.issubset(actual_nodes)
        )


    def test_completed_agent_continues_workflow(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "success")

    def test_failed_agent_is_retried(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "retry_counts": {
                "repository_metadata": 1,
            },
            "agent_outputs": {
                "repository_metadata": {
                    "failure_type": "transient",
                },
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "retry")

    def test_agent_can_use_second_retry(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "agent_outputs": {
                "repository_metadata": {
                    "failure_type": "transient",
                },
            },
            "retry_counts": {
                "repository_metadata": 2,
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "retry")

    def test_agent_stops_after_retry_limit(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "retry_counts": {
                "repository_metadata": 3,
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "error")


    def test_permanent_failure_stops_without_retry(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "agent_outputs": {
                "repository_metadata": {
                    "failure_type": "permanent",
                },
            },
            "retry_counts": {
                "repository_metadata": 0,
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "error")

    def test_unknown_failure_stops_without_retry(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "agent_outputs": {
                "repository_metadata": {
                    "failure_type": "unknown",
                },
            },
            "retry_counts": {
                "repository_metadata": 0,
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "error")

    def test_transient_failure_retries(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "agent_outputs": {
                "repository_metadata": {
                    "failure_type": "transient",
                },
            },
            "retry_counts": {
                "repository_metadata": 1,
            },
        }

        result = route_after_agent_execution(
            state,
            "repository_metadata",
        )

        self.assertEqual(result, "retry")


    def test_graph_retries_failed_repository_agent(self):
        with (
            patch(
                "repositories.agents.graph.validate_repository_input",
                return_value={},
            ),
            patch(
                "repositories.agents.graph.route_after_validation",
                return_value="continue",
            ),
            patch.object(
                RepositoryAgent,
                "load_repository_metadata",
                side_effect=[
                    TimeoutError("Temporary failure 1"),
                    TimeoutError("Temporary failure 2"),
                    {"analysis_status": "repository_loaded"},
                ],
            ) as repository_mock,
            patch.object(
                RepositoryAgent,
                "discover_dependencies",
                side_effect=RuntimeError("Stop after retry test"),
            ),
        ):
            graph = build_dependency_graph()
            result = graph.invoke({"repository_id": 1})

        self.assertEqual(repository_mock.call_count, 3)

        self.assertEqual(
            result["agent_status"]["repository_metadata"],
            "completed",
        )

        self.assertEqual(
            result["retry_counts"]["repository_metadata"],
            2,
        )

        self.assertEqual(
            len([
                item
                for item in result["execution_trace"]
                if item["agent"] == "repository_metadata"
            ]),
            3,
        )

    @patch("repositories.agents.nodes.EvaluationService.record_validation")
    @patch("repositories.agents.nodes.UpgradeValidationService")
    def test_validation_node_enables_workspace_cleanup(
        self,
        mock_validation_service,
        mock_record_validation,
    ):
        mock_validation_service.return_value.resolve_and_validate_dependencies.return_value = {
            "success": True,
            "stage": "completed",
            "workspace": {},
            "resolution": {},
            "validation": {},
        }

        state = {
            "repository_id": 1,
            "analysis_run_id": 1,
            "approved_constraint_changes": [
                {
                    "approval_id": 1,
                    "package": "django",
                    "version": "5.2",
                },
            ],
        }

        result = validate_approved_upgrades(state)

        mock_validation_service.return_value.resolve_and_validate_dependencies.assert_called_once_with(
            package_name="django",
            version="5.2",
            cleanup_after_validation=True,
        )

        mock_record_validation.assert_called_once()

        self.assertEqual(
            result["validation_results"][0]["success"],
            True,
        )

    @patch.object(SecurityAgent, "analyze_repository_vulnerabilities")
    def test_graph_preserves_security_assessment(
        self,
        mock_security_agent,
    ):
        assessment = {
            "overall_risk": "HIGH",
            "priority": "HIGH",
            "technical_impact": ["Potential security impact."],
            "affected_packages": ["requests"],
            "remediation_considerations": ["Review the fixed version."],
            "evidence_gaps": [],
            "unsupported_claims": [],
        }

        validation = {
            "valid": True,
            "validated_packages": ["requests"],
        }

        mock_security_agent.return_value = {
            "vulnerabilities": [
                {"package_name": "requests", "severity": "HIGH"}
            ],
            "security_assessment": assessment,
            "security_assessment_validation": validation,
            "security_reasoning_status": "completed",
        }

        from repositories.agents.graph import track_agent_result

        result = track_agent_result(
            {},
            "security_analysis",
            SecurityAgent.analyze_repository_vulnerabilities,
        )

        self.assertEqual(result["security_assessment"], assessment)
        self.assertEqual(
            result["security_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["security_reasoning_status"],
            "completed",
        )
        self.assertEqual(
            result["agent_status"]["security_analysis"],
            "completed",
        )

    @patch.object(ConflictAgent, "analyze_conflicts")
    def test_graph_preserves_conflict_assessment(
        self,
        mock_conflict_agent,
    ):
        assessment = {
            "overall_assessment": "CONFLICTS_FOUND",
            "risk_level": "HIGH",
            "technical_explanation": ["Incompatible constraints detected."],
            "affected_packages": ["urllib3"],
            "compatibility_concerns": [],
            "resolution_considerations": ["Review version constraints."],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_packages": ["urllib3"],
        }

        mock_conflict_agent.return_value = {
            "dependency_conflicts": [
                {"package": "urllib3", "status": "conflict"}
            ],
            "conflict_assessment": assessment,
            "conflict_assessment_validation": validation,
            "conflict_reasoning_status": "completed",
        }

        from repositories.agents.graph import track_agent_result

        result = track_agent_result(
            {},
            "conflict_analysis",
            ConflictAgent.analyze_conflicts,
        )

        self.assertEqual(result["conflict_assessment"], assessment)
        self.assertEqual(
            result["conflict_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["conflict_reasoning_status"],
            "completed",
        )
        self.assertEqual(
            result["agent_status"]["conflict_analysis"],
            "completed",
        )

    @patch.object(UpgradeAgent, "plan_upgrades")
    def test_graph_preserves_upgrade_assessment(
        self,
        mock_upgrade_agent,
    ):
        assessment = {
            "overall_assessment": "UPGRADES_AVAILABLE",
            "risk_level": "LOW",
            "package_explanations": ["A compatible candidate is available."],
            "recommended_candidates": ["requests==2.32.0"],
            "compatibility_concerns": [],
            "remediation_considerations": ["Review before approval."],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_candidates": ["requests==2.32.0"],
        }

        mock_upgrade_agent.return_value = {
            "upgrade_candidates": [],
            "upgrade_assessment": assessment,
            "upgrade_assessment_validation": validation,
            "upgrade_reasoning_status": "completed",
            "dynamic_upgrade_plan": [
                {"package": "requests", "version": "2.32.0"}
            ],
            "dynamic_plan_summary": {
                "total_steps": 1,
                "eligible_for_validation": 1,
            },
        }

        from repositories.agents.graph import track_agent_result

        result = track_agent_result(
            {},
            "upgrade_planning",
            UpgradeAgent.plan_upgrades,
        )

        self.assertEqual(result["upgrade_assessment"], assessment)
        self.assertEqual(
            result["upgrade_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["upgrade_reasoning_status"],
            "completed",
        )
        self.assertEqual(
            result["agent_status"]["upgrade_planning"],
            "completed",
        )

        self.assertEqual(
            result["dynamic_upgrade_plan"],
            mock_upgrade_agent.return_value["dynamic_upgrade_plan"],
        )
        self.assertEqual(
            result["dynamic_plan_summary"],
            mock_upgrade_agent.return_value["dynamic_plan_summary"],
        )

    @patch.object(ApprovalAgent, "evaluate_upgrades")
    def test_graph_preserves_approval_assessment(
        self,
        mock_approval_agent,
    ):
        assessment = {
            "overall_assessment": "MIXED",
            "risk_level": "MODERATE",
            "approval_explanations": ["Candidate eligibility evaluated."],
            "eligible_candidates": ["requests==2.32.0"],
            "rejected_candidates": ["urllib3==2.2.0"],
            "constraint_change_candidates": ["django==5.2.0"],
            "review_considerations": ["Review constraint changes."],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_candidates": ["requests==2.32.0"],
        }

        mock_approval_agent.return_value = {
            "approved_candidates": [],
            "approval_assessment": assessment,
            "approval_assessment_validation": validation,
            "approval_reasoning_status": "completed",
        }

        from repositories.agents.graph import track_agent_result

        result = track_agent_result(
            {},
            "approval_evaluation",
            ApprovalAgent.evaluate_upgrades,
        )

        self.assertEqual(result["approval_assessment"], assessment)
        self.assertEqual(
            result["approval_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["approval_reasoning_status"],
            "completed",
        )
        self.assertEqual(
            result["agent_status"]["approval_evaluation"],
            "completed",
        )

    @patch.object(ValidationAgent, "validate_approved_upgrades")
    def test_graph_preserves_validation_assessment(
        self,
        mock_validation_agent,
    ):
        assessment = {
            "overall_assessment": "ALL_PASSED",
            "risk_level": "LOW",
            "validation_explanations": ["All validations passed."],
            "successful_candidates": ["requests==2.32.0"],
            "failed_candidates": [],
            "failure_analysis": [],
            "review_considerations": [],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_candidates": ["requests==2.32.0"],
        }

        mock_validation_agent.return_value = {
            "validation_results": [
                {"package": "requests", "success": True}
            ],
            "validation_assessment": assessment,
            "validation_assessment_validation": validation,
            "validation_reasoning_status": "completed",
        }

        from repositories.agents.graph import track_agent_result

        result = track_agent_result(
            {},
            "validation",
            ValidationAgent.validate_approved_upgrades,
        )

        self.assertEqual(result["validation_assessment"], assessment)
        self.assertEqual(
            result["validation_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["validation_reasoning_status"],
            "completed",
        )
        self.assertEqual(
            result["agent_status"]["validation"],
            "completed",
        )

    def test_successful_agents_return_control_to_supervisor(self):
        graph = build_dependency_graph()

        edges = {
            (edge.source, edge.target)
            for edge in graph.get_graph().edges
        }

        expected_edges = {
            ("load_repository", "supervisor"),
            ("load_dependencies", "supervisor"),
            ("load_vulnerabilities", "supervisor"),
            ("analyze_conflicts", "supervisor"),
            ("plan_upgrades", "supervisor"),
            ("evaluate_approvals", "supervisor"),
            ("load_constraint_decisions", "supervisor"),
            ("validate_upgrades", "supervisor"),
        }

        for edge in expected_edges:
            with self.subTest(edge=edge):
                self.assertIn(edge, edges)