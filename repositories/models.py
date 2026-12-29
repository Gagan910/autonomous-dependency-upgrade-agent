
import uuid

from django.db import models
from django.utils import timezone


class Repository(models.Model):

    # GitHub's unique repository identifier
    github_id = models.BigIntegerField(unique=True)

    # Basic repository information
    name = models.CharField(max_length=255)
    full_name = models.CharField(max_length=255, unique=True)
    owner = models.CharField(max_length=255)

    # Repository URLs
    github_url = models.URLField(max_length=500, unique=True)
    clone_url = models.URLField(max_length=500)

    # Repository metadata
    description = models.TextField(blank=True, default="")
    primary_language = models.CharField(
        max_length=100,
        blank=True,
        default=""
    )
    default_branch = models.CharField(
        max_length=255,
        default="main"
    )

    # Repository status
    is_private = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    # GitHub statistics
    stars = models.PositiveIntegerField(default=0)
    forks = models.PositiveIntegerField(default=0)
    open_issues = models.PositiveIntegerField(default=0)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.full_name


class DependencyAnalysisRun(models.Model):

    STATUS_CHOICES = [
        ("running", "Running"),
        ("waiting_for_approval", "Waiting for Approval"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="analysis_runs",
    )

    thread_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="running",
    )

    error_message = models.TextField(
        blank=True,
        default="",
    )

    started_at = models.DateTimeField(auto_now_add=True)

    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    processing_token = models.UUIDField(
        null=True,
        blank=True,
    )

    lease_expires_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    attempt_count = models.PositiveIntegerField(
        default=0,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.repository.full_name} - "
            f"{self.thread_id} - {self.status}"
        )


class DependencyFile(models.Model):

    FILE_TYPE_CHOICES = [
        ("requirements.txt", "Requirements"),
        ("pyproject.toml", "PyProject"),
        ("Pipfile", "Pipfile"),
        ("poetry.lock", "Poetry Lock"),
    ]

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="dependency_files",
    )

    name = models.CharField(max_length=255)

    path = models.CharField(max_length=1000)

    file_type = models.CharField(
        max_length=50,
        choices=FILE_TYPE_CHOICES,
    )

    download_url = models.URLField(max_length=1000)

    size = models.PositiveBigIntegerField(default=0)

    content_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
    )

    last_scanned_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "path"],
                name="unique_dependency_file_per_repository",
            )
        ]

    def __str__(self):
        return f"{self.repository.full_name} - {self.path}"



class Dependency(models.Model):

    dependency_file = models.ForeignKey(
        DependencyFile,
        on_delete=models.CASCADE,
        related_name="dependencies",
    )

    package_name = models.CharField(max_length=255)

    version_specifier = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    declared_version = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    resolved_version = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    extras = models.JSONField(default=list, blank=True)

    marker = models.CharField(
        max_length=500,
        blank=True,
        default="",
    )

    resolution_markers = models.JSONField(
        default=list,
        blank=True,
    )

    lock_source = models.JSONField(
        default=dict,
        blank=True,
    )

    is_applicable = models.BooleanField(default=True)

    dependency_group = models.CharField(
        max_length=100,
        default="runtime",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["package_name"]

    def __str__(self):
        return f"{self.package_name} {self.version_specifier}"



class Vulnerability(models.Model):

    osv_id = models.CharField(
        max_length=100,
        unique=True,
    )

    summary = models.TextField(blank=True, default="")

    details = models.TextField(blank=True, default="")

    aliases = models.JSONField(default=list, blank=True)

    severity = models.CharField(
        max_length=50,
        blank=True,
        default="",
    )

    cvss_score = models.TextField(
        blank=True,
        default="",
    )

    published_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    modified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    references = models.JSONField(default=list, blank=True)

    affected_ranges = models.JSONField(default=list, blank=True)

    source = models.CharField(
        max_length=50,
        default="OSV",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-modified_at"]

    def __str__(self):
        return self.osv_id



class DependencyVulnerability(models.Model):

    dependency = models.ForeignKey(
        Dependency,
        on_delete=models.CASCADE,
        related_name="vulnerability_links",
    )

    vulnerability = models.ForeignKey(
        Vulnerability,
        on_delete=models.CASCADE,
        related_name="dependency_links",
    )

    # Exact version found during dependency analysis
    detected_version = models.CharField(max_length=100)

    # First known safe version, when provided by OSV
    fixed_version = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    # Preserve the OSV affected-range evidence
    affected_ranges = models.JSONField(
        default=list,
        blank=True,
    )

    is_resolved = models.BooleanField(default=False)

    first_detected_at = models.DateTimeField(auto_now_add=True)
    last_detected_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_detected_at"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "dependency",
                    "vulnerability",
                    "detected_version",
                ],
                name="unique_dependency_vulnerability_version",
            )
        ]

    def __str__(self):
        return (
            f"{self.dependency.package_name} "
            f"{self.detected_version} - {self.vulnerability.osv_id}"
        )

