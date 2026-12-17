
from unittest.mock import patch

from django.test import TestCase

from repositories.models import Repository, DependencyFile, Dependency
from repositories.services.dependency_service import DependencyService


class DependencyServiceTests(TestCase):
    
    

    def test_poetry_lock_saves_resolved_versions(self):

        self.dependency_file.file_type = "poetry.lock"
        self.dependency_file.name = "poetry.lock"
        self.dependency_file.path = "poetry.lock"
        self.dependency_file.save()

        lock_content = """
        [[package]]
        name = "django"
        version = "5.2.8"
        groups = ["main"]

        [[package]]
        name = "requests"
        version = "2.32.5"
        groups = ["main"]
        """
        
        with patch(
            "repositories.services.dependency_service.GitHubService.download_dependency_file",
            return_value=lock_content,
        ):

            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        self.assertEqual(len(saved), 2)

        django = next(
            item for item in saved
            if item.package_name == "django"
        )

        self.assertEqual(django.resolved_version, "5.2.8")
        self.assertEqual(django.declared_version, "")

    def test_poetry_lock_updates_existing_resolved_version(self):

        self.dependency_file.file_type = "poetry.lock"
        self.dependency_file.name = "poetry.lock"
        self.dependency_file.path = "poetry.lock"
        self.dependency_file.save()

        dependency = Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            resolved_version="5.2.7",
            dependency_group="runtime",
        )

        lock_content = """
        [[package]]
        name = "django"
        version = "5.2.8"
        groups = ["main"]
        """

        with patch(
            "repositories.services.dependency_service.GitHubService.download_dependency_file",
            return_value=lock_content,
        ):

            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        dependency.refresh_from_db()

        self.assertEqual(len(saved), 1)
        self.assertEqual(dependency.resolved_version, "5.2.8")
    
    
    def test_uv_lock_saves_resolved_versions(self):

        self.dependency_file.file_type = "uv.lock"
        self.dependency_file.name = "uv.lock"
        self.dependency_file.path = "uv.lock"
        self.dependency_file.save()

        lock_content = """
        version = 1

        [[package]]
        name = "django"
        version = "5.2.8"

        [[package]]
        name = "requests"
        version = "2.32.5"
        """

        with patch(
            "repositories.services.dependency_service."
            "GitHubService.download_dependency_file",
            return_value=lock_content,
        ):
            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        self.assertEqual(len(saved), 2)

        django = next(
            item for item in saved
            if item.package_name == "django"
        )

        self.assertEqual(django.resolved_version, "5.2.8")
        self.assertEqual(django.declared_version, "")
        self.assertEqual(django.dependency_group, "unknown")

    def test_uv_lock_updates_existing_resolved_version(self):

        self.dependency_file.file_type = "uv.lock"
        self.dependency_file.name = "uv.lock"
        self.dependency_file.path = "uv.lock"
        self.dependency_file.save()

        dependency = Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            resolved_version="5.2.7",
            declared_version="",
            dependency_group="unknown",
        )

        lock_content = """
        version = 1

        [[package]]
        name = "django"
        version = "5.2.8"
        """

        with patch(
            "repositories.services.dependency_service."
            "GitHubService.download_dependency_file",
            return_value=lock_content,
        ):
            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        dependency.refresh_from_db()

        self.assertEqual(len(saved), 1)
        self.assertEqual(dependency.resolved_version, "5.2.8")
        self.assertEqual(dependency.declared_version, "")


    def test_uv_lock_preserves_multiple_environment_specific_versions(self):

        self.dependency_file.file_type = "uv.lock"
        self.dependency_file.name = "uv.lock"
        self.dependency_file.path = "uv.lock"
        self.dependency_file.save()

        lock_content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }

        [package.dev-dependencies]
        dev = [
            { name = "click" }
        ]

        [[package]]
        name = "click"
        version = "8.4.2"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["python_full_version == '3.12.*'"]

        [[package]]
        name = "click"
        version = "8.5.0"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["python_full_version >= '3.13'"]
        """

        with patch(
            "repositories.services.dependency_service."
            "GitHubService.download_dependency_file",
            return_value=lock_content,
        ):
            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        self.assertEqual(len(saved), 2)

        versions = {
            dependency.resolved_version
            for dependency in saved
        }

        self.assertEqual(versions, {"8.4.2", "8.5.0"})

        self.assertTrue(
            all(
                dependency.dependency_group == "development:dev"
                for dependency in saved
            )
        )

        applicability = {
            dependency.resolved_version: dependency.is_applicable
            for dependency in saved
        }

        self.assertEqual(
            applicability,
            {
                "8.4.2": True,
                "8.5.0": False,
            },
        )


    def test_repeated_uv_lock_import_does_not_duplicate_versions(self):

        self.dependency_file.file_type = "uv.lock"
        self.dependency_file.name = "uv.lock"
        self.dependency_file.path = "uv.lock"
        self.dependency_file.save()

        lock_content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }

        [package.dev-dependencies]
        dev = [
            { name = "click" }
        ]

        [[package]]
        name = "click"
        version = "8.4.2"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["python_full_version == '3.12.*'"]

        [[package]]
        name = "click"
        version = "8.5.0"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["python_full_version >= '3.13'"]
        """

        with patch(
            "repositories.services.dependency_service."
            "GitHubService.download_dependency_file",
            return_value=lock_content,
        ):
            first_import = DependencyService.parse_and_save(
                self.dependency_file
            )

            second_import = DependencyService.parse_and_save(
                self.dependency_file
            )

        self.assertEqual(len(first_import), 2)
        self.assertEqual(len(second_import), 2)

        self.assertEqual(
            Dependency.objects.filter(
                dependency_file=self.dependency_file
            ).count(),
            2,
        )

        self.assertEqual(
            set(
                Dependency.objects.filter(
                    dependency_file=self.dependency_file
                ).values_list("resolved_version", flat=True)
            ),
            {"8.4.2", "8.5.0"},
        )

    def test_saves_declared_exact_version(self):
 
        self.dependency_file.file_type = "requirements.txt"
        self.dependency_file.name = "requirements.txt"
        self.dependency_file.path = "requirements.txt"
        self.dependency_file.save()
        
        self.dependency_file.download_url = (
            "https://example.com/requirements.txt"
        )

        with patch(
            "repositories.services.dependency_service.GitHubService.download_dependency_file",
            return_value="Django==4.2.10",
        ):

            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].declared_version, "4.2.10")
        self.assertEqual(saved[0].resolved_version, "")

    def test_clears_declared_version_when_pin_removed(self):
        
        self.dependency_file.file_type = "requirements.txt"
        self.dependency_file.name = "requirements.txt"
        self.dependency_file.path = "requirements.txt"
        self.dependency_file.save()

        self.dependency_file.download_url = (
            "https://example.com/requirements.txt"
        )

        with patch(
            "repositories.services.dependency_service.GitHubService.download_dependency_file",
            return_value="Django==4.2.10",
        ):

            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        dependency = saved[0]

        with patch(
            "repositories.services.dependency_service.GitHubService.download_dependency_file",
            return_value="Django>=4.2,<5.0",
        ):

            saved = DependencyService.parse_and_save(
                self.dependency_file
            )

        dependency.refresh_from_db()

        self.assertEqual(dependency.declared_version, "")
        self.assertEqual(dependency.resolved_version, "")


    def setUp(self):

        self.repository = Repository.objects.create(
            github_id=987654321,
            name="sample-project",
            full_name="example/sample-project",
            owner="example",
            github_url="https://github.com/example/sample-project",
            clone_url="https://github.com/example/sample-project.git",
        )

        self.dependency_file = DependencyFile.objects.create(
            repository=self.repository,
            name="pyproject.toml",
            path="pyproject.toml",
            file_type="pyproject.toml",
            download_url="https://example.com/pyproject.toml",
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_creates_new_dependencies(self, mock_download):

        mock_download.return_value = """
        [project]
        dependencies = ["django>=5.2", "requests>=2.31"]
        """

        result = DependencyService.parse_and_save(
            self.dependency_file
        )

        self.assertEqual(len(result), 2)
        self.assertEqual(
            Dependency.objects.filter(
                dependency_file=self.dependency_file
            ).count(),
            2,
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_updates_existing_constraint(self, mock_download):

        Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            version_specifier=">=5.1",
            dependency_group="runtime",
        )

        mock_download.return_value = """
        [project]
        dependencies = ["django>=5.2"]
        """

        DependencyService.parse_and_save(self.dependency_file)

        dependency = Dependency.objects.get(
            dependency_file=self.dependency_file,
            package_name="django",
        )

        self.assertEqual(
            dependency.version_specifier,
            ">=5.2",
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_removes_stale_dependencies(self, mock_download):

        Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            dependency_group="runtime",
        )

        Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="requests",
            dependency_group="runtime",
        )

        mock_download.return_value = """
        [project]
        dependencies = ["django>=5.2"]
        """

        DependencyService.parse_and_save(self.dependency_file)

        self.assertTrue(
            Dependency.objects.filter(
                dependency_file=self.dependency_file,
                package_name="django",
            ).exists()
        )

        self.assertFalse(
            Dependency.objects.filter(
                dependency_file=self.dependency_file,
                package_name="requests",
            ).exists()
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_repeated_import_does_not_create_duplicates(self, mock_download):

        mock_download.return_value = """
        [project]
        dependencies = ["django>=5.2"]
        """

        DependencyService.parse_and_save(self.dependency_file)
        DependencyService.parse_and_save(self.dependency_file)

        self.assertEqual(
            Dependency.objects.filter(
                dependency_file=self.dependency_file
            ).count(),
            1,
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_same_package_in_different_groups_is_preserved(
        self,
        mock_download,
    ):

        mock_download.return_value = """
        [project]
        dependencies = ["requests>=2.31"]

        [project.optional-dependencies]
        dev = ["requests>=2.32"]
        """

        result = DependencyService.parse_and_save(
            self.dependency_file
        )

        self.assertEqual(len(result), 2)

        self.assertEqual(
            Dependency.objects.filter(
                dependency_file=self.dependency_file,
                package_name="requests",
            ).count(),
            2,
        )

    @patch(
        "repositories.services.dependency_service."
        "GitHubService.download_dependency_file"
    )
    def test_malformed_declaration_preserves_existing_records(
        self,
        mock_download,
    ):

        existing = Dependency.objects.create(
            dependency_file=self.dependency_file,
            package_name="django",
            version_specifier=">=5.1",
            dependency_group="runtime",
        )

        mock_download.return_value = """
        [project]
        dependencies = ["django>=5.2", "invalid requirement !!!"]
        """

        with self.assertRaises(ValueError):
            DependencyService.parse_and_save(self.dependency_file)

        existing.refresh_from_db()

        self.assertEqual(existing.version_specifier, ">=5.1")
        self.assertEqual(
            Dependency.objects.filter(
                dependency_file=self.dependency_file
            ).count(),
            1,
        )
