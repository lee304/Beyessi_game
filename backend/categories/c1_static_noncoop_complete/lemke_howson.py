"""Lemke-Howson 算法求解器 - 通过互补枢轴法求解一个混合策略纳什均衡."""

from __future__ import annotations

from typing import Any

import nashpy as nash
import numpy as np

from backend.core.matrix_utils import payoff_matrices_from_lists
from backend.core.models import TwoPlayerPayoff
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory

_EPS = 1e-10


@AlgorithmRegistry.register
class LemkeHowsonSolver:
    """Lemke-Howson 互补枢轴法: 求解双人非零和博弈的一个混合策略纳什均衡."""

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="lemke_howson",
            name="Lemke-Howson 算法",
            name_en="Lemke-Howson Algorithm",
            category=GameCategory.C1_STATIC_NONCOOP_COMPLETE,
            description=(
                "将双矩阵博弈转化为线性互补问题 (LCP), "
                "沿互补路径枢轴求解一个混合策略纳什均衡."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="最坏 O(2^min(m,n)), 实际通常远快于此",
            input_schema={
                "type": "object",
                "required": ["matrix_a", "matrix_b", "row_strategies", "col_strategies"],
                "properties": {
                    "matrix_a": {"type": "array", "description": "行玩家收益矩阵"},
                    "matrix_b": {"type": "array", "description": "列玩家收益矩阵"},
                    "row_strategies": {"type": "array", "items": {"type": "string"}},
                    "col_strategies": {"type": "array", "items": {"type": "string"}},
                },
            },
            output_schema={
                "type": "object",
                "properties": {
                    "row_strategy": {"type": "object", "description": "行玩家混合策略"},
                    "col_strategy": {"type": "object", "description": "列玩家混合策略"},
                    "expected_payoffs": {"type": "object"},
                },
            },
            tags=["nash", "mixed_strategy", "lemke_howson", "lcp"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "lemke_howson"
        try:
            payoff = TwoPlayerPayoff(**input_data)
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

            game = nash.Game(A, B)

            # Try dropping each label 0..m+n-1; collect ALL distinct equilibria
            all_equilibria: list[tuple[np.ndarray, np.ndarray, float, float]] = []
            seen: set[tuple[tuple[float, ...], tuple[float, ...]]] = set()
            best_row: np.ndarray | None = None
            best_col: np.ndarray | None = None

            for drop in range(m + n):
                try:
                    rp, cp = game.lemke_howson(initial_dropped_label=drop)
                    rp = np.where(np.abs(rp) < _EPS, 0.0, rp)
                    cp = np.where(np.abs(cp) < _EPS, 0.0, cp)
                    key = (tuple(np.round(rp, 8)), tuple(np.round(cp, 8)))
                    if key not in seen:
                        seen.add(key)
                        ep_a = float(rp @ A @ cp)
                        ep_b = float(rp @ B @ cp)
                        all_equilibria.append((rp, cp, ep_a, ep_b))
                    # Existing best-selection logic: prefer mixed equilibrium
                    if best_row is None:
                        best_row, best_col = rp, cp
                    if np.count_nonzero(rp > _EPS) > 1 or np.count_nonzero(cp > _EPS) > 1:
                        best_row, best_col = rp, cp
                except Exception:
                    continue

            if best_row is None or best_col is None:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error="Lemke-Howson 算法未能找到均衡 (所有初始标签均失败)",
                )

            # Clean near-zero values
            best_row = np.where(np.abs(best_row) < _EPS, 0.0, best_row)
            best_col = np.where(np.abs(best_col) < _EPS, 0.0, best_col)

            row_strategy = {
                payoff.row_strategies[i]: round(float(best_row[i]), 10)
                for i in range(m)
                if best_row[i] > 0
            }
            col_strategy = {
                payoff.col_strategies[j]: round(float(best_col[j]), 10)
                for j in range(n)
                if best_col[j] > 0
            }

            ep_a = float(best_row @ A @ best_col)
            ep_b = float(best_row @ B @ best_col)

            # ---- ranked_strategies: all found equilibria + pure profiles ----
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []
            for rp, cp, ea, eb in all_equilibria:
                row_strat = {
                    payoff.row_strategies[i]: round(float(rp[i]), 10)
                    for i in range(m) if rp[i] > 0
                }
                col_strat = {
                    payoff.col_strategies[j]: round(float(cp[j]), 10)
                    for j in range(n) if cp[j] > 0
                }
                strategies.append({
                    "type": "nash_equilibrium",
                    "row_strategy": row_strat,
                    "col_strategy": col_strat,
                })
                payoffs_list.append({"row_player": ea, "col_player": eb})

            # Add pure strategy profiles if we don't have enough
            if len(strategies) < MIN_STRATEGIES:
                for i in range(m):
                    for j in range(n):
                        strategies.append({
                            "type": "pure_profile",
                            "row_strategy": {payoff.row_strategies[i]: 1.0},
                            "col_strategy": {payoff.col_strategies[j]: 1.0},
                        })
                        payoffs_list.append({
                            "row_player": float(A[i, j]),
                            "col_player": float(B[i, j]),
                        })

            ranked = build_ranked_strategies(strategies, payoffs_list)
            ranked["ranked_strategies"] = ranked["ranked_strategies"][
                :max(MIN_STRATEGIES, len(all_equilibria))
            ]

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "row_strategy": row_strategy,
                    "col_strategy": col_strategy,
                    "expected_payoffs": {
                        "row_player": round(ep_a, 10),
                        "col_player": round(ep_b, 10),
                    },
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
