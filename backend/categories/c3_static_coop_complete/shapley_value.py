"""Shapley值求解器 - 合作博弈中公平分配的经典解概念.

支持两种计算模式:
- exact: 枚举所有排列计算边际贡献 (n <= 12)
- monte_carlo: 随机采样排列近似计算 (大规模博弈)
"""

from __future__ import annotations

import math
import random
from itertools import permutations
from typing import Any

from backend.core.models import CoalitionValueFunction
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory

_MAX_EXACT_PLAYERS = 12


def _coalition_key(players: list[str]) -> str:
    """生成排序后的联盟键."""
    return ",".join(sorted(players))


def _get_coalition_value(values: dict[str, float], players: list[str]) -> float:
    """查询联盟价值, 空联盟返回 0."""
    if not players:
        return values.get("", 0.0)
    return values.get(_coalition_key(players), 0.0)


def _shapley_exact(
    player_set: list[str],
    values: dict[str, float],
) -> dict[str, float]:
    """精确计算: 枚举全部 n! 排列."""
    n = len(player_set)
    shapley: dict[str, float] = {p: 0.0 for p in player_set}
    count = 0

    for perm in permutations(player_set):
        coalition: list[str] = []
        prev_value = 0.0
        for player in perm:
            coalition.append(player)
            curr_value = _get_coalition_value(values, coalition)
            shapley[player] += curr_value - prev_value
            prev_value = curr_value
        count += 1

    factorial_n = math.factorial(n)
    for p in player_set:
        shapley[p] /= factorial_n

    return shapley


def _shapley_monte_carlo(
    player_set: list[str],
    values: dict[str, float],
    num_samples: int,
    seed: int | None = None,
) -> dict[str, float]:
    """蒙特卡洛近似: 随机采样排列."""
    rng = random.Random(seed)
    shapley: dict[str, float] = {p: 0.0 for p in player_set}
    players = list(player_set)

    for _ in range(num_samples):
        rng.shuffle(players)
        coalition: list[str] = []
        prev_value = 0.0
        for player in players:
            coalition.append(player)
            curr_value = _get_coalition_value(values, coalition)
            shapley[player] += curr_value - prev_value
            prev_value = curr_value

    for p in player_set:
        shapley[p] /= num_samples

    return shapley


@AlgorithmRegistry.register
class ShapleyValueSolver:
    """Shapley值求解器.

    Shapley值是合作博弈中唯一满足效率性、对称性、虚拟玩家和可加性
    四条公理的分配方案.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="shapley_value",
            name="Shapley值",
            name_en="Shapley Value",
            category=GameCategory.C3_STATIC_COOP_COMPLETE,
            description="计算合作博弈中每个玩家的Shapley值, 满足效率性/对称性/虚拟玩家/可加性公理",
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="精确: O(n·n!), 蒙特卡洛: O(n·num_samples)",
            input_schema={
                "type": "object",
                "properties": {
                    "values": {
                        "type": "object",
                        "description": "联盟价值函数, 键为排序后的玩家id用逗号连接",
                    },
                    "player_set": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "玩家集合",
                    },
                    "method": {
                        "type": "string",
                        "enum": ["exact", "monte_carlo"],
                        "description": "计算方法, 默认自动选择",
                    },
                    "num_samples": {
                        "type": "integer",
                        "description": "蒙特卡洛采样数, 默认10000",
                    },
                    "seed": {
                        "type": "integer",
                        "description": "随机种子 (仅蒙特卡洛模式)",
                    },
                },
                "required": ["values", "player_set"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "shapley_values": {
                        "type": "object",
                        "description": "每个玩家的Shapley值",
                    },
                    "method_used": {"type": "string"},
                    "efficiency_check": {
                        "type": "number",
                        "description": "分配总和与大联盟价值之差 (应接近0)",
                    },
                },
            },
            tags=["合作博弈", "公平分配", "Shapley"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "shapley_value"
        try:
            cvf = CoalitionValueFunction(
                values=input_data["values"],
                player_set=input_data["player_set"],
            )
        except (KeyError, ValueError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"输入验证失败: {exc}",
            )

        player_set = cvf.player_set
        values = cvf.values
        n = len(player_set)

        if n == 0:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error="玩家集合不能为空",
            )

        # 选择计算方法
        method = input_data.get("method")
        if method is None:
            method = "exact" if n <= _MAX_EXACT_PLAYERS else "monte_carlo"

        if method == "exact" and n > _MAX_EXACT_PLAYERS:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"精确模式最多支持 {_MAX_EXACT_PLAYERS} 个玩家, 当前 {n} 个. "
                      f"请使用 monte_carlo 模式.",
            )

        num_samples = int(input_data.get("num_samples", 10000))
        if num_samples <= 0:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error="num_samples 必须为正整数",
            )

        seed = input_data.get("seed")

        try:
            if method == "exact":
                shapley = _shapley_exact(player_set, values)
            elif method == "monte_carlo":
                shapley = _shapley_monte_carlo(player_set, values, num_samples, seed)
            else:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"未知计算方法: {method}, 可选: exact, monte_carlo",
                )
        except Exception as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"计算过程出错: {exc}",
            )

        # 效率性检验: sum(shapley) 应等于 v(N)
        grand_coalition_value = _get_coalition_value(values, player_set)
        allocation_sum = sum(shapley.values())
        efficiency_gap = abs(allocation_sum - grand_coalition_value)

        # ---- ranked_strategies: 多种分配方案对比 ----
        strategies_desc: list[dict[str, Any]] = []
        payoffs_list: list[dict[str, float]] = []

        # 1) Shapley 值
        strategies_desc.append({"name": "Shapley值", "name_en": "Shapley Value"})
        payoffs_list.append(dict(shapley))

        # 2) 均等分配: v(N) / n
        equal_split = {p: grand_coalition_value / n for p in player_set}
        strategies_desc.append({"name": "均等分配", "name_en": "Equal Split"})
        payoffs_list.append(equal_split)

        # 3) 按个体价值比例分配: v({i}) / sum(v({i})) * v(N)
        individual_values = {
            p: _get_coalition_value(values, [p]) for p in player_set
        }
        total_individual = sum(individual_values.values())
        if total_individual > 1e-15:
            proportional = {
                p: (individual_values[p] / total_individual) * grand_coalition_value
                for p in player_set
            }
        else:
            proportional = dict(equal_split)
        strategies_desc.append({"name": "个体价值比例分配", "name_en": "Proportional to Individual Value"})
        payoffs_list.append(proportional)

        ranked = build_ranked_strategies(strategies_desc, payoffs_list)

        return SolverResult(
            algorithm_id=algorithm_id,
            success=True,
            data={
                "shapley_values": shapley,
                "method_used": method,
                "num_players": n,
                "grand_coalition_value": grand_coalition_value,
                "allocation_sum": allocation_sum,
                "efficiency_check": efficiency_gap,
                **ranked,
            },
            metadata={
                "num_samples": num_samples if method == "monte_carlo" else None,
                "seed": seed,
            },
        )
