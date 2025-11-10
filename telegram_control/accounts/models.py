from django.db import models
from django.utils import timezone


class TelegramAccount(models.Model):
    """
    Represents a human Telegram account whose credentials are stored for automated exports/invites.
    """

    class Status(models.TextChoices):
        NEW = "new", "New"
        CODE_REQUIRED = "code_required", "Awaiting Code"
        PASSWORD_REQUIRED = "password_required", "Password Required"
        READY = "ready", "Ready"
        WAITING = "waiting", "Flood Wait"
        ERROR = "error", "Error"

    name = models.CharField(max_length=100, help_text="Friendly name for this account")
    api_id = models.PositiveIntegerField()
    api_hash = models.CharField(max_length=128)
    phone_number = models.CharField(max_length=32, unique=True)
    session_file = models.FileField(
        upload_to="sessions/",
        blank=True,
        null=True,
        help_text="Telethon session file stored after successful authentication.",
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    invites_per_hour = models.PositiveIntegerField(
        default=100, help_text="Soft limit for number of invites per hour."
    )
    long_wait_threshold = models.PositiveIntegerField(
        default=600,
        help_text="Seconds threshold that marks a wait as 'long' when flood wait happens.",
    )

    status = models.CharField(
        max_length=32, choices=Status.choices, default=Status.NEW
    )
    phone_code_hash = models.CharField(max_length=255, blank=True)
    wait_until = models.DateTimeField(blank=True, null=True)
    flood_wait_seconds = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    last_used_at = models.DateTimeField(blank=True, null=True)
    last_login_at = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.phone_number})"

    def mark_used(self) -> None:
        now = timezone.now()
        self.last_used_at = now
        self.last_login_at = now
        self.save(update_fields=["last_used_at", "last_login_at"])

    @property
    def wait_seconds_remaining(self) -> int:
        if not self.wait_until:
            return 0
        delta = (self.wait_until - timezone.now()).total_seconds()
        return int(max(delta, 0))

    def clear_wait(self) -> None:
        self.wait_until = None
        self.flood_wait_seconds = 0

# Create your models here.
