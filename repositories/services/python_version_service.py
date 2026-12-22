
import re
import tomllib

from pathlib import Path


class PythonVersionService:

    @staticmethod
    def detect_from_python_version(content: str):
        version = content.strip()

        if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
            return version

        return None

    @staticmethod
    def detect_from_pyproject(content: str):
        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return None

        requires_python = (
            data.get("project", {}).get("requires-python")
        )

        if not requires_python:
            return None

        match = re.search(
            r"(?<!\d)(\d+\.\d+(?:\.\d+)?)(?!\d)",
            requires_python,
        )

        return match.group(1) if match else None

    @staticmethod
    def detect_from_pipfile(content: str):
        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            return None

        python_version = (
            data.get("requires", {}).get("python_version")
        )

        if not python_version:
            return None

        return PythonVersionService.detect_from_python_version(
            str(python_version)
        )

    @staticmethod
    def detect_from_runtime(content: str):
        version = content.strip()

        match = re.search(
            r"python-(\d+\.\d+(?:\.\d+)?)",
            version,
            re.IGNORECASE,
        )

        return match.group(1) if match else None


    @classmethod
    def detect_repository_version(cls, owner: str, repo: str):
        from repositories.services.github_service import GitHubService

        repository_files = (
            GitHubService.get_python_version_files(
                owner=owner,
                repo=repo,
            )
        )

        return cls.detect_version(repository_files)

    @classmethod
    def detect_version(cls, repository_files: dict):
        detectors = [
            (".python-version", cls.detect_from_python_version),
            ("pyproject.toml", cls.detect_from_pyproject),
            ("Pipfile", cls.detect_from_pipfile),
            ("runtime.txt", cls.detect_from_runtime),
        ]

        for filename, detector in detectors:
            content = repository_files.get(filename)

            if content:
                version = detector(content)

                if version:
                    return {
                        "python_version": version,
                        "source": filename,
                    }

        return {
            "python_version": None,
            "source": None,
        }
