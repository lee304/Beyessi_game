"""核仁(Nucleolus)求解器 - 通过序贯线性规划计算核仁.

核仁是合作博弈中字典序最小化最大超额(不满意度)的唯一分配方案.
算法步骤:
1. 求最小核(least core): 最小化 epsilon 使得 x(S) >= v(S) - epsilon
2. 固定达到最大超额的联盟约束, 对剩余联盟重复最小化
3. 迭代直到所有联盟被固定或分配唯一确定
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.lp_utils import solve_lp
from backend.core.models import CoalitionValueFunction
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory

_EPS_TOL = 1e-8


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
    for mask in range(1, (1 << n) - 1):
        coalition = [player_set[i] for i in range(n) if mask & (1 << i)]
        coalitions.append(coalition)
    return coalitions


def _compute_nucleolus(
    player_set: list[str],
    values: dict[str, float],
) -> dict[str, float] | str:
    """序贯LP算法计算核仁.

    返回分配字典, 或错误信息字符串.
    """
    n = len(player_set)
    player_index = {p: i for i, p in enumerate(player_set)}
    grand_value = _get_coalition_value(values, player_set)

    all_coalitions = _enumerate_coalitions(player_set)
    if not all_coalitions:
        # 只有一个玩家, 分配全部价值
        return {player_set[0]: grand_value}

    # 活跃联盟索引 (尚未被固定的联盟)
    active_indices = list(range(len(all_coalitions)))

    # 累积的等式约束 (来自已固定的联盟)
    # 初始只有效率性约束: sum(x) = v(N)
    fixed_A_eq_rows: list[np.ndarray] = [np.ones(n)]
    fixed_b_eq_vals: list[float] = [grand_value]

    max_iterations = len(all_coalitions)
    epsilon_sequence: list[float] = []

    for iteration in range(max_iterations):
        if not active_indices:
            break

        num_active = len(active_indices)

        # LP 变量: [x_0, ..., x_{n-1}, epsilon]
        # min epsilon
        # s.t. -x(S) - epsilon <= -v(S)  对每个活跃联盟 S
        #      固定的等式约束
        #      epsilon 无界 (可为负, 表示核心内部)

        c = np.zeros(n + 1)
        c[n] = 1.0  # minimize epsilon

        # 活跃联盟的不等式约束: -x(S) - epsilon <= -v(S)
        A_ub = np.zeros((num_active, n + 1))
        b_ub = np.zeros(num_active)

        for row, coal_idx in enumerate(active_indices):
            coalition = all_coalitions[coal_idx]
            coal_val = _get_coalition_value(values, coalition)
            for player in coalition:
                A_ub[row, player_index[player]] = -1.0
            A_ub[row, n] = -1.0  # -epsilon
            b_ub[row] = -coal_val

        # 等式约束: 效率性 + 已固定联盟
        num_eq = len(fixed_A_eq_rows)
        A_eq = np.zeros((num_eq, n + 1))
        b_eq = np.zeros(num_eq)
        for i, (row_vec, rhs) in enumerate(
            zip(fixed_A_eq_rows, fixed_b_eq_vals)
        ):
            A_eq[i, :n] = row_vec
            b_eq[i] = rhs

        bounds = [(None, None)] * n + [(None, None)]

        result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)

        if not result.success:
            return f"第 {iteration + 1} 轮LP求解失败: {result.message}"

        x_opt = result.solution[:n]
        eps_opt = result.solution[n]
        epsilon_sequence.append(float(eps_opt))

        # 找出达到最大超额 (epsilon) 的联盟 — 即紧约束
        tight_indices: list[int] = []
        remaining_indices: list[int] = []

        for coal_idx in active_indices:
            coalition = all_coalitions[coal_idx]
            coal_val = _get_coalition_value(values, coalition)
            alloc_sum = sum(x_opt[player_index[p]] for p in coalition)
            excess = alloc_sum - coal_val  # excess = x(S) - v(S)
            # 紧约束: excess ≈ -epsilon (即 x(S) - v(S) ≈ -eps_opt)
            if abs(excess + eps_opt) < _EPS_TOL:
                tight_indices.append(coal_idx)
            else:
                remaining_indices.append(coal_idx)

        if not tight_indices:
            # 没有紧约束, 所有联盟都有严格余量, 算法收敛
            break

        # 将紧约束联盟固定为等式: x(S) = v(S) - eps_opt
        for coal_idx in tight_indices:
            coalition = all_coalitions[coal_idx]
            coal_val = _get_coalition_value(values, coalition)
            eq_row = np.zeros(n)
            for player in coalition:
                eq_row[player_index[player]] = 1.0
            fixed_A_eq_rows.append(eq_row)
            fixed_b_eq_vals.append(coal_val - eps_opt)

        active_indices = remaining_indices

        # 检查是否已唯一确定 (等式约束数 >= 变量数)
        if len(fixed_A_eq_rows) >= n:
            # 求解确定的等式系统
            A_final = np.array(fixed_A_eq_rows)
            b_final = np.array(fixed_b_eq_vals)
            try:
                x_final, residuals, rank, _ = np.linalg.lstsq(A_final, b_final, rcond=None)
                if rank >= n:
                    return {player_set[i]: float(x_final[i]) for i in range(n)}
            except np.linalg.LinAlgError:
                pass
            # 如果不满秩, 继续迭代

    # 返回最后一次LP的解
    return {player_set[i]: float(x_opt[i]) for i in range(n)}


@AlgorithmRegistry.register
class NucleolusSolver:
    """核仁(Nucleolus)求解器.

    核仁是合作博弈中唯一的、字典序最小化联盟不满意度向量的分配方案.
    它总是存在且唯一, 且当核心非空时核仁属于核心.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="nucleolus",
            name="核仁",
            name_en="Nucleolus",
            category=GameCategory.C3_STATIC_COOP_COMPLETE,
            description="通过序贯线性规划计算核仁, 字典序最小化联盟的最大不满意度",
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(2^n) 个联盟约束, 最多 2^n 轮LP迭代",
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
                    "nucleolus": {
                        "type": "object",
                        "description": "核仁分配方案",
                    },
                    "epsilon_sequence": {
                        "type": "array",
                        "description": "每轮迭代的最优epsilon值",
                    },
                    "is_in_core": {
                        "type": "boolean",
                        "description": "核仁是否在核心中 (epsilon <= 0)",
                    },
                },
            },
            tags=["合作博弈", "核仁", "线性规划", "稳定性"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "nucleolus"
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

        if n > 20:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"玩家数量 {n} 过大 (最多支持20人), 联盟数量为 2^n 级别",
            )

        try:
            result = _compute_nucleolus(player_set, values)
        except Exception as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"计算过程出错: {exc}",
            )

        if isinstance(result, str):
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=result,
            )

        nucleolus = result
        grand_value = _get_coalition_value(values, player_set)
        allocation_sum = sum(nucleolus.values())

        # 计算所有联盟的超额, 判断是否在核心中
        all_coalitions = _enumerate_coalitions(player_set)
        excesses: dict[str, float] = {}
        min_excess = float("inf")

        for coalition in all_coalitions:
            key = _coalition_key(coalition)
            coal_val = _get_coalition_value(values, coalition)
            alloc_sum = sum(nucleolus[p] for p in coalition)
            excess = alloc_sum - coal_val
            excesses[key] = float(excess)
            if excess < min_excess:
                min_excess = excess

        is_in_core = min_excess >= -_EPS_TOL

        # ---- ranked_strategies: 多种分配方案对比 ----
        strategies_desc: list[dict[str, Any]] = []
        payoffs_list: list[dict[str, float]] = []

        # 1) 核仁
        strategies_desc.append({"name": "核仁", "name_en": "Nucleolus"})
        payoffs_list.append(dict(nucleolus))

        # 2) 均等分配: v(N) / n
        equal_split = {p: grand_value / n for p in player_set}
        strategies_desc.append({"name": "均等分配", "name_en": "Equal Split"})
        payoffs_list.append(equal_split)

        # 3) 按个体价值比例分配
        individual_values = {
            p: _get_coalition_value(values, [p]) for p in player_set
        }
        total_individual = sum(individual_values.values())
        if total_individual > 1e-15:
            proportional = {
                p: (individual_values[p] / total_individual) * grand_value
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
                "nucleolus": nucleolus,
                "grand_coalition_value": grand_value,
                "allocation_sum": allocation_sum,
                "efficiency_check": abs(allocation_sum - grand_value),
                "is_in_core": is_in_core,
                "min_excess": float(min_excess),
                "coalition_excesses": excesses,
                "num_players": n,
                "num_coalitions": len(all_coalitions),
                **ranked,
            },
        )
