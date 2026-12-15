from fastapi import APIRouter

from app.api.routes import ai, analytics, auth, cleaning, dashboards, datasets, ml, reports, users, workspaces

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(workspaces.router)
api_router.include_router(datasets.router)
api_router.include_router(cleaning.router)
api_router.include_router(analytics.router)
api_router.include_router(dashboards.router)
api_router.include_router(ai.router)
api_router.include_router(ml.router)
api_router.include_router(reports.router)
