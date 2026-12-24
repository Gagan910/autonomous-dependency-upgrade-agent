
from django.db import transaction
from django.utils import timezone

from repositories.models import ConstraintChangeApproval, Repository


class ConstraintApprovalService:

    @staticmethod
    @transaction.atomic
    def save_proposals(repository_id, proposals):
        try:
            repository = Repository.objects.get(id=repository_id)
        except Repository.DoesNotExist:
            raise ValueError("Repository not found.")

        saved_records = []

        for item in proposals:
            proposal = item.get("proposal", {})

            package_name = item.get("package")
            proposed_version = item.get("version")
            current_constraint = proposal.get("current_constraint") or ""
            proposed_constraint = proposal.get("proposed_constraint")

            if not all([
                package_name,
                proposed_version,
                proposed_constraint,
            ]):
                continue

            approval, created = ConstraintChangeApproval.objects.get_or_create(
                repository=repository,
                package_name=package_name,
                current_constraint=current_constraint,
                proposed_constraint=proposed_constraint,
                defaults={
                    "proposed_version": proposed_version,
                    "status": "pending",
                },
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
