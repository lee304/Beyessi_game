"""博弈场景配置 CRUD 端点."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/scenarios", tags=["博弈场景"])


# ============================================================
# Request / Response 模型
# ============================================================

class ScenarioCreate(BaseModel):
    """创建场景请求."""
    model_config = {"frozen": True}

    name: str
    description: str = ""
    game_type: str  # zero_sum / non_zero_sum
    phases_config: dict[str, Any]


class ScenarioUpdate(BaseModel):
    """更新场景请求."""
    model_config = {"frozen": True}

    name: str | None = None
    description: str | None = None
    game_type: str | None = None
    phases_config: dict[str, Any] | None = None


# ============================================================
# 工具函数
# ============================================================

def _row_to_dict(row: Any) -> dict[str, Any]:
    """将数据库行转换为字典, 解析 JSON 字段."""
    d = dict(row)
    if "phases_config" in d and isinstance(d["phases_config"], str):
        d["phases_config"] = json.loads(d["phases_config"])
    return d


def _gen_id() -> str:
    return uuid.uuid4().hex[:8]


# ============================================================
# 端点
# ============================================================

@router.get("")
def list_scenarios() -> dict[str, Any]:
    """列出所有博弈场景."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM scenarios ORDER BY created_at DESC"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"scenarios": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/{scenario_id}")
def get_scenario(scenario_id: str) -> dict[str, Any]:
    """获取单个博弈场景."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", (scenario_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"场景未找到: {scenario_id}")
        return _row_to_dict(row)
    finally:
        conn.close()


@router.post("")
def create_scenario(body: ScenarioCreate) -> dict[str, Any]:
    """创建新博弈场景."""
    if body.game_type not in ("zero_sum", "non_zero_sum"):
        raise HTTPException(
            status_code=400,
            detail=f"无效的博弈类型: {body.game_type}, 允许值: zero_sum, non_zero_sum",
        )

    new_id = _gen_id()
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO scenarios (id, name, description, game_type, phases_config)
               VALUES (?, ?, ?, ?, ?)""",
            (
                new_id,
                body.name,
                body.description,
                body.game_type,
                json.dumps(body.phases_config, ensure_ascii=False),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", (new_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.put("/{scenario_id}")
def update_scenario(scenario_id: str, body: ScenarioUpdate) -> dict[str, Any]:
    """更新博弈场景."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", (scenario_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"场景未找到: {scenario_id}")

        updates: list[str] = []
        values: list[Any] = []

        if body.name is not None:
            updates.append("name = ?")
            values.append(body.name)
        if body.description is not None:
            updates.append("description = ?")
            values.append(body.description)
        if body.game_type is not None:
            if body.game_type not in ("zero_sum", "non_zero_sum"):
                raise HTTPException(
                    status_code=400,
                    detail=f"无效的博弈类型: {body.game_type}",
                )
            updates.append("game_type = ?")
            values.append(body.game_type)
        if body.phases_config is not None:
            updates.append("phases_config = ?")
            values.append(json.dumps(body.phases_config, ensure_ascii=False))

        if not updates:
            return _row_to_dict(existing)

        updates.append("updated_at = CURRENT_TIMESTAMP")
        values.append(scenario_id)

        conn.execute(
            f"UPDATE scenarios SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", (scenario_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.delete("/{scenario_id}")
def delete_scenario(scenario_id: str) -> dict[str, str]:
    """删除博弈场景."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM scenarios WHERE id = ?", (scenario_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"场景未找到: {scenario_id}")
        conn.execute("DELETE FROM bayesian_iterations WHERE scenario_id = ?", (scenario_id,))
        conn.execute("DELETE FROM bayesian_learning_rounds WHERE scenario_id = ?", (scenario_id,))
        conn.execute("DELETE FROM rl_training_sessions WHERE scenario_id = ?", (scenario_id,))
        conn.execute("DELETE FROM upload_images WHERE scenario_id = ?", (scenario_id,))
        conn.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,))
        conn.commit()

        # 清理上传的图片文件
        import shutil
        from pathlib import Path as _P
        upload_dir = _P(__file__).parent.parent / "data" / "uploads" / scenario_id
        if upload_dir.exists():
            shutil.rmtree(upload_dir, ignore_errors=True)

        return {"message": f"场景 {scenario_id} 已删除"}
    finally:
        conn.close()
