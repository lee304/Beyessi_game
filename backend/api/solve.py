"""求解端点 - POST /solve/{algorithm_id}."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.core.registry import AlgorithmRegistry

router = APIRouter()


class SolveRequest(BaseModel):
    """求解请求."""
    params: dict[str, Any]


class SolveResponse(BaseModel):
    """求解响应."""
    algorithm_id: str
    success: bool
    data: dict[str, Any] | None = None
    error: str | None = None
    computation_time_ms: float = 0.0
    metadata: dict[str, Any] = {}


@router.post("/solve/{algorithm_id}", response_model=SolveResponse)
def solve(algorithm_id: str, request: SolveRequest) -> SolveResponse:
    """调用指定算法求解博弈问题."""
    try:
        result = AlgorithmRegistry.solve(algorithm_id, request.params)
        return SolveResponse(
            algorithm_id=result.algorithm_id,
            success=result.success,
            data=result.data,
            error=result.error,
            computation_time_ms=result.computation_time_ms,
            metadata=result.metadata,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"算法未找到: {algorithm_id}")
    except Exception as e:
        return SolveResponse(
            algorithm_id=algorithm_id,
            success=False,
            error=str(e),
        )
