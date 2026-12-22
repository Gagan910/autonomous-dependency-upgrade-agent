from django.urls import path

from repositories.views import (
    RepositoryRegisterView,
    RepositoryScanView,
    RepositoryVulnerabilityScanView,
    DependencyUpgradePlanView,
)

urlpatterns = [
    path("register/", RepositoryRegisterView.as_view(), name="repository-register"),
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
]