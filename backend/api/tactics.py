"""战法库 CRUD 端点."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/tactics", tags=["战法库"])


# ============================================================
# Request / Response 模型
# ============================================================

class TacticsCreate(BaseModel):
    """创建战法库请求."""
    model_config = {"frozen": True}

    phase: str
    name: str
    red_tactics: list[str]
    blue_tactics: list[str]
    matrix: list[list[float]]


class TacticsUpdate(BaseModel):
    """更新战法库请求."""
    model_config = {"frozen": True}

    phase: str | None = None
    name: str | None = None
    red_tactics: list[str] | None = None
    blue_tactics: list[str] | None = None
    matrix: list[list[float]] | None = None


# ============================================================
# 工具函数
# ============================================================

def _row_to_dict(row: Any) -> dict[str, Any]:
    """将数据库行转换为字典, 解析 JSON 字段."""
    d = dict(row)
    for field in ("red_tactics", "blue_tactics", "matrix"):
        if field in d and isinstance(d[field], str):
            d[field] = json.loads(d[field])
    return d


def _gen_id() -> str:
    return uuid.uuid4().hex[:8]


def _backup_version(conn: Any, library_id: str, version: int, data: dict[str, Any]) -> None:
    """将当前版本保存到 tactics_versions."""
    conn.execute(
        """INSERT INTO tactics_versions (library_id, version, data)
           VALUES (?, ?, ?)""",
        (library_id, version, json.dumps(data, ensure_ascii=False)),
    )


# ============================================================
# 端点
# ============================================================

@router.get("")
def list_tactics(phase: str | None = Query(None, description="按阶段筛选")) -> dict[str, Any]:
    """列出所有战法库, 可按阶段筛选."""
    conn = get_connection()
    try:
        if phase:
            rows = conn.execute(
                "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at DESC",
                (phase,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tactics_libraries ORDER BY created_at DESC"
            ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"tactics": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/export")
def export_tactics() -> dict[str, Any]:
    """导出所有战法库为 JSON."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM tactics_libraries ORDER BY created_at"
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"tactics": items, "total": len(items)}
    finally:
        conn.close()


