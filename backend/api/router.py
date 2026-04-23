"""API路由聚合."""

from fastapi import APIRouter

from backend.api.solve import router as solve_router
from backend.api.algorithms import router as algorithms_router
from backend.api.categories import router as categories_router
from backend.api.capability import router as capability_router
from backend.api.tactics import router as tactics_router
from backend.api.cpt import router as cpt_router
from backend.api.scenario import router as scenario_router
from backend.api.bayesian_net import router as bayesian_router
from backend.api.source_code import router as source_router
from backend.api.bayesian_learning import router as bayesian_learning_router
from backend.api.reinforcement_learning import router as rl_router
from backend.api.phase_blue_tactics import router as phase_blue_router
from backend.api.uploads import router as uploads_router

api_router = APIRouter()
api_router.include_router(solve_router, tags=["求解"])
api_router.include_router(algorithms_router, tags=["算法"])
api_router.include_router(categories_router, tags=["分类"])
api_router.include_router(capability_router, tags=["能力包"])
api_router.include_router(tactics_router, tags=["战法库"])
api_router.include_router(cpt_router, tags=["CPT表"])
api_router.include_router(scenario_router, tags=["博弈场景"])
api_router.include_router(bayesian_router, tags=["贝叶斯网络"])
api_router.include_router(bayesian_learning_router, tags=["贝叶斯学习迭代"])
api_router.include_router(source_router, tags=["源码"])
api_router.include_router(rl_router, tags=["强化学习"])
api_router.include_router(phase_blue_router, tags=["蓝方战法"])
api_router.include_router(uploads_router, tags=["图片上传"])
