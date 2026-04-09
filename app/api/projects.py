from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.base import get_db
from app.db.models import Project
from app.models.schemas import (
    MetadataBackfillResponse,
    ProjectCreate,
    ProjectRead,
    RefreshJobStartResponse,
    RefreshJobStatusResponse,
    RefreshRequest,
    RefreshResponse,
    ScholarBackfillResponse,
    ScholarBackfillJobStartResponse,
    ScholarBackfillJobStatusResponse,
    TopicCreate,
    TopicRead,
)
from app.services.projects import add_topic, create_project, get_project_or_404
from app.services.project_tags import generate_project_tags
from app.services.scholar_backfill import backfill_project_scholar_metrics
from app.services.project_backfill import backfill_project_metadata
from app.services.refresh_jobs import get_refresh_job, start_citation_backfill_job, start_refresh_job
from app.services.recommendations import refresh_recommendations_for_project

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectRead])
async def list_projects_endpoint(db: Session = Depends(get_db)):
    projects = list(
        db.scalars(
            select(Project).options(selectinload(Project.topics)).order_by(Project.updated_at.desc())
        ).all()
    )
    result = []
    for project in projects:
        item = ProjectRead.model_validate(project)
        item.generated_tags = await generate_project_tags(project)
        result.append(item)
    return result


@router.post("", response_model=ProjectRead)
async def create_project_endpoint(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = create_project(db, payload)
    item = ProjectRead.model_validate(project)
    item.generated_tags = await generate_project_tags(project)
    return item


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project_endpoint(project_id: int, db: Session = Depends(get_db)):
    try:
        project = get_project_or_404(db, project_id)
        item = ProjectRead.model_validate(project)
        item.generated_tags = await generate_project_tags(project)
        return item
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{project_id}/topics", response_model=TopicRead)
def add_topic_endpoint(project_id: int, payload: TopicCreate, db: Session = Depends(get_db)):
    try:
        get_project_or_404(db, project_id)
        return add_topic(db, project_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{project_id}/refresh", response_model=RefreshResponse)
async def refresh_project_endpoint(project_id: int, payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        project = get_project_or_404(db, project_id)
        result = await refresh_recommendations_for_project(
            db,
            project,
            limit_per_provider=payload.limit_per_provider,
            query_override=payload.query_override or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Refresh failed: {exc}") from exc

    return {
        "project_id": project_id,
        "created_recommendations": len(result.recommendations),
        "warnings": result.warnings,
        "queries": result.queries,
        "fetched_candidates": result.fetched_candidates,
        "unique_candidates": result.unique_candidates,
        "analyzed_candidates": result.analyzed_candidates,
        "source_breakdown": result.source_breakdown,
        "source_policy": result.source_policy,
    }


@router.post("/{project_id}/refresh/start", response_model=RefreshJobStartResponse)
async def start_refresh_project_endpoint(
    project_id: int, payload: RefreshRequest, db: Session = Depends(get_db)
):
    try:
        get_project_or_404(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    job = start_refresh_job(
        project_id=project_id,
        limit_per_provider=payload.limit_per_provider,
        query_override=payload.query_override or "",
    )
    return {
        "task_id": job["task_id"],
        "project_id": project_id,
        "status": job["status"],
        "phase": job["phase"],
        "message": job["message"],
        "progress": job["progress"],
    }


@router.get("/{project_id}/refresh/status/{task_id}", response_model=RefreshJobStatusResponse)
async def get_refresh_project_status_endpoint(
    project_id: int, task_id: str, db: Session = Depends(get_db)
):
    try:
        get_project_or_404(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    job = get_refresh_job(task_id)
    if not job or job["project_id"] != project_id:
        raise HTTPException(status_code=404, detail=f"Refresh task {task_id} not found")

    return {
        "task_id": job["task_id"],
        "project_id": project_id,
        "status": job["status"],
        "phase": job["phase"],
        "message": job["message"],
        "progress": job["progress"],
        "current": job["current"],
        "total": job["total"],
        "result": job["result"],
        "error": job["error"],
    }


@router.post("/{project_id}/backfill-metadata", response_model=MetadataBackfillResponse)
async def backfill_project_metadata_endpoint(project_id: int, db: Session = Depends(get_db)):
    try:
        get_project_or_404(db, project_id)
        result = await backfill_project_metadata(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "project_id": project_id,
        "checked_papers": result.checked_papers,
        "updated_papers": result.updated_papers,
    }


@router.post("/{project_id}/backfill-citations", response_model=ScholarBackfillResponse)
async def backfill_project_citations_endpoint(project_id: int, db: Session = Depends(get_db)):
    try:
        get_project_or_404(db, project_id)
        result = await backfill_project_scholar_metrics(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "project_id": project_id,
        "checked_papers": result.checked_papers,
        "updated_papers": result.updated_papers,
        "unknown_papers": result.unknown_papers,
    }


@router.post("/{project_id}/backfill-citations/start", response_model=ScholarBackfillJobStartResponse)
async def start_backfill_project_citations_endpoint(project_id: int, db: Session = Depends(get_db)):
    try:
        get_project_or_404(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    job = start_citation_backfill_job(project_id)
    return {
        "task_id": job["task_id"],
        "project_id": project_id,
        "status": job["status"],
        "phase": job["phase"],
        "message": job["message"],
        "progress": job["progress"],
    }


@router.get("/{project_id}/backfill-citations/status/{task_id}", response_model=ScholarBackfillJobStatusResponse)
async def get_backfill_project_citations_status_endpoint(
    project_id: int, task_id: str, db: Session = Depends(get_db)
):
    try:
        get_project_or_404(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    job = get_refresh_job(task_id)
    if not job or job["project_id"] != project_id:
        raise HTTPException(status_code=404, detail=f"Citation backfill task {task_id} not found")

    return {
        "task_id": job["task_id"],
        "project_id": project_id,
        "status": job["status"],
        "phase": job["phase"],
        "message": job["message"],
        "progress": job["progress"],
        "current": job["current"],
        "total": job["total"],
        "current_paper": job.get("current_paper", ""),
        "current_author": job.get("current_author", ""),
        "result": job["result"],
        "error": job["error"],
    }
