"""算法列表端点."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.core.registry import AlgorithmRegistry
from backend.core.types import GameCategory

router = APIRouter()


@router.get("/algorithms")
def list_algorithms(category: str | None = None):
    """列出所有已注册算法, 可按分类筛选."""
    if category:
        try:
            cat = GameCategory(category)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"无效分类: {category}")
        metas = AlgorithmRegistry.list_by_category(cat)
    else:
        metas = AlgorithmRegistry.list_all()
    return {"algorithms": [m.model_dump() for m in metas], "total": len(metas)}


@router.get("/algorithms/{algorithm_id}")
def get_algorithm(algorithm_id: str):
    """获取单个算法详情."""
    try:
        solver_cls = AlgorithmRegistry.get(algorithm_id)
        return solver_cls.meta().model_dump()
    except KeyError:
        raise HTTPException(status_code=404, detail=f"算法未找到: {algorithm_id}")
