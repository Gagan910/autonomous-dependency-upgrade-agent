
import requests
class SupervisorAgent:

    AGENT_SEQUENCE = [
        "repository_metadata",
        "dependency_discovery",
        "security_analysis",
        "conflict_analysis",
        "upgrade_planning",
        "approval_evaluation",
        "constraint_proposals",
        "approval_decisions",
        "upgrade_validation",
    ]
    MAX_RETRIES = 2

    AGENT_DEPENDENCIES = {
        "repository_metadata": [],
        "dependency_discovery": [
            "repository_metadata",
        ],
        "security_analysis": [
            "dependency_discovery",
        ],
        "conflict_analysis": [
            "dependency_discovery",
            "security_analysis",
        ],
        "upgrade_planning": [
            "dependency_discovery",
            "security_analysis",
            "conflict_analysis",
        ],
        "approval_evaluation": [
            "upgrade_planning",
        ],
        "constraint_proposals": [
            "approval_evaluation",
        ],
        "approval_decisions": [
            "constraint_proposals",
        ],
        "upgrade_validation": [
            "approval_decisions",
        ],
    }

    TRANSIENT_ERRORS = (
        TimeoutError,
        ConnectionError,
    )

    PERMANENT_ERROR_KEYWORDS = (
        "not found",
        "invalid repository",
        "authentication failed",
        "permission denied",
        "invalid configuration",
    )

    @staticmethod
    def classify_failure(error: Exception) -> str:
        if isinstance(
            error,
            (
                TimeoutError,
                ConnectionError,
                requests.exceptions.Timeout,
                requests.exceptions.ConnectionError,
            ),
        ):
            return "transient"

        if isinstance(error, requests.exceptions.HTTPError):
            response = error.response

            if response is None:
                return "unknown"

            status_code = response.status_code

            if status_code in {408, 425, 429, 500, 502, 503, 504}:
                return "transient"

            if 400 <= status_code < 500:
                return "permanent"

            return "unknown"

        error_message = str(error).lower()

        if any(
            keyword in error_message
            for keyword in SupervisorAgent.PERMANENT_ERROR_KEYWORDS
        ):
            return "permanent"

        return "unknown"

    @staticmethod
    def get_next_agent_dynamically(state: dict) -> str:
        agent_status = state.get("agent_status", {})
        retry_counts = state.get("retry_counts", {})
        completed_agents = set(state.get("completed_agents", []))

        # Human approval is a mandatory gate before validation.
        if agent_status.get("approval_decisions") == "completed":
            pending_changes = state.get(
                "pending_constraint_changes", []
            )
            approved_changes = state.get(
                "approved_constraint_changes", []
            )

            if pending_changes:
                return "waiting_for_approval"

            if not approved_changes:
                return "completed"

        for agent in SupervisorAgent.AGENT_SEQUENCE:
            status = agent_status.get(agent)

            if status == "completed" or agent in completed_agents:
                continue

            if status == "failed":
                if retry_counts.get(agent, 0) > SupervisorAgent.MAX_RETRIES:
                    return "failed"

            dependencies = SupervisorAgent.AGENT_DEPENDENCIES.get(
                agent, []
            )

            dependencies_completed = all(
                dependency in completed_agents
                or agent_status.get(dependency) == "completed"
                for dependency in dependencies
            )

            if not dependencies_completed:
                continue

            if status in (None, "failed", "pending"):
                return agent

        return "completed"

    @staticmethod
    def get_next_agent(state: dict) -> str:
        agent_status = state.get("agent_status", {})
        retry_counts = state.get("retry_counts", {})

        for agent in SupervisorAgent.AGENT_SEQUENCE:
            status = agent_status.get(agent)

            if status == "completed":
                continue

            if (
                status == "failed"
                and retry_counts.get(agent, 0)
                > SupervisorAgent.MAX_RETRIES
            ):
                return "failed"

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


    @staticmethod
    def record_agent_failure(
        state: dict,
        agent_name: str,
        error: Exception,
    ) -> dict:

        agent_status = dict(state.get("agent_status", {}))
        agent_outputs = dict(state.get("agent_outputs", {}))
        execution_trace = list(state.get("execution_trace", []))
        retry_counts = dict(state.get("retry_counts", {}))

        error_type = SupervisorAgent.classify_failure(error)
        error_message = str(error)

        if error_type == "transient":
            retry_counts[agent_name] = (
                retry_counts.get(agent_name, 0) + 1
            )
        else:
            retry_counts[agent_name] = (
                SupervisorAgent.MAX_RETRIES + 1
            )

        agent_status[agent_name] = "failed"

        agent_outputs[agent_name] = {
            "error": error_message,
            "failure_type": error_type,
        }

        execution_trace.append({
            "agent": agent_name,
            "status": "failed",
            "error": error_message,
            "failure_type": error_type,
            "retry_count": retry_counts[agent_name],
        })

        return {
            "agent_status": agent_status,
            "agent_outputs": agent_outputs,
            "execution_trace": execution_trace,
            "retry_counts": retry_counts,
        }
