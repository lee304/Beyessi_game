"""极小极大 LP 求解器 - 零和博弈的线性规划求解."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.lp_utils import solve_lp
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory


@AlgorithmRegistry.register
class MinimaxLPSolver:
    """零和博弈极小极大定理: 将行/列玩家最优混合策略转化为对偶线性规划求解."""

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="minimax_lp",
            name="极小极大 LP 求解",
            name_en="Minimax Linear Programming",
            category=GameCategory.C1_STATIC_NONCOOP_COMPLETE,
            description=(
                "利用极小极大定理, 将零和博弈转化为线性规划. "
                "行玩家最大化最小期望收益, 列玩家最小化最大期望损失."
            ),
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="O(poly(m, n)), 取决于 LP 求解器 (HiGHS)",
            input_schema={
                "type": "object",
                "required": ["payoff_matrix"],
                "properties": {
                    "payoff_matrix": {
                        "type": "array",
                        "description": "行玩家收益矩阵 (零和假设: 列玩家收益为其负值)",
                    },
                    "row_strategies": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "行策略名称 (可选)",
                    },
                    "col_strategies": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "列策略名称 (可选)",
                    },
                },
            },
            output_schema={
                "type": "object",
                "properties": {
                    "game_value": {"type": "number"},
                    "row_strategy": {"type": "object"},
                    "col_strategy": {"type": "object"},
                },
            },
            tags=["zero_sum", "minimax", "linear_programming"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "minimax_lp"
        try:
            raw_matrix = input_data.get("payoff_matrix")
            if raw_matrix is None:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error="缺少必需字段: payoff_matrix",
                )

            A = np.array(raw_matrix, dtype=float)
            if A.ndim != 2 or A.shape[0] == 0 or A.shape[1] == 0:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error="payoff_matrix 必须为非空二维数组",
                )

            m, n = A.shape

            row_names = input_data.get("row_strategies") or [f"R{i}" for i in range(m)]
            col_names = input_data.get("col_strategies") or [f"C{j}" for j in range(n)]

            if len(row_names) != m:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"row_strategies 长度 ({len(row_names)}) 与矩阵行数 ({m}) 不匹配",
                )
            if len(col_names) != n:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"col_strategies 长度 ({len(col_names)}) 与矩阵列数 ({n}) 不匹配",
                )

            # ----------------------------------------------------------
            # Row player LP (maximiser):
            #   max v  s.t.  A^T p >= v * 1,  sum(p) = 1,  p >= 0
            #
            # Rewrite as minimisation for solve_lp:
            #   min -v
            #   Variables: x = [p_0, ..., p_{m-1}, v]  (m+1 vars)
            #   -A^T p + v * 1 <= 0   (n constraints)
            #   sum(p) = 1
            #   p_i >= 0, v unbounded
            # ----------------------------------------------------------
            c_row = np.zeros(m + 1)
            c_row[m] = -1.0  # min -v

            A_ub_row = np.zeros((n, m + 1))
            A_ub_row[:, :m] = -A.T          # -A^T p
            A_ub_row[:, m] = 1.0             # + v
            b_ub_row = np.zeros(n)

            A_eq_row = np.zeros((1, m + 1))
            A_eq_row[0, :m] = 1.0
            b_eq_row = np.array([1.0])

            bounds_row = [(0.0, None)] * m + [(None, None)]

            lp_row = solve_lp(
                c=c_row,
                A_ub=A_ub_row,
                b_ub=b_ub_row,
                A_eq=A_eq_row,
                b_eq=b_eq_row,
                bounds=bounds_row,
            )

            if not lp_row.success:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"行玩家 LP 求解失败: {lp_row.message}",
                )

            row_probs = lp_row.solution[:m]
            game_value = float(lp_row.solution[m])

            # ----------------------------------------------------------
            # Column player LP (minimiser):
            #   min w  s.t.  A q <= w * 1,  sum(q) = 1,  q >= 0
            #
            #   Variables: y = [q_0, ..., q_{n-1}, w]  (n+1 vars)
            #   A q - w * 1 <= 0   (m constraints)
            #   sum(q) = 1
            #   q_j >= 0, w unbounded
            # ----------------------------------------------------------
            c_col = np.zeros(n + 1)
            c_col[n] = 1.0  # min w

            A_ub_col = np.zeros((m, n + 1))
            A_ub_col[:, :n] = A               # A q
            A_ub_col[:, n] = -1.0              # - w
            b_ub_col = np.zeros(m)

            A_eq_col = np.zeros((1, n + 1))
            A_eq_col[0, :n] = 1.0
            b_eq_col = np.array([1.0])

            bounds_col = [(0.0, None)] * n + [(None, None)]

            lp_col = solve_lp(
                c=c_col,
                A_ub=A_ub_col,
                b_ub=b_ub_col,
                A_eq=A_eq_col,
                b_eq=b_eq_col,
                bounds=bounds_col,
            )

            if not lp_col.success:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"列玩家 LP 求解失败: {lp_col.message}",
                )

            col_probs = lp_col.solution[:n]

            # Clean near-zero noise
            row_probs = np.where(np.abs(row_probs) < 1e-10, 0.0, row_probs)
            col_probs = np.where(np.abs(col_probs) < 1e-10, 0.0, col_probs)

            row_strategy = {
                row_names[i]: round(float(row_probs[i]), 10)
                for i in range(m)
                if row_probs[i] > 0
            }
            col_strategy = {
                col_names[j]: round(float(col_probs[j]), 10)
                for j in range(n)
                if col_probs[j] > 0
            }

            # ---- ranked_strategies: optimal + exclusion variants + pure ----
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            # Add the optimal mixed strategy
            strategies.append({
                "type": "optimal_mixed",
                "description": "LP最优混合策略",
                "row_strategy": row_strategy,
                "col_strategy": col_strategy,
            })
            payoffs_list.append({
                "row_player": game_value,
                "col_player": -game_value,
            })

            # Generate exclusion variants: re-solve LP excluding each
            # support strategy to discover alternative mixed strategies
            support_rows = [i for i in range(m) if row_probs[i] > 1e-10]
            seen_keys: set[tuple[tuple[float, ...], ...]] = set()
            seen_keys.add(tuple(
                (round(float(row_probs[i]), 6),) for i in range(m)
            ))

            if len(support_rows) > 1:
                for excl in support_rows:
                    # Row LP with strategy excl forced to 0
                    bounds_excl = [(0.0, None)] * m + [(None, None)]
                    bounds_excl[excl] = (0.0, 0.0)
                    lp_excl = solve_lp(
                        c=c_row,
                        A_ub=A_ub_row,
                        b_ub=b_ub_row,
                        A_eq=A_eq_row,
                        b_eq=b_eq_row,
                        bounds=bounds_excl,
                    )
                    if not lp_excl.success:
                        continue
                    rp_excl = np.where(
                        np.abs(lp_excl.solution[:m]) < 1e-10, 0.0,
                        lp_excl.solution[:m],
                    )
                    gv_excl = float(lp_excl.solution[m])

                    # Dedup
                    key = tuple(
                        (round(float(rp_excl[i]), 6),) for i in range(m)
                    )
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)

                    # Solve column LP for this variant
                    lp_col_excl = solve_lp(
                        c=c_col,
                        A_ub=A_ub_col,
                        b_ub=b_ub_col,
                        A_eq=A_eq_col,
                        b_eq=b_eq_col,
                        bounds=bounds_col,
                    )
                    cp_excl = col_probs  # fallback
                    if lp_col_excl.success:
                        cp_excl = np.where(
                            np.abs(lp_col_excl.solution[:n]) < 1e-10, 0.0,
                            lp_col_excl.solution[:n],
                        )

                    rs_excl = {
                        row_names[i]: round(float(rp_excl[i]), 10)
                        for i in range(m) if rp_excl[i] > 0
                    }
                    cs_excl = {
                        col_names[j]: round(float(cp_excl[j]), 10)
                        for j in range(n) if cp_excl[j] > 0
                    }
                    strategies.append({
                        "type": "exclusion_variant",
                        "description": f"排除 {row_names[excl]} 后的混合策略",
                        "excluded": row_names[excl],
                        "row_strategy": rs_excl,
                        "col_strategy": cs_excl,
                    })
                    payoffs_list.append({
                        "row_player": gv_excl,
                        "col_player": -gv_excl,
                    })

            # Add each pure row strategy vs optimal col
            for i in range(m):
                ep = float(A[i, :] @ col_probs)
                strategies.append({
                    "type": "pure_row",
                    "description": f"纯策略 {row_names[i]}",
                    "row_strategy": {row_names[i]: 1.0},
                    "col_strategy": col_strategy,
                })
                payoffs_list.append({
                    "row_player": ep,
                    "col_player": -ep,
                })

            ranked = build_ranked_strategies(strategies, payoffs_list, sort_key="row_player")
            ranked["ranked_strategies"] = ranked["ranked_strategies"][
                :max(MIN_STRATEGIES, len(strategies))
            ]

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "game_value": round(game_value, 10),
                    "row_strategy": row_strategy,
                    "col_strategy": col_strategy,
                    "ranked_strategies": ranked["ranked_strategies"],
                    "normalization_range": ranked["normalization_range"],
                },
                metadata={
                    "matrix_shape": [m, n],
                    "support_size_row": len(row_strategy),
                    "support_size_col": len(col_strategy),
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
