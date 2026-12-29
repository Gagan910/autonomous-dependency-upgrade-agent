
import json

from repositories.agents.nodes import plan_repository_upgrades


class UpgradeAgent:
    """
    Coordinates deterministic dependency upgrade planning
    and optional LLM-based upgrade assessment.

    The deterministic planner remains authoritative.
    LLM reasoning cannot approve or execute upgrades.
    """

    MAX_CANDIDATES_PER_PACKAGE = 2
    MAX_PACKAGES_IN_PROMPT = 40
    MAX_TEXT_LENGTH = 300
    MAX_BLOCK_REASONS = 3

    @staticmethod
    def plan_upgrades(state: dict) -> dict:
        result = plan_repository_upgrades(state)

        reasoning_state = {
            **state,
            "upgrade_candidates": result.get(
                "upgrade_candidates", []
            ),
        }

        reasoning_result = UpgradeAgent.reason_about_upgrades(
            reasoning_state
        )

        return {
            **result,
            "upgrade_assessment": reasoning_result["analysis"],
            "upgrade_assessment_validation": reasoning_result["validation"],
            "upgrade_reasoning_status": (
                "completed"
                if reasoning_result["success"]
                else "fallback"
            ),
            "upgrade_reasoning_model": reasoning_result.get("model"),
        }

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

    @staticmethod
    def _short_text(value, max_length=None):
        if value is None:
            return None

        limit = max_length or UpgradeAgent.MAX_TEXT_LENGTH
        text = str(value).strip()

        if len(text) > limit:
            return text[:limit - 3] + "..."

        return text

    @staticmethod
    def _build_compact_plans(upgrade_candidates):
        """
        Keep only the evidence needed for LLM assessment.

        Original deterministic plans are never modified.
        """

        compact_plans = []

        for plan in upgrade_candidates[
            :UpgradeAgent.MAX_PACKAGES_IN_PROMPT
        ]:
            candidates = []

            for candidate in plan.get("candidates", [])[
                :UpgradeAgent.MAX_CANDIDATES_PER_PACKAGE
            ]:
                impact = candidate.get("upgrade_impact") or {}

                block_reasons = [
                    UpgradeAgent._short_text(reason)
                    for reason in candidate.get("block_reasons", [])[
                        :UpgradeAgent.MAX_BLOCK_REASONS
                    ]
                ]

                candidates.append({
                    "version": UpgradeAgent._short_text(
                        candidate.get("version"), 80
                    ),
                    "upgrade_status": candidate.get(
                        "upgrade_status"
                    ),
                    "requires_manual_review": candidate.get(
                        "requires_manual_review"
                    ),
                    "block_reasons": block_reasons,
                    "constraint_satisfied": candidate.get(
                        "constraint_satisfied"
                    ),
                    "python_compatible": candidate.get(
                        "python_compatible"
                    ),
                    "environment_compatible": candidate.get(
                        "environment_compatible"
                    ),
                    "artifact_status": candidate.get(
                        "artifact_status"
                    ),
                    "impact": {
                        "status": impact.get("status"),
                        "total_affected": impact.get(
                            "total_affected", 0
                        ),
                        "total_review_required": impact.get(
                            "total_review_required", 0
                        ),
                    },
                })

            compact_plans.append({
                "package": UpgradeAgent._short_text(
                    plan.get("package"), 100
                ),
                "status": plan.get("status"),
                "reason": UpgradeAgent._short_text(
                    plan.get("reason")
                ),
                "current_version": plan.get("current_version"),
                "constraint": UpgradeAgent._short_text(
                    plan.get("constraint"), 120
                ),
                "target_python_version": plan.get(
                    "target_python_version"
                ),
                "total_candidates": len(
                    plan.get("candidates", [])
                ),
                "candidates": candidates,
            })

        return compact_plans

    @staticmethod
    def _build_fallback_assessment(
        upgrade_candidates,
        error_message,
    ):
        """
        Produce a truthful deterministic assessment if Groq
        is unavailable or its response cannot be validated.
        """

        all_candidates = []

        for plan in upgrade_candidates:
            for candidate in plan.get("candidates", []):
                all_candidates.append({
                    "package": plan.get("package"),
                    "version": candidate.get("version"),
                    "status": candidate.get("upgrade_status"),
                    "block_reasons": candidate.get(
                        "block_reasons", []
                    ),
                })

        ready = [
            item for item in all_candidates
            if item["status"] == "ready"
        ]

        review_required = [
            item for item in all_candidates
            if item["status"] in {
                "review_required",
                "constraint_change_required",
            }
        ]

        blocked = [
            item for item in all_candidates
            if item["status"] in {
                "incompatible_python",
                "incompatible_environment",
            }
        ]

        if not all_candidates:
            overall = "NO_CANDIDATES"
        elif ready and (review_required or blocked):
            overall = "MIXED"
        elif ready:
            overall = "UPGRADES_AVAILABLE"
        elif review_required:
            overall = "REVIEW_REQUIRED"
        else:
            overall = "BLOCKED"

        package_explanations = []

        for plan in upgrade_candidates:
            package = plan.get("package", "unknown")
            status = plan.get("status", "unverified")

            package_explanations.append(
                f"{package}: deterministic planner status is {status}."
            )

        compatibility_concerns = []

        for item in all_candidates:
            for reason in item["block_reasons"][:3]:
                compatibility_concerns.append(
                    f"{item['package']}=={item['version']}: "
                    f"{reason}"
                )

        assessment = {
            "overall_assessment": overall,
            "risk_level": "UNKNOWN",
            "package_explanations": package_explanations,
            "recommended_candidates": [],
            "compatibility_concerns": compatibility_concerns,
            "remediation_considerations": [
                "Review deterministic upgrade planner results.",
                "Resolve compatibility blockers before proposing upgrades.",
                "Obtain required human approval before applying changes.",
            ],
            "evidence_gaps": [
                "LLM assessment was unavailable or invalid. "
                "The deterministic upgrade planner results remain authoritative.",
                UpgradeAgent._short_text(
                    error_message, 250
                ) or "No additional error information was available.",
            ],
        }

        validation = UpgradeAgent.validate_upgrade_assessment(
            assessment,
            upgrade_candidates,
        )

        return {
            "success": False,
            "analysis": assessment,
            "validation": validation,
            "model": None,
        }

    @staticmethod
    def reason_about_upgrades(state: dict) -> dict:
        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import (
            SystemMessage,
            HumanMessage,
        )

        upgrade_candidates = state.get(
            "upgrade_candidates", []
        )

        if not upgrade_candidates:
            analysis = {
                "overall_assessment": "NO_CANDIDATES",
                "risk_level": "LOW",
                "package_explanations": [],
                "recommended_candidates": [],
                "compatibility_concerns": [],
                "remediation_considerations": [],
                "evidence_gaps": [],
            }

            validation = UpgradeAgent.validate_upgrade_assessment(
                analysis,
                upgrade_candidates,
            )

            return {
                "success": True,
                "analysis": analysis,
                "validation": validation,
                "model": getattr(settings, "GROQ_MODEL", None),
            }

        try:
            api_key = getattr(settings, "GROQ_API_KEY", None)
            model = getattr(settings, "GROQ_MODEL", None)

            if not api_key or not model:
                raise ValueError(
                    "Groq API key or model configuration is missing."
                )

            llm = ChatGroq(
                model=model,
                api_key=api_key,
                temperature=0,
                max_retries=0,
                timeout=30,
            )

            structured_llm = llm.with_structured_output({
                "title": "UpgradeAssessment",
                "type": "object",
                "properties": {
                    "overall_assessment": {
                        "type": "string",
                        "enum": [
                            "UPGRADES_AVAILABLE",
                            "REVIEW_REQUIRED",
                            "NO_CANDIDATES",
                            "BLOCKED",
                            "MIXED",
                        ],
                    },
                    "risk_level": {
                        "type": "string",
                        "enum": [
                            "HIGH",
                            "MODERATE",
                            "LOW",
                            "UNKNOWN",
                        ],
                    },
                    "package_explanations": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "recommended_candidates": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "compatibility_concerns": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "remediation_considerations": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "evidence_gaps": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "overall_assessment",
                    "risk_level",
                    "package_explanations",
                    "recommended_candidates",
                    "compatibility_concerns",
                    "remediation_considerations",
                    "evidence_gaps",
                ],
            })

            compact_plans = UpgradeAgent._build_compact_plans(
                upgrade_candidates
            )

            omitted_packages = max(
                0,
                len(upgrade_candidates) - len(compact_plans),
            )

            system_prompt = """
You are a senior Python dependency upgrade analyst.

Analyze only the supplied deterministic upgrade planner evidence.

Rules:
1. Never invent package names or versions.
2. Never recommend a candidate absent from the evidence.
3. Recommend only candidates explicitly marked ready.
4. A ready candidate is not an approved upgrade.
5. Never classify unverified candidates as compatible.
6. Respect Python and environment compatibility results.
7. Respect dependency impact and constraint-change requirements.
8. Never override deterministic planner statuses.
9. Explain concerns using supplied evidence only.
10. Identify missing information in evidence_gaps.
11. Never approve or execute an upgrade.

For recommended_candidates, use exactly this format:
package==version

Return the requested structured assessment.
"""

            human_prompt = (
                "Assess the following compact dependency upgrade evidence.\n"
                "Do not infer missing information.\n\n"
                + __import__("json").dumps(
                    compact_plans,
                    separators=(",", ":"),
                    ensure_ascii=True,
                )
            )

            if omitted_packages:
                human_prompt += (
                    f"\nAdditional packages omitted from this LLM "
                    f"assessment: {omitted_packages}. "
                    "Do not make recommendations about omitted packages."
                )

            analysis = structured_llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=human_prompt),
            ])

            validation = UpgradeAgent.validate_upgrade_assessment(
                analysis,
                upgrade_candidates,
            )

            return {
                "success": True,
                "analysis": analysis,
                "validation": validation,
                "model": model,
            }

        except Exception as exc:
            # LLM failure must not discard deterministic planner results.
            return UpgradeAgent._build_fallback_assessment(
                upgrade_candidates,
                str(exc),
            )

    @staticmethod
    def validate_upgrade_assessment(
        analysis: dict,
        upgrade_candidates: list,
    ) -> dict:
        required_fields = {
            "overall_assessment",
            "risk_level",
            "package_explanations",
            "recommended_candidates",
            "compatibility_concerns",
            "remediation_considerations",
            "evidence_gaps",
        }

        if not isinstance(analysis, dict):
            raise ValueError(
                "Upgrade assessment must be a dictionary."
            )

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                "Upgrade assessment missing fields: "
                f"{sorted(missing_fields)}"
            )

        allowed_assessments = {
            "UPGRADES_AVAILABLE",
            "REVIEW_REQUIRED",
            "NO_CANDIDATES",
            "BLOCKED",
            "MIXED",
        }

        allowed_risks = {
            "HIGH",
            "MODERATE",
            "LOW",
            "UNKNOWN",
        }

        if analysis["overall_assessment"] not in allowed_assessments:
            raise ValueError("Invalid overall assessment.")

        if analysis["risk_level"] not in allowed_risks:
            raise ValueError("Invalid risk level.")

        list_fields = required_fields - {
            "overall_assessment",
            "risk_level",
        }

        for field in list_fields:
            if not isinstance(analysis[field], list):
                raise ValueError(f"{field} must be a list.")

            if not all(
                isinstance(item, str)
                for item in analysis[field]
            ):
                raise ValueError(
                    f"Every item in {field} must be a string."
                )

        known_candidates = {}

        for plan in upgrade_candidates:
            package = plan.get("package")

            for candidate in plan.get("candidates", []):
                version = candidate.get("version")

                if package and version:
                    candidate_key = f"{package}=={version}"
                    known_candidates[candidate_key] = candidate

        returned_candidates = set(
            analysis["recommended_candidates"]
        )

        unknown_candidates = (
            returned_candidates - set(known_candidates)
        )

        if unknown_candidates:
            raise ValueError(
                "LLM returned unknown upgrade candidates: "
                f"{sorted(unknown_candidates)}"
            )

        unsuitable_candidates = {
            candidate_key
            for candidate_key in returned_candidates
            if known_candidates[candidate_key].get(
                "upgrade_status"
            ) != "ready"
        }

        if unsuitable_candidates:
            raise ValueError(
                "LLM recommended candidates that are not marked ready: "
                f"{sorted(unsuitable_candidates)}"
            )

        return {
            "valid": True,
            "validated_candidates": sorted(
                returned_candidates
            ),
        }