@router.get("/options")
def tactics_options(phase: str = Query(..., description="杀伤链环节")) -> dict[str, Any]:
    """获取指定环节所有战法库的红蓝战法聚合去重列表."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT red_tactics, blue_tactics FROM tactics_libraries WHERE phase = ?",
            (phase,),
        ).fetchall()
        red: list[str] = []
        blue: list[str] = []
        seen_red: set[str] = set()
        seen_blue: set[str] = set()
        for r in rows:
            for t in json.loads(r["red_tactics"]) if isinstance(r["red_tactics"], str) else r["red_tactics"]:
                if t not in seen_red:
                    seen_red.add(t)
                    red.append(t)
            for t in json.loads(r["blue_tactics"]) if isinstance(r["blue_tactics"], str) else r["blue_tactics"]:
                if t not in seen_blue:
                    seen_blue.add(t)
                    blue.append(t)
        return {"red_tactics": red, "blue_tactics": blue}
    finally:
        conn.close()


@router.get("/excel-folders")
def list_excel_folders() -> dict[str, Any]:
    """列出战法库目录下所有可导入的子文件夹."""
    project_root = Path(__file__).resolve().parent.parent.parent
    base_dir = project_root / "战法库"
    if not base_dir.exists():
        return {"folders": []}

    folders = []
    for d in sorted(base_dir.iterdir(), reverse=True):
        if d.is_dir() and not d.name.startswith("."):
            xlsx_count = len(list(d.glob("*.xlsx")))
            if xlsx_count > 0:
                folders.append({"name": d.name, "xlsx_count": xlsx_count})
    return {"folders": folders}


@router.get("/export-excel")
def export_excel(phase: str = Query(..., description="杀伤链环节")) -> StreamingResponse:
    """导出指定阶段所有战法库为单个 Excel 文件."""
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端缺少 openpyxl, 请 pip install openpyxl")

    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at ASC",
            (phase,),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail=f"该阶段暂无战法库: {phase}")

        # 每个战法库生成一个 Sheet
        wb = openpyxl.Workbook()
        # 移除默认 sheet
        wb.remove(wb.active)

        for row in rows:
            lib = _row_to_dict(row)
            ws = wb.create_sheet(title=lib["name"][:31])  # Excel sheet 名最长 31 字符

            # 第一行: 空 + 蓝方战法
            ws.cell(row=1, column=1, value="红方↓ / 蓝方→")
            for j, bt in enumerate(lib["blue_tactics"]):
                ws.cell(row=1, column=j + 2, value=bt)

            # 后续行: 红方战法 + 矩阵值
            for i, rt in enumerate(lib["red_tactics"]):
                ws.cell(row=i + 2, column=1, value=rt)
                for j, val in enumerate(lib["matrix"][i] if i < len(lib["matrix"]) else []):
                    ws.cell(row=i + 2, column=j + 2, value=val)

        import io
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        wb.close()

        phase_label = {
            "discover": "发现", "locate": "定位", "track": "跟踪",
            "aim": "瞄准", "engage_attack": "红攻蓝防",
            "engage_defend": "红防蓝攻", "assess": "评估",
        }.get(phase, phase)
        filename = f"{phase_label}环节战法库.xlsx"

        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )
    finally:
        conn.close()


@router.post("/import-excel-upload")
async def import_excel_upload(
    file: UploadFile = File(...),
    phase: str = Query(..., description="杀伤链环节"),
) -> dict[str, Any]:
    """上传单个 Excel 文件并导入为战法库."""
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 格式文件")

    try:
        import openpyxl
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端缺少 openpyxl, 请 pip install openpyxl")

    import tempfile
    content = await file.read()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    try:
        tmp.write(content)
        tmp.close()

        wb = openpyxl.load_workbook(tmp.name, read_only=True, data_only=True)
        results: list[dict[str, Any]] = []

        for ws in wb.worksheets:
            sheet_rows = list(ws.iter_rows(values_only=True))
            if len(sheet_rows) < 2:
                continue

            blue_tactics = [str(c).strip() for c in sheet_rows[0][1:] if c is not None]
            if not blue_tactics:
                continue

            red_tactics: list[str] = []
            matrix: list[list[float]] = []
            for row in sheet_rows[1:]:
                if row[0] is None:
                    continue
                name = str(row[0]).strip()
                if name and name[0].isdigit() and "." in name:
                    dot_idx = name.index(".")
                    cleaned = name[dot_idx + 1:].strip()
                    if cleaned:
                        name = cleaned
                red_tactics.append(name)
                vals = []
                for c in row[1:1 + len(blue_tactics)]:
                    try:
                        vals.append(round(float(c), 4))
                    except (TypeError, ValueError):
                        import random
                        vals.append(round(random.uniform(0.40, 0.60), 4))
                matrix.append(vals)

            if red_tactics and blue_tactics:
                lib_name = ws.title or (os.path.splitext(file.filename or "")[0])
                results.append({
                    "phase": phase,
                    "name": lib_name,
                    "red_tactics": red_tactics,
                    "blue_tactics": blue_tactics,
                    "matrix": matrix,
                })

        wb.close()

        if not results:
            raise HTTPException(status_code=400, detail="无法从 Excel 文件中解析出有效战法库数据")

        conn = get_connection()
        inserted: list[dict[str, Any]] = []
        try:
            for item in results:
                new_id = _gen_id()
                conn.execute(
                    """INSERT INTO tactics_libraries (id, phase, name, red_tactics, blue_tactics, matrix)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        new_id,
                        item["phase"],
                        item["name"],
                        json.dumps(item["red_tactics"], ensure_ascii=False),
                        json.dumps(item["blue_tactics"], ensure_ascii=False),
                        json.dumps(item["matrix"], ensure_ascii=False),
                    ),
                )
                inserted.append({
                    "id": new_id,
                    "name": item["name"],
                    "phase": item["phase"],
                    "red_count": len(item["red_tactics"]),
                    "blue_count": len(item["blue_tactics"]),
                })
            conn.commit()
            return {"imported": len(inserted), "items": inserted}
        except Exception as exc:
            conn.rollback()
            raise HTTPException(status_code=400, detail=f"导入失败: {exc}")
        finally:
            conn.close()
    finally:
        os.unlink(tmp.name)


