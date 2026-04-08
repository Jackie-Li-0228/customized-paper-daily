from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Project, ProjectTopic
from app.models.schemas import ProjectCreate, TopicCreate


def create_project(db: Session, payload: ProjectCreate) -> Project:
    project = Project(
        name=payload.name,
        main_goal=payload.main_goal,
        current_stage="scoping",
        notes=payload.notes,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.scalar(
        select(Project)
        .options(selectinload(Project.topics), selectinload(Project.recommendations))
        .where(Project.id == project_id)
    )
    if not project:
        raise ValueError(f"Project {project_id} not found")
    return project


def add_topic(db: Session, project_id: int, payload: TopicCreate) -> ProjectTopic:
    topic = db.scalar(
        select(ProjectTopic).where(
            ProjectTopic.project_id == project_id,
            ProjectTopic.topic == payload.topic,
            ProjectTopic.kind == payload.kind,
        )
    )
    if topic:
        topic.weight = payload.weight
    else:
        topic = ProjectTopic(project_id=project_id, topic=payload.topic, kind=payload.kind, weight=payload.weight)
        db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic
