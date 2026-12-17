
import hashlib

from django.db import transaction
from django.utils import timezone

from repositories.models import DependencyFile, Repository
from repositories.services.github_service import GitHubService


class DependencyFileService:

    @staticmethod
    def scan_repository(repository: Repository) -> list[dict]:

        discovered_files = GitHubService.find_dependency_files(
            owner=repository.owner,
            repo=repository.name,
        )

        scan_results = []

        for file_info in discovered_files:

            content = GitHubService.download_dependency_file(
                file_info["download_url"]
            )

            content_hash = hashlib.sha256(
                content.encode("utf-8")
            ).hexdigest()

            with transaction.atomic():

                dependency_file, created = (
                    DependencyFile.objects.select_for_update().get_or_create(
                        repository=repository,
                        path=file_info["path"],
                        defaults={
                            "name": file_info["name"],
                            "file_type": file_info["name"],
                            "download_url": file_info["download_url"],
                            "size": file_info["size"],
                            "content_hash": content_hash,
                            "last_scanned_at": timezone.now(),
                        },
                    )
                )

                if created:
                    status = "new"

                elif dependency_file.content_hash != content_hash:

                    dependency_file.name = file_info["name"]
                    dependency_file.file_type = file_info["name"]
                    dependency_file.download_url = file_info["download_url"]
                    dependency_file.size = file_info["size"]
                    dependency_file.content_hash = content_hash
                    dependency_file.last_scanned_at = timezone.now()

                    dependency_file.save()

                    status = "changed"

                else:

                    dependency_file.download_url = file_info["download_url"]
                    dependency_file.last_scanned_at = timezone.now()

                    dependency_file.save(
                        update_fields=[
                            "download_url",
                            "last_scanned_at",
                            "updated_at",
                        ]
                    )

                    status = "unchanged"

            scan_results.append({
                "file": dependency_file,
                "status": status,
                "content_hash": content_hash,
                "content": content,
            })

        return scan_results