@router.get("/{tactics_id}")
def get_tactics(tactics_id: str) -> dict[str, Any]:
    """获取单个战法库."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")
        return _row_to_dict(row)
    finally:
        conn.close()


@router.get("/{tactics_id}/versions")
def get_tactics_versions(tactics_id: str) -> dict[str, Any]:
    """获取战法库版本历史."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")

        rows = conn.execute(
            "SELECT * FROM tactics_versions WHERE library_id = ? ORDER BY version DESC",
            (tactics_id,),
        ).fetchall()
        versions = []
        for r in rows:
            d = dict(r)
            if isinstance(d.get("data"), str):
                d["data"] = json.loads(d["data"])
            versions.append(d)
        return {"library_id": tactics_id, "versions": versions, "total": len(versions)}
    finally:
        conn.close()


@router.post("")
def create_tactics(body: TacticsCreate) -> dict[str, Any]:
    """创建新战法库."""
    new_id = _gen_id()
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO tactics_libraries (id, phase, name, red_tactics, blue_tactics, matrix)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                new_id,
                body.phase,
                body.name,
                json.dumps(body.red_tactics, ensure_ascii=False),
                json.dumps(body.blue_tactics, ensure_ascii=False),
                json.dumps(body.matrix, ensure_ascii=False),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (new_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.put("/{tactics_id}")
def update_tactics(tactics_id: str, body: TacticsUpdate) -> dict[str, Any]:
    """更新战法库 (自动备份旧版本)."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")

        old_data = _row_to_dict(existing)
        old_version = old_data["version"]

        # 备份当前版本
        _backup_version(conn, tactics_id, old_version, old_data)

        updates: list[str] = []
        values: list[Any] = []

        if body.phase is not None:
            updates.append("phase = ?")
            values.append(body.phase)
        if body.name is not None:
            updates.append("name = ?")
            values.append(body.name)
        if body.red_tactics is not None:
            updates.append("red_tactics = ?")
            values.append(json.dumps(body.red_tactics, ensure_ascii=False))
        if body.blue_tactics is not None:
            updates.append("blue_tactics = ?")
            values.append(json.dumps(body.blue_tactics, ensure_ascii=False))
        if body.matrix is not None:
            updates.append("matrix = ?")
            values.append(json.dumps(body.matrix, ensure_ascii=False))

        if not updates:
            return old_data

        new_version = old_version + 1
        updates.append("version = ?")
        values.append(new_version)
        updates.append("updated_at = CURRENT_TIMESTAMP")
        values.append(tactics_id)

        conn.execute(
            f"UPDATE tactics_libraries SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


@router.delete("/{tactics_id}")
def delete_tactics(tactics_id: str) -> dict[str, str]:
    """删除战法库."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")
        conn.execute("DELETE FROM tactics_versions WHERE library_id = ?", (tactics_id,))
        conn.execute("DELETE FROM tactics_libraries WHERE id = ?", (tactics_id,))
        conn.commit()
        return {"message": f"战法库 {tactics_id} 已删除"}
    finally:
        conn.close()


