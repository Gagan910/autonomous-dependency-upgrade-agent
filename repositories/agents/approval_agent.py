from repositories.agents.nodes import (
    evaluate_upgrade_approvals,
    propose_constraint_changes,
    load_constraint_approval_decisions,
)


class ApprovalAgent:

    @staticmethod
    def evaluate_upgrades(state: dict) -> dict:
        return evaluate_upgrade_approvals(state)

    @staticmethod
    def propose_constraint_changes(state: dict) -> dict:
        return propose_constraint_changes(state)

    @staticmethod
    def load_approval_decisions(state: dict) -> dict:
        return load_constraint_approval_decisions(state)