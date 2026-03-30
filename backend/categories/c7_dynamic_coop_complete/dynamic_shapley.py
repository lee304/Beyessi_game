"""动态Shapley值求解器 - 多时期合作博弈的公平分配.

在每个时期计算Shapley值, 考虑时间贴现.
支持精确计算和蒙特卡洛近似.
"""

from __future__ import annotations

import math
import random
from itertools import permutations
from typing import Any

from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity

_MAX_EXACT = 12


def _coalition_key(players: list[str]) -> str:
    return ",".join(sorted(players))


def _get_value(values: dict[str, float], players: list[str]) -> float:
    if not players:
        return values.get("", 0.0)
    return values.get(_coalition_key(players), 0.0)


def _shapley_single_period(
    player_set: list[str],
    values: dict[str, float],
    method: str = "exact",
    num_samples: int = 10000,
    seed: int | None = None,
) -> dict[str, float]:
    """单期Shapley值计算."""
    n = len(player_set)
    shapley: dict[str, float] = {p: 0.0 for p in player_set}

    if method == "exact" and n <= _MAX_EXACT:
        count = 0
        for perm in permutations(player_set):
            coalition: list[str] = []
            prev = 0.0
            for p in perm:
                coalition.append(p)
                curr = _get_value(values, coalition)
                shapley[p] += curr - prev
                prev = curr
            count += 1
        for p in player_set:
            shapley[p] /= math.factorial(n)
    else:
        rng = random.Random(seed)
        players = list(player_set)
        for _ in range(num_samples):
            rng.shuffle(players)
            coalition: list[str] = []
            prev = 0.0
            for p in players:
                coalition.append(p)
                curr = _get_value(values, coalition)
                shapley[p] += curr - prev
                prev = curr
        for p in player_set:
            shapley[p] /= num_samples

    return shapley


@AlgorithmRegistry.register
class DynamicShapleySolver:
    """动态Shapley值求解器.

    多时期合作博弈中, 每期计算Shapley值并按贴现因子加权,
    得到整体的动态公平分配.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="dynamic_shapley",
            name="动态Shapley值",
            name_en="Dynamic Shapley Value",
            category=GameCategory.C7_DYNAMIC_COOP_COMPLETE,
            description="多时期合作博弈的动态Shapley值分配, 按贴现因子加权各期边际贡献",
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="每期 O(n·n!) 精确 或 O(n·samples) 近似, 共T期",
            input_schema={
                "type": "object",
                "properties": {
                    "player_set": {"type": "array", "items": {"type": "string"}},
                    "coalition_values_by_period": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "每期联盟价值函数",
                    },
                    "discount_factor": {"type": "number", "default": 0.9},
                    "method": {
                        "type": "string",
                        "enum": ["exact", "monte_carlo"],
                    },
                    "num_samples": {"type": "integer", "default": 10000},
                },
                "required": ["player_set", "coalition_values_by_period"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "per_period_shapley": {"type": "array"},
                    "discounted_total": {"type": "object"},
                },
            },
            tags=["合作博弈", "Shapley值", "动态", "公平分配"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "dynamic_shapley"
        try:
            player_set = input_data["player_set"]
            periods = input_data["coalition_values_by_period"]
            discount = input_data.get("discount_factor", 0.9)
            method = input_data.get("method")
            num_samples = int(input_data.get("num_samples", 10000))

            if not player_set:
                raise ValueError("玩家集合不能为空")
            if not periods:
                raise ValueError("至少需要一个时期")

            n = len(player_set)
            if method is None:
                method = "exact" if n <= _MAX_EXACT else "monte_carlo"

            per_period: list[dict[str, float]] = []
            discounted_total: dict[str, float] = {p: 0.0 for p in player_set}

            for t, values in enumerate(periods):
                sv = _shapley_single_period(player_set, values, method, num_samples)
                per_period.append(sv)
                weight = discount ** t
                for p in player_set:
                    discounted_total[p] += weight * sv[p]

            # ------ 构建 ranked_strategies ------
            strategies: list[dict[str, Any]] = []
            payoffs_list_ranked: list[dict[str, float]] = []

            # 策略1: Shapley值分配
            strategies.append({
                "type": "shapley",
                "per_period": per_period,
                "description": "动态Shapley值分配",
            })
            payoffs_list_ranked.append(
                {p: round(discounted_total[p], 6) for p in player_set}
            )

            # 策略2: 等分分配
            equal_total: dict[str, float] = {p: 0.0 for p in player_set}
            equal_per_period: list[dict[str, float]] = []
            for t, values in enumerate(periods):
                grand_key = _coalition_key(player_set)
                grand_value = values.get(grand_key, 0.0)
                share = grand_value / max(len(player_set), 1)
                equal_per_period.append({p: share for p in player_set})
                weight = discount ** t
                for p in player_set:
                    equal_total[p] += weight * share
            strategies.append({
                "type": "equal_split",
                "per_period": equal_per_period,
                "description": "等分分配",
            })
            payoffs_list_ranked.append(
                {p: round(equal_total[p], 6) for p in player_set}
            )

            # 策略3: 按个人贡献比例分配
            proportional_total: dict[str, float] = {p: 0.0 for p in player_set}
            proportional_per_period: list[dict[str, float]] = []
            for t, values in enumerate(periods):
                grand_key = _coalition_key(player_set)
                grand_value = values.get(grand_key, 0.0)
                # 个人贡献 = v({i})
                individual_vals = {
                    p: values.get(p, 0.0) for p in player_set
                }
                total_individual = sum(individual_vals.values())
                if total_individual > 0:
                    proportional_alloc = {
                        p: grand_value * individual_vals[p] / total_individual
                        for p in player_set
                    }
                else:
                    share = grand_value / max(len(player_set), 1)
                    proportional_alloc = {p: share for p in player_set}
                proportional_per_period.append(proportional_alloc)
                weight = discount ** t
                for p in player_set:
                    proportional_total[p] += weight * proportional_alloc[p]
            strategies.append({
                "type": "proportional",
                "per_period": proportional_per_period,
                "description": "按个人贡献比例分配",
            })
            payoffs_list_ranked.append(
                {p: round(proportional_total[p], 6) for p in player_set}
            )

            ranked_output = build_ranked_strategies(strategies, payoffs_list_ranked)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "per_period_shapley": per_period,
                    "discounted_total": discounted_total,
                    "num_periods": len(periods),
                    "discount_factor": discount,
                    "method_used": method,
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
