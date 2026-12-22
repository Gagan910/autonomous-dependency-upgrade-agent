from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from packaging.tags import (
    compatible_tags,
    cpython_tags,
    generic_tags,
    parse_tag,
    sys_tags,
)


class EnvironmentCompatibilityService:

    @staticmethod
    def generate_target_tags(target_environment):
        python_version = target_environment.get("python_version")
        implementation = target_environment.get("implementation")
        interpreter = target_environment.get("interpreter")
        abi_tags = target_environment.get("abi_tags", [])
        platform_tags = target_environment.get("platform_tags", [])

        if not python_version:
            raise ValueError("Python version is required.")

        if not platform_tags:
            raise ValueError("At least one platform tag is required.")

        try:
            version_parts = python_version.split(".")

            if len(version_parts) != 2:
                raise ValueError

            version_tuple = tuple(
                int(part) for part in version_parts
            )

            if any(part < 0 for part in version_tuple):
                raise ValueError

        except (AttributeError, ValueError):
            raise ValueError(
                "Python version must use the MAJOR.MINOR format."
            )

        if implementation == "cpython":
            generated_tags = cpython_tags(
                python_version=version_tuple,
                abis=abi_tags or None,
                platforms=platform_tags,
            )

            interpreter_tag = f"cp{version_tuple[0]}{version_tuple[1]}"

        else:
            if not interpreter:
                raise ValueError(
                    "Interpreter tag is required for non-CPython."
                )

            generated_tags = generic_tags(
                interpreter=interpreter,
                abis=abi_tags or None,
                platforms=platform_tags,
            )

            interpreter_tag = interpreter

        generated_tags = list(generated_tags)

        generated_tags.extend(
            compatible_tags(
                python_version=version_tuple,
                interpreter=interpreter_tag,
                platforms=platform_tags,
            )
        )

        return {
            str(tag)
            for tag in generated_tags
        }

    @staticmethod
    def get_current_environment_tags():
        return {
            str(tag)
            for tag in sys_tags()
        }

    @staticmethod
    def is_python_version_compatible(
        requires_python,
        target_python_version,
    ):
        if not requires_python:
            return True

        try:
            specifier = SpecifierSet(requires_python)
            version = Version(target_python_version)

            return specifier.contains(
                version,
                prereleases=True,
            )

        except (InvalidSpecifier, InvalidVersion, TypeError):
            return False

    @staticmethod
    def select_compatible_wheel(
        distribution_files,
        target_environment,
    ):
        if not isinstance(distribution_files, list):
            raise ValueError(
                "Distribution files must be a list."
            )

        python_version = target_environment.get("python_version")

        if not python_version:
            raise ValueError("Python version is required.")

        for artifact in distribution_files:
            if not isinstance(artifact, dict):
                continue

            filename = artifact.get("filename")

            if not filename or not filename.endswith(".whl"):
                continue

            if artifact.get("is_yanked", False):
                continue

            python_compatible = (
                EnvironmentCompatibilityService
                .is_python_version_compatible(
                    artifact.get("requires_python"),
                    python_version,
                )
            )

            if not python_compatible:
                continue

            wheel_compatible = (
                EnvironmentCompatibilityService
                .evaluate_wheel_for_target_environment(
                    filename,
                    target_environment,
                )
            )

            if wheel_compatible is True:
                return artifact

        return None

    @staticmethod
    def parse_wheel_tags(filename):
        if not filename or not filename.endswith(".whl"):
            return set()

        try:
            wheel_parts = filename[:-4].split("-")

            if len(wheel_parts) < 5:
                return set()

            python_tag = wheel_parts[-3]
            abi_tag = wheel_parts[-2]
            platform_tag = wheel_parts[-1]

            tag_string = (
                f"{python_tag}-{abi_tag}-{platform_tag}"
            )

            return {
                str(tag)
                for tag in parse_tag(tag_string)
            }

        except (ValueError, TypeError):
            return set()

    @staticmethod
    def classify_distribution_artifact(
        filename,
        target_environment,
    ):
        if not filename:
            return {
                "artifact_type": "unknown",
                "compatibility": None,
                "status": "unknown",
            }

        if filename.endswith(".whl"):
            compatible = (
                EnvironmentCompatibilityService
                .evaluate_wheel_for_target_environment(
                    filename,
                    target_environment,
                )
            )

            if compatible is True:
                status = "wheel_compatible"
            elif compatible is False:
                status = "wheel_incompatible"
            else:
                status = "unknown"

            return {
                "artifact_type": "wheel",
                "compatibility": compatible,
                "status": status,
            }

        if filename.endswith((".tar.gz", ".zip", ".tar.bz2")):
            return {
                "artifact_type": "source_distribution",
                "compatibility": None,
                "status": "source_build_required",
            }

        return {
            "artifact_type": "unknown",
            "compatibility": None,
            "status": "unsupported_artifact",
        }

    @staticmethod
    def evaluate_wheel_for_target_environment(
        wheel_filename,
        target_environment,
    ):
        supported_tags = (
            EnvironmentCompatibilityService
            .generate_target_tags(target_environment)
        )

        return (
            EnvironmentCompatibilityService
            .evaluate_wheel_compatibility(
                wheel_filename,
                supported_tags,
            )
        )

    @staticmethod
    def evaluate_wheel_compatibility(
        wheel_filename,
        supported_tags,
    ):
        wheel_tags = (
            EnvironmentCompatibilityService.parse_wheel_tags(
                wheel_filename
            )
        )

        if not wheel_tags:
            return None

        if not supported_tags:
            return None

        return bool(wheel_tags.intersection(supported_tags))
