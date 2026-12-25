from repositories.agents.nodes import validate_approved_upgrades


class ValidationAgent:

    @staticmethod
    def validate_approved_upgrades(state: dict) -> dict:
        return validate_approved_upgrades(state)

    @staticmethod
    def get_validation_summary(state: dict) -> dict:
        results = state.get("validation_results", [])

        successful = sum(
            1 for item in results if item.get("success") is True
        )

        return {
            "total": len(results),
            "successful": successful,
            "failed": len(results) - successful,
            "all_passed": len(results) == successful,
        }