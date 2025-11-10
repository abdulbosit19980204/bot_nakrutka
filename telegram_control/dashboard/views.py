import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import TelegramAccount
from telegram_control.celery import debug_task
from kombu.exceptions import OperationalError as KombuOperationalError
from transfers.models import TransferJob, TransferResult
from transfers.tasks import (
    enqueue_export_job,
    enqueue_invite_job,
    process_export_job,
    process_invite_job,
    resume_transfer_job,
)

logger = logging.getLogger(__name__)


@method_decorator(ensure_csrf_cookie, name="dispatch")
@method_decorator(login_required, name="dispatch")
class DashboardView(TemplateView):
    template_name = "dashboard/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        jobs_qs = (
            TransferJob.objects.select_related("source_channel")
            .prefetch_related("target_channels", "telegram_accounts")
            .order_by("-created_at")
        )
        context["jobs"] = jobs_qs[:10]
        context["export_jobs"] = jobs_qs.filter(
            job_type=TransferJob.JobType.EXPORT
        )[:20]
        context["invite_jobs"] = jobs_qs.filter(
            job_type=TransferJob.JobType.INVITE
        )[:20]
        return context


@method_decorator(ensure_csrf_cookie, name="dispatch")
class DashboardSummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        total_accounts = TelegramAccount.objects.count()
        active_jobs = TransferJob.objects.filter(
            status__in=[TransferJob.Status.RUNNING, TransferJob.Status.WAITING]
        ).count()
        pending_jobs = TransferJob.objects.filter(status=TransferJob.Status.PENDING).count()
        recent_invites = TransferResult.objects.filter(
            status__icontains="invited"
        ).order_by("-created_at")[:10]

        return Response(
            {
                "total_accounts": total_accounts,
                "active_jobs": active_jobs,
                "pending_jobs": pending_jobs,
                "recent_invites": [
                    {
                        "job": result.job.name,
                        "member_username": result.member_username,
                        "status": result.status,
                        "created_at": result.created_at,
                    }
                    for result in recent_invites
                ],
            }
        )


@login_required
def run_debug_task(request):
    if request.method == "POST":
        try:
            debug_task.delay()
        except KombuOperationalError as exc:
            logger.exception("Failed to queue debug task")
            messages.error(
                request,
                "Failed to queue task. Check that Redis/Celery are running.",
            )
        else:
            messages.success(request, "Background task has been queued.")
    return redirect("dashboard")


@login_required
def execute_job(request, job_id: int):
    selected_job_id = job_id
    if job_id == 0:
        selected_job_id = request.POST.get("job_id")
        if not selected_job_id:
            messages.error(request, "Please select a job to run.")
            return redirect("dashboard")
    try:
        selected_job_id = int(selected_job_id)
    except (TypeError, ValueError):
        messages.error(request, "Invalid job selection.")
        return redirect("dashboard")

    job = get_object_or_404(TransferJob, pk=selected_job_id)
    action = request.POST.get("action", "start")

    try:
        if action == "start":
            if job.job_type == TransferJob.JobType.EXPORT:
                enqueue_export_job.delay(job.id)
                messages.success(request, f"Export job '{job.name}' queued.")
            else:
                enqueue_invite_job.delay(job.id)
                messages.success(request, f"Invite job '{job.name}' queued.")
        elif action == "resume":
            resume_transfer_job.delay(job.id)
            messages.success(request, f"Resume queued for job '{job.name}'.")
        elif action == "cancel":
            job.status = TransferJob.Status.CANCELLED
            job.finished_at = timezone.now()
            job.save(update_fields=["status", "finished_at"])
            messages.info(request, f"Job '{job.name}' marked as cancelled.")
        else:
            messages.warning(request, "Unknown action.")
    except KombuOperationalError as exc:
        logger.exception("Failed to queue job %s action %s", job.id, action)
        messages.warning(
            request,
            "Celery broker unavailable. Running job synchronously instead.",
        )
        if action == "start":
            if job.job_type == TransferJob.JobType.EXPORT:
                process_export_job(job)
                messages.success(
                    request, f"Export job '{job.name}' processed synchronously."
                )
            else:
                process_invite_job(job)
                messages.success(
                    request, f"Invite job '{job.name}' processed synchronously."
                )
        elif action == "resume":
            if job.job_type == TransferJob.JobType.EXPORT:
                process_export_job(job)
            else:
                process_invite_job(job)
            messages.success(
                request, f"Job '{job.name}' resumed synchronously."
            )
    except Exception as exc:  # pylint: disable=broad-except
        logger.exception("Unexpected error while handling job %s", job.id)
        messages.error(
            request,
            "Unexpected error occurred while queuing the job. Check logs for details.",
        )
    return redirect("dashboard")
