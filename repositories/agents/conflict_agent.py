
from repositories.agents.nodes import analyze_dependency_conflicts


class ConflictAgent:

    @staticmethod
    def analyze_conflicts(state: dict) -> dict:
        result = analyze_dependency_conflicts(state)

        reasoning_state = {
            **state,
            "dependency_conflicts": result.get(
                "dependency_conflicts", []
            ),
            "conflict_analysis": result.get(
                "conflict_analysis", {}
            ),
        }

        reasoning_result = ConflictAgent.reason_about_conflicts(
            reasoning_state
        )

        return {
            **result,
            "conflict_assessment": reasoning_result["analysis"],
            "conflict_assessment_validation": reasoning_result["validation"],
            "conflict_reasoning_status": "completed",
        }

    @staticmethod
    def get_conflict_summary(state: dict) -> dict:
        conflicts = state.get("dependency_conflicts", [])

        return {
            "total_conflicts": len(conflicts),
            "has_conflicts": len(conflicts) > 0,
            "conflicts": conflicts,
        }

    @staticmethod
    def reason_about_conflicts(state: dict) -> dict:
        import json

        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage

        conflict_analysis = state.get("conflict_analysis", {})
        conflicts = state.get("dependency_conflicts", [])
        review_required = conflict_analysis.get("review_required", [])

        if not conflicts and not review_required:
            analysis = {
                "overall_assessment": "NO_CONFLICTS",
                "risk_level": "LOW",
                "technical_explanation": [],
                "affected_packages": [],
                "compatibility_concerns": [],
                "resolution_considerations": [],
                "evidence_gaps": [],
            }

            validation = ConflictAgent.validate_conflict_assessment(
                analysis,
                conflict_analysis,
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
                "title": "ConflictAssessment",
                "type": "object",
                "properties": {
                    "overall_assessment": {
                        "type": "string",
                        "enum": [
                            "CONFLICTS_FOUND",
                            "REVIEW_REQUIRED",
                            "NO_CONFLICTS",
                        ],
                    },
                    "risk_level": {
                        "type": "string",
                        "enum": ["HIGH", "MODERATE", "LOW", "UNKNOWN"],
                    },
                    "technical_explanation": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "affected_packages": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "compatibility_concerns": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "resolution_considerations": {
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
                    "technical_explanation",
                    "affected_packages",
                    "compatibility_concerns",
                    "resolution_considerations",
                    "evidence_gaps",
                ],
            }
        )

        system_prompt = """
You are a senior Python dependency compatibility analyst.

Analyze only the supplied deterministic dependency conflict results.

STRICT RULES:
1. Never invent package names or version constraints.
2. Treat proven conflicts as conflicts.
3. Treat requires_review results as uncertain, never as proven conflicts.
4. Never classify compatible packages as conflicting.
5. Do not invent compatible or fixed versions.
6. Do not modify the deterministic conflict results.
7. Explain the technical implications using supplied evidence only.
8. Identify missing evidence in evidence_gaps.
9. Provide resolution considerations, not automatic changes.
10. Do not approve or execute dependency upgrades.

Return only the requested structured assessment.
"""

        human_prompt = f"""
Analyze these dependency conflict results:

{json.dumps(conflict_analysis, indent=2, default=str)}

Proven conflicts:
{json.dumps(conflicts, indent=2, default=str)}

Packages requiring review:
{json.dumps(review_required, indent=2, default=str)}
"""

        analysis = structured_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ])

        validation = ConflictAgent.validate_conflict_assessment(
            analysis,
            conflict_analysis,
        )

        return {
            "success": True,
            "analysis": analysis,
            "validation": validation,
            "model": settings.GROQ_MODEL,
        }

    @staticmethod
    def validate_conflict_assessment(
        analysis: dict,
        conflict_analysis: dict,
    ) -> dict:
        required_fields = {
            "overall_assessment",
            "risk_level",
            "technical_explanation",
            "affected_packages",
            "compatibility_concerns",
            "resolution_considerations",
            "evidence_gaps",
        }

        if not isinstance(analysis, dict):
            raise ValueError("Conflict assessment must be a dictionary.")

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                f"Conflict assessment missing fields: {sorted(missing_fields)}"
            )

        allowed_assessments = {
            "CONFLICTS_FOUND",
            "REVIEW_REQUIRED",
            "NO_CONFLICTS",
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

        proven_conflicts = conflict_analysis.get("conflicts", [])
        review_required = conflict_analysis.get("review_required", [])

        if proven_conflicts:
            expected_assessment = "CONFLICTS_FOUND"
        elif review_required:
            expected_assessment = "REVIEW_REQUIRED"
        else:
            expected_assessment = "NO_CONFLICTS"

        if analysis["overall_assessment"] != expected_assessment:
            raise ValueError(
                "LLM assessment contradicts deterministic conflict results."
            )

        for field in list_fields:
            if not isinstance(analysis[field], list):
                raise ValueError(f"{field} must be a list.")

            if not all(isinstance(item, str) for item in analysis[field]):
                raise ValueError(f"Every item in {field} must be a string.")

        known_packages = {
            item["package"]
            for key in ("conflicts", "review_required", "packages")
            for item in conflict_analysis.get(key, [])
            if item.get("package")
        }

        returned_packages = set(analysis["affected_packages"])

        unknown_packages = returned_packages - known_packages

        if unknown_packages:
            raise ValueError(
                f"LLM returned unknown packages: {sorted(unknown_packages)}"
            )

        return {
            "valid": True,
            "validated_packages": sorted(returned_packages),
        }
