from repositories.agents.nodes import plan_repository_upgrades


class UpgradeAgent:

    @staticmethod
    def plan_upgrades(state: dict) -> dict:
        return plan_repository_upgrades(state)

    @staticmethod
    def get_upgrade_summary(state: dict) -> dict:
        upgrade_plans = state.get("upgrade_candidates", [])

        summary = {
            "total_packages": len(upgrade_plans),
            "ready": 0,
            "blocked": 0,
            "review_required": 0,
            "unverified": 0,
            "errors": 0,
        }

        for plan in upgrade_plans:
            status = plan.get("status", "unverified")

            if status == "error":
                summary["errors"] += 1
            elif status in summary:
                summary[status] += 1
            else:
                summary["unverified"] += 1

        return summary