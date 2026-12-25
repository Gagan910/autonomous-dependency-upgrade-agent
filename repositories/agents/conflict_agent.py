from repositories.agents.nodes import analyze_dependency_conflicts


class ConflictAgent:

    @staticmethod
    def analyze_conflicts(state: dict) -> dict:
        return analyze_dependency_conflicts(state)

    @staticmethod
    def get_conflict_summary(state: dict) -> dict:
        conflicts = state.get("dependency_conflicts", [])

        return {
            "total_conflicts": len(conflicts),
            "has_conflicts": len(conflicts) > 0,
            "conflicts": conflicts,
        }