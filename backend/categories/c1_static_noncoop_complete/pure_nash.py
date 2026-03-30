"""纯策略纳什均衡求解器 - 枚举法."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.matrix_utils import payoff_matrices_from_lists, best_response_pure
from backend.core.models import TwoPlayerPayoff
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import Complexity, GameCategory


@AlgorithmRegistry.register
class PureNashSolver:
    """枚举所有纯策略组合, 检查是否存在单方面偏离获得更高收益的情况."""

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="pure_nash",
            name="纯策略纳什均衡",
            name_en="Pure Strategy Nash Equilibrium",
            category=GameCategory.C1_STATIC_NONCOOP_COMPLETE,
            description="枚举所有纯策略组合, 检查每个组合是否为纳什均衡 (无玩家可通过单方面偏离获益).",
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="O(m * n * (m + n)), m/n 为两玩家策略数",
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
                    "equilibria": {
                        "type": "array",
                        "description": "纯策略纳什均衡列表",
                    },
                    "count": {"type": "integer"},
                },
            },
            tags=["nash", "pure_strategy", "enumeration"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "pure_nash"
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

            equilibria: list[dict[str, Any]] = []

            for i in range(m):
                for j in range(n):
                    # Check: is i a best response for row player given column j?
                    row_brs = best_response_pure(A, j, is_row_player=True)
                    # Check: is j a best response for col player given row i?
                    col_brs = best_response_pure(B, i, is_row_player=False)

                    if i in row_brs and j in col_brs:
                        equilibria.append({
                            "row_player": payoff.row_strategies[i],
                            "col_player": payoff.col_strategies[j],
                            "row_index": i,
                            "col_index": j,
                            "payoff_a": float(A[i, j]),
                            "payoff_b": float(B[i, j]),
                        })

            # ---- ranked_strategies: enumerate ALL pure strategy profiles ----
            all_profiles: list[dict[str, Any]] = []
            all_payoffs: list[dict[str, float]] = []
            for i in range(m):
                for j in range(n):
                    is_ne = any(
                        eq["row_index"] == i and eq["col_index"] == j
                        for eq in equilibria
                    )
                    all_profiles.append({
                        "row_player": payoff.row_strategies[i],
                        "col_player": payoff.col_strategies[j],
                        "row_index": i,
                        "col_index": j,
                        "is_nash_equilibrium": is_ne,
                    })
                    all_payoffs.append({
                        "row_player": float(A[i, j]),
                        "col_player": float(B[i, j]),
                    })

            ranked = build_ranked_strategies(all_profiles, all_payoffs)
            ranked["ranked_strategies"] = ranked["ranked_strategies"][
                :max(MIN_STRATEGIES, len(equilibria))
            ]

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "equilibria": equilibria,
                    "count": len(equilibria),
                    "has_pure_nash": len(equilibria) > 0,
                    "ranked_strategies": ranked["ranked_strategies"],
                    "normalization_range": ranked["normalization_range"],
                },
                metadata={
                    "matrix_shape": [m, n],
                    "profiles_checked": m * n,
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
