from repositories.services.pypi_service import PyPIService
from repositories.services.artifact_download_service import (
    ArtifactDownloadService,
)


class DependencyArtifactService:

    def __init__(
        self,
        pypi_service=None,
        artifact_download_service=None,
    ):
        self.pypi_service = (
            pypi_service or PyPIService()
        )

        self.artifact_download_service = (
            artifact_download_service
            or ArtifactDownloadService()
        )

    def download_dependency_wheel(
        self,
        package_name,
        version,
        target_environment,
        wheelhouse_path,
    ):
        artifact = self.pypi_service.get_compatible_wheel(
            package_name,
            version,
            target_environment,
        )

        return self.artifact_download_service.download_wheel(
            artifact,
            wheelhouse_path,
        )