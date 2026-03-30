"""核心(Core)求解器 - 通过线性规划检验核心是否非空.

核心是合作博弈中满足集体理性和个体理性的所有分配方案的集合.
对每个联盟 S: sum_{i in S} x_i >= v(S), 且 sum_{i in N} x_i = v(N).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.lp_utils import solve_lp
from backend.core.models import CoalitionValueFunction
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory


def _coalition_key(players: list[str]) -> str:
    """生成排序后的联盟键."""
    return ",".join(sorted(players))


def _get_coalition_value(values: dict[str, float], players: list[str]) -> float:
    """查询联盟价值, 空联盟返回 0."""
    if not players:
        return values.get("", 0.0)
    return values.get(_coalition_key(players), 0.0)


def _enumerate_coalitions(player_set: list[str]) -> list[list[str]]:
    """枚举所有非空真子集联盟 (排除空集和大联盟)."""
    n = len(player_set)
    coalitions: list[list[str]] = []
    # 从 1 到 2^n - 2 (排除空集 0 和大联盟 2^n - 1)
    for mask in range(1, (1 << n) - 1):
        coalition = [player_set[i] for i in range(n) if mask & (1 << i)]
        coalitions.append(coalition)
    return coalitions


@AlgorithmRegistry.register
class CoreLPSolver:
    """核心(Core)求解器.

    通过求解线性规划判断合作博弈的核心是否非空.
    若非空, 返回核心中的一个可行分配方案.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="core_lp",
            name="核心(LP检验)",
            name_en="Core (LP Feasibility)",
            category=GameCategory.C3_STATIC_COOP_COMPLETE,
            description="通过线性规划检验合作博弈的核心是否非空, 若非空则返回一个核心分配",
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(2^n) 个约束, LP求解多项式时间",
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
                },
                "required": ["values", "player_set"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "is_core_empty": {"type": "boolean"},
                    "core_allocation": {
                        "type": "object",
                        "description": "核心中的一个分配方案 (若非空)",
                        "nullable": True,
                    },
                    "violated_coalitions": {
                        "type": "array",
                        "description": "使核心为空的违反约束的联盟列表 (若为空)",
                    },
                },
            },
            tags=["合作博弈", "核心", "线性规划", "稳定性"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "core_lp"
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

        if n > 25:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"玩家数量 {n} 过大 (最多支持25人), 联盟数量为 2^n 级别",
            )

        player_index = {p: i for i, p in enumerate(player_set)}
        grand_value = _get_coalition_value(values, player_set)

        # 枚举所有非空真子集联盟
        coalitions = _enumerate_coalitions(player_set)
        num_coalitions = len(coalitions)

        # 构建 LP:
        #   min 0^T x  (可行性问题, 目标函数为零)
        #   s.t. -sum_{i in S} x_i <= -v(S)  对每个联盟 S  (即 x(S) >= v(S))
        #        sum_{i in N} x_i = v(N)      (效率性)
        #
        # 变量: x_i 为玩家 i 的分配值, 无界 (可为负)

        # 目标: 零向量 (纯可行性检验)
        c = np.zeros(n)

        # 不等式约束: -x(S) <= -v(S)
        if num_coalitions > 0:
            A_ub = np.zeros((num_coalitions, n))
            b_ub = np.zeros(num_coalitions)

            for row, coalition in enumerate(coalitions):
                coalition_value = _get_coalition_value(values, coalition)
                for player in coalition:
                    A_ub[row, player_index[player]] = -1.0
                b_ub[row] = -coalition_value
        else:
            A_ub = None
            b_ub = None

        # 等式约束: sum(x) = v(N)
        A_eq = np.ones((1, n))
        b_eq = np.array([grand_value])

        # 变量无界
        bounds = [(None, None)] * n

        try:
            result = solve_lp(
                c=c,
                A_ub=A_ub,
                b_ub=b_ub,
                A_eq=A_eq,
                b_eq=b_eq,
                bounds=bounds,
            )
        except Exception as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"LP求解出错: {exc}",
            )

        if result.success:
            allocation = {
                player_set[i]: float(result.solution[i]) for i in range(n)
            }

            # ---- ranked_strategies: 核心极端点 ----
            # 对每个玩家, 求解 max x_i s.t. x in Core, 得到核心极端点
            strategies_desc: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            # 先添加可行性LP的默认核心分配
            strategies_desc.append({
                "name": "核心分配(默认)", "name_en": "Core Allocation (default)",
            })
            payoffs_list.append(allocation)

            seen_allocations: set[tuple[float, ...]] = {
                tuple(round(allocation[p], 10) for p in player_set)
            }

            for target_i in range(n):
                # max x_{target_i}  =>  min -x_{target_i}
                c_max = np.zeros(n)
                c_max[target_i] = -1.0

                try:
                    max_result = solve_lp(
                        c=c_max,
                        A_ub=A_ub,
                        b_ub=b_ub,
                        A_eq=A_eq,
                        b_eq=b_eq,
                        bounds=bounds,
                    )
                except Exception:
                    continue

                if max_result.success:
                    alloc_i = {
                        player_set[j]: float(max_result.solution[j])
                        for j in range(n)
                    }
                    sig = tuple(round(alloc_i[p], 10) for p in player_set)
                    if sig not in seen_allocations:
                        seen_allocations.add(sig)
                        strategies_desc.append({
                            "name": f"核心极端点(max {player_set[target_i]})",
                            "name_en": f"Core Extreme (max {player_set[target_i]})",
                        })
                        payoffs_list.append(alloc_i)

            # 若极端点不足 MIN_STRATEGIES, 添加均等分配作为参考
            if len(strategies_desc) < MIN_STRATEGIES:
                equal_split = {p: grand_value / n for p in player_set}
                strategies_desc.append({
                    "name": "均等分配(参考)", "name_en": "Equal Split (reference)",
                })
                payoffs_list.append(equal_split)

            ranked = build_ranked_strategies(strategies_desc, payoffs_list)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "is_core_empty": False,
                    "core_allocation": allocation,
                    "grand_coalition_value": grand_value,
                    "num_coalitions_checked": num_coalitions,
                    **ranked,
                },
            )

        # 核心为空 — 找出违反的联盟
        # 尝试用最小松弛量 epsilon 找到最接近核心的分配
        # min epsilon, s.t. x(S) >= v(S) - epsilon, x(N) = v(N)
        # 变量: [x_0, ..., x_{n-1}, epsilon]
        c_slack = np.zeros(n + 1)
        c_slack[n] = 1.0  # minimize epsilon

        if num_coalitions > 0:
            A_ub_slack = np.zeros((num_coalitions, n + 1))
            b_ub_slack = np.zeros(num_coalitions)
            for row, coalition in enumerate(coalitions):
                coalition_value = _get_coalition_value(values, coalition)
                for player in coalition:
                    A_ub_slack[row, player_index[player]] = -1.0
                A_ub_slack[row, n] = -1.0  # -epsilon 项
                b_ub_slack[row] = -coalition_value
        else:
            A_ub_slack = None
            b_ub_slack = None

        A_eq_slack = np.zeros((1, n + 1))
        A_eq_slack[0, :n] = 1.0
        b_eq_slack = np.array([grand_value])

        bounds_slack = [(None, None)] * n + [(0.0, None)]

        try:
            slack_result = solve_lp(
                c=c_slack,
                A_ub=A_ub_slack,
                b_ub=b_ub_slack,
                A_eq=A_eq_slack,
                b_eq=b_eq_slack,
                bounds=bounds_slack,
            )
        except Exception:
            slack_result = None

        violated: list[dict[str, Any]] = []
        if slack_result is not None and slack_result.success:
            x_approx = slack_result.solution[:n]
            for coalition in coalitions:
                alloc_sum = sum(x_approx[player_index[p]] for p in coalition)
                coal_val = _get_coalition_value(values, coalition)
                if alloc_sum < coal_val - 1e-9:
                    violated.append({
                        "coalition": _coalition_key(coalition),
                        "value": coal_val,
                        "allocation_sum": float(alloc_sum),
                        "deficit": float(coal_val - alloc_sum),
                    })

        return SolverResult(
            algorithm_id=algorithm_id,
            success=True,
            data={
                "is_core_empty": True,
                "core_allocation": None,
                "grand_coalition_value": grand_value,
                "num_coalitions_checked": num_coalitions,
                "min_epsilon": float(slack_result.optimal_value)
                if slack_result and slack_result.success
                else None,
                "violated_coalitions": violated,
            },
        )
