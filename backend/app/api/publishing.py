from __future__ import annotations

import logging

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from app.schemas.publishing import (
    ApproveAndPublishRequest,
    ApprovePublishingJobRequest,
    CancelScheduledJobRequest,
    CreatePublishingJobRequest,
    SchedulePublishingJobRequest,
    UpdatePublishingScheduleRequest,
)
from app.services.auth_service import CurrentUser, get_current_user
from app.services.publishing_service import (
    PublishingDisabled,
    PublishingError,
    approve_and_publish,
    approve_and_publish_job,
    cancel_scheduled_job,
    cancel_job,
    create_job,
    get_job,
    is_enabled,
    list_calendar_jobs,
    list_due_jobs,
    list_job_events,
    list_jobs,
    process_due_jobs,
    publish_scheduled_job_now,
    schedule_job,
    update_schedule,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/publishing", tags=["publishing"])


def _publishing_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PublishingDisabled):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/config")
def publishing_config(current_user: CurrentUser = Depends(get_current_user)):
    return {
        "enabled": is_enabled(),
        "platforms": ["devto"] if is_enabled() else [],
        "default_publish_mode": "draft",
        "approval_required": True,
        "queue_mode": "manual",
    }


@router.get("/jobs")
def recent_jobs(
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    schedule_status: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        jobs = list_jobs(
            current_user.user_id,
            limit=limit,
            status=status_filter,
            platform=platform,
            schedule_status=schedule_status,
        )
        return {"items": jobs, "jobs": jobs}
    except PublishingDisabled as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not list publishing jobs")
        raise HTTPException(status_code=500, detail="Could not read publishing jobs.") from exc


@router.post("/jobs")
def create_publishing_job(payload: CreatePublishingJobRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        job = create_job(current_user.user_id, payload)
        return {"job": job}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not create publishing job")
        raise HTTPException(status_code=500, detail="Could not create publishing job.") from exc


@router.post("/schedule")
def schedule_publishing_job(payload: SchedulePublishingJobRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        job = schedule_job(current_user.user_id, payload)
        return {"job": job}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not schedule publishing job")
        raise HTTPException(status_code=500, detail="Could not schedule publishing job.") from exc


@router.get("/calendar")
def publishing_calendar(
    start: str | None = Query(default=None, alias="from"),
    end: str | None = Query(default=None, alias="to"),
    platform: str | None = Query(default=None),
    schedule_status: str | None = Query(default=None, alias="status"),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        return {
            "items": list_calendar_jobs(
                current_user.user_id,
                start=start,
                end=end,
                platform=platform,
                status=schedule_status,
            )
        }
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not read publishing calendar")
        raise HTTPException(status_code=500, detail="Could not read publishing calendar.") from exc


@router.get("/queue/due")
def due_publishing_jobs(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        return {"items": list_due_jobs(current_user.user_id, limit=limit)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not read due publishing jobs")
        raise HTTPException(status_code=500, detail="Could not read due publishing jobs.") from exc


@router.post("/queue/process-due")
def process_due_publishing_jobs(
    limit: int = Query(default=10, ge=1, le=25),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        return {"items": process_due_jobs(current_user.user_id, limit=limit)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not process due publishing jobs")
        raise HTTPException(status_code=500, detail="Could not process due publishing jobs.") from exc


@router.get("/jobs/{job_id}")
def read_publishing_job(job_id: str, current_user: CurrentUser = Depends(get_current_user)):
    try:
        job = get_job(current_user.user_id, job_id)
    except PublishingDisabled as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not read publishing job")
        raise HTTPException(status_code=500, detail="Could not read publishing job.") from exc
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found.")
    from app.services.publishing_service import _format_job

    return {"job": _format_job(job)}


@router.get("/jobs/{job_id}/events")
def read_publishing_job_events(job_id: str, current_user: CurrentUser = Depends(get_current_user)):
    try:
        return {"items": list_job_events(current_user.user_id, job_id)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not read publishing events")
        raise HTTPException(status_code=500, detail="Could not read publishing events.") from exc


@router.post("/jobs/{job_id}/cancel")
def cancel_publishing_job(
    job_id: str,
    payload: CancelScheduledJobRequest | None = Body(default=None),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        if payload and payload.reason:
            return {"job": cancel_scheduled_job(current_user.user_id, job_id, reason=payload.reason)}
        return {"job": cancel_job(current_user.user_id, job_id)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not cancel publishing job")
        raise HTTPException(status_code=500, detail="Could not cancel publishing job.") from exc


@router.patch("/jobs/{job_id}/schedule")
def update_publishing_schedule(
    job_id: str,
    payload: UpdatePublishingScheduleRequest,
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        return {"job": update_schedule(current_user.user_id, job_id, payload)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not update publishing schedule")
        raise HTTPException(status_code=500, detail="Could not update publishing schedule.") from exc


@router.post("/jobs/{job_id}/publish-now")
def publish_scheduled_now(job_id: str, current_user: CurrentUser = Depends(get_current_user)):
    try:
        return {"job": publish_scheduled_job_now(current_user.user_id, job_id)}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not publish scheduled job")
        raise HTTPException(status_code=500, detail="Could not publish scheduled job.") from exc


@router.post("/jobs/{job_id}/approve")
def approve_publishing_job(job_id: str, payload: ApprovePublishingJobRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        job = approve_and_publish_job(current_user.user_id, job_id, approved=payload.approved)
        return {"job": job}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not publish job")
        raise HTTPException(status_code=500, detail="Could not publish content.") from exc


@router.post("/approve-and-publish")
def approve_and_publish_endpoint(payload: ApproveAndPublishRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        job = approve_and_publish(current_user.user_id, payload, approved=payload.approved)
        return {"job": job}
    except PublishingError as exc:
        raise _publishing_error(exc) from exc
    except Exception as exc:
        logger.exception("Could not publish content")
        raise HTTPException(status_code=500, detail="Could not publish content.") from exc
