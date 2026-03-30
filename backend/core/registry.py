"""算法注册表 - 自动发现与管理所有求解器."""

from __future__ import annotations

from typing import Any

from backend.core.types import GameCategory
from backend.core.solver import AlgorithmMeta, Solver, SolverResult


class AlgorithmRegistry:
    """全局算法注册表."""

    _solvers: dict[str, type] = {}

    @classmethod
    def register(cls, solver_cls: type) -> type:
        """注册求解器 (可用作装饰器)."""
        meta = solver_cls.meta()
        cls._solvers[meta.id] = solver_cls
        return solver_cls

    @classmethod
    def get(cls, algorithm_id: str) -> type:
        """获取求解器类."""
        if algorithm_id not in cls._solvers:
            raise KeyError(f"算法未注册: {algorithm_id}")
        return cls._solvers[algorithm_id]

    @classmethod
    def solve(cls, algorithm_id: str, input_data: dict[str, Any]) -> SolverResult:
        """调度求解."""
        import time
        solver_cls = cls.get(algorithm_id)
        start = time.perf_counter()
        result = solver_cls.solve(input_data)
        elapsed_ms = (time.perf_counter() - start) * 1000
        return SolverResult(
            algorithm_id=result.algorithm_id,
            success=result.success,
            data=result.data,
            error=result.error,
            computation_time_ms=elapsed_ms,
            metadata=result.metadata,
        )

    @classmethod
    def list_all(cls) -> list[AlgorithmMeta]:
        """列出所有已注册算法的元数据."""
        return [s.meta() for s in cls._solvers.values()]

    @classmethod
    def list_by_category(cls, category: GameCategory) -> list[AlgorithmMeta]:
        """按分类筛选算法."""
        return [s.meta() for s in cls._solvers.values() if s.meta().category == category]
