from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.schemas import RecommendationFeedback, RecommendationRead
from app.services.recommendations import (
    list_paper_library,
    list_recommendations,
    update_recommendation_status,
)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("/project/{project_id}", response_model=list[RecommendationRead])
def list_recommendations_endpoint(
    project_id: int,
    sort_by: str = Query(default="score"),
    db: Session = Depends(get_db),
):
    return list_recommendations(db, project_id, sort_by=sort_by)


@router.get("/project/{project_id}/library", response_model=list[RecommendationRead])
def list_paper_library_endpoint(
    project_id: int,
    status: str = Query(default="all"),
    query: str = Query(default=""),
    sort_by: str = Query(default="score"),
    db: Session = Depends(get_db),
):
    return list_paper_library(db, project_id, status=status, query=query, sort_by=sort_by)


@router.post("/{recommendation_id}/feedback", response_model=RecommendationRead)
def update_recommendation_feedback_endpoint(
    recommendation_id: int,
    payload: RecommendationFeedback,
    db: Session = Depends(get_db),
):
    try:
        if payload.status is None and payload.starred is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one of status or starred must be provided",
            )
        return update_recommendation_status(
            db,
            recommendation_id,
            status=payload.status,
            starred=payload.starred,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
