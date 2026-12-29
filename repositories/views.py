
from repositories.services.evaluation_service import EvaluationService

from requests.exceptions import HTTPError, RequestException

from langgraph.types import Command

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from repositories.services.outbox_service import (
    create_analysis_run_with_outbox,
)

from repositories.agents.graph import build_dependency_graph
from repositories.agents.checkpointer import get_checkpointer

from repositories.models import (
    Dependency,
    DependencyAnalysisRun,
    Repository,
)

from repositories.serializers import (
    ConstraintChangeApprovalSerializer,
    ConstraintChangeProposalSerializer,
    RepositorySerializer,
)

from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)
from repositories.services.repository_service import RepositoryService
from repositories.services.dependency_file_service import DependencyFileService
from repositories.services.dependency_service import DependencyService
from repositories.services.dependency_conflict_service import (
    DependencyConflictService,
)
from repositories.services.repository_vulnerability_service import (
    RepositoryVulnerabilityService,
)
from repositories.services.upgrade_planner_service import (
    UpgradePlannerService,
)

from repositories.services.kafka_producer import (
    publish_dependency_analysis_job,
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

            repository_dependencies = Dependency.objects.filter(
                dependency_file__repository=repository
            ).select_related("dependency_file")

            conflict_input = [
                {
                    "name": dependency.package_name,
                    "version_specifier": dependency.version_specifier,
                    "group": dependency.dependency_group,
                    "marker": dependency.marker,
                    "is_applicable": dependency.is_applicable,
                }
                for dependency in repository_dependencies
            ]


            conflict_report = (
                DependencyConflictService.analyze_dependencies(
                    conflict_input
                )
            )

            return Response(
                {
                    "repository": repository.full_name,
                    "files_scanned": len(dependency_summary),
                    "results": dependency_summary,
                    "dependency_conflicts": conflict_report,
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


class DependencyUpgradePlanView(APIView):

    def post(self, request, repository_id, dependency_id):

        try:
            repository = Repository.objects.get(
                id=repository_id
            )

            dependency = Dependency.objects.select_related(
                "dependency_file",
                "dependency_file__repository",
            ).get(
                id=dependency_id,
                dependency_file__repository=repository,
            )

        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Dependency.DoesNotExist:
            return Response(
                {"error": "Dependency not found in this repository."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            target_python_version = request.data.get(
                "target_python_version"
            )

            target_environment = request.data.get(
                "target_environment"
            )

            dependency_records = [
                {
                    "name": record["package_name"],
                    "version_specifier": record["version_specifier"],
                    "group": record["dependency_group"],
                    "marker": record["marker"],
                    "is_applicable": record["is_applicable"],
                }
                for record in Dependency.objects.filter(
                    dependency_file__repository=repository
                ).values(
                    "package_name",
                    "version_specifier",
                    "dependency_group",
                    "marker",
                    "is_applicable",
                )
            ]

            planner = UpgradePlannerService()

            result = planner.plan_dependency_upgrade(
                dependency=dependency,
                target_python_version=target_python_version,
                target_environment=target_environment,
                dependency_records=dependency_records,
            )

            return Response(
                result,
                status=status.HTTP_200_OK,
            )

        except RequestException:
            return Response(
                {"error": "Unable to retrieve package information from PyPI."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        except (ValueError, RuntimeError) as error:
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )



class ConstraintChangeProposalView(APIView):

    def post(self, request, repository_id):

        try:
            repository = Repository.objects.get(
                id=repository_id
            )

        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            analysis_run, outbox_event = (
                create_analysis_run_with_outbox(repository)
            )

            return Response(
                {
                    "repository_id": repository.id,
                    "analysis_run_id": analysis_run.id,
                    "thread_id": str(analysis_run.thread_id),
                    "repository": repository.full_name,
                    "status": "queued",
                    "message": (
                        "Dependency analysis job accepted "
                        "and stored in the transactional outbox."
                    ),
                    "outbox": {
                        "event_id": outbox_event.id,
                        "published": False,
                    },
                },
                status=status.HTTP_202_ACCEPTED,
            )

        except Exception:
            return Response(
                {
                    "error": (
                        "Unable to queue dependency analysis job."
                    )
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class DependencyAnalysisRunStatusView(APIView):

    def get(self, request, repository_id, analysis_run_id):

        try:
            analysis_run = DependencyAnalysisRun.objects.get(
                id=analysis_run_id,
                repository_id=repository_id,
            )

        except DependencyAnalysisRun.DoesNotExist:
            return Response(
                {"error": "Analysis run not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "repository_id": repository_id,
                "analysis_run_id": analysis_run.id,
                "thread_id": str(analysis_run.thread_id),
                "status": analysis_run.status,
                "error_message": analysis_run.error_message,
                "started_at": analysis_run.started_at,
                "completed_at": analysis_run.completed_at,
            },
            status=status.HTTP_200_OK,
        )


class ConstraintChangeApprovalView(APIView):

    def post(self, request, repository_id, approval_id):

        try:
            repository = Repository.objects.get(
                id=repository_id
            )

        except Repository.DoesNotExist:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            approval = ConstraintApprovalService.review_proposal(
                approval_id=approval_id,
                repository_id=repository_id,
                decision=request.data.get("decision"),
                reviewed_by=request.data.get("reviewed_by", ""),
                review_comment=request.data.get("review_comment", ""),
            )

            analysis_run = approval.analysis_run

            if analysis_run is None:
                serializer = ConstraintChangeApprovalSerializer(approval)

                return Response(
                    {
                        "approval": serializer.data,
                        "workflow_status": "approval_saved",
                        "message": (
                            "Approval saved, but no analysis run "
                            "is associated with this record."
                        ),
                    },
                    status=status.HTTP_200_OK,
                )

            # Do not resume while other proposals remain pending.
            from repositories.models import ConstraintChangeApproval

            pending_count = (
                ConstraintChangeApproval.objects.filter(
                    analysis_run=analysis_run,
                    status="pending",
                ).count()
            )

            serializer = ConstraintChangeApprovalSerializer(approval)

            if pending_count > 0:
                return Response(
                    {
                        "approval": serializer.data,
                        "analysis_run_id": analysis_run.id,
                        "workflow_status": "waiting_for_approval",
                        "pending_approvals": pending_count,
                        "message": (
                            "Decision saved. Waiting for the remaining "
                            "approval decisions."
                        ),
                    },
                    status=status.HTTP_200_OK,
                )

            # All approval records have now been reviewed.
            checkpointer = get_checkpointer()

            checkpointed_graph = build_dependency_graph(
                checkpointer=checkpointer
            )

            config = {
                "configurable": {
                    "thread_id": str(analysis_run.thread_id),
                }
            }

            # Resume the original interrupted execution.
            result = checkpointed_graph.invoke(
                Command(
                    resume={
                        "approval_id": approval.id,
                        "decision": approval.status,
                    }
                ),
                config=config,
            )

            # Inspect the actual graph state after resuming.
            graph_state = checkpointed_graph.get_state(config)

            if graph_state.next:
                workflow_status = "waiting_for_approval"
                analysis_run.status = "waiting_for_approval"
            else:
                workflow_status = result.get(
                    "analysis_status",
                    "completed",
                )
                analysis_run.status = "completed"

            analysis_run.error_message = ""

            analysis_run.save(
                update_fields=[
                    "status",
                    "error_message",
                    "updated_at",
                ]
            )

            return Response(
                {
                    "approval": serializer.data,
                    "analysis_run_id": analysis_run.id,
                    "thread_id": str(analysis_run.thread_id),
                    "workflow_status": workflow_status,
                    "result": result,
                },
                status=status.HTTP_200_OK,
            )
        except ValueError as error:
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except (RequestException, RuntimeError) as error:
            return Response(
                {
                    "error": str(error),
                    "workflow_status": "resume_failed",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class RepositoryEvaluationView(APIView):

    def get(self, request, repository_id):

        repository = Repository.objects.filter(
            id=repository_id
        ).first()

        if repository is None:
            return Response(
                {"error": "Repository not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        metrics = EvaluationService.get_metrics(
            repository_id=repository_id
        )

        return Response(
            {
                "repository": repository.full_name,
                "evaluation_metrics": metrics,
            },
            status=status.HTTP_200_OK,
        )