
class UpgradeApprovalService:
    """
    Determines whether an upgrade candidate can enter
    the automated validation workflow.
    """

    ALLOWED_STATUSES = {"ready"}

    def evaluate_candidate(self, candidate):
        if not isinstance(candidate, dict):
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Invalid upgrade candidate.",
                "action": "reject",
            }

        if candidate.get("python_compatible") is False:
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate is incompatible with the target Python version.",
                "action": "reject",
            }

        if candidate.get("environment_compatible") is False:
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate is incompatible with the target environment.",
                "action": "reject",
            }

        upgrade_status = candidate.get("upgrade_status")

        if upgrade_status == "constraint_change_required":
            return {
                "eligible": False,
                "status": "requires_constraint_change",
                "reason": (
                    "The proposed version requires changes "
                    "to the existing dependency constraints."
                ),
                "action": "review_dependency_constraints",
            }

        if upgrade_status not in self.ALLOWED_STATUSES:
            return {
                "eligible": False,
                "status": "rejected",
                "reason": (
                    f"Candidate is not eligible for automatic "
                    f"validation: {upgrade_status or 'missing status'}."
                ),
                "action": "reject",
            }

        if candidate.get("requires_manual_review", True):
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate requires manual review.",
                "action": "manual_review",
            }

        if candidate.get("block_reasons"):
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate contains unresolved blocking reasons.",
                "action": "resolve_blockers",
            }

        return {
            "eligible": True,
            "status": "eligible",
            "reason": "Candidate passed the upgrade eligibility checks.",
            "action": "validate",
        }
