"""博弈分类端点."""

from __future__ import annotations

from fastapi import APIRouter

from backend.core.types import GameCategory
from backend.core.registry import AlgorithmRegistry

router = APIRouter()

CATEGORY_INFO = {
    GameCategory.C1_STATIC_NONCOOP_COMPLETE: {
        "name": "静态+非合作+完全信息",
        "name_en": "Static Non-cooperative Complete Information",
        "description": "所有玩家同时决策，博弈结构和收益函数是公共知识",
    },
    GameCategory.C2_STATIC_NONCOOP_INCOMPLETE: {
        "name": "静态+非合作+不完全信息",
        "name_en": "Static Non-cooperative Incomplete Information",
        "description": "玩家同时决策，但部分收益相关信息是私有的（贝叶斯博弈）",
    },
    GameCategory.C3_STATIC_COOP_COMPLETE: {
        "name": "静态+合作+完全信息",
        "name_en": "Static Cooperative Complete Information",
        "description": "玩家可签订约束性协议，联盟价值函数是公共知识",
    },
    GameCategory.C4_STATIC_COOP_INCOMPLETE: {
        "name": "静态+合作+不完全信息",
        "name_en": "Static Cooperative Incomplete Information",
        "description": "玩家可合作，但联盟价值依赖于私有信息",
    },
    GameCategory.C5_DYNAMIC_NONCOOP_COMPLETE: {
        "name": "动态+非合作+完全信息",
        "name_en": "Dynamic Non-cooperative Complete Information",
        "description": "玩家序贯决策，博弈结构、收益和状态转移是公共知识",
    },
    GameCategory.C6_DYNAMIC_NONCOOP_INCOMPLETE: {
        "name": "动态+非合作+不完全信息",
        "name_en": "Dynamic Non-cooperative Incomplete Information",
        "description": "玩家序贯决策，但存在私有信息",
    },
    GameCategory.C7_DYNAMIC_COOP_COMPLETE: {
        "name": "动态+合作+完全信息",
        "name_en": "Dynamic Cooperative Complete Information",
        "description": "玩家序贯决策，可签订约束性协议，博弈结构完全公开",
    },
    GameCategory.C8_DYNAMIC_COOP_INCOMPLETE: {
        "name": "动态+合作+不完全信息",
        "name_en": "Dynamic Cooperative Incomplete Information",
        "description": "玩家序贯决策，可合作，但存在不确定性或私有信息",
    },
}


@router.get("/categories")
def list_categories():
    """列出8类博弈分类及其已注册算法数量."""
    result = []
    for cat, info in CATEGORY_INFO.items():
        algos = AlgorithmRegistry.list_by_category(cat)
        result.append({
            "id": cat.value,
            **info,
            "algorithm_count": len(algos),
        })
    return {"categories": result}
