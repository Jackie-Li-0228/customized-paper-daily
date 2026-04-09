from __future__ import annotations

from datetime import datetime
from typing import Literal
from typing import Optional

from pydantic import BaseModel, Field


TopicKind = Literal["main", "side", "negative"]
RecommendationStatus = Literal["new", "shown", "rejected", "already_read"]
ChatRole = Literal["user", "assistant"]


class TopicCreate(BaseModel):
    topic: str
    kind: TopicKind
    weight: float = 1.0


class TopicRead(TopicCreate):
    id: int
    project_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    name: str
    main_goal: str
    notes: str = ""


class ProjectRead(ProjectCreate):
    id: int
    created_at: datetime
    updated_at: datetime
    topics: list[TopicRead] = Field(default_factory=list)
    generated_tags: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class PaperCandidate(BaseModel):
    title: str
    abstract: str = ""
    authors: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    publication_date: Optional[str] = None
    source: str
    source_id: str
    doi: Optional[str] = None
    url: str
    venue_name: Optional[str] = None
    venue_type: Optional[str] = None
    publisher: Optional[str] = None
    presentation_type: Optional[str] = None
    ccf_rank: Optional[str] = None
    ccf_category: Optional[str] = None
    venue_metadata_source: Optional[str] = None
    citation_sum_verified: Optional[int] = None
    verified_author_count: Optional[int] = None
    total_author_count: Optional[int] = None
    citation_match_quality: Optional[str] = None


class PaperRead(BaseModel):
    id: int
    title: str
    abstract: str
    authors: str
    year: Optional[int] = None
    publication_date: Optional[str] = None
    source: str
    source_id: str
    doi: Optional[str] = None
    url: str
    title_norm_hash: str
    venue_name: Optional[str] = None
    venue_type: Optional[str] = None
    publisher: Optional[str] = None
    presentation_type: Optional[str] = None
    ccf_rank: Optional[str] = None
    ccf_category: Optional[str] = None
    venue_metadata_source: Optional[str] = None
    citation_sum_verified: Optional[int] = None
    verified_author_count: Optional[int] = None
    total_author_count: Optional[int] = None
    citation_match_quality: Optional[str] = None

    model_config = {"from_attributes": True}


class RecommendationRead(BaseModel):
    id: int
    project_id: int
    paper_id: int
    reason: str
    score: float
    status: RecommendationStatus
    starred: bool = False
    recommended_at: datetime
    paper: PaperRead

    model_config = {"from_attributes": True}


class RecommendationFeedback(BaseModel):
    status: Optional[RecommendationStatus] = None
    starred: Optional[bool] = None


class ProjectQueryProfile(BaseModel):
    main_query: str
    side_queries: list[str]
    exclude_terms: list[str]


class RefreshRequest(BaseModel):
    query_override: Optional[str] = None
    limit_per_provider: int = 10


class RefreshResponse(BaseModel):
    project_id: int
    created_recommendations: int
    warnings: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    fetched_candidates: int = 0
    unique_candidates: int = 0
    analyzed_candidates: int = 0
    source_breakdown: dict[str, int] = Field(default_factory=dict)
    source_policy: str = "balanced"


class RefreshJobStartResponse(BaseModel):
    task_id: str
    project_id: int
    status: str
    phase: str
    message: str
    progress: int


class RefreshJobStatusResponse(BaseModel):
    task_id: str
    project_id: int
    status: str
    phase: str
    message: str
    progress: int
    current: int
    total: int
    result: Optional[RefreshResponse] = None
    error: str = ""


class MetadataBackfillResponse(BaseModel):
    project_id: int
    checked_papers: int
    updated_papers: int


class ScholarBackfillResponse(BaseModel):
    project_id: int
    checked_papers: int
    updated_papers: int
    unknown_papers: int


class ScholarBackfillJobStartResponse(BaseModel):
    task_id: str
    project_id: int
    status: str
    phase: str
    message: str
    progress: int


class ScholarBackfillJobStatusResponse(BaseModel):
    task_id: str
    project_id: int
    status: str
    phase: str
    message: str
    progress: int
    current: int
    total: int
    current_paper: str = ""
    current_author: str = ""
    result: Optional[ScholarBackfillResponse] = None
    error: str = ""


class AgentChatRequest(BaseModel):
    project_id: int
    message: str
    history: list["AgentChatTurn"] = Field(default_factory=list)


class AgentChatTurn(BaseModel):
    role: ChatRole
    content: str


class AgentChatResponse(BaseModel):
    message: str
    actions: list[str] = Field(default_factory=list)
