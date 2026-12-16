
from requests.exceptions import HTTPError, RequestException
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from repositories.services.repository_service import RepositoryService
from repositories.serializers import RepositorySerializer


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
