"""CPT表 CRUD 端点."""

from __future__ import annotations

import io
import json
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.data.database import get_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cpt", tags=["CPT表"])

# ============================================================
# CPT Excel 解析 (从 main.py 提取, 供 API 和启动加载共用)
# ============================================================

_CPT_PHASE_MAP: dict[str, tuple[str, str]] = {
    "发现→定位": ("discover", "locate"),
    "定位→跟踪": ("locate", "track"),
    "跟踪→瞄准": ("track", "aim"),
    "瞄准→交战(攻)": ("aim", "engage_attack"),
    "瞄准→交战(防)": ("aim", "engage_defend"),
    "交战(攻)→评估": ("engage_attack", "assess"),
    "交战(防)→评估": ("engage_defend", "assess"),
}

_PHASE_LABEL: dict[str, str] = {
    "discover": "发现", "locate": "定位", "track": "跟踪",
    "aim": "瞄准", "engage_attack": "交战(攻)",
    "engage_defend": "交战(防)", "assess": "评估",
}


def _clean_tactic_name(name: str) -> str:
    """清理序号前缀 (如 '14.综合毁伤评估模型' → '综合毁伤评估模型')."""
    if name and name[0].isdigit() and "." in name:
        dot_idx = name.index(".")
        cleaned = name[dot_idx + 1:].strip()
        if cleaned:
            return cleaned
    return name


def _parse_cpt_excel(filepath: str) -> dict | None:
    """解析 CPT Excel 文件, 返回 {from_phase, to_phase, name, associations}."""
    try:
        import openpyxl
    except ImportError:
        logger.warning("缺少 openpyxl, 无法解析 CPT Excel")
        return None

    wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        wb.close()
        return None

    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        wb.close()
        return None

    col_tactics = [str(c).strip() for c in rows[0][1:] if c is not None]
    if not col_tactics:
        wb.close()
        return None

    col_tactics = [_clean_tactic_name(t) for t in col_tactics]

    associations: dict[str, float] = {}
    for row in rows[1:]:
        if row[0] is None:
            continue
        row_tactic = _clean_tactic_name(str(row[0]).strip())
        for ci, col_tactic in enumerate(col_tactics):
            cell_val = row[1 + ci] if (1 + ci) < len(row) else None
            try:
                prob = round(float(cell_val), 4)
            except (TypeError, ValueError):
                prob = 0.0
            if prob > 0:
                associations[f"{row_tactic}→{col_tactic}"] = prob

    wb.close()

    basename = os.path.splitext(os.path.basename(filepath))[0]
    from_phase = None
    to_phase = None
    for keyword, (fp, tp) in _CPT_PHASE_MAP.items():
        if keyword in basename:
            from_phase, to_phase = fp, tp
            break

    if from_phase is None or to_phase is None:
        return None

    name = basename
    if name.startswith("CPT_"):
        name = name[4:]

    return {
        "from_phase": from_phase,
        "to_phase": to_phase,
        "name": name,
        "associations": associations,
    }


def _get_cpt_excel_dir() -> Path:
    """获取 CPT Excel 文件目录."""
    return Path(__file__).resolve().parent.parent.parent / "贝叶斯CPT表"


# ============================================================
# Request / Response 模型
# ============================================================

class CptCreate(BaseModel):
    """创建 CPT 表请求."""
    model_config = {"frozen": True}

    from_phase: str
    to_phase: str
    name: str
    associations: dict[str, float]


class CptUpdate(BaseModel):
    """更新 CPT 表请求."""
    model_config = {"frozen": True}

    from_phase: str | None = None
    to_phase: str | None = None
    name: str | None = None
    associations: dict[str, float] | None = None


# ============================================================
# 工具函数
# ============================================================

def _row_to_dict(row: Any) -> dict[str, Any]:
    """将数据库行转换为字典, 解析 JSON 字段."""
    d = dict(row)
    if "associations" in d and isinstance(d["associations"], str):
        d["associations"] = json.loads(d["associations"])
    return d


def _gen_id() -> str:
    return uuid.uuid4().hex[:8]


def _backup_version(conn: Any, cpt_id: str, version: int, data: dict[str, Any]) -> None:
    """将当前版本保存到 cpt_versions."""
    conn.execute(
        """INSERT INTO cpt_versions (cpt_id, version, data)
           VALUES (?, ?, ?)""",
        (cpt_id, version, json.dumps(data, ensure_ascii=False)),
    )


# ============================================================
# 端点
# ============================================================

@router.get("")
def list_cpt() -> dict[str, Any]:
    """列出所有 CPT 表."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM cpt_tables ORDER BY created_at DESC"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"cpt_tables": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/export")
def export_cpt() -> dict[str, Any]:
    """导出所有 CPT 表为 JSON."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM cpt_tables ORDER BY created_at"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"cpt_tables": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/{cpt_id}")
def get_cpt(cpt_id: str) -> dict[str, Any]:
    """获取单个 CPT 表."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")
        return _row_to_dict(row)
    finally:
        conn.close()


@router.get("/{cpt_id}/versions")
def get_cpt_versions(cpt_id: str) -> dict[str, Any]:
    """获取 CPT 表版本历史."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")

        rows = conn.execute(
            "SELECT * FROM cpt_versions WHERE cpt_id = ? ORDER BY version DESC",
            (cpt_id,),
        ).fetchall()
        versions = []
        for r in rows:
            d = dict(r)
            if isinstance(d.get("data"), str):
                d["data"] = json.loads(d["data"])
            versions.append(d)
        return {"cpt_id": cpt_id, "versions": versions, "total": len(versions)}
    finally:
        conn.close()


@router.post("")
def create_cpt(body: CptCreate) -> dict[str, Any]:
    """创建新 CPT 表."""
    new_id = _gen_id()
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO cpt_tables (id, from_phase, to_phase, name, associations)
               VALUES (?, ?, ?, ?, ?)""",
            (
                new_id,
                body.from_phase,
                body.to_phase,
                body.name,
                json.dumps(body.associations, ensure_ascii=False),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (new_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.put("/{cpt_id}")
def update_cpt(cpt_id: str, body: CptUpdate) -> dict[str, Any]:
    """更新 CPT 表 (自动备份旧版本)."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")

        old_data = _row_to_dict(existing)
        old_version = old_data["version"]

        # 备份当前版本
        _backup_version(conn, cpt_id, old_version, old_data)

        updates: list[str] = []
        values: list[Any] = []

        if body.from_phase is not None:
            updates.append("from_phase = ?")
            values.append(body.from_phase)
        if body.to_phase is not None:
            updates.append("to_phase = ?")
            values.append(body.to_phase)
        if body.name is not None:
            updates.append("name = ?")
            values.append(body.name)
        if body.associations is not None:
            updates.append("associations = ?")
            values.append(json.dumps(body.associations, ensure_ascii=False))

        if not updates:
            return old_data

        new_version = old_version + 1
        updates.append("version = ?")
        values.append(new_version)
        updates.append("updated_at = CURRENT_TIMESTAMP")
        values.append(cpt_id)

        conn.execute(
            f"UPDATE cpt_tables SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.delete("/{cpt_id}")
def delete_cpt(cpt_id: str) -> dict[str, str]:
    """删除 CPT 表."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")
        conn.execute("DELETE FROM cpt_versions WHERE cpt_id = ?", (cpt_id,))
        conn.execute("DELETE FROM cpt_tables WHERE id = ?", (cpt_id,))
        conn.commit()
        return {"message": f"CPT表 {cpt_id} 已删除"}
    finally:
        conn.close()


@router.post("/{cpt_id}/restore/{version}")
def restore_cpt_version(cpt_id: str, version: int) -> dict[str, Any]:
    """恢复 CPT 表到指定版本."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")

        version_row = conn.execute(
            "SELECT * FROM cpt_versions WHERE cpt_id = ? AND version = ?",
            (cpt_id, version),
        ).fetchone()
        if version_row is None:
            raise HTTPException(
                status_code=404,
                detail=f"版本 {version} 未找到 (CPT表: {cpt_id})",
            )

        # 备份当前版本
        current_data = _row_to_dict(existing)
        _backup_version(conn, cpt_id, current_data["version"], current_data)

        # 恢复目标版本
        restored = json.loads(version_row["data"]) if isinstance(version_row["data"], str) else version_row["data"]
        new_version = current_data["version"] + 1

        conn.execute(
            """UPDATE cpt_tables
               SET from_phase = ?, to_phase = ?, name = ?,
                   associations = ?, version = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (
                restored["from_phase"],
                restored["to_phase"],
                restored["name"],
                json.dumps(restored["associations"], ensure_ascii=False) if isinstance(restored["associations"], dict) else restored["associations"],
                new_version,
                cpt_id,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.post("/import")
def import_cpt(items: list[CptCreate]) -> dict[str, Any]:
    """批量导入 CPT 表."""
    conn = get_connection()
    created: list[dict[str, Any]] = []
    try:
        for item in items:
            new_id = _gen_id()
            conn.execute(
                """INSERT INTO cpt_tables (id, from_phase, to_phase, name, associations)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    new_id,
                    item.from_phase,
                    item.to_phase,
                    item.name,
                    json.dumps(item.associations, ensure_ascii=False),
                ),
            )
            created.append({"id": new_id, "name": item.name})
        conn.commit()
        return {"imported": len(created), "items": created}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"导入失败: {exc}")
    finally:
        conn.close()


# ============================================================
# Excel 导出
# ============================================================

def _parse_associations(associations: dict[str, float]) -> tuple[list[str], list[str], list[list[float]]]:
    """将 associations dict 解析为 sources, targets, matrix."""
    src_set: dict[str, int] = {}
    tgt_set: dict[str, int] = {}
    for key in associations:
        parts = key.split("→")
        if len(parts) != 2:
            continue
        s, t = parts
        if s not in src_set:
            src_set[s] = len(src_set)
        if t not in tgt_set:
            tgt_set[t] = len(tgt_set)

    sources = list(src_set.keys())
    targets = list(tgt_set.keys())
    matrix = [[0.0] * len(targets) for _ in range(len(sources))]
    for key, val in associations.items():
        parts = key.split("→")
        if len(parts) != 2:
            continue
        si = src_set.get(parts[0])
        ti = tgt_set.get(parts[1])
        if si is not None and ti is not None:
            matrix[si][ti] = val
    return sources, targets, matrix


@router.get("/{cpt_id}/export-excel")
def export_excel(cpt_id: str) -> StreamingResponse:
    """导出单个 CPT 表为 Excel 文件."""
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端缺少 openpyxl, 请 pip install openpyxl")

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"CPT表未找到: {cpt_id}")

        data = _row_to_dict(row)
        sources, targets, matrix = _parse_associations(data["associations"])

        wb = openpyxl.Workbook()
        ws = wb.active
        if ws is None:
            ws = wb.create_sheet()

        from_label = _PHASE_LABEL.get(data["from_phase"], data["from_phase"])
        to_label = _PHASE_LABEL.get(data["to_phase"], data["to_phase"])
        ws.cell(row=1, column=1, value=f"{from_label}↓ / {to_label}→")

        for j, tgt in enumerate(targets):
            ws.cell(row=1, column=j + 2, value=tgt)

        for i, src in enumerate(sources):
            ws.cell(row=i + 2, column=1, value=src)
            for j, val in enumerate(matrix[i]):
                ws.cell(row=i + 2, column=j + 2, value=round(val, 4))

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        wb.close()

        filename = f"CPT_{data['name']}.xlsx"
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )
    finally:
        conn.close()


# ============================================================
# Excel 上传导入
# ============================================================

@router.post("/import-excel-upload")
async def import_excel_upload(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """上传 Excel 文件并导入为 CPT 表."""
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 格式文件")

    try:
        import openpyxl  # noqa: F401
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端缺少 openpyxl, 请 pip install openpyxl")

    content = await file.read()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    try:
        tmp.write(content)
        tmp.close()

        result = _parse_cpt_excel(tmp.name)
        if result is None:
            raise HTTPException(
                status_code=400,
                detail="无法解析该 Excel 文件, 请检查格式或文件名 (需包含如 '发现→定位' 等关键字)",
            )

        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT * FROM cpt_tables WHERE from_phase = ? AND to_phase = ? LIMIT 1",
                (result["from_phase"], result["to_phase"]),
            ).fetchone()

            if existing is not None:
                old_data = _row_to_dict(existing)
                old_version = old_data["version"]
                _backup_version(conn, old_data["id"], old_version, old_data)
                new_version = old_version + 1
                conn.execute(
                    """UPDATE cpt_tables
                       SET name = ?, associations = ?, version = ?,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (
                        result["name"],
                        json.dumps(result["associations"], ensure_ascii=False),
                        new_version,
                        old_data["id"],
                    ),
                )
                conn.commit()
                return {"action": "updated", "id": old_data["id"], "name": result["name"]}
            else:
                new_id = _gen_id()
                conn.execute(
                    """INSERT INTO cpt_tables (id, from_phase, to_phase, name, associations)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        new_id,
                        result["from_phase"],
                        result["to_phase"],
                        result["name"],
                        json.dumps(result["associations"], ensure_ascii=False),
                    ),
                )
                conn.commit()
                return {"action": "created", "id": new_id, "name": result["name"]}
        finally:
            conn.close()
    finally:
        os.unlink(tmp.name)


# ============================================================
# 本地 Excel 文件列表 + 文件夹导入
# ============================================================

@router.get("/excel-files")
def list_excel_files() -> dict[str, Any]:
    """列出本地 贝叶斯CPT表 目录下的 Excel 文件."""
    cpt_dir = _get_cpt_excel_dir()
    if not cpt_dir.exists():
        return {"files": [], "directory": str(cpt_dir)}

    files = []
    for fp in sorted(cpt_dir.glob("*.xlsx")):
        stat = fp.stat()
        files.append({
            "name": fp.name,
            "size_bytes": stat.st_size,
            "modified": stat.st_mtime,
        })
    return {"files": files, "directory": str(cpt_dir)}


@router.post("/import-excel-folder")
def import_excel_folder(
    filename: str = Query(
        default="",
        description="指定导入的文件名 (如 'CPT_发现→定位.xlsx'), 为空则导入全部",
    ),
) -> dict[str, Any]:
    """从本地 贝叶斯CPT表 文件夹导入 Excel 文件."""
    cpt_dir = _get_cpt_excel_dir()
    if not cpt_dir.exists():
        raise HTTPException(status_code=404, detail=f"CPT表目录不存在: {cpt_dir}")

    if filename:
        target = cpt_dir / filename
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"文件不存在: {target}")
        excel_files = [target]
    else:
        excel_files = sorted(cpt_dir.glob("*.xlsx"))

    if not excel_files:
        raise HTTPException(status_code=404, detail="目录中没有 .xlsx 文件")

    conn = get_connection()
    imported = 0
    updated = 0
    errors: list[str] = []
    try:
        for fp in excel_files:
            try:
                result = _parse_cpt_excel(str(fp))
                if result is None:
                    errors.append(f"{fp.name}: 无法解析")
                    continue

                existing = conn.execute(
                    "SELECT * FROM cpt_tables WHERE from_phase = ? AND to_phase = ? LIMIT 1",
                    (result["from_phase"], result["to_phase"]),
                ).fetchone()

                if existing is not None:
                    old_data = _row_to_dict(existing)
                    _backup_version(conn, old_data["id"], old_data["version"], old_data)
                    conn.execute(
                        """UPDATE cpt_tables
                           SET name = ?, associations = ?, version = ?,
                               updated_at = CURRENT_TIMESTAMP
                           WHERE id = ?""",
                        (
                            result["name"],
                            json.dumps(result["associations"], ensure_ascii=False),
                            old_data["version"] + 1,
                            old_data["id"],
                        ),
                    )
                    updated += 1
                else:
                    new_id = _gen_id()
                    conn.execute(
                        """INSERT INTO cpt_tables (id, from_phase, to_phase, name, associations)
                           VALUES (?, ?, ?, ?, ?)""",
                        (
                            new_id,
                            result["from_phase"],
                            result["to_phase"],
                            result["name"],
                            json.dumps(result["associations"], ensure_ascii=False),
                        ),
                    )
                    imported += 1
            except Exception as exc:
                errors.append(f"{fp.name}: {exc}")

        conn.commit()
        return {
            "imported": imported,
            "updated": updated,
            "errors": errors,
            "total_files": len(excel_files),
        }
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"导入失败: {exc}")
    finally:
        conn.close()
