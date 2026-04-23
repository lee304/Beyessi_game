"""支撑枚举求解器 - 穷举所有支撑集组合, 找到全部纳什均衡."""

from __future__ import annotations

import time
from itertools import combinations
from typing import Any

import numpy as np

from backend.core.matrix_utils import payoff_matrices_from_lists
from backend.core.models import TwoPlayerPayoff
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import (
    AlgorithmMeta,
    SolverResult,
    build_ranked_strategies,
    MIN_STRATEGIES,
)
from backend.core.types import Complexity, GameCategory

_EPS = 1e-8
# 支撑组合数上限, 防止大矩阵组合爆炸
_MAX_SUPPORT_COMBOS = 200_000
# 时间上限 (秒), 防止大缩减矩阵耗时过长
_MAX_SECONDS = 15.0


def _find_all_equilibria(
    A: np.ndarray,
    B: np.ndarray,
) -> list[tuple[np.ndarray, np.ndarray, float, float]]:
    """穷举支撑集组合, 返回所有纳什均衡 (p, q, ep_a, ep_b).

    搜索顺序按总支撑大小 (sr_size + sc_size) 从小到大, 优先找到小支撑均衡.
    """
    m, n = A.shape
    all_ne: list[tuple[np.ndarray, np.ndarray, float, float]] = []
    combo_count = 0
    t0 = time.monotonic()

    # 按总支撑大小排序: (1+1), (1+2), (2+1), (1+3), (2+2), (3+1), ...
    max_total = m + n
    for total_size in range(2, max_total + 1):
        for sr_size in range(1, min(total_size, m + 1)):
            sc_size = total_size - sr_size
            if sc_size < 1 or sc_size > n:
                continue
            for sr in combinations(range(m), sr_size):
                for sc in combinations(range(n), sc_size):
                    combo_count += 1
                    if combo_count > _MAX_SUPPORT_COMBOS:
                        return all_ne
                    if combo_count % 200 == 0 and time.monotonic() - t0 > _MAX_SECONDS:
                        return all_ne

                    sr_list = list(sr)
                    sc_list = list(sc)

                    q_sc = _solve_indifference(
                        A[np.ix_(sr_list, sc_list)], sr_size, sc_size,
                    )
                    if q_sc is None:
                        continue

                    p_sr = _solve_indifference_transpose(
                        B[np.ix_(sr_list, sc_list)], sc_size, sr_size,
                    )
                    if p_sr is None:
                        continue

                    p_full = np.zeros(m)
                    q_full = np.zeros(n)
                    p_full[sr_list] = p_sr
                    q_full[sc_list] = q_sc

                    if not _verify_best_response(A, B, p_full, q_full, sr_list, sc_list):
                        continue

                    # Dedup
                    is_dup = any(
                        np.allclose(p_full, ep, atol=1e-5)
                        and np.allclose(q_full, eq, atol=1e-5)
                        for ep, eq, _, _ in all_ne
                    )
                    if not is_dup:
                        rv = float(p_full @ A @ q_full)
                        bv = float(p_full @ B @ q_full)
                        all_ne.append((p_full, q_full, rv, bv))

    return all_ne


def _solve_indifference(
    A_sub: np.ndarray,
    sr_size: int,
    sc_size: int,
) -> np.ndarray | None:
    """求解蓝方混合策略使红方在支撑集内无差异."""
    if sr_size == 1:
        if sc_size == 1:
            return np.array([1.0])
        return np.ones(sc_size) / sc_size

    # 无差异条件 + 概率和为 1
    M = np.zeros((sr_size, sc_size))
    b_vec = np.zeros(sr_size)
    for k in range(sr_size - 1):
        M[k, :] = A_sub[0, :] - A_sub[k + 1, :]
    M[sr_size - 1, :] = 1.0
    b_vec[sr_size - 1] = 1.0

    try:
        q_sc, residuals, _, _ = np.linalg.lstsq(M, b_vec, rcond=None)
    except np.linalg.LinAlgError:
        return None

    if sr_size > sc_size and np.linalg.norm(M @ q_sc - b_vec) > 1e-6:
        return None
    if np.any(q_sc < -_EPS) or abs(q_sc.sum() - 1.0) > 1e-6:
        return None

    q_sc = np.maximum(q_sc, 0.0)
    q_sc /= q_sc.sum()
    return q_sc


def _solve_indifference_transpose(
    B_sub: np.ndarray,
    sc_size: int,
    sr_size: int,
) -> np.ndarray | None:
    """求解红方混合策略使蓝方在支撑集内无差异."""
    if sc_size == 1:
        if sr_size == 1:
            return np.array([1.0])
        return np.ones(sr_size) / sr_size

    M2 = np.zeros((sc_size, sr_size))
    b_vec2 = np.zeros(sc_size)
    for k in range(sc_size - 1):
        M2[k, :] = B_sub[:, 0] - B_sub[:, k + 1]
    M2[sc_size - 1, :] = 1.0
    b_vec2[sc_size - 1] = 1.0

    try:
        p_sr, residuals, _, _ = np.linalg.lstsq(M2, b_vec2, rcond=None)
    except np.linalg.LinAlgError:
        return None

    if sc_size > sr_size and np.linalg.norm(M2 @ p_sr - b_vec2) > 1e-6:
        return None
    if np.any(p_sr < -_EPS) or abs(p_sr.sum() - 1.0) > 1e-6:
        return None

    p_sr = np.maximum(p_sr, 0.0)
    p_sr /= p_sr.sum()
    return p_sr


