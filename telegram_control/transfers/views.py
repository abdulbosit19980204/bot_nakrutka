from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import ChannelSource, ChannelTarget, TransferJob, TransferResult
from .serializers import (
    ChannelSourceSerializer,
    ChannelTargetSerializer,
    TransferJobSerializer,
    TransferResultSerializer,
)
from .tasks import enqueue_export_job, enqueue_invite_job, resume_transfer_job


class ChannelSourceViewSet(viewsets.ModelViewSet):
    queryset = ChannelSource.objects.all()
    serializer_class = ChannelSourceSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ["name", "input_identifier"]
    ordering_fields = ["name", "created_at", "last_exported_at", "total_members"]
    ordering = ["name"]


class ChannelTargetViewSet(viewsets.ModelViewSet):
    queryset = ChannelTarget.objects.all()
    serializer_class = ChannelTargetSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ["name", "input_identifier"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]


class TransferJobViewSet(viewsets.ModelViewSet):
    queryset = TransferJob.objects.prefetch_related(
        "telegram_accounts", "target_channels"
    ).select_related("source_channel")
    serializer_class = TransferJobSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["job_type", "status"]
    search_fields = ["name", "last_error"]
    ordering_fields = ["created_at", "started_at", "finished_at", "status"]
    ordering = ["-created_at"]

    def perform_create(self, serializer):
        job = serializer.save(creator=self.request.user)
        self._enqueue(job)

    def perform_update(self, serializer):
        job = serializer.save()
        if self.request.data.get("restart"):
            self._enqueue(job)

    def _enqueue(self, job: TransferJob) -> None:
        if job.job_type == TransferJob.JobType.EXPORT:
            enqueue_export_job.delay(job.id)
        elif job.job_type == TransferJob.JobType.INVITE:
            enqueue_invite_job.delay(job.id)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        job = self.get_object()
        job.status = TransferJob.Status.CANCELLED
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at"])
        return Response({"status": "cancelled"})

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        job = self.get_object()
        resume_transfer_job.delay(job.id)
        return Response({"status": "resuming"})

    @action(detail=True, methods=["get"])
    def results(self, request, pk=None):
        job = self.get_object()
        queryset = job.results.select_related("telegram_account").all()
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = TransferResultSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = TransferResultSerializer(queryset, many=True)
        return Response(serializer.data)
