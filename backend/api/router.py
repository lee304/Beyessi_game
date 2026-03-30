"""API路由聚合."""

from fastapi import APIRouter

from backend.api.solve import router as solve_router
from backend.api.algorithms import router as algorithms_router
from backend.api.categories import router as categories_router

api_router = APIRouter()
api_router.include_router(solve_router, tags=["求解"])
api_router.include_router(algorithms_router, tags=["算法"])
api_router.include_router(categories_router, tags=["分类"])
