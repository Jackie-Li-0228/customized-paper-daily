import asyncio
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import get_settings
from app.db.base import session_scope
from app.db.models import Project
from app.services.recommendations import refresh_recommendations_for_project

logger = logging.getLogger(__name__)


def _refresh_all_projects() -> None:
    with session_scope() as db:
        projects = db.query(Project).all()
        for project in projects:
            logger.info("Refreshing recommendations for project %s", project.id)
            asyncio.run(refresh_recommendations_for_project(db, project))


def build_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _refresh_all_projects,
        trigger=CronTrigger.from_crontab(settings.paper_refresh_cron),
        id="paper_refresh",
        replace_existing=True,
    )
    return scheduler
