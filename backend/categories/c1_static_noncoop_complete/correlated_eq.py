"""相关均衡求解器 - 基于激励相容约束的线性规划."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.lp_utils import solve_lp
from backend.core.matrix_utils import payoff_matrices_from_lists
from backend.core.models import TwoPlayerPayoff
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory

_VALID_OBJECTIVES = ("social_welfare", "max_min")


def _build_incentive_constraints(
    A: np.ndarray, B: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Build incentive compatibility (IC) constraints for correlated equilibrium.

    For each player, for each pair (s, s') where s != s', the player should
    not want to deviate from s to s' when told to play s.

    Joint distribution variable ordering: p_{i,j} for i in 0..m-1, j in 0..n-1,
    flattened in row-major order (index = i * n + j).

    Row player IC (m * (m-1) constraints):
        For each i, i' (i != i'):
            sum_j [ A[i,j] - A[i',j] ] * p_{i,j} >= 0

    Col player IC (n * (n-1) constraints):
        For each j, j' (j != j'):
            sum_i [ B[i,j] - B[i,j'] ] * p_{i,j} >= 0

    Returns (A_ub, b_ub) for the form A_ub @ x <= b_ub (negate the >= constraints).
    """
    m, n = A.shape
    num_vars = m * n

    rows: list[np.ndarray] = []

    # Row player IC
    for i in range(m):
        for i_prime in range(m):
            if i == i_prime:
                continue
            row = np.zeros(num_vars)
            for j in range(n):
                # Coefficient of p_{i,j}: -(A[i,j] - A[i',j])  (negate for <= form)
                row[i * n + j] = -(A[i, j] - A[i_prime, j])
            rows.append(row)

    # Col player IC
    for j in range(n):
        for j_prime in range(n):
            if j == j_prime:
                continue
            row = np.zeros(num_vars)
            for i in range(m):
                # Coefficient of p_{i,j}: -(B[i,j] - B[i,j'])  (negate for <= form)
                row[i * n + j] = -(B[i, j] - B[i, j_prime])
            rows.append(row)

    A_ub = np.array(rows) if rows else np.zeros((0, num_vars))
    b_ub = np.zeros(len(rows))
    return A_ub, b_ub


