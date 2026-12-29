from django.urls import path

from repositories.views import (
    RepositoryRegisterView,
    RepositoryScanView,
    RepositoryVulnerabilityScanView,
    DependencyUpgradePlanView,
    ConstraintChangeProposalView,
    ConstraintChangeApprovalView,
    DependencyAnalysisRunStatusView,
    RepositoryEvaluationView,
)

urlpatterns = [
    path(
        "register/",
        RepositoryRegisterView.as_view(),
        name="repository-register",
    ),
    path(
        "<int:repository_id>/scan/",
        RepositoryScanView.as_view(),
        name="repository-scan",
    ),
    path(
        "<int:repository_id>/vulnerabilities/scan/",
        RepositoryVulnerabilityScanView.as_view(),
        name="repository-vulnerability-scan",
    ),
    path(
        "<int:repository_id>/dependencies/<int:dependency_id>/upgrade-plan/",
        DependencyUpgradePlanView.as_view(),
        name="dependency-upgrade-plan",
    ),
    path(
        "<int:repository_id>/constraint-proposals/",
        ConstraintChangeProposalView.as_view(),
        name="constraint-change-proposals",
    ),
    path(
        "<int:repository_id>/constraint-proposals/<int:approval_id>/review/",
        ConstraintChangeApprovalView.as_view(),
        name="constraint-change-review",
    ),
    path(
        "<int:repository_id>/analysis-runs/<int:analysis_run_id>/",
        DependencyAnalysisRunStatusView.as_view(),
        name="analysis-run-status",
    ),
    path(
        "<int:repository_id>/evaluation/",
        RepositoryEvaluationView.as_view(),
        name="repository-evaluation",
    ),
]
