"""求解器协议与结果模型."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel

from backend.core.types import GameCategory, Complexity


class AlgorithmMeta(BaseModel, frozen=True):
    """算法元数据 - 用于前端动态渲染."""
    id: str
    name: str
    name_en: str
    category: GameCategory
    description: str
    complexity: Complexity
    complexity_detail: str
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}
    tags: list[str] = []


class SolverResult(BaseModel, frozen=True):
    """统一求解结果."""
    algorithm_id: str
    success: bool
    data: dict[str, Any] | None = None
    error: str | None = None
    computation_time_ms: float = 0.0
    metadata: dict[str, Any] = {}


class Solver(Protocol):
    """求解器协议 - 所有算法必须实现."""

    @staticmethod
    def meta() -> AlgorithmMeta: ...

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult: ...


# ============================================================
# 多策略排序 + 收益归一化 工具函数
# ============================================================

MIN_STRATEGIES = 10


def normalize_payoffs(
    payoffs_list: list[dict[str, float]],
) -> tuple[list[dict[str, float]], dict[str, dict[str, float]]]:
    """对多组收益进行 min-max 归一化到 [0, 1].

    Args:
        payoffs_list: 每个元素是 {player_id: raw_payoff} 的字典.

    Returns:
        (normalized_list, ranges) 其中 ranges = {player_id: {"min": ..., "max": ...}}
    """
    if not payoffs_list:
        return [], {}

    players = list(payoffs_list[0].keys())
    ranges: dict[str, dict[str, float]] = {}

    for pid in players:
        vals = [p[pid] for p in payoffs_list]
        ranges[pid] = {"min": min(vals), "max": max(vals)}

    normalized: list[dict[str, float]] = []
    for payoff in payoffs_list:
        norm = {}
        for pid in players:
            lo, hi = ranges[pid]["min"], ranges[pid]["max"]
            norm[pid] = (payoff[pid] - lo) / (hi - lo) if hi > lo else 1.0
        normalized.append(norm)

    return normalized, ranges


def build_ranked_strategies(
    strategies: list[dict[str, Any]],
    payoffs_list: list[dict[str, float]],
    sort_key: str | None = None,
) -> dict[str, Any]:
    """构建排序后的策略列表 + 归一化收益.

    Args:
        strategies: 策略描述列表, 每个元素是任意 dict.
        payoffs_list: 与 strategies 一一对应的原始收益.
        sort_key: 用哪个 player_id 的收益排序; None 则用所有玩家收益之和.

    Returns:
        {"ranked_strategies": [...], "normalization_range": {...}}
    """
    if not strategies or not payoffs_list:
        return {"ranked_strategies": [], "normalization_range": {}}

    normalized, ranges = normalize_payoffs(payoffs_list)

    items = list(zip(strategies, payoffs_list, normalized))

    if sort_key and sort_key in payoffs_list[0]:
        items.sort(key=lambda x: x[1][sort_key], reverse=True)
    else:
        items.sort(key=lambda x: sum(x[1].values()), reverse=True)

    ranked = []
    for rank, (strat, raw, norm) in enumerate(items, 1):
        ranked.append({
            "rank": rank,
            "strategy": strat,
            "payoffs": raw,
            "normalized_payoffs": norm,
        })

    return {
        "ranked_strategies": ranked,
        "normalization_range": ranges,
    }
