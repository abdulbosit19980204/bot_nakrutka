import logging

from celery import shared_task
from django.utils import timezone

from .models import TransferJob

logger = logging.getLogger(__name__)


def process_export_job(job: TransferJob) -> None:
    if job.status in {TransferJob.Status.RUNNING, TransferJob.Status.WAITING}:
        logger.info("Job %s already running or waiting", job.id)
        return

    job.status = TransferJob.Status.RUNNING
    job.started_at = job.started_at or timezone.now()
    job.save(update_fields=["status", "started_at"])
    logger.info("Export job %s started", job.id)

    # TODO: integrate Telethon export logic.

    job.status = TransferJob.Status.COMPLETED
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at"])
    logger.info("Export job %s completed", job.id)


def process_invite_job(job: TransferJob) -> None:
    if job.status in {TransferJob.Status.RUNNING, TransferJob.Status.WAITING}:
        logger.info("Job %s already running or waiting", job.id)
        return

    job.status = TransferJob.Status.RUNNING
    job.started_at = job.started_at or timezone.now()
    job.save(update_fields=["status", "started_at"])
    logger.info("Invite job %s started", job.id)

    # TODO: integrate Telethon invite logic with flood-wait handling.

    job.status = TransferJob.Status.COMPLETED
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at"])
    logger.info("Invite job %s completed", job.id)


@shared_task(bind=True, ignore_result=True)
def enqueue_export_job(self, job_id: int) -> None:
    try:
        job = TransferJob.objects.get(pk=job_id)
    except TransferJob.DoesNotExist:
        logger.warning("Export job %s not found", job_id)
        return

    process_export_job(job)


@shared_task(bind=True, ignore_result=True)
def enqueue_invite_job(self, job_id: int) -> None:
    try:
        job = TransferJob.objects.get(pk=job_id)
    except TransferJob.DoesNotExist:
        logger.warning("Invite job %s not found", job_id)
        return

    process_invite_job(job)


@shared_task(bind=True, ignore_result=True)
def resume_transfer_job(self, job_id: int) -> None:
    try:
        job = TransferJob.objects.get(pk=job_id)
    except TransferJob.DoesNotExist:
        logger.warning("Resume job %s not found", job_id)
        return

    if job.status != TransferJob.Status.WAITING:
        logger.info("Job %s is not waiting; skipping resume", job_id)
        return

    job.status = TransferJob.Status.RUNNING
    job.save(update_fields=["status"])
    logger.info("Resuming job %s", job_id)

    if job.job_type == TransferJob.JobType.EXPORT:
        process_export_job(job)
    else:
        process_invite_job(job)
