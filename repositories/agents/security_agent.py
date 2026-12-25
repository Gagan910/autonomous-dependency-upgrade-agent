from repositories.agents.nodes import load_repository_vulnerabilities


class SecurityAgent:

    @staticmethod
    def analyze_repository_vulnerabilities(state: dict) -> dict:
        return load_repository_vulnerabilities(state)

    @staticmethod
    def get_vulnerability_summary(state: dict) -> dict:
        vulnerabilities = state.get("vulnerabilities", [])

        severity_counts = {}

        for vulnerability in vulnerabilities:
            severity = vulnerability.get("severity") or "UNKNOWN"
            severity = severity.upper()

            severity_counts[severity] = (
                severity_counts.get(severity, 0) + 1
            )

        return {
            "total_vulnerabilities": len(vulnerabilities),
            "severity_counts": severity_counts,
            "affected_packages": sorted({
                item["package_name"]
                for item in vulnerabilities
            }),
        }