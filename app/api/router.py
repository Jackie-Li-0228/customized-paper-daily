from fastapi import APIRouter

from app.api import agent, projects, recommendations


api_router = APIRouter()
api_router.include_router(projects.router)
api_router.include_router(recommendations.router)
api_router.include_router(agent.router)