class ConstraintChangeApproval(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="constraint_change_approvals",
    )

    analysis_run = models.ForeignKey(
        DependencyAnalysisRun,
        on_delete=models.CASCADE,
        related_name="constraint_approvals",
        null=True,
        blank=True,
    )

    package_name = models.CharField(max_length=255)

    current_constraint = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    proposed_constraint = models.CharField(max_length=255)

    proposed_version = models.CharField(max_length=100)

    source_content_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    reviewed_by = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    review_comment = models.TextField(
        blank=True,
        default="",
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "analysis_run",
                    "repository",
                    "package_name",
                    "current_constraint",
                    "proposed_constraint",
                ],
                name="unique_constraint_change_approval",
            )
        ]

    def __str__(self):
        return (
            f"{self.repository.full_name} - "
            f"{self.package_name}: {self.status}"
        )


class DependencyAnalysisOutboxEvent(models.Model):
    EVENT_TYPE_CHOICES = [
        ("dependency_analysis.requested", "Dependency Analysis Requested"),
    ]

    analysis_run = models.ForeignKey(
        DependencyAnalysisRun,
        on_delete=models.CASCADE,
        related_name="outbox_events",
    )

    event_type = models.CharField(
        max_length=100,
        choices=EVENT_TYPE_CHOICES,
    )

    payload = models.JSONField(default=dict)

    attempts = models.PositiveIntegerField(default=0)

    last_error = models.TextField(blank=True, default="")

    available_at = models.DateTimeField(default=timezone.now)

    published_at = models.DateTimeField(null=True, blank=True)

    # Prevent multiple publishers from claiming the same event.
    claim_token = models.UUIDField(null=True, blank=True)

    locked_until = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["analysis_run", "event_type"],
                name="unique_analysis_outbox_event",
            ),
        ]
        indexes = [
            models.Index(
                fields=["published_at", "available_at"],
                name="outbox_pending_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.event_type} - "
            f"Analysis Run {self.analysis_run_id}"
        )

class UpgradeEvaluation(models.Model):

    OUTCOME_CHOICES = [
        ("success", "Success"),
        ("failure", "Failure"),
    ]

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="upgrade_evaluations",
    )

    analysis_run = models.ForeignKey(
        "DependencyAnalysisRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="upgrade_evaluations",
    )

    approval = models.ForeignKey(
        "ConstraintChangeApproval",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="upgrade_evaluations",
    )

    package_name = models.CharField(max_length=255)

    proposed_version = models.CharField(max_length=100)

    outcome = models.CharField(
        max_length=20,
        choices=OUTCOME_CHOICES,
    )

    stage = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    duration_ms = models.PositiveBigIntegerField(default=0)

    error_message = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["repository", "created_at"],
                name="upgrade_eval_repo_date_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.package_name} {self.proposed_version} "
            f"- {self.outcome}"
        )
