from django.db import IntegrityError, transaction

from repositories.models import Repository
from repositories.services.github_service import GitHubService


class RepositoryService:

    @staticmethod
    def register_repository(owner: str, repo: str) -> Repository:

        # Fetch actual metadata from GitHub
        github_data = GitHubService.get_repository(owner, repo)

        # Map GitHub API fields to our Django model
        repository_data = {
            "github_id": github_data["id"],
            "name": github_data["name"],
            "full_name": github_data["full_name"],
            "owner": github_data["owner"]["login"],
            "github_url": github_data["html_url"],
            "clone_url": github_data["clone_url"],
            "description": github_data.get("description") or "",
            "primary_language": github_data.get("language") or "",
            "default_branch": github_data["default_branch"],
            "is_private": github_data["private"],
            "is_archived": github_data["archived"],
            "is_active": not github_data["archived"],
            "stars": github_data["stargazers_count"],
            "forks": github_data["forks_count"],
            "open_issues": github_data["open_issues_count"],
        }

        # Save or update the repository atomically
        with transaction.atomic():
            repository, created = Repository.objects.update_or_create(
                github_id=github_data["id"],
                defaults=repository_data,
            )

        return repository, created