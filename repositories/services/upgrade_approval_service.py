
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
            }

        upgrade_status = candidate.get("upgrade_status")

        if upgrade_status not in self.ALLOWED_STATUSES:
            return {
                "eligible": False,
                "status": "rejected",
                "reason": (
                    f"Candidate is not eligible for automatic "
                    f"validation: {upgrade_status or 'missing status'}."
                ),
            }

        if candidate.get("requires_manual_review", True):
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate requires manual review.",
            }

        if candidate.get("block_reasons"):
            return {
                "eligible": False,
                "status": "rejected",
                "reason": "Candidate contains unresolved blocking reasons.",
            }

        return {
            "eligible": True,
            "status": "eligible",
            "reason": "Candidate passed the upgrade eligibility checks.",
        }
