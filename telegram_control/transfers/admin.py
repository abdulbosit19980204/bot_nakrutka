from django.contrib import admin

from .models import ChannelSource, ChannelTarget, TransferJob, TransferResult


@admin.register(ChannelSource)
class ChannelSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "input_identifier", "total_members", "last_exported_at")
    search_fields = ("name", "input_identifier")
    ordering = ("name",)


@admin.register(ChannelTarget)
class ChannelTargetAdmin(admin.ModelAdmin):
    list_display = ("name", "input_identifier", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "input_identifier")


class TransferResultInline(admin.TabularInline):
    model = TransferResult
    extra = 0
    readonly_fields = ("telegram_account", "member_id", "member_username", "status", "detail", "created_at")


@admin.register(TransferJob)
class TransferJobAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "job_type",
        "status",
        "total_members",
        "processed_count",
        "success_count",
        "failure_count",
        "started_at",
        "finished_at",
    )
    list_filter = ("job_type", "status")
    search_fields = ("name", "last_error")
    filter_horizontal = ("telegram_accounts", "target_channels")
    inlines = [TransferResultInline]
    readonly_fields = ("created_at", "updated_at", "started_at", "finished_at", "wait_until")


@admin.register(TransferResult)
class TransferResultAdmin(admin.ModelAdmin):
    list_display = ("job", "telegram_account", "member_username", "member_id", "status", "created_at")
    search_fields = ("member_username", "member_id", "detail")
    list_filter = ("status", "telegram_account")
