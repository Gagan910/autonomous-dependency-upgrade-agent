
import hashlib
from django.db import transaction
from django.utils import timezone

from repositories.models import ConstraintChangeApproval, Repository


class ConstraintApprovalService:

    @staticmethod
    def calculate_content_hash(content):
        if not isinstance(content, str):
            raise ValueError("File content must be a string.")

        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    @staticmethod
    @transaction.atomic
    def save_proposals(
        repository_id,
        proposals,
        source_content,
        analysis_run_id,
    ):
        try:
            repository = Repository.objects.get(id=repository_id)
        except Repository.DoesNotExist:
            raise ValueError("Repository not found.")

        from repositories.models import DependencyAnalysisRun

        try:
            analysis_run = DependencyAnalysisRun.objects.get(
                id=analysis_run_id,
                repository=repository,
            )
        except DependencyAnalysisRun.DoesNotExist:
            raise ValueError("Analysis run not found.")

        if not isinstance(source_content, (str, dict)):
            raise ValueError(
                "Source content must be a string or a file-content mapping."
            )

        saved_records = []

        for item in proposals:
            proposal = item.get("proposal", {})

            package_name = item.get("package")
            proposed_version = item.get("version")

            current_constraint = (
                proposal.get("current_constraint") or ""
            )

            proposed_constraint = proposal.get(
                "proposed_constraint"
            )

            if not all([
                package_name,
                proposed_version,
                proposed_constraint,
            ]):
                continue

            dependency_file_id = item.get("dependency_file_id")

            if isinstance(source_content, dict):
                file_content = source_content.get(
                    dependency_file_id
                )

                if not isinstance(file_content, str):
                    raise ValueError(
                        f"Source content not found for dependency file "
                        f"{dependency_file_id}."
                    )
            else:
                file_content = source_content

            source_content_hash = (
                ConstraintApprovalService.calculate_content_hash(
                    file_content
                )
            )

            approval, created = (
                ConstraintChangeApproval.objects.get_or_create(
                    analysis_run=analysis_run,
                    repository=repository,
                    package_name=package_name,
                    current_constraint=current_constraint,
                    proposed_constraint=proposed_constraint,
                    defaults={
                        "proposed_version": proposed_version,
                        "source_content_hash": source_content_hash,
                        "status": "pending",
                    },
                )
            )

            saved_records.append(approval)

        return saved_records

    @staticmethod
    @transaction.atomic
    def review_proposal(
        approval_id,
        repository_id,
        decision,
        reviewed_by="",
        review_comment="",
    ):
        if decision not in {"approved", "rejected"}:
            raise ValueError(
                "Decision must be either approved or rejected."
            )

        try:
            approval = ConstraintChangeApproval.objects.select_for_update().get(
                id=approval_id,
                repository_id=repository_id,
            )
        except ConstraintChangeApproval.DoesNotExist:
            raise ValueError("Constraint change approval not found.")

        if approval.status != "pending":
            raise ValueError(
                "This proposal has already been reviewed."
            )

        approval.status = decision
        approval.reviewed_by = reviewed_by
        approval.review_comment = review_comment
        approval.reviewed_at = timezone.now()

        approval.save(
            update_fields=[
                "status",
                "reviewed_by",
                "review_comment",
                "reviewed_at",
                "updated_at",
            ]
        )

        return approval

    @staticmethod
    def verify_approved_proposal(
        repository_id,
        package_name,
        current_constraint,
        proposed_version,
        source_content,
    ):
        if not package_name or not proposed_version:
            raise ValueError(
                "Package name and proposed version are required."
            )

        proposed_constraint = f"=={proposed_version}"

        try:
            approval = ConstraintChangeApproval.objects.get(
                repository_id=repository_id,
                package_name__iexact=package_name,
                current_constraint=current_constraint or "",
                proposed_constraint=proposed_constraint,
                proposed_version=proposed_version,
            )
        except ConstraintChangeApproval.DoesNotExist:
            raise ValueError(
                "No matching approved constraint change was found."
            )
        except ConstraintChangeApproval.MultipleObjectsReturned:
            raise ValueError(
                "Multiple matching approval records were found."
            )

        if approval.status != "approved":
            raise ValueError(
                "Constraint change has not been approved."
            )
        current_hash = (
            ConstraintApprovalService.calculate_content_hash(
                source_content
            )
        )

        if not approval.source_content_hash:
            raise ValueError(
                "Approval does not contain a source file hash."
            )

        if approval.source_content_hash != current_hash:
            raise ValueError(
                "Dependency file changed after approval."
            )

        return approval

