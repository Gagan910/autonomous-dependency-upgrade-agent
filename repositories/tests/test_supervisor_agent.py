
import requests
from django.test import SimpleTestCase

from repositories.agents.supervisor_agent import SupervisorAgent


class SupervisorAgentTests(SimpleTestCase):

    def test_get_next_agent_returns_first_agent(self):
        result = SupervisorAgent.get_next_agent({})

        self.assertEqual(result, "repository_metadata")

    def test_get_next_agent_skips_completed_agents(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
                "dependency_discovery": "completed",
                "security_analysis": "completed",
            }
        }

        result = SupervisorAgent.get_next_agent(state)

        self.assertEqual(result, "conflict_analysis")

    def test_get_next_agent_returns_completed(self):
        state = {
            "agent_status": {
                agent: "completed"
                for agent in SupervisorAgent.AGENT_SEQUENCE
            }
        }

        result = SupervisorAgent.get_next_agent(state)

        self.assertEqual(result, "completed")

    def test_record_agent_result(self):
        state = {
            "agent_status": {},
            "agent_outputs": {},
            "execution_trace": [],
        }

        result = SupervisorAgent.record_agent_result(
            state=state,
            agent_name="repository",
            result={"repository_name": "psf/requests"},
        )

        self.assertEqual(
            result["agent_status"]["repository"],
            "completed",
        )
        self.assertEqual(
            result["agent_outputs"]["repository"]["repository_name"],
            "psf/requests",
        )
        self.assertEqual(len(result["execution_trace"]), 1)


    def test_record_agent_failure(self):
        state = {
            "agent_status": {},
            "agent_outputs": {},
            "execution_trace": [],
            "retry_counts": {},
        }

        result = SupervisorAgent.record_agent_failure(
            state=state,
            agent_name="security",
            error=TimeoutError("OSV API unavailable"),
        )

        self.assertEqual(
            result["agent_status"]["security"],
            "failed",
        )
        self.assertEqual(
            result["retry_counts"]["security"],
            1,
        )
        self.assertEqual(
            result["agent_outputs"]["security"]["error"],
            "OSV API unavailable",
        )


    def test_classify_timeout_as_transient(self):
        result = SupervisorAgent.classify_failure(
            TimeoutError("API request timed out")
        )

        self.assertEqual(result, "transient")

    def test_classify_invalid_repository_as_permanent(self):
        result = SupervisorAgent.classify_failure(
            ValueError("Invalid repository")
        )

        self.assertEqual(result, "permanent")

    def test_classify_unrecognized_error_as_unknown(self):
        result = SupervisorAgent.classify_failure(
            RuntimeError("Unexpected internal failure")
        )

        self.assertEqual(result, "unknown")

    def test_classify_http_429_as_transient(self):
        response = requests.Response()
        response.status_code = 429

        error = requests.exceptions.HTTPError(
            "Rate limit exceeded",
            response=response,
        )

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "transient",
        )

    def test_classify_http_503_as_transient(self):
        response = requests.Response()
        response.status_code = 503

        error = requests.exceptions.HTTPError(
            "Service unavailable",
            response=response,
        )

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "transient",
        )

    def test_classify_http_404_as_permanent(self):
        response = requests.Response()
        response.status_code = 404

        error = requests.exceptions.HTTPError(
            "Resource not found",
            response=response,
        )

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "permanent",
        )

    def test_classify_http_401_as_permanent(self):
        response = requests.Response()
        response.status_code = 401
        error = requests.exceptions.HTTPError(response=response)

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "permanent",
        )

    def test_classify_http_403_as_permanent(self):
        response = requests.Response()
        response.status_code = 403
        error = requests.exceptions.HTTPError(response=response)

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "permanent",
        )

    def test_classify_http_500_as_transient(self):
        response = requests.Response()
        response.status_code = 500
        error = requests.exceptions.HTTPError(response=response)

        self.assertEqual(
            SupervisorAgent.classify_failure(error),
            "transient",
        )

    def test_supervisor_stops_after_max_retries(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
                "dependency_discovery": "completed",
                "security_analysis": "failed",
            },
            "retry_counts": {
                "security_analysis": SupervisorAgent.MAX_RETRIES + 1,
            },
        }

        result = SupervisorAgent.get_next_agent(state)

        self.assertEqual(result, "failed")

    def test_dynamic_selection_returns_first_agent(self):
        result = SupervisorAgent.get_next_agent_dynamically({})

        self.assertEqual(result, "repository_metadata")

    def test_dynamic_selection_skips_completed_agents(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
                "dependency_discovery": "completed",
            },
            "completed_agents": [
                "repository_metadata",
                "dependency_discovery",
            ],
        }

        result = SupervisorAgent.get_next_agent_dynamically(state)

        self.assertEqual(result, "security_analysis")

    def test_dynamic_selection_respects_retry_limit(self):
        state = {
            "agent_status": {
                "repository_metadata": "failed",
            },
            "retry_counts": {
                "repository_metadata": SupervisorAgent.MAX_RETRIES + 1,
            },
        }

        result = SupervisorAgent.get_next_agent_dynamically(state)

        self.assertEqual(result, "failed")

    def test_dynamic_selection_waits_for_approval_decisions(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
                "dependency_discovery": "completed",
                "security_analysis": "completed",
                "conflict_analysis": "completed",
                "upgrade_planning": "completed",
                "approval_evaluation": "completed",
                "constraint_proposals": "completed",
            },
            "completed_agents": [
                "repository_metadata",
                "dependency_discovery",
                "security_analysis",
                "conflict_analysis",
                "upgrade_planning",
                "approval_evaluation",
                "constraint_proposals",
            ],
        }

        result = SupervisorAgent.get_next_agent_dynamically(state)

        self.assertEqual(result, "approval_decisions")

    def test_dynamic_selection_waits_for_pending_approval(self):
        state = {
            "agent_status": {
                "repository_metadata": "completed",
                "dependency_discovery": "completed",
                "security_analysis": "completed",
                "conflict_analysis": "completed",
                "upgrade_planning": "completed",
                "approval_evaluation": "completed",
                "constraint_proposals": "completed",
                "approval_decisions": "completed",
            },
            "approved_constraint_changes": [],
            "rejected_constraint_changes": [],
            "pending_constraint_changes": [
                {
                    "approval_id": 1,
                    "package": "django",
                    "version": "5.2",
                    "status": "pending",
                },
            ],
        }

        result = SupervisorAgent.get_next_agent_dynamically(state)

        self.assertEqual(result, "waiting_for_approval")