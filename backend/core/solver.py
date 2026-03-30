"""求解器协议与结果模型."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel

from backend.core.types import GameCategory, Complexity


class AlgorithmMeta(BaseModel, frozen=True):
    """算法元数据 - 用于前端动态渲染."""
    id: str
    name: str
    name_en: str
    category: GameCategory
    description: str
    complexity: Complexity
    complexity_detail: str
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}
    tags: list[str] = []


class SolverResult(BaseModel, frozen=True):
    """统一求解结果."""
    algorithm_id: str
    success: bool
    data: dict[str, Any] | None = None
    error: str | None = None
    computation_time_ms: float = 0.0
    metadata: dict[str, Any] = {}


class Solver(Protocol):
    """求解器协议 - 所有算法必须实现."""

    @staticmethod
    def meta() -> AlgorithmMeta: ...

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult: ...