@router.post("/import")
def import_tactics(items: list[TacticsCreate]) -> dict[str, Any]:
    """批量导入战法库."""
    conn = get_connection()
    created: list[dict[str, Any]] = []
    try:
        for item in items:
            new_id = _gen_id()
            conn.execute(
                """INSERT INTO tactics_libraries (id, phase, name, red_tactics, blue_tactics, matrix)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    new_id,
                    item.phase,
                    item.name,
                    json.dumps(item.red_tactics, ensure_ascii=False),
                    json.dumps(item.blue_tactics, ensure_ascii=False),
                    json.dumps(item.matrix, ensure_ascii=False),
                ),
            )
            created.append({"id": new_id, "name": item.name, "phase": item.phase})
        conn.commit()
        return {"imported": len(created), "items": created}
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"导入失败: {exc}")
    finally:
        conn.close()


@router.post("/{tactics_id}/restore/{version}")
def restore_tactics_version(tactics_id: str, version: int) -> dict[str, Any]:
    """恢复战法库到指定版本."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")

        version_row = conn.execute(
            "SELECT * FROM tactics_versions WHERE library_id = ? AND version = ?",
            (tactics_id, version),
        ).fetchone()
        if version_row is None:
            raise HTTPException(
                status_code=404,
                detail=f"版本 {version} 未找到 (战法库: {tactics_id})",
            )

        # 备份当前版本
        current_data = _row_to_dict(existing)
        _backup_version(conn, tactics_id, current_data["version"], current_data)

        # 恢复目标版本
        restored = json.loads(version_row["data"]) if isinstance(version_row["data"], str) else version_row["data"]
        new_version = current_data["version"] + 1

        conn.execute(
            """UPDATE tactics_libraries
               SET phase = ?, name = ?, red_tactics = ?, blue_tactics = ?,
                   matrix = ?, version = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (
                restored["phase"],
                restored["name"],
                json.dumps(restored["red_tactics"], ensure_ascii=False) if isinstance(restored["red_tactics"], list) else restored["red_tactics"],
                json.dumps(restored["blue_tactics"], ensure_ascii=False) if isinstance(restored["blue_tactics"], list) else restored["blue_tactics"],
                json.dumps(restored["matrix"], ensure_ascii=False) if isinstance(restored["matrix"], list) else restored["matrix"],
                new_version,
                tactics_id,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


# ============================================================
# Excel 文件夹导入
# ============================================================

_PHASE_MAP: dict[str, str] = {
    "发现": "discover",
    "定位": "locate",
    "跟踪": "track",
    "瞄准": "aim",
    "红攻蓝防": "engage_attack",
    "红防蓝攻": "engage_defend",
    "评估": "assess",
}


def _parse_excel(filepath: str) -> dict[str, Any] | None:
    """解析单个 Excel 战法库文件, 返回 TacticsCreate 兼容字典."""
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端缺少 openpyxl, 请 pip install openpyxl")

    wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        return None

    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        return None

    # 第一行: 蓝方战法 (跳过 A1)
    blue_tactics = [str(c).strip() for c in rows[0][1:] if c is not None]
    if not blue_tactics:
        return None

    red_tactics: list[str] = []
    matrix: list[list[float]] = []
    for row in rows[1:]:
        if row[0] is None:
            continue
        name = str(row[0]).strip()
        # 清理序号前缀 (如 "14.综合毁伤评估模型" → "综合毁伤评估模型")
        if name and name[0].isdigit() and "." in name:
            dot_idx = name.index(".")
            cleaned = name[dot_idx + 1:].strip()
            if cleaned:
                name = cleaned
        red_tactics.append(name)
        vals = []
        for c in row[1:1 + len(blue_tactics)]:
            try:
                vals.append(round(float(c), 4))
            except (TypeError, ValueError):
                # 非数值单元格: 用随机值代替固定 0.5, 避免系统性压缩方差
                import random
                vals.append(round(random.uniform(0.40, 0.60), 4))
        matrix.append(vals)

    wb.close()

    # 从文件名推断 phase
    basename = os.path.basename(filepath)
    phase = None
    for keyword in ("红攻蓝防", "红防蓝攻", "发现", "定位", "跟踪", "瞄准", "评估"):
        if keyword in basename:
            phase = _PHASE_MAP[keyword]
            break
    if phase is None:
        return None

    # 从文件名生成友好名称
    lib_name = os.path.splitext(basename)[0]
    if "_" in lib_name:
        lib_name = lib_name.split("_", 1)[1]

    return {
        "phase": phase,
        "name": lib_name,
        "red_tactics": red_tactics,
        "blue_tactics": blue_tactics,
        "matrix": matrix,
    }


@router.post("/import-excel-folder")
def import_excel_folder(
    folder: str = Query(
        default="",
        description="Excel 文件夹名 (战法库/ 下的子目录名), 如 '20260330'",
    ),
) -> dict[str, Any]:
    """扫描指定文件夹中的 Excel 文件并批量导入为战法库."""
    project_root = Path(__file__).resolve().parent.parent.parent
    base_dir = project_root / "战法库"

    if folder:
        target_dir = base_dir / folder
    else:
        subdirs = sorted(
            [d for d in base_dir.iterdir() if d.is_dir()],
            key=lambda d: d.name,
            reverse=True,
        )
        if not subdirs:
            raise HTTPException(status_code=404, detail="战法库目录下没有子文件夹")
        target_dir = subdirs[0]

    if not target_dir.exists() or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"文件夹不存在: {target_dir}")

    excel_files = sorted(target_dir.glob("*.xlsx"))
    if not excel_files:
        raise HTTPException(status_code=404, detail=f"文件夹中没有 .xlsx 文件: {target_dir}")

    parsed: list[dict[str, Any]] = []
    errors: list[str] = []
    for fp in excel_files:
        try:
            result = _parse_excel(str(fp))
            if result:
                parsed.append(result)
            else:
                errors.append(f"{fp.name}: 无法解析或识别环节")
        except Exception as exc:
            errors.append(f"{fp.name}: {exc}")

    if not parsed:
        raise HTTPException(status_code=400, detail=f"没有成功解析的文件. 错误: {errors}")

    conn = get_connection()
    updated: list[dict[str, Any]] = []
    inserted: list[dict[str, Any]] = []
    try:
        for item in parsed:
            existing = conn.execute(
                "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at ASC LIMIT 1",
                (item["phase"],),
            ).fetchone()

            if existing is not None:
                old_data = _row_to_dict(existing)
                _backup_version(conn, old_data["id"], old_data["version"], old_data)
                conn.execute(
                    """UPDATE tactics_libraries
                       SET name = ?, red_tactics = ?, blue_tactics = ?,
                           matrix = ?, version = 1, updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (
                        item["name"],
                        json.dumps(item["red_tactics"], ensure_ascii=False),
                        json.dumps(item["blue_tactics"], ensure_ascii=False),
                        json.dumps(item["matrix"], ensure_ascii=False),
                        old_data["id"],
                    ),
                )
                updated.append({
                    "id": old_data["id"],
                    "name": item["name"],
                    "phase": item["phase"],
                    "red_count": len(item["red_tactics"]),
                    "blue_count": len(item["blue_tactics"]),
                })
            else:
                new_id = _gen_id()
                conn.execute(
                    """INSERT INTO tactics_libraries (id, phase, name, red_tactics, blue_tactics, matrix)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        new_id,
                        item["phase"],
                        item["name"],
                        json.dumps(item["red_tactics"], ensure_ascii=False),
                        json.dumps(item["blue_tactics"], ensure_ascii=False),
                        json.dumps(item["matrix"], ensure_ascii=False),
                    ),
                )
                inserted.append({
                    "id": new_id,
                    "name": item["name"],
                    "phase": item["phase"],
                    "red_count": len(item["red_tactics"]),
                    "blue_count": len(item["blue_tactics"]),
                })

        conn.commit()
        return {
            "imported": len(inserted) + len(updated),
            "inserted": len(inserted),
            "updated": len(updated),
            "items": inserted + updated,
            "errors": errors,
            "source_folder": str(target_dir),
        }
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"导入失败: {exc}")
    finally:
        conn.close()
