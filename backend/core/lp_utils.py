"""LP求解器封装 - 基于scipy.optimize.linprog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import linprog, LinearConstraint


@dataclass(frozen=True)
class LPResult:
    """LP求解结果."""
    optimal_value: float
    solution: np.ndarray
    success: bool
    message: str


def solve_lp(
    c: np.ndarray,
    A_ub: np.ndarray | None = None,
    b_ub: np.ndarray | None = None,
    A_eq: np.ndarray | None = None,
    b_eq: np.ndarray | None = None,
    bounds: list[tuple[float | None, float | None]] | None = None,
    method: str = "highs",
) -> LPResult:
    """求解线性规划: min c^T x, s.t. A_ub x <= b_ub, A_eq x = b_eq."""
    result = linprog(
        c=c,
        A_ub=A_ub,
        b_ub=b_ub,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method=method,
    )
    return LPResult(
        optimal_value=float(result.fun) if result.success else float("inf"),
        solution=result.x if result.success else np.array([]),
        success=result.success,
        message=result.message,
    )
