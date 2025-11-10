from django.conf import settings
from django.db import models

from accounts.models import TelegramAccount


class ChannelSource(models.Model):
    name = models.CharField(max_length=150)
    input_identifier = models.CharField(
        max_length=255,
        unique=True,
        help_text="Channel username, invite link, or numeric ID used for exporting.",
    )
    last_exported_at = models.DateTimeField(blank=True, null=True)
    total_members = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ChannelTarget(models.Model):
    name = models.CharField(max_length=150)
    input_identifier = models.CharField(
        max_length=255,
        unique=True,
        help_text="Target group/channel identifier used for invites.",
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class TransferJob(models.Model):
    class JobType(models.TextChoices):
        EXPORT = "export", "Export members"
        INVITE = "invite", "Invite members"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        WAITING = "waiting", "Waiting (Flood wait)"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    job_type = models.CharField(max_length=10, choices=JobType.choices)
    name = models.CharField(max_length=200, help_text="Administrative label for this job.")
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="created_transfer_jobs",
    )
    telegram_accounts = models.ManyToManyField(
        TelegramAccount,
        related_name="transfer_jobs",
        blank=True,
        help_text="Accounts used for this job (round-robin when inviting).",
    )
    source_channel = models.ForeignKey(
        ChannelSource,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="jobs",
    )
    target_channels = models.ManyToManyField(
        ChannelTarget,
        blank=True,
        related_name="jobs",
    )
    csv_file = models.FileField(
        upload_to="exports/",
        blank=True,
        null=True,
        help_text="Optional CSV members file when importing from external source.",
    )
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
    )
    total_members = models.PositiveIntegerField(default=0)
    processed_count = models.PositiveIntegerField(default=0)
    success_count = models.PositiveIntegerField(default=0)
    failure_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    wait_until = models.DateTimeField(blank=True, null=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_job_type_display()})"


class TransferResult(models.Model):
    job = models.ForeignKey(
        TransferJob, related_name="results", on_delete=models.CASCADE
    )
    telegram_account = models.ForeignKey(
        TelegramAccount, on_delete=models.CASCADE, related_name="results"
    )
    member_id = models.BigIntegerField()
    member_username = models.CharField(max_length=150, blank=True)
    status = models.CharField(max_length=20)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["job", "telegram_account"]),
            models.Index(fields=["member_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.member_username or self.member_id} -> {self.status}"

# Create your models here.
