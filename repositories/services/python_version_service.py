
import re
import tomllib

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version


class PythonVersionService:

    @staticmethod
    def detect_from_python_version(content: str):
        version = content.strip()

        if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
            return None

        try:
            Version(version)
        except InvalidVersion:
            return None

        return version

    @staticmethod
    def detect_from_pyproject(content: str):
        try:
            data = tomllib.loads(content)
        except (tomllib.TOMLDecodeError, TypeError):
            return None

        requires_python = (
            data.get("project", {}).get("requires-python")
        )

        if not isinstance(requires_python, str):
            return None

        requires_python = requires_python.strip()

        if not requires_python:
            return None

        try:
            SpecifierSet(requires_python)
        except InvalidSpecifier:
            return None

        return requires_python

    @staticmethod
    def detect_from_pipfile(content: str):
        try:
            data = tomllib.loads(content)
        except (tomllib.TOMLDecodeError, TypeError):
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
        if not isinstance(content, str):
            return None

        version = content.strip()

        match = re.fullmatch(
            r"python-(\d+\.\d+(?:\.\d+)?)",
            version,
            re.IGNORECASE,
        )

        if not match:
            return None

        return PythonVersionService.detect_from_python_version(
            match.group(1)
        )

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
        if not isinstance(repository_files, dict):
            raise ValueError("Repository files must be a dictionary.")

        # Exact runtime declarations take priority over compatibility ranges.
        exact_detectors = [
            (".python-version", cls.detect_from_python_version),
            ("Pipfile", cls.detect_from_pipfile),
            ("runtime.txt", cls.detect_from_runtime),
        ]

        for filename, detector in exact_detectors:
            content = repository_files.get(filename)

            if content:
                version = detector(content)

                if version:
                    return {
                        "python_version": version,
                        "requires_python": None,
                        "source": filename,
                        "detection_type": "exact",
                    }

        # requires-python describes supported versions, not the actual runtime.
        pyproject_content = repository_files.get("pyproject.toml")

        if pyproject_content:
            requires_python = cls.detect_from_pyproject(
                pyproject_content
            )

            if requires_python:
                return {
                    "python_version": None,
                    "requires_python": requires_python,
                    "source": "pyproject.toml",
                    "detection_type": "range",
                }

        return {
            "python_version": None,
            "requires_python": None,
            "source": None,
            "detection_type": "unknown",
        }