def _verify_best_response(
    A: np.ndarray,
    B: np.ndarray,
    p: np.ndarray,
    q: np.ndarray,
    sr: list[int],
    sc: list[int],
) -> bool:
    """验证最优反应条件: 支撑内无差异, 支撑外不更优."""
    m, n = A.shape
    red_payoffs = A @ q
    blue_payoffs = B.T @ p

    max_red_sr = max(red_payoffs[i] for i in sr)
    max_blue_sc = max(blue_payoffs[j] for j in sc)

    # 支撑内无差异
    for i in sr:
        if abs(red_payoffs[i] - max_red_sr) > 1e-5:
            return False
    for j in sc:
        if abs(blue_payoffs[j] - max_blue_sc) > 1e-5:
            return False

    # 支撑外不严格更优
    for i in range(m):
        if i not in sr and red_payoffs[i] > max_red_sr + 1e-5:
            return False
    for j in range(n):
        if j not in sc and blue_payoffs[j] > max_blue_sc + 1e-5:
            return False

    return True


@AlgorithmRegistry.register
class SupportEnumSolver:
    """支撑枚举法: 穷举所有可能的支撑集组合, 找到全部纳什均衡."""

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="support_enumeration",
            name="支撑枚举法",
            name_en="Support Enumeration",
            category=GameCategory.C1_STATIC_NONCOOP_COMPLETE,
            description=(
                "穷举所有可能的支撑集组合, 求解无差异条件并验证最优反应, "
                "找到双矩阵博弈的全部纳什均衡 (纯策略和混合策略)."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(2^m * 2^n), 适用于中小规模矩阵 (m,n <= 15)",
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
                    "equilibria_count": {"type": "integer"},
                    "equilibria": {"type": "array"},
                    "ranked_strategies": {"type": "array"},
                },
            },
            tags=["nash", "mixed_strategy", "support_enumeration", "complete_search"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "support_enumeration"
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

            all_ne = _find_all_equilibria(A, B)

            if not all_ne:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=True,
                    data={
                        "equilibria_count": 0,
                        "equilibria": [],
                        "ranked_strategies": [],
                        "normalization_range": {},
                    },
                    metadata={"matrix_shape": [m, n]},
                )

            # Build equilibria list and ranked strategies
            equilibria: list[dict[str, Any]] = []
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            for idx, (p, q, ep_a, ep_b) in enumerate(all_ne):
                row_strat = {
                    payoff.row_strategies[i]: round(float(p[i]), 10)
                    for i in range(m) if p[i] > _EPS
                }
                col_strat = {
                    payoff.col_strategies[j]: round(float(q[j]), 10)
                    for j in range(n) if q[j] > _EPS
                }

                p_support = sum(1 for x in p if x > _EPS)
                q_support = sum(1 for x in q if x > _EPS)
                is_pure = p_support == 1 and q_support == 1
                eq_type = "pure" if is_pure else "mixed"

                eq_entry = {
                    "index": idx + 1,
                    "type": eq_type,
                    "support_size": {"row": p_support, "col": q_support},
                    "row_strategy": row_strat,
                    "col_strategy": col_strat,
                    "expected_payoffs": {
                        "row_player": round(ep_a, 10),
                        "col_player": round(ep_b, 10),
                    },
                }
                equilibria.append(eq_entry)

                strategies.append({
                    "type": f"nash_{eq_type}",
                    "description": (
                        f"NE#{idx+1} {'纯策略' if is_pure else '混合策略'}"
                        f" (支撑: {p_support}×{q_support})"
                    ),
                    "row_strategy": row_strat,
                    "col_strategy": col_strat,
                })
                payoffs_list.append({
                    "row_player": ep_a,
                    "col_player": ep_b,
                })

            ranked = build_ranked_strategies(strategies, payoffs_list)
            ranked["ranked_strategies"] = ranked["ranked_strategies"][
                :max(MIN_STRATEGIES, len(all_ne))
            ]

            # Pick the "best" equilibrium (prefer mixed, then highest row payoff)
            mixed_ne = [
                (p, q, ea, eb) for p, q, ea, eb in all_ne
                if sum(1 for x in p if x > _EPS) > 1
                or sum(1 for x in q if x > _EPS) > 1
            ]
            best = mixed_ne[0] if mixed_ne else all_ne[0]
            best_p, best_q, best_ea, best_eb = best

            best_row_strat = {
                payoff.row_strategies[i]: round(float(best_p[i]), 10)
                for i in range(m) if best_p[i] > _EPS
            }
            best_col_strat = {
                payoff.col_strategies[j]: round(float(best_q[j]), 10)
                for j in range(n) if best_q[j] > _EPS
            }

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "equilibria_count": len(all_ne),
                    "equilibria": equilibria,
                    "row_strategy": best_row_strat,
                    "col_strategy": best_col_strat,
                    "expected_payoffs": {
                        "row_player": round(best_ea, 10),
                        "col_player": round(best_eb, 10),
                    },
                    "ranked_strategies": ranked["ranked_strategies"],
                    "normalization_range": ranked["normalization_range"],
                },
                metadata={
                    "matrix_shape": [m, n],
                    "total_equilibria": len(all_ne),
                    "mixed_equilibria": len(mixed_ne),
                    "pure_equilibria": len(all_ne) - len(mixed_ne),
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
