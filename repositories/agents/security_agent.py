from repositories.agents.nodes import load_repository_vulnerabilities


class SecurityAgent:

    @staticmethod
    def analyze_repository_vulnerabilities(state: dict) -> dict:
        result = load_repository_vulnerabilities(state)

        reasoning_state = {
            **state,
            "vulnerabilities": result["vulnerabilities"],
        }

        reasoning_result = SecurityAgent.reason_about_vulnerabilities(
            reasoning_state
        )

        return {
            **result,
            "security_assessment": reasoning_result["analysis"],
            "security_assessment_validation": reasoning_result["validation"],
            "security_reasoning_status": "completed",
        }

    @staticmethod
    def get_vulnerability_summary(state: dict) -> dict:
        vulnerabilities = state.get("vulnerabilities", [])
        severity_counts = {}

        for vulnerability in vulnerabilities:
            severity = vulnerability.get("severity") or "UNKNOWN"
            severity = severity.upper()
            severity_counts[severity] = severity_counts.get(severity, 0) + 1

        return {
            "total_vulnerabilities": len(vulnerabilities),
            "severity_counts": severity_counts,
            "affected_packages": sorted({
                item["package_name"]
                for item in vulnerabilities
            }),
        }

    @staticmethod
    def reason_about_vulnerabilities(state: dict) -> dict:
        import json
        from django.conf import settings
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage

        vulnerabilities = state.get("vulnerabilities", [])

        if not vulnerabilities:
            analysis = {
                "overall_risk": "UNKNOWN",
                "priority": "NONE",
                "technical_impact": [],
                "affected_packages": [],
                "remediation_considerations": [],
                "evidence_gaps": [],
                "unsupported_claims": [],
            }

            validation = SecurityAgent.validate_security_assessment(
                analysis,
                vulnerabilities,
            )

            return {
                "success": True,
                "analysis": analysis,
                "validation": validation,
                "findings_analyzed": 0,
                "model": settings.GROQ_MODEL,
            }

        llm = ChatGroq(
            model=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=0,
        )

        structured_llm = llm.with_structured_output(
            {
                "title": "SecurityAssessment",
                "description": "Evidence-grounded vulnerability assessment",
                "type": "object",
                "properties": {
                    "overall_risk": {
                        "type": "string",
                        "enum": ["CRITICAL", "HIGH", "MODERATE", "LOW", "UNKNOWN"],
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["IMMEDIATE", "HIGH", "MEDIUM", "LOW", "NONE"],
                    },
                    "technical_impact": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "affected_packages": {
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
                    "unsupported_claims": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "overall_risk",
                    "priority",
                    "technical_impact",
                    "affected_packages",
                    "remediation_considerations",
                    "evidence_gaps",
                    "unsupported_claims",
                ],
            }
        )

        system_prompt = """
You are a senior application security analyst.

Analyze only the supplied OSV vulnerability evidence.

STRICT RULES:
1. Never invent CVEs, package names, affected versions, or fixed versions.
2. Never modify the original OSV severity.
3. Do not calculate CVSS scores.
4. Do not assume exploitability without supporting evidence.
5. Separate documented facts from reasonable interpretations.
6. Never recommend a specific version unless it appears in the evidence.
7. Identify missing information in evidence_gaps.
8. Record unsupported assumptions in unsupported_claims.
9. Do not approve or execute upgrades.
10. If evidence is insufficient, use UNKNOWN rather than guessing.

Return only the requested structured assessment.
"""

        human_prompt = f"""
Analyze these OSV vulnerability records:

{json.dumps(vulnerabilities, indent=2, default=str)}

Assess:
- Overall risk based on supplied severity evidence.
- Remediation priority based on available evidence.
- Technical impact documented in the vulnerability details.
- Affected packages.
- Evidence-supported remediation considerations.
- Missing evidence.
- Claims that cannot be established from the supplied records.
"""

        analysis = structured_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ])

        validation = SecurityAgent.validate_security_assessment(
            analysis=analysis,
            vulnerabilities=vulnerabilities,
        )

        return {
            "success": True,
            "analysis": analysis,
            "validation": validation,
            "findings_analyzed": len(vulnerabilities),
            "model": settings.GROQ_MODEL,
        }

    @staticmethod
    def validate_security_assessment(
        analysis: dict,
        vulnerabilities: list,
    ) -> dict:
        required_fields = {
            "overall_risk",
            "priority",
            "technical_impact",
            "affected_packages",
            "remediation_considerations",
            "evidence_gaps",
            "unsupported_claims",
        }

        allowed_risks = {
            "CRITICAL",
            "HIGH",
            "MODERATE",
            "LOW",
            "UNKNOWN",
        }

        allowed_priorities = {
            "IMMEDIATE",
            "HIGH",
            "MEDIUM",
            "LOW",
            "NONE",
        }

        if not isinstance(analysis, dict):
            raise ValueError("Security assessment must be a dictionary.")

        missing_fields = required_fields - analysis.keys()

        if missing_fields:
            raise ValueError(
                f"Security assessment missing fields: {sorted(missing_fields)}"
            )

        if analysis["overall_risk"] not in allowed_risks:
            raise ValueError("Invalid overall risk value.")

        if analysis["priority"] not in allowed_priorities:
            raise ValueError("Invalid priority value.")

        list_fields = required_fields - {
            "overall_risk",
            "priority",
        }

        for field in list_fields:
            value = analysis[field]

            if not isinstance(value, list):
                raise ValueError(f"{field} must be a list.")

            if not all(isinstance(item, str) for item in value):
                raise ValueError(
                    f"Every item in {field} must be a string."
                )

        known_packages = set()

        for vulnerability in vulnerabilities:
            package_name = vulnerability.get("package_name")

            if package_name:
                known_packages.add(package_name.lower())

            affected_ranges = vulnerability.get("affected_ranges", [])

            if isinstance(affected_ranges, list):
                for affected_range in affected_ranges:
                    if not isinstance(affected_range, dict):
                        continue

                    nested_package = (
                        affected_range.get("package", {}).get("name")
                    )

                    if nested_package:
                        known_packages.add(nested_package.lower())

        returned_packages = {
            package.lower()
            for package in analysis["affected_packages"]
        }

        unknown_packages = returned_packages - known_packages

        if unknown_packages:
            raise ValueError(
                f"LLM returned unknown packages: {sorted(unknown_packages)}"
            )

        return {
            "valid": True,
            "validated_packages": sorted(returned_packages),
        }