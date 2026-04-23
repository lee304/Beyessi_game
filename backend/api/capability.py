"""能力包 CRUD 端点."""

from __future__ import annotations

import json
import random
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/capabilities", tags=["能力包"])


# ============================================================
# Request / Response 模型
# ============================================================

class CapabilityCreate(BaseModel):
    """创建能力包请求."""
    model_config = {"frozen": True}

    name: str
    description: str = ""
    kill_chain: dict[str, Any]


class CapabilityUpdate(BaseModel):
    """更新能力包请求."""
    model_config = {"frozen": True}

    name: str | None = None
    description: str | None = None
    kill_chain: dict[str, Any] | None = None


class CapabilityResponse(BaseModel):
    """能力包响应."""
    model_config = {"frozen": True}

    id: str
    name: str
    description: str
    kill_chain: dict[str, Any]
    created_at: str
    updated_at: str


class CapabilityListResponse(BaseModel):
    """能力包列表响应."""
    model_config = {"frozen": True}

    capabilities: list[dict[str, Any]]
    total: int


# ============================================================
# 工具函数
# ============================================================

def _row_to_dict(row: Any) -> dict[str, Any]:
    """将数据库行转换为字典, 解析 JSON 字段, 兼容旧/新 kill_chain 格式.

    蓝方战法已独立管理 (phase_blue_tactics 表), 能力包中 blue_tactics 始终为空.
    """
    d = dict(row)
    if "kill_chain" in d and isinstance(d["kill_chain"], str):
        d["kill_chain"] = json.loads(d["kill_chain"])
    if isinstance(d.get("kill_chain"), dict):
        normalized: dict[str, Any] = {}
        for phase, val in d["kill_chain"].items():
            if isinstance(val, list):
                normalized[phase] = {"red_tactics": val, "blue_tactics": []}
            elif isinstance(val, dict):
                normalized[phase] = {"red_tactics": val.get("red_tactics", []), "blue_tactics": []}
            else:
                normalized[phase] = {"red_tactics": [], "blue_tactics": []}
        d["kill_chain"] = normalized
    return d


def _gen_id() -> str:
    return uuid.uuid4().hex[:8]


# ============================================================
# 端点
# ============================================================

@router.get("")
def list_capabilities() -> dict[str, Any]:
    """列出所有能力包."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM capability_packages ORDER BY created_at DESC"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"capabilities": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/summary")
def capabilities_summary() -> dict[str, Any]:
    """按杀伤链阶段汇总战术.

    红方战法来自能力包聚合, 蓝方战法来自 phase_blue_tactics 独立配置.
    """
    conn = get_connection()
    try:
        # 红方战法: 从能力包聚合
        rows = conn.execute("SELECT kill_chain FROM capability_packages").fetchall()
        summary: dict[str, dict[str, list[str]]] = {}
        for row in rows:
            kc = json.loads(row["kill_chain"]) if isinstance(row["kill_chain"], str) else row["kill_chain"]
            for phase, val in kc.items():
                if phase not in summary:
                    summary[phase] = {"red_tactics": [], "blue_tactics": []}
                if isinstance(val, list):
                    for t in val:
                        if t not in summary[phase]["red_tactics"]:
                            summary[phase]["red_tactics"].append(t)
                elif isinstance(val, dict):
                    for t in val.get("red_tactics", []):
                        if t not in summary[phase]["red_tactics"]:
                            summary[phase]["red_tactics"].append(t)

        # 蓝方战法: 从 phase_blue_tactics 独立读取
        blue_rows = conn.execute("SELECT phase, blue_tactics FROM phase_blue_tactics").fetchall()
        for br in blue_rows:
            phase = br["phase"]
            bt = br["blue_tactics"]
            if isinstance(bt, str):
                bt = json.loads(bt)
            if phase not in summary:
                summary[phase] = {"red_tactics": [], "blue_tactics": []}
            summary[phase]["blue_tactics"] = bt

        return {"summary": summary, "phase_count": len(summary)}
    finally:
        conn.close()


@router.get("/export")
def export_capabilities() -> dict[str, Any]:
    """导出所有能力包为 JSON."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM capability_packages ORDER BY created_at"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"capabilities": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/sample-blue-tactics")
def sample_blue_tactics(count: int = Query(8, ge=1, le=20)) -> dict[str, Any]:
    """从各环节战法库中随机抽取蓝方战法.

    返回格式: { "discover": ["战法1", "战法2", ...], "locate": [...], ... }
    每个环节从该环节的所有战法库中聚合蓝方战法池，然后随机抽取 count 个。
    """
    conn = get_connection()
    try:
        phases = ["discover", "locate", "track", "aim", "engage_attack", "engage_defend", "assess"]
        result: dict[str, list[str]] = {}

        for phase in phases:
            rows = conn.execute(
                "SELECT blue_tactics FROM tactics_libraries WHERE phase = ?",
                (phase,),
            ).fetchall()

            blue_pool: set[str] = set()
            for row in rows:
                tactics = row["blue_tactics"]
                if isinstance(tactics, str):
                    tactics = json.loads(tactics)
                blue_pool.update(tactics)

            blue_list = list(blue_pool)
            sampled = random.sample(blue_list, min(count, len(blue_list))) if blue_list else []
            result[phase] = sampled

        return {"blue_tactics_by_phase": result, "count_per_phase": count}
    finally:
        conn.close()


