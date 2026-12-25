class SupervisorAgent:

    AGENT_SEQUENCE = [
        "repository",
        "security",
        "conflict",
        "upgrade",
        "approval",
        "validation",
    ]

    @staticmethod
    def get_next_agent(state: dict) -> str:
        completed_agents = state.get("agent_status", {})

        for agent in SupervisorAgent.AGENT_SEQUENCE:
            if completed_agents.get(agent) != "completed":
                return agent

        return "completed"

    @staticmethod
    def record_agent_result(
        state: dict,
        agent_name: str,
        result: dict,
    ) -> dict:

        agent_status = dict(state.get("agent_status", {}))
        agent_outputs = dict(state.get("agent_outputs", {}))
        execution_trace = list(state.get("execution_trace", []))

        agent_status[agent_name] = "completed"
        agent_outputs[agent_name] = result

        execution_trace.append({
            "agent": agent_name,
            "status": "completed",
        })

        return {
            "agent_status": agent_status,
            "agent_outputs": agent_outputs,
            "execution_trace": execution_trace,
        }