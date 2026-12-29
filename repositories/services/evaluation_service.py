from django.db.models import Avg, Count, Q

from repositories.models import UpgradeEvaluation


class EvaluationService:

    @staticmethod
    def record_validation(
        repository_id,
        analysis_run_id,
        approval_id,
        package_name,
        proposed_version,
        success,
        stage,
        duration_ms,
        error_message="",
    ):
        return UpgradeEvaluation.objects.create(
            repository_id=repository_id,
            analysis_run_id=analysis_run_id,
            approval_id=approval_id,
            package_name=package_name,
            proposed_version=proposed_version,
            outcome="success" if success else "failure",
            stage=stage or "",
            duration_ms=max(0, duration_ms),
            error_message=error_message or "",
        )

    @staticmethod
    def get_metrics(repository_id=None):
        records = UpgradeEvaluation.objects.all()

        if repository_id is not None:
            records = records.filter(
                repository_id=repository_id
            )

        summary = records.aggregate(
            total=Count("id"),
            successful=Count(
                "id",
                filter=Q(outcome="success"),
            ),
            failed=Count(
                "id",
                filter=Q(outcome="failure"),
            ),
            average_duration_ms=Avg("duration_ms"),
        )

        total = summary["total"] or 0
        successful = summary["successful"] or 0
        failed = summary["failed"] or 0

        return {
            "total_validations": total,
            "successful_validations": successful,
            "failed_validations": failed,
            "success_rate": round(
                successful / total * 100, 2
            ) if total else 0.0,
            "failure_rate": round(
                failed / total * 100, 2
            ) if total else 0.0,
            "average_duration_ms": round(
                summary["average_duration_ms"] or 0, 2
            ),
        }