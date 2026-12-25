from django.test import SimpleTestCase

from repositories.agents.graph import build_dependency_graph


class DependencyGraphTests(SimpleTestCase):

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