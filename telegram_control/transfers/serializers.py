from rest_framework import serializers

from accounts.serializers import TelegramAccountSerializer
from accounts.models import TelegramAccount
from .models import ChannelSource, ChannelTarget, TransferJob, TransferResult


class ChannelSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelSource
        fields = [
            "id",
            "name",
            "input_identifier",
            "last_exported_at",
            "total_members",
            "notes",
            "created_at",
        ]


class ChannelTargetSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelTarget
        fields = [
            "id",
            "name",
            "input_identifier",
            "description",
            "is_active",
            "created_at",
        ]


class TransferResultSerializer(serializers.ModelSerializer):
    telegram_account = TelegramAccountSerializer(read_only=True)

    class Meta:
        model = TransferResult
        fields = [
            "id",
            "telegram_account",
            "member_id",
            "member_username",
            "status",
            "detail",
            "created_at",
        ]


class TransferJobSerializer(serializers.ModelSerializer):
    telegram_accounts = serializers.PrimaryKeyRelatedField(
        queryset=TelegramAccount.objects.all(), many=True
    )
    target_channels = serializers.PrimaryKeyRelatedField(
        queryset=ChannelTarget.objects.all(), many=True, required=False
    )
    source_channel = serializers.PrimaryKeyRelatedField(
        queryset=ChannelSource.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = TransferJob
        fields = [
            "id",
            "name",
            "job_type",
            "status",
            "telegram_accounts",
            "source_channel",
            "target_channels",
            "csv_file",
            "total_members",
            "processed_count",
            "success_count",
            "failure_count",
            "last_error",
            "started_at",
            "finished_at",
            "wait_until",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "total_members",
            "processed_count",
            "success_count",
            "failure_count",
            "last_error",
            "started_at",
            "finished_at",
            "wait_until",
            "metadata",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        telegram_accounts = validated_data.pop("telegram_accounts", [])
        target_channels = validated_data.pop("target_channels", [])
        job = super().create(validated_data)
        if telegram_accounts:
            job.telegram_accounts.set(telegram_accounts)
        if target_channels:
            job.target_channels.set(target_channels)
        return job

    def update(self, instance, validated_data):
        telegram_accounts = validated_data.pop("telegram_accounts", None)
        target_channels = validated_data.pop("target_channels", None)
        job = super().update(instance, validated_data)
        if telegram_accounts is not None:
            job.telegram_accounts.set(telegram_accounts)
        if target_channels is not None:
            job.target_channels.set(target_channels)
        return job