@AlgorithmRegistry.register
class CorrelatedEqSolver:
    """相关均衡求解器: 在激励相容约束下优化联合行动分布."""

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="correlated_equilibrium",
            name="相关均衡",
            name_en="Correlated Equilibrium",
            category=GameCategory.C1_STATIC_NONCOOP_COMPLETE,
            description=(
                "构建激励相容约束的线性规划, 在联合行动分布上优化目标函数 "
                "(社会福利最大化或最大化最小收益)."
            ),
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="O(poly(m, n)), LP 约束数 O(m^2 + n^2)",
            input_schema={
                "type": "object",
                "required": ["matrix_a", "matrix_b", "row_strategies", "col_strategies"],
                "properties": {
                    "matrix_a": {"type": "array", "description": "行玩家收益矩阵"},
                    "matrix_b": {"type": "array", "description": "列玩家收益矩阵"},
                    "row_strategies": {"type": "array", "items": {"type": "string"}},
                    "col_strategies": {"type": "array", "items": {"type": "string"}},
                    "objective": {
                        "type": "string",
                        "enum": list(_VALID_OBJECTIVES),
                        "description": "优化目标: social_welfare (社会福利) 或 max_min (最大化最小收益)",
                        "default": "social_welfare",
                    },
                },
            },
            output_schema={
                "type": "object",
                "properties": {
                    "distribution": {
                        "type": "array",
                        "description": "联合行动概率分布",
                    },
                    "objective_value": {"type": "number"},
                },
            },
            tags=["correlated_equilibrium", "linear_programming", "incentive_compatibility"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "correlated_equilibrium"
        try:
            objective = input_data.get("objective", "social_welfare")
            if objective not in _VALID_OBJECTIVES:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"无效目标函数: {objective}, 可选: {_VALID_OBJECTIVES}",
                )

            # Build and validate payoff data
            payoff_fields = {
                k: input_data[k]
                for k in ("matrix_a", "matrix_b", "row_strategies", "col_strategies")
            }
            payoff = TwoPlayerPayoff(**payoff_fields)
            A, B = payoff_matrices_from_lists(payoff.matrix_a, payoff.matrix_b)
            m, n = A.shape

            if len(payoff.row_strategies) != m:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"行策略数 ({len(payoff.row_strategies)}) 与矩阵行数 ({m}) 不匹配",
                )
            if len(payoff.col_strategies) != n:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"列策略数 ({len(payoff.col_strategies)}) 与矩阵列数 ({n}) 不匹配",
                )

            num_vars = m * n  # p_{i,j} variables

            # IC constraints (A_ic @ x <= b_ic)
            A_ic, b_ic = _build_incentive_constraints(A, B)

            # Probability simplex: sum(p) = 1, p >= 0
            A_eq = np.ones((1, num_vars))
            b_eq = np.array([1.0])
            bounds = [(0.0, None)] * num_vars

            if objective == "social_welfare":
                # max sum_{i,j} (A[i,j] + B[i,j]) * p_{i,j}
                # → min -sum (A+B) * p
                welfare = (A + B).flatten()
                c = -welfare

                lp_result = solve_lp(
                    c=c,
                    A_ub=A_ic if A_ic.shape[0] > 0 else None,
                    b_ub=b_ic if A_ic.shape[0] > 0 else None,
                    A_eq=A_eq,
                    b_eq=b_eq,
                    bounds=bounds,
                )

                if not lp_result.success:
                    return SolverResult(
                        algorithm_id=algorithm_id,
                        success=False,
                        error=f"LP 求解失败: {lp_result.message}",
                    )

                obj_value = -lp_result.optimal_value

            else:
                # max_min: max v  s.t.  sum_j A[i,j]*p_{i,j} >= v for all i (row player)
                #                       sum_i B[i,j]*p_{i,j} >= v for all j (col player)
                #          + IC constraints + simplex
                #
                # Variables: [p_{0,0}, ..., p_{m-1,n-1}, v]  (num_vars + 1)
                extended_vars = num_vars + 1
                c = np.zeros(extended_vars)
                c[num_vars] = -1.0  # min -v

                # Extend IC constraints with a zero column for v
                if A_ic.shape[0] > 0:
                    A_ic_ext = np.hstack([A_ic, np.zeros((A_ic.shape[0], 1))])
                else:
                    A_ic_ext = np.zeros((0, extended_vars))

                # Row player min-payoff constraints:
                #   sum_j A[i,j] * p_{i,j} >= v  →  -sum_j A[i,j]*p_{i,j} + v <= 0
                row_min_rows: list[np.ndarray] = []
                for i in range(m):
                    row = np.zeros(extended_vars)
                    for j in range(n):
                        row[i * n + j] = -A[i, j]
                    row[num_vars] = 1.0
                    row_min_rows.append(row)

                # Col player min-payoff constraints:
                #   sum_i B[i,j] * p_{i,j} >= v  →  -sum_i B[i,j]*p_{i,j} + v <= 0
                col_min_rows: list[np.ndarray] = []
                for j in range(n):
                    row = np.zeros(extended_vars)
                    for i in range(m):
                        row[i * n + j] = -B[i, j]
                    row[num_vars] = 1.0
                    col_min_rows.append(row)

                A_ub_all = np.vstack(
                    [r for r in [A_ic_ext] + [np.array(row_min_rows), np.array(col_min_rows)] if r.shape[0] > 0]
                )
                b_ub_all = np.zeros(A_ub_all.shape[0])

                A_eq_ext = np.zeros((1, extended_vars))
                A_eq_ext[0, :num_vars] = 1.0
                b_eq_ext = np.array([1.0])

                bounds_ext = [(0.0, None)] * num_vars + [(None, None)]

                lp_result = solve_lp(
                    c=c,
                    A_ub=A_ub_all,
                    b_ub=b_ub_all,
                    A_eq=A_eq_ext,
                    b_eq=b_eq_ext,
                    bounds=bounds_ext,
                )

                if not lp_result.success:
                    return SolverResult(
                        algorithm_id=algorithm_id,
                        success=False,
                        error=f"LP 求解失败: {lp_result.message}",
                    )

                obj_value = float(lp_result.solution[num_vars])

            # Extract distribution
            probs = lp_result.solution[:num_vars]
            probs = np.where(np.abs(probs) < 1e-10, 0.0, probs)

            distribution: list[dict[str, Any]] = []
            for i in range(m):
                for j in range(n):
                    p = float(probs[i * n + j])
                    if p > 0:
                        distribution.append({
                            "row_action": payoff.row_strategies[i],
                            "col_action": payoff.col_strategies[j],
                            "probability": round(p, 10),
                            "payoff_a": float(A[i, j]),
                            "payoff_b": float(B[i, j]),
                        })

            # Compute expected payoffs under the distribution
            ep_a = float(probs @ A.flatten())
            ep_b = float(probs @ B.flatten())

            # ---- ranked_strategies: all action pairs ranked by total payoff ----
            all_strategies: list[dict[str, Any]] = []
            all_payoffs: list[dict[str, float]] = []
            for i in range(m):
                for j in range(n):
                    p = float(probs[i * n + j])
                    all_strategies.append({
                        "row_action": payoff.row_strategies[i],
                        "col_action": payoff.col_strategies[j],
                        "probability": round(max(p, 0.0), 10),
                        "in_support": p > 1e-10,
                    })
                    all_payoffs.append({
                        "row_player": float(A[i, j]),
                        "col_player": float(B[i, j]),
                    })

            ranked = build_ranked_strategies(all_strategies, all_payoffs)
            ranked["ranked_strategies"] = ranked["ranked_strategies"][
                :max(MIN_STRATEGIES, len(distribution))
            ]

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "distribution": distribution,
                    "objective": objective,
                    "objective_value": round(obj_value, 10),
                    "expected_payoffs": {
                        "row_player": round(ep_a, 10),
                        "col_player": round(ep_b, 10),
                    },
                    "ranked_strategies": ranked["ranked_strategies"],
                    "normalization_range": ranked["normalization_range"],
                },
                metadata={
                    "matrix_shape": [m, n],
                    "num_ic_constraints": A_ic.shape[0],
                    "support_size": len(distribution),
                },
            )

        except (ValueError, TypeError, KeyError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"输入验证失败: {exc}",
            )
        except Exception as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解异常: {exc}",
            )
