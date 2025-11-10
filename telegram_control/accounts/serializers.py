from rest_framework import serializers

from .models import TelegramAccount


class TelegramAccountSerializer(serializers.ModelSerializer):
    wait_seconds = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()

    class Meta:
        model = TelegramAccount
        fields = [
            "id",
            "name",
            "api_id",
            "api_hash",
            "phone_number",
            "description",
            "is_active",
            "invites_per_hour",
            "long_wait_threshold",
            "status",
            "status_display",
            "wait_until",
            "flood_wait_seconds",
            "wait_seconds",
            "last_error",
            "session_file",
            "last_used_at",
            "last_login_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "status_display",
            "wait_until",
            "flood_wait_seconds",
            "wait_seconds",
            "last_error",
            "session_file",
            "last_used_at",
            "last_login_at",
            "created_at",
            "updated_at",
        ]

    def get_wait_seconds(self, obj: TelegramAccount) -> int:
        return obj.wait_seconds_remaining

    def get_status_display(self, obj: TelegramAccount) -> str:
        return obj.get_status_display()
