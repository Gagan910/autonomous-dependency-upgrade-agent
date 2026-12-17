from django.urls import path

from repositories.views import (
    RepositoryRegisterView,
    RepositoryScanView,
    RepositoryVulnerabilityScanView,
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
]