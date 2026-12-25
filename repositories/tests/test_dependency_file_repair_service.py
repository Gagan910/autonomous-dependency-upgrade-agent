
from django.test import TestCase

from repositories.models import Repository, ConstraintChangeApproval
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)
from repositories.services.dependency_file_repair_service import (
    DependencyFileRepairService,
)


class DependencyFileRepairServiceTests(TestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654322,
            name="repair-test-repo",
            full_name="test-owner/repair-test-repo",
            owner="test-owner",
            github_url="https://github.com/test-owner/repair-test-repo",
            clone_url="https://github.com/test-owner/repair-test-repo.git",
        )

        self.service = DependencyFileRepairService()

    def create_approved_proposal(
        self,
        package_name,
        current_constraint,
        proposed_version,
        source_content,
    ):
        source_hash = ConstraintApprovalService.calculate_content_hash(
            source_content
        )

        return ConstraintChangeApproval.objects.create(
            repository=self.repository,
            package_name=package_name,
            current_constraint=current_constraint,
            proposed_constraint=f"=={proposed_version}",
            proposed_version=proposed_version,
            source_content_hash=source_hash,
            status="approved",
        )

    def test_updates_exact_package_version(self):
        content = "requests==2.31.0\nDjango==5.2.0\n"

        self.create_approved_proposal(
            "requests", "==2.31.0", "2.32.5", content
        )

        result = self.service.update_requirements_file(
            content=content,
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
        )

        self.assertEqual(
            result["updated_content"],
            "requests==2.32.5\nDjango==5.2.0\n",
        )
        self.assertFalse(result["repository_modified"])

    def test_preserves_comments_and_environment_markers(self):
        content = (
            "requests>=2.31.0; python_version >= '3.10' "
            "# HTTP library\n"
        )

        self.create_approved_proposal(
            "requests", ">=2.31.0", "2.32.5", content
        )

        result = self.service.update_requirements_file(
            content=content,
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
        )

        self.assertEqual(
            result["updated_content"],
            "requests==2.32.5; python_version >= '3.10' "
            "# HTTP library\n",
        )

    def test_matches_package_names_canonically(self):
        content = "scikit_learn==1.4.0\n"

        self.create_approved_proposal(
            "scikit_learn", "==1.4.0", "1.5.2", content
        )

        result = self.service.update_requirements_file(
            content=content,
            package_name="scikit-learn",
            proposed_version="1.5.2",
            repository_id=self.repository.id,
        )

        self.assertIn(
            "scikit_learn==1.5.2",
            result["updated_content"],
        )

    def test_rejects_duplicate_package_declarations(self):
        content = "requests==2.31.0\nrequests>=2.30.0\n"

        with self.assertRaises(ValueError):
            self.service.update_requirements_file(
                content=content,
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )

    def test_rejects_missing_package(self):
        with self.assertRaises(ValueError):
            self.service.update_requirements_file(
                content="Django==5.2.0\n",
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )

    def test_rejects_invalid_version(self):
        with self.assertRaises(ValueError):
            self.service.update_requirements_file(
                content="requests==2.31.0\n",
                package_name="requests",
                proposed_version="invalid",
                repository_id=self.repository.id,
            )

    def test_rejects_direct_url_requirement(self):
        content = "requests @ https://example.com/requests.whl\n"

        with self.assertRaises(ValueError):
            self.service.update_requirements_file(
                content=content,
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )

    def test_preserves_extras(self):
        content = "requests[security]>=2.31.0\n"

        self.create_approved_proposal(
            "requests", ">=2.31.0", "2.32.5", content
        )

        result = self.service.update_requirements_file(
            content=content,
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
        )

        self.assertEqual(
            result["updated_content"],
            "requests[security]==2.32.5\n",
        )

    def test_preserves_crlf_line_endings(self):
        content = "requests==2.31.0\r\nDjango==5.2.0\r\n"

        self.create_approved_proposal(
            "requests", "==2.31.0", "2.32.5", content
        )

        result = self.service.update_requirements_file(
            content=content,
            package_name="requests",
            proposed_version="2.32.5",
            repository_id=self.repository.id,
        )

        self.assertEqual(
            result["updated_content"],
            "requests==2.32.5\r\nDjango==5.2.0\r\n",
        )

    def test_rejects_invalid_requirement_lines(self):
        content = "requests==2.31.0\nthis is not valid\n"

        with self.assertRaises(ValueError):
            self.service.update_requirements_file(
                content=content,
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )

    def test_rejects_unapproved_proposal(self):
        with self.assertRaisesMessage(
            ValueError,
            "No matching approved constraint change was found.",
        ):
            self.service.update_requirements_file(
                content="requests==2.31.0\n",
                package_name="requests",
                proposed_version="2.32.5",
                repository_id=self.repository.id,
            )
