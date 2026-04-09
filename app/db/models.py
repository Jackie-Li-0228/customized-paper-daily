from typing import Optional

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    main_goal: Mapped[str] = mapped_column(Text, nullable=False)
    current_stage: Mapped[str] = mapped_column(String(128), default="scoping", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    topics: Mapped[list["ProjectTopic"]] = relationship(
        "ProjectTopic", back_populates="project", cascade="all, delete-orphan"
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        "Recommendation", back_populates="project", cascade="all, delete-orphan"
    )
    runs: Mapped[list["Run"]] = relationship("Run", back_populates="project", cascade="all, delete-orphan")


class ProjectTopic(Base):
    __tablename__ = "project_topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    project: Mapped["Project"] = relationship("Project", back_populates="topics")

    __table_args__ = (UniqueConstraint("project_id", "topic", "kind", name="uq_project_topic_kind"),)


class Paper(Base):
    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    abstract: Mapped[str] = mapped_column(Text, default="", nullable=False)
    authors: Mapped[str] = mapped_column(Text, default="", nullable=False)
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    publication_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    doi: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    title_norm_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    venue_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    venue_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    publisher: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    presentation_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ccf_rank: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    ccf_category: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    venue_metadata_source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    citation_sum_verified: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verified_author_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_author_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    citation_match_quality: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    metadata_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    recommendations: Mapped[list["Recommendation"]] = relationship(
        "Recommendation", back_populates="paper", cascade="all, delete-orphan"
    )
    analyses: Mapped[list["PaperAnalysis"]] = relationship(
        "PaperAnalysis", back_populates="paper", cascade="all, delete-orphan"
    )
    author_citation_matches: Mapped[list["PaperAuthorCitationMatch"]] = relationship(
        "PaperAuthorCitationMatch", back_populates="paper", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_paper_source_source_id"),
        UniqueConstraint("doi", name="uq_paper_doi"),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="new", nullable=False)
    starred: Mapped[bool] = mapped_column(default=False, nullable=False)
    recommended_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    project: Mapped["Project"] = relationship("Project", back_populates="recommendations")
    paper: Mapped["Paper"] = relationship("Paper", back_populates="recommendations")

    __table_args__ = (UniqueConstraint("project_id", "paper_id", name="uq_project_paper_recommendation"),)


class PaperAnalysis(Base):
    __tablename__ = "paper_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False, index=True)
    profile_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(32), nullable=False, default="background")
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), default="heuristic", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    project: Mapped["Project"] = relationship("Project")
    paper: Mapped["Paper"] = relationship("Paper", back_populates="analyses")

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "paper_id",
            "profile_fingerprint",
            name="uq_project_paper_profile_analysis",
        ),
    )


class PaperAuthorCitationMatch(Base):
    __tablename__ = "paper_author_citation_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False, index=True)
    author_position: Mapped[int] = mapped_column(Integer, nullable=False)
    paper_author_name_raw: Mapped[str] = mapped_column(String(255), nullable=False)
    matched_author_name_raw: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    matched_author_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    citation_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    h_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    match_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    verification_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    data_source: Mapped[str] = mapped_column(String(64), nullable=False, default="semantic_scholar")
    last_checked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    paper: Mapped["Paper"] = relationship("Paper", back_populates="author_citation_matches")

    __table_args__ = (
        UniqueConstraint(
            "paper_id",
            "author_position",
            "data_source",
            name="uq_paper_author_position_source",
        ),
    )


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    run_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    project: Mapped["Project"] = relationship("Project", back_populates="runs")
