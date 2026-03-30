"""动态核心求解器 - 多时期合作博弈的稳定分配.

扩展静态核心到动态设定: 在每个时期, 分配必须满足联盟理性约束,
考虑后续的延续价值.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.lp_utils import solve_lp
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult
from backend.core.types import GameCategory, Complexity


def _coalition_key(players: list[str]) -> str:
    return ",".join(sorted(players))


def _enumerate_coalitions(player_set: list[str]) -> list[list[str]]:
    """枚举所有非空真子集联盟."""
    n = len(player_set)
    coalitions: list[list[str]] = []
    for mask in range(1, (1 << n) - 1):
        coalition = [player_set[i] for i in range(n) if mask & (1 << i)]
        coalitions.append(coalition)
    return coalitions


def _solve_dynamic_core(
    player_set: list[str],
    coalition_values_by_period: list[dict[str, float]],
    discount_factor: float,
) -> tuple[bool, list[dict[str, float]] | None]:
    """求解多时期动态核心.

    对T个时期, 找分配序列 x_t(i) 使得:
    - 效率性: 每期 sum_i x_t(i) = v_t(N)
    - 联盟理性: 对每个联盟S, 每个时期t:
      sum_{tau=t}^T gamma^(tau-t) sum_{i in S} x_tau(i) >= sum_{tau=t}^T gamma^(tau-t) v_tau(S)
      (从t期开始的贴现累计收益不低于联盟S自己获得的贴现累计价值)

    简化实现: 对每一期独立检验核心约束 (单期核心).
    """
    n = len(player_set)
    T = len(coalition_values_by_period)
    player_index = {p: i for i, p in enumerate(player_set)}
    coalitions = _enumerate_coalitions(player_set)

    allocations: list[dict[str, float]] = []

    for t in range(T):
        values = coalition_values_by_period[t]
        grand_key = _coalition_key(player_set)
        grand_value = values.get(grand_key, 0.0)

        num_coalitions = len(coalitions)

        # LP: min 0^T x, s.t. x(S) >= v(S), x(N) = v(N)
        c = np.zeros(n)

        if num_coalitions > 0:
            A_ub = np.zeros((num_coalitions, n))
            b_ub = np.zeros(num_coalitions)
            for row, coalition in enumerate(coalitions):
                coal_val = values.get(_coalition_key(coalition), 0.0)
                for p in coalition:
                    A_ub[row, player_index[p]] = -1.0
                b_ub[row] = -coal_val
        else:
            A_ub = None
            b_ub = None

        A_eq = np.ones((1, n))
        b_eq = np.array([grand_value])
        bounds = [(None, None)] * n

        result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)

        if not result.success:
            return False, None

        allocation = {player_set[i]: float(result.solution[i]) for i in range(n)}
        allocations.append(allocation)

    return True, allocations


@AlgorithmRegistry.register
class DynamicCoreSolver:
    """动态核心求解器.

    扩展静态核心到多时期动态合作博弈.
    检验每个时期的联盟理性约束, 寻找稳定的分配序列.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="dynamic_core",
            name="动态核心",
            name_en="Dynamic Core",
            category=GameCategory.C7_DYNAMIC_COOP_COMPLETE,
            description="多时期合作博弈的核心稳定分配, 每期满足联盟理性和效率性",
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(T × 2^n) 个约束, LP求解",
            input_schema={
                "type": "object",
                "properties": {
                    "player_set": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "coalition_values_by_period": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "每期的联盟价值函数 [{coalition_key: value}, ...]",
                    },
                    "discount_factor": {"type": "number", "default": 0.9},
                },
                "required": ["player_set", "coalition_values_by_period"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "is_core_empty": {"type": "boolean"},
                    "allocations": {
                        "type": "array",
                        "description": "每期的核心分配 [{player: value}, ...]",
                    },
                },
            },
            tags=["合作博弈", "动态核心", "多时期", "稳定性"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "dynamic_core"
        try:
            player_set = input_data["player_set"]
            periods = input_data["coalition_values_by_period"]
            discount = input_data.get("discount_factor", 0.9)

            if not player_set:
                raise ValueError("玩家集合不能为空")
            if not periods:
                raise ValueError("至少需要一个时期")
            if len(player_set) > 20:
                raise ValueError(f"玩家数量 {len(player_set)} 过大 (最多20人)")

            is_nonempty, allocations = _solve_dynamic_core(player_set, periods, discount)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "is_core_empty": not is_nonempty,
                    "allocations": allocations,
                    "num_periods": len(periods),
                    "num_players": len(player_set),
                    "discount_factor": discount,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
