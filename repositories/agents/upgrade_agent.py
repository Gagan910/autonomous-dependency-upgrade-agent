
from repositories.agents.nodes import plan_repository_upgrades


class UpgradeAgent:

    @staticmethod
    def plan_upgrades(state: dict) -> dict:
        result = plan_repository_upgrades(state)

        reasoning_state = {
            **state,
            "upgrade_candidates": result.get("upgrade_candidates", []),
        }

        reasoning_result = UpgradeAgent.reason_about_upgrades(
            reasoning_state
        )

        return {
            **result,
            "upgrade_assessment": reasoning_result["analysis"],
            "upgrade_assessment_validation": reasoning_result["validation"],
            "upgrade_reasoning_status": "completed",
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
    def reason_about_upgrades(state: dict) -> dict:
        import json

        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage

        upgrade_candidates = state.get("upgrade_candidates", [])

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
                "model": settings.GROQ_MODEL,
            }

        llm = ChatGroq(
            model=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=0,
        )

        structured_llm = llm.with_structured_output(
            {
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
                        "enum": ["HIGH", "MODERATE", "LOW", "UNKNOWN"],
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
            }
        )

        system_prompt = """
You are a senior Python dependency upgrade analyst.

Analyze only the supplied deterministic upgrade planner results.

STRICT RULES:
1. Never invent package names or release versions.
2. Never recommend versions absent from the supplied candidates.
3. A ready candidate is not an approved upgrade.
4. Never classify unverified candidates as compatible.
5. Respect Python and environment incompatibility results.
6. Respect dependency impact and constraint-change requirements.
7. Do not override deterministic candidate statuses.
8. Explain compatibility concerns using supplied evidence only.
9. Identify missing information in evidence_gaps.
10. Never approve or execute upgrades.

Return only the requested structured assessment.
"""

        human_prompt = f"""
Analyze these dependency upgrade plans:

{json.dumps(upgrade_candidates, indent=2, default=str)}

Assess:
- Overall upgrade planning outcome.
- Technical risk.
- Package-specific explanations.
- Suitable candidates from the supplied planner output.
- Compatibility concerns.
- Remediation considerations.
- Missing evidence.
"""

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
            "model": settings.GROQ_MODEL,
        }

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
            raise ValueError("Upgrade assessment must be a dictionary.")

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                f"Upgrade assessment missing fields: {sorted(missing_fields)}"
            )

        allowed_assessments = {
            "UPGRADES_AVAILABLE",
            "REVIEW_REQUIRED",
            "NO_CANDIDATES",
            "BLOCKED",
            "MIXED",
        }

        allowed_risks = {"HIGH", "MODERATE", "LOW", "UNKNOWN"}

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

            if not all(isinstance(item, str) for item in analysis[field]):
                raise ValueError(f"Every item in {field} must be a string.")

        known_candidates = {}

        for plan in upgrade_candidates:
            package = plan.get("package")

            for candidate in plan.get("candidates", []):
                version = candidate.get("version")

                if package and version:
                    candidate_key = f"{package}=={version}"

                    known_candidates[candidate_key] = candidate

        returned_candidates = set(analysis["recommended_candidates"])

        unknown_candidates = returned_candidates - set(known_candidates)

        if unknown_candidates:
            raise ValueError(
                f"LLM returned unknown upgrade candidates: "
                f"{sorted(unknown_candidates)}"
            )

        unsuitable_candidates = {
            candidate_key
            for candidate_key in returned_candidates
            if known_candidates[candidate_key].get("upgrade_status")
            != "ready"
        }

        if unsuitable_candidates:
            raise ValueError(
                "LLM recommended candidates that are not marked ready: "
                f"{sorted(unsuitable_candidates)}"
            )

        return {
            "valid": True,
            "validated_candidates": sorted(returned_candidates),
        }
