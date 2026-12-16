
import requests


class OSVService:

    BASE_URL = "https://api.osv.dev/v1"

    @staticmethod
    def query_package_version(
        package_name: str,
        version: str,
        ecosystem: str = "PyPI",
    ) -> dict:

        if not package_name.strip():
            raise ValueError("Package name cannot be empty.")

        if not version.strip():
            raise ValueError(
                "An exact package version is required for vulnerability scanning."
            )

        url = f"{OSVService.BASE_URL}/query"

        payload = {
            "package": {
                "name": package_name,
                "ecosystem": ecosystem,
            },
            "version": version,
        }

        response = requests.post(
            url,
            json=payload,
            headers={
                "Content-Type": "application/json",
            },
            timeout=20,
        )

        response.raise_for_status()

        return response.json()
