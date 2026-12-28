
from repositories.agents.nodes import (
    evaluate_upgrade_approvals,
    propose_constraint_changes,
    load_constraint_approval_decisions,
)


class ApprovalAgent:

    @staticmethod
    def evaluate_upgrades(state: dict) -> dict:
        result = evaluate_upgrade_approvals(state)

        reasoning_state = {
            **state,
            **result,
        }

        reasoning_result = ApprovalAgent.reason_about_approvals(
            reasoning_state
        )

        return {
            **result,
            "approval_assessment": reasoning_result["analysis"],
            "approval_assessment_validation": reasoning_result["validation"],
            "approval_reasoning_status": "completed",
        }

    @staticmethod
    def propose_constraint_changes(state: dict) -> dict:
        return propose_constraint_changes(state)

    @staticmethod
    def load_approval_decisions(state: dict) -> dict:
        return load_constraint_approval_decisions(state)

    @staticmethod
    def reason_about_approvals(state: dict) -> dict:
        import json

        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage

        approved = state.get("approved_candidates", [])
        rejected = state.get("rejected_candidates", [])
        constraint_changes = state.get(
            "constraint_change_candidates", []
        )

        evaluations = approved + rejected + constraint_changes

        if not evaluations:
            analysis = {
                "overall_assessment": "NO_CANDIDATES",
                "risk_level": "LOW",
                "approval_explanations": [],
                "eligible_candidates": [],
                "rejected_candidates": [],
                "constraint_change_candidates": [],
                "review_considerations": [],
                "evidence_gaps": [],
            }

            validation = ApprovalAgent.validate_approval_assessment(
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
                "title": "ApprovalAssessment",
                "type": "object",
                "properties": {
                    "overall_assessment": {
                        "type": "string",
                        "enum": [
                            "ELIGIBLE_CANDIDATES",
                            "REVIEW_REQUIRED",
                            "REJECTIONS_ONLY",
                            "NO_CANDIDATES",
                            "MIXED",
                        ],
                    },
                    "risk_level": {
                        "type": "string",
                        "enum": ["HIGH", "MODERATE", "LOW", "UNKNOWN"],
                    },
                    "approval_explanations": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "eligible_candidates": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "rejected_candidates": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "constraint_change_candidates": {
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
                    "approval_explanations",
                    "eligible_candidates",
                    "rejected_candidates",
                    "constraint_change_candidates",
                    "review_considerations",
                    "evidence_gaps",
                ],
            }
        )

        system_prompt = """
You are a senior Python dependency approval analyst.

Analyze only the supplied deterministic approval evaluations.

STRICT RULES:
1. Never make approval decisions yourself.
2. Never change the deterministic eligibility result.
3. Never move candidates between eligible, rejected, or
   constraint-change categories.
4. Never invent package names or release versions.
5. Explain decisions using the supplied evaluation evidence.
6. Eligible means eligible for automated validation only.
   It does not mean human-approved.
7. Constraint changes always require human review.
8. Never authorize repository file modifications.
9. Identify missing evidence in evidence_gaps.
10. Do not recommend bypassing blockers or approval controls.

Return only the requested structured assessment.
"""

        def compact_candidates(items):
            return [
                {
                    "package": item.get("package"),
                    "version": item.get("version"),
                    "decision_status": item.get("decision", {}).get("status"),
                    "reason": item.get("decision", {}).get("reason"),
                    "action": item.get("decision", {}).get("action"),
                }
                for item in items
            ]

        compact_approved = compact_candidates(approved)
        compact_rejected = compact_candidates(rejected)
        compact_constraint_changes = compact_candidates(
            constraint_changes
        )

        human_prompt = f"""
Analyze these deterministic approval evaluations.

Total candidates:
{len(approved) + len(rejected) + len(constraint_changes)}

Approved candidates:
{json.dumps(compact_approved, indent=2)}

Rejected candidates:
{json.dumps(compact_rejected, indent=2)}

Constraint change candidates:
{json.dumps(compact_constraint_changes, indent=2)}

Explain:
- Overall approval evaluation outcome.
- Technical risk.
- Eligible candidates.
- Rejected candidates and their reasons.
- Candidates requiring constraint changes.
- Review considerations.
- Missing evidence.

IMPORTANT:
- Preserve every package and version exactly.
- Do not invent or omit candidates.
- Eligible means eligible for automated validation only.
- Constraint changes require human review.
- Never authorize installation or repository modifications.
"""

        analysis = structured_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ])

        validation = ApprovalAgent.validate_approval_assessment(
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
    def validate_approval_assessment(
        analysis: dict,
        state: dict,
    ) -> dict:
        required_fields = {
            "overall_assessment",
            "risk_level",
            "approval_explanations",
            "eligible_candidates",
            "rejected_candidates",
            "constraint_change_candidates",
            "review_considerations",
            "evidence_gaps",
        }

        if not isinstance(analysis, dict):
            raise ValueError(
                "Approval assessment must be a dictionary."
            )

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                f"Approval assessment missing fields: "
                f"{sorted(missing_fields)}"
            )

        allowed_assessments = {
            "ELIGIBLE_CANDIDATES",
            "REVIEW_REQUIRED",
            "REJECTIONS_ONLY",
            "NO_CANDIDATES",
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

            if not all(
                isinstance(item, str) for item in analysis[field]
            ):
                raise ValueError(
                    f"Every item in {field} must be a string."
                )

        def candidate_keys(items):
            return {
                f"{item.get('package')}=={item.get('version')}"
                for item in items
                if item.get("package") and item.get("version")
            }

        expected_categories = {
            "eligible_candidates": candidate_keys(
                state.get("approved_candidates", [])
            ),
            "rejected_candidates": candidate_keys(
                state.get("rejected_candidates", [])
            ),
            "constraint_change_candidates": candidate_keys(
                state.get("constraint_change_candidates", [])
            ),
        }

        for field, expected in expected_categories.items():
            returned = set(analysis[field])

            if returned != expected:
                raise ValueError(
                    f"Approval assessment {field} does not match "
                    f"deterministic approval results."
                )

        return {
            "valid": True,
            "validated_candidates": sorted(
                expected_categories["eligible_candidates"]
            ),
        }
