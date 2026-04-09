import asyncio
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from app.db.base import SessionLocal
from app.services.projects import get_project_or_404
from app.services.recommendations import refresh_recommendations_for_project
from app.services.scholar_backfill import backfill_project_scholar_metrics_with_progress

_jobs: Dict[str, Dict[str, Any]] = {}


def _set_job(task_id: str, **updates: Any) -> None:
    job = _jobs.get(task_id)
    if not job:
        return
    job.update(updates)


def get_refresh_job(task_id: str) -> Optional[Dict[str, Any]]:
    return _jobs.get(task_id)


async def _run_refresh_job(
    task_id: str,
    project_id: int,
    limit_per_provider: int,
    query_override: str,
) -> None:
    def progress_callback(current: int, total: int, phase: str, message: str) -> None:
        progress = 0 if total <= 0 else int((current / total) * 100)
        _set_job(
            task_id,
            current=current,
            total=total,
            progress=progress,
            phase=phase,
            message=message,
        )

    db = SessionLocal()
    try:
        project = get_project_or_404(db, project_id)
        result = await refresh_recommendations_for_project(
            db,
            project,
            limit_per_provider=limit_per_provider,
            query_override=query_override,
            progress_callback=progress_callback,
        )
        _set_job(
            task_id,
            status="completed",
            current=100,
            total=100,
            progress=100,
            phase="completed",
            message="Refresh completed.",
            result={
                "project_id": project_id,
                "created_recommendations": len(result.recommendations),
                "warnings": result.warnings,
                "queries": result.queries,
                "fetched_candidates": result.fetched_candidates,
                "unique_candidates": result.unique_candidates,
                "analyzed_candidates": result.analyzed_candidates,
                "source_breakdown": result.source_breakdown,
                "source_policy": result.source_policy,
            },
            finished_at=datetime.utcnow().isoformat(),
        )
    except Exception as exc:
        _set_job(
            task_id,
            status="failed",
            phase="failed",
            message=f"Refresh failed: {exc}",
            error=str(exc),
            finished_at=datetime.utcnow().isoformat(),
        )
    finally:
        db.close()


def start_refresh_job(project_id: int, limit_per_provider: int, query_override: str) -> Dict[str, Any]:
    task_id = uuid4().hex
    _jobs[task_id] = {
        "task_id": task_id,
        "project_id": project_id,
        "status": "running",
        "phase": "queued",
        "message": "Queued refresh job.",
        "current": 0,
        "total": 100,
        "progress": 0,
        "result": None,
        "error": "",
        "started_at": datetime.utcnow().isoformat(),
        "finished_at": None,
    }
    asyncio.create_task(_run_refresh_job(task_id, project_id, limit_per_provider, query_override))
    return _jobs[task_id]


async def _run_citation_backfill_job(task_id: str, project_id: int) -> None:
    def progress_callback(
        current: int,
        total: int,
        phase: str,
        message: str,
        paper_title: Optional[str],
        author_name: Optional[str],
    ) -> None:
        progress = 0 if total <= 0 else int((current / total) * 100)
        _set_job(
            task_id,
            current=current,
            total=total,
            progress=progress,
            phase=phase,
            message=message,
            current_paper=paper_title or "",
            current_author=author_name or "",
        )

    db = SessionLocal()
    try:
        get_project_or_404(db, project_id)
        result = await backfill_project_scholar_metrics_with_progress(
            db,
            project_id,
            progress_callback=progress_callback,
        )
        _set_job(
            task_id,
            status="completed",
            current=result.checked_papers,
            total=result.checked_papers or 1,
            progress=100,
            phase="completed",
            message="Citation backfill completed.",
            result={
                "project_id": project_id,
                "checked_papers": result.checked_papers,
                "updated_papers": result.updated_papers,
                "unknown_papers": result.unknown_papers,
            },
            finished_at=datetime.utcnow().isoformat(),
        )
    except Exception as exc:
        _set_job(
            task_id,
            status="failed",
            phase="failed",
            message=f"Citation backfill failed: {exc}",
            error=str(exc),
            finished_at=datetime.utcnow().isoformat(),
        )
    finally:
        db.close()


def start_citation_backfill_job(project_id: int) -> Dict[str, Any]:
    task_id = uuid4().hex
    _jobs[task_id] = {
        "task_id": task_id,
        "project_id": project_id,
        "status": "running",
        "phase": "queued",
        "message": "Queued citation backfill job.",
        "current": 0,
        "total": 100,
        "progress": 0,
        "current_paper": "",
        "current_author": "",
        "result": None,
        "error": "",
        "started_at": datetime.utcnow().isoformat(),
        "finished_at": None,
    }
    asyncio.create_task(_run_citation_backfill_job(task_id, project_id))
    return _jobs[task_id]
