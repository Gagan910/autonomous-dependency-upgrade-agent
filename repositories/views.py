
from requests.exceptions import HTTPError, RequestException
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from repositories.services.repository_service import RepositoryService
from repositories.models import Repository
from repositories.services.dependency_file_service import DependencyFileService
from repositories.services.dependency_service import DependencyService

from repositories.serializers import RepositorySerializer

from repositories.services.repository_vulnerability_service import (
    RepositoryVulnerabilityService,
)

class RepositoryRegisterView(APIView):

    def post(self, request):

        owner = request.data.get("owner")
        repo = request.data.get("repo")

        if not isinstance(owner, str) or not owner.strip():
            return Response(
                {"error": "A valid owner is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(repo, str) or not repo.strip():
            return Response(
                {"error": "A valid repository name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            repository, created = RepositoryService.register_repository(
                owner=owner.strip(),
                repo=repo.strip(),
            )

            serializer = RepositorySerializer(repository)

            response_status = (
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            )

            return Response(
                serializer.data,
                status=response_status,
            )

        except HTTPError as error:
            response = error.response

            if response is not None and response.status_code == 404:
                return Response(
                    {"error": "GitHub repository not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            return Response(
                {"error": "GitHub API returned an unsuccessful response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except RequestException:
            return Response(
                {"error": "Unable to communicate with GitHub."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

class RepositoryScanView(APIView):

    def post(self, request, repository_id):

        try:
            repository = Repository.objects.get(id=repository_id)

        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            scan_results = DependencyFileService.scan_repository(repository)

            dependency_summary = []

            for item in scan_results:
                dependency_file = item["file"]

                dependencies = DependencyService.parse_and_save(
                    dependency_file,
                    content=item["content"],
                )

                dependency_summary.append({
                    "file": dependency_file.path,
                    "status": item["status"],
                    "dependencies_found": len(dependencies),
                })

            return Response(
                {
                    "repository": repository.full_name,
                    "files_scanned": len(dependency_summary),
                    "results": dependency_summary,
                },
                status=status.HTTP_200_OK,
            )

        except RequestException:
            return Response(
                {"error": "Unable to download repository dependency files."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        except (ValueError, RuntimeError) as error:
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
            

class RepositoryVulnerabilityScanView(APIView):

    def post(self, request, repository_id):

        try:
            repository = Repository.objects.get(id=repository_id)

        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            results = RepositoryVulnerabilityService.scan_repository(
                repository
            )

            return Response(
                results,
                status=status.HTTP_200_OK,
            )

        except RequestException:
            return Response(
                {"error": "Unable to communicate with OSV API."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        except (ValueError, RuntimeError) as error:
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
