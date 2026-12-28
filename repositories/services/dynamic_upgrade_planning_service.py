
from __future__ import annotations

from typing import Any

from repositories.services.upgrade_approval_service import (
    UpgradeApprovalService,
)


class DynamicUpgradePlanningService:
    """
    Build a deterministic, security-prioritized execution plan.

    Existing compatibility and approval services remain authoritative.
    This service does not execute upgrades or bypass approval decisions.
    """

    SEVERITY_RANKS = {
        "critical": 5,
        "high": 4,
        "moderate": 3,
        "medium": 3,
        "low": 2,
        "negligible": 1,
        "unknown": 0,
    }

    def __init__(self, approval_service=None):
        self.approval_service = (
            approval_service or UpgradeApprovalService()
        )

    @staticmethod
    def _normalize_package(value: Any) -> str:
        return str(value or "").strip().lower().replace("_", "-").replace(".", "-")

    @staticmethod
    def _parse_cvss(value: Any) -> float:
        try:
            score = float(value)
            return score if 0 <= score <= 10 else 0.0
        except (TypeError, ValueError):
            return 0.0

    def _security_evidence(
        self,
        package: str,
        vulnerabilities: list[dict],
    ) -> dict:
        package_key = self._normalize_package(package)

        matches = [
            vulnerability
            for vulnerability in vulnerabilities
            if self._normalize_package(
                vulnerability.get("package_name")
            ) == package_key
        ]

        highest_severity = "unknown"
        highest_cvss = 0.0

        for vulnerability in matches:
            severity = str(
                vulnerability.get("severity") or "unknown"
            ).strip().lower()

            cvss = self._parse_cvss(
                vulnerability.get("cvss_score")
            )

            if (
                self.SEVERITY_RANKS.get(severity, 0)
                > self.SEVERITY_RANKS.get(highest_severity, 0)
            ):
                highest_severity = severity

            highest_cvss = max(highest_cvss, cvss)

        return {
            "vulnerability_count": len(matches),
            "highest_severity": highest_severity,
            "highest_cvss": highest_cvss,
            "vulnerability_ids": sorted(
                str(item.get("osv_id"))
                for item in matches
                if item.get("osv_id")
            ),
        }

    def _priority(self, security: dict) -> tuple[int, float]:
        severity_rank = self.SEVERITY_RANKS.get(
            security["highest_severity"],
            0,
        )

        return severity_rank, security["highest_cvss"]

    def _classify_candidate(
        self,
        candidate: dict,
        decision: dict,
    ) -> dict:
        status = decision.get("status")

        if status == "eligible":
            return {
                "execution_status": "eligible_for_validation",
                "action": "validate",
                "approval_required": False,
            }

        if status == "requires_constraint_change":
            return {
                "execution_status": "awaiting_constraint_approval",
                "action": "review_dependency_constraints",
                "approval_required": True,
            }

        if decision.get("action") == "manual_review":
            return {
                "execution_status": "manual_review",
                "action": "manual_review",
                "approval_required": True,
            }

        return {
            "execution_status": "blocked",
            "action": decision.get("action", "resolve_blockers"),
            "approval_required": False,
        }

    def build_plan(
        self,
        upgrade_candidates: list[dict],
        vulnerabilities: list[dict] | None = None,
        dependency_conflicts: list[dict] | None = None,
    ) -> dict:
        vulnerabilities = vulnerabilities or []
        dependency_conflicts = dependency_conflicts or []

        plan_steps = []

        for package_plan in upgrade_candidates:
            package = package_plan.get("package", "unknown")
            package_status = package_plan.get("status")

            security = self._security_evidence(
                package,
                vulnerabilities,
            )

            candidates = package_plan.get("candidates", [])

            if not candidates:
                plan_steps.append({
                    "package": package,
                    "version": None,
                    "priority": "security_urgent"
                    if security["highest_severity"] in {
                        "critical", "high"
                    }
                    else "normal",
                    "security": security,
                    "execution_status": (
                        "planning_error"
                        if package_status == "error"
                        else "no_candidates"
                    ),
                    "action": "investigate",
                    "approval_required": False,
                    "reason": package_plan.get(
                        "reason",
                        "No upgrade candidates are available.",
                    ),
                })
                continue

            for candidate in candidates:
                decision = self.approval_service.evaluate_candidate(
                    candidate
                )

                classification = self._classify_candidate(
                    candidate,
                    decision,
                )

                severity = security["highest_severity"]

                if severity in {"critical", "high"}:
                    priority = "security_urgent"
                elif security["vulnerability_count"]:
                    priority = "security"
                else:
                    priority = "normal"

                plan_steps.append({
                    "package": package,
                    "version": candidate.get("version"),
                    "current_version": package_plan.get(
                        "current_version"
                    ),
                    "priority": priority,
                    "priority_rank": self._priority(security)[0],
                    "priority_cvss": security["highest_cvss"],
                    "security": security,
                    **classification,
                    "approval_decision": decision,
                    "reason": decision.get("reason"),
                })

        plan_steps.sort(
            key=lambda step: (
                -step.get("priority_rank", 0),
                -step.get("priority_cvss", 0.0),
                step["package"].lower(),
                str(step.get("version") or ""),
            )
        )

        eligible = sum(
            step["execution_status"] == "eligible_for_validation"
            for step in plan_steps
        )

        awaiting_approval = sum(
            step["execution_status"] == "awaiting_constraint_approval"
            for step in plan_steps
        )

        blocked = sum(
            step["execution_status"] == "blocked"
            for step in plan_steps
        )

        manual_review = sum(
            step["execution_status"] == "manual_review"
            for step in plan_steps
        )

        security_urgent = sum(
            step["priority"] == "security_urgent"
            for step in plan_steps
        )

        return {
            "steps": plan_steps,
            "summary": {
                "total_steps": len(plan_steps),
                "eligible_for_validation": eligible,
                "awaiting_constraint_approval": awaiting_approval,
                "manual_review": manual_review,
                "blocked": blocked,
                "security_urgent": security_urgent,
                "vulnerability_count": len(vulnerabilities),
                "conflict_count": len(dependency_conflicts),
            },
            "planning_status": "completed",
            "execution_started": False,
        }