@router.post("/generate-with-unified-blue")
def generate_capability_with_unified_blue(
    name: str = Query(..., description="能力包名称"),
    description: str = Query("", description="能力包描述"),
    blue_count: int = Query(8, ge=1, le=10, description="每环节抽取的红方战法数量"),
) -> dict[str, Any]:
    """生成能力包 (仅包含红方战法, 蓝方战法由 phase_blue_tactics 独立管理)."""
    conn = get_connection()
    try:
        phases = ["discover", "locate", "track", "aim", "engage_attack", "engage_defend", "assess"]
        kill_chain: dict[str, dict[str, list[str]]] = {}

        for phase in phases:
            rows = conn.execute(
                "SELECT red_tactics FROM tactics_libraries WHERE phase = ?",
                (phase,),
            ).fetchall()

            red_pool: set[str] = set()
            for row in rows:
                red_tactics = row["red_tactics"]
                if isinstance(red_tactics, str):
                    red_tactics = json.loads(red_tactics)
                red_pool.update(red_tactics)

            red_list = list(red_pool)
            sampled_red = random.sample(red_list, min(blue_count, len(red_list))) if red_list else []

            kill_chain[phase] = {
                "red_tactics": sampled_red,
                "blue_tactics": [],
            }

        new_id = _gen_id()
        conn.execute(
            """INSERT INTO capability_packages (id, name, description, kill_chain)
               VALUES (?, ?, ?, ?)""",
            (new_id, name, description, json.dumps(kill_chain, ensure_ascii=False)),
        )
        conn.commit()

        row = conn.execute(
            "SELECT * FROM capability_packages WHERE id = ?", (new_id,)
        ).fetchone()

        return _row_to_dict(row)
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"生成失败: {exc}")
    finally:
        conn.close()


@router.get("/{capability_id}")
def get_capability(capability_id: str) -> dict[str, Any]:
    """获取单个能力包."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM capability_packages WHERE id = ?", (capability_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"能力包未找到: {capability_id}")
        return _row_to_dict(row)
    finally:
        conn.close()


def _strip_blue_tactics(kill_chain: dict[str, Any]) -> dict[str, Any]:
    """从 kill_chain 中移除蓝方战法, 仅保留红方战法."""
    result: dict[str, Any] = {}
    for phase, val in kill_chain.items():
        if isinstance(val, dict):
            result[phase] = {"red_tactics": val.get("red_tactics", []), "blue_tactics": []}
        elif isinstance(val, list):
            result[phase] = {"red_tactics": val, "blue_tactics": []}
        else:
            result[phase] = {"red_tactics": [], "blue_tactics": []}
    return result


@router.post("")
def create_capability(body: CapabilityCreate) -> dict[str, Any]:
    """创建新能力包 (蓝方战法由 phase_blue_tactics 独立管理, 此处忽略)."""
    new_id = _gen_id()
    kc = _strip_blue_tactics(body.kill_chain)
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO capability_packages (id, name, description, kill_chain)
               VALUES (?, ?, ?, ?)""",
            (new_id, body.name, body.description, json.dumps(kc, ensure_ascii=False)),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM capability_packages WHERE id = ?", (new_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.put("/{capability_id}")
def update_capability(capability_id: str, body: CapabilityUpdate) -> dict[str, Any]:
    """更新能力包."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM capability_packages WHERE id = ?", (capability_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"能力包未找到: {capability_id}")

        updates: list[str] = []
        values: list[Any] = []

        if body.name is not None:
            updates.append("name = ?")
            values.append(body.name)
        if body.description is not None:
            updates.append("description = ?")
            values.append(body.description)
        if body.kill_chain is not None:
            updates.append("kill_chain = ?")
            values.append(json.dumps(_strip_blue_tactics(body.kill_chain), ensure_ascii=False))

        if not updates:
            return _row_to_dict(existing)

        updates.append("updated_at = CURRENT_TIMESTAMP")
        values.append(capability_id)
        conn.execute(
            f"UPDATE capability_packages SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM capability_packages WHERE id = ?", (capability_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.delete("/{capability_id}")
def delete_capability(capability_id: str) -> dict[str, str]:
    """删除能力包."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM capability_packages WHERE id = ?", (capability_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"能力包未找到: {capability_id}")
        conn.execute("DELETE FROM capability_packages WHERE id = ?", (capability_id,))
        conn.commit()
        return {"message": f"能力包 {capability_id} 已删除"}
    finally:
        conn.close()


@router.post("/import")
def import_capabilities(items: list[CapabilityCreate]) -> dict[str, Any]:
    """批量导入能力包.

    蓝方战法由 phase_blue_tactics 表独立管理, 导入时忽略 blue_tactics 字段.
    """
    if not items:
        return {"imported": 0, "items": []}

    conn = get_connection()
    created: list[dict[str, Any]] = []
    try:
        for item in items:
            kc = _strip_blue_tactics(item.kill_chain)
            new_id = _gen_id()
            conn.execute(
                """INSERT INTO capability_packages (id, name, description, kill_chain)
                   VALUES (?, ?, ?, ?)""",
                (new_id, item.name, item.description, json.dumps(kc, ensure_ascii=False)),
            )
            created.append({"id": new_id, "name": item.name})
        conn.commit()
        return {"imported": len(created), "items": created}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"导入失败: {exc}")
    finally:
        conn.close()
