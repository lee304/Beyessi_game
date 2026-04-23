"""各环节共享蓝方战法 CRUD API — 独立于能力包."""

from __future__ import annotations

import json
import random
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/phase-blue-tactics")

_PHASES = [
    "discover", "locate", "track", "aim",
    "engage_attack", "engage_defend", "assess",
]


class PhaseBlueTacticsUpdate(BaseModel):
    blue_tactics: list[str]


class PhaseBlueTacticsBulkUpdate(BaseModel):
    phases: dict[str, list[str]]


@router.get("")
def list_phase_blue_tactics() -> dict[str, Any]:
    """返回所有环节的共享蓝方战法."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT phase, blue_tactics FROM phase_blue_tactics").fetchall()
        phases: dict[str, list[str]] = {}
        for row in rows:
            bt = row["blue_tactics"]
            phases[row["phase"]] = json.loads(bt) if isinstance(bt, str) else bt
        # 确保 7 个环节都有条目
        for p in _PHASES:
            if p not in phases:
                phases[p] = []
        return {"phases": phases}
    finally:
        conn.close()


@router.put("/{phase}")
def update_phase_blue_tactics(phase: str, body: PhaseBlueTacticsUpdate) -> dict[str, Any]:
    """更新单个环节的蓝方战法."""
    if phase not in _PHASES:
        raise HTTPException(status_code=400, detail=f"无效环节: {phase}")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO phase_blue_tactics (phase, blue_tactics, updated_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(phase) DO UPDATE SET
                 blue_tactics = excluded.blue_tactics,
                 updated_at = CURRENT_TIMESTAMP""",
            (phase, json.dumps(body.blue_tactics, ensure_ascii=False)),
        )
        conn.commit()
        return {"phase": phase, "blue_tactics": body.blue_tactics}
    finally:
        conn.close()


@router.put("")
def bulk_update_phase_blue_tactics(body: PhaseBlueTacticsBulkUpdate) -> dict[str, Any]:
    """批量更新所有环节的蓝方战法."""
    conn = get_connection()
    try:
        for phase, tactics in body.phases.items():
            if phase not in _PHASES:
                continue
            conn.execute(
                """INSERT INTO phase_blue_tactics (phase, blue_tactics, updated_at)
                   VALUES (?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(phase) DO UPDATE SET
                     blue_tactics = excluded.blue_tactics,
                     updated_at = CURRENT_TIMESTAMP""",
                (phase, json.dumps(tactics, ensure_ascii=False)),
            )
        conn.commit()
        return {"updated": list(body.phases.keys())}
    finally:
        conn.close()


@router.post("/sample")
def sample_phase_blue_tactics(count: int = Query(8, ge=1, le=20)) -> dict[str, Any]:
    """从战法库随机抽取蓝方战法, 保存到 phase_blue_tactics 并返回."""
    conn = get_connection()
    try:
        result: dict[str, list[str]] = {}
        for phase in _PHASES:
            rows = conn.execute(
                "SELECT blue_tactics FROM tactics_libraries WHERE phase = ?", (phase,),
            ).fetchall()
            pool: set[str] = set()
            for row in rows:
                tactics = row["blue_tactics"]
                if isinstance(tactics, str):
                    tactics = json.loads(tactics)
                pool.update(tactics)
            pool_list = list(pool)
            sampled = random.sample(pool_list, min(count, len(pool_list))) if pool_list else []
            result[phase] = sampled

            conn.execute(
                """INSERT INTO phase_blue_tactics (phase, blue_tactics, updated_at)
                   VALUES (?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(phase) DO UPDATE SET
                     blue_tactics = excluded.blue_tactics,
                     updated_at = CURRENT_TIMESTAMP""",
                (phase, json.dumps(sampled, ensure_ascii=False)),
            )
        conn.commit()
        return {"phases": result, "count_per_phase": count}
    finally:
        conn.close()
