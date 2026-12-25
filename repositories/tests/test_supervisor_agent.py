from django.test import SimpleTestCase

from repositories.agents.supervisor_agent import SupervisorAgent


class SupervisorAgentTests(SimpleTestCase):

    def test_get_next_agent_returns_first_agent(self):
        result = SupervisorAgent.get_next_agent({})

        self.assertEqual(result, "repository")

    def test_get_next_agent_skips_completed_agents(self):
        state = {
            "agent_status": {
                "repository": "completed",
                "security": "completed",
            }
        }

        result = SupervisorAgent.get_next_agent(state)

        self.assertEqual(result, "conflict")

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