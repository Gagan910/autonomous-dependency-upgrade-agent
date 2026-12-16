from django.urls import path

from repositories.views import RepositoryRegisterView


urlpatterns = [
    path(
        "register/",
        RepositoryRegisterView.as_view(),
        name="repository-register",
    ),
]