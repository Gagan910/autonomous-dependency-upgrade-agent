from repositories.agents.nodes import validate_approved_upgrades


class ValidationAgent:

    @staticmethod
    def validate_approved_upgrades(state: dict) -> dict:
        result = validate_approved_upgrades(state)

        reasoning_state = {
            **state,
            **result,
        }

        reasoning_result = ValidationAgent.reason_about_validation(
            reasoning_state
        )

        return {
            **result,
            "validation_assessment": reasoning_result["analysis"],
            "validation_assessment_validation": reasoning_result["validation"],
            "validation_reasoning_status": "completed",
        }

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

    @staticmethod
    def reason_about_validation(state: dict) -> dict:
        import json

        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage

        results = state.get("validation_results", [])

        if not results:
            analysis = {
                "overall_assessment": "NO_VALIDATIONS",
                "risk_level": "UNKNOWN",
                "validation_explanations": [],
                "successful_candidates": [],
                "failed_candidates": [],
                "failure_analysis": [],
                "review_considerations": [],
                "evidence_gaps": [],
            }

            validation = ValidationAgent.validate_validation_assessment(
                analysis,
                state,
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
                "title": "ValidationAssessment",
                "type": "object",
                "properties": {
                    "overall_assessment": {
                        "type": "string",
                        "enum": [
                            "ALL_PASSED",
                            "SOME_FAILED",
                            "ALL_FAILED",
                            "NO_VALIDATIONS",
                        ],
                    },
                    "risk_level": {
                        "type": "string",
                        "enum": ["HIGH", "MODERATE", "LOW", "UNKNOWN"],
                    },
                    "validation_explanations": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "successful_candidates": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "failed_candidates": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "failure_analysis": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "review_considerations": {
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
                    "validation_explanations",
                    "successful_candidates",
                    "failed_candidates",
                    "failure_analysis",
                    "review_considerations",
                    "evidence_gaps",
                ],
            }
        )

        system_prompt = """
You are a senior Python dependency validation analyst.

Analyze only the supplied deterministic validation results.

STRICT RULES:
1. Never change a validation success or failure result.
2. Never claim a failed validation succeeded.
3. Never claim a successful validation failed.
4. Never invent package names, versions, or execution results.
5. Explain outcomes using only supplied validation evidence.
6. Treat missing logs or evidence as evidence gaps.
7. Do not authorize dependency upgrades.
8. Do not recommend bypassing validation failures.
9. Do not claim that a package is production-safe solely
   because its dependency resolution and validation passed.
10. Preserve the exact candidate classification.

Return only the requested structured assessment.
"""

        human_prompt = f"""
Analyze these deterministic dependency validation results:

{json.dumps(results, indent=2, default=str)}

Explain:
- Overall validation outcome.
- Technical risk.
- Successful package/version candidates.
- Failed package/version candidates.
- Failure causes supported by the evidence.
- Review considerations.
- Missing evidence.
"""

        analysis = structured_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ])

        validation = ValidationAgent.validate_validation_assessment(
            analysis,
            state,
        )

        return {
            "success": True,
            "analysis": analysis,
            "validation": validation,
            "model": settings.GROQ_MODEL,
        }

    @staticmethod
    def validate_validation_assessment(
        analysis: dict,
        state: dict,
    ) -> dict:
        required_fields = {
            "overall_assessment",
            "risk_level",
            "validation_explanations",
            "successful_candidates",
            "failed_candidates",
            "failure_analysis",
            "review_considerations",
            "evidence_gaps",
        }

        if not isinstance(analysis, dict):
            raise ValueError(
                "Validation assessment must be a dictionary."
            )

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                f"Validation assessment missing fields: "
                f"{sorted(missing_fields)}"
            )

        allowed_assessments = {
            "ALL_PASSED",
            "SOME_FAILED",
            "ALL_FAILED",
            "NO_VALIDATIONS",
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

            if not all(
                isinstance(item, str) for item in analysis[field]
            ):
                raise ValueError(
                    f"Every item in {field} must be a string."
                )

        results = state.get("validation_results", [])

        expected_successful = {
            f"{item.get('package')}=={item.get('version')}"
            for item in results
            if item.get("success") is True
            and item.get("package")
            and item.get("version")
        }

        expected_failed = {
            f"{item.get('package')}=={item.get('version')}"
            for item in results
            if item.get("success") is False
            and item.get("package")
            and item.get("version")
        }

        if set(analysis["successful_candidates"]) != expected_successful:
            raise ValueError(
                "Successful candidates do not match deterministic validation results."
            )

        if set(analysis["failed_candidates"]) != expected_failed:
            raise ValueError(
                "Failed candidates do not match deterministic validation results."
            )

        successful_count = sum(
            1 for item in results if item.get("success") is True
        )
        failed_count = sum(
            1 for item in results if item.get("success") is False
        )

        if successful_count and not failed_count:
            expected_assessment = "ALL_PASSED"
        elif successful_count and failed_count:
            expected_assessment = "SOME_FAILED"
        elif failed_count:
            expected_assessment = "ALL_FAILED"
        else:
            expected_assessment = "NO_VALIDATIONS"

        if analysis["overall_assessment"] != expected_assessment:
            raise ValueError(
                "Overall assessment does not match deterministic validation results."
            )

        return {
            "valid": True,
            "validated_candidates": sorted(
                expected_successful | expected_failed
            ),
        }