"""图片上传管理端点."""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile, File

from backend.data.database import get_connection

router = APIRouter(prefix="/uploads", tags=["图片上传"])

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
VALID_PHASES = frozenset({
    "discover", "locate", "track", "aim",
    "engage_attack", "engage_defend", "assess",
})
UPLOAD_BASE = Path(__file__).parent.parent / "data" / "uploads"


def _sanitize_filename(name: str) -> str:
    """Remove special characters from filename, keep extension."""
    stem = Path(name).stem
    ext = Path(name).suffix.lower()
    # Keep only alphanumeric, Chinese chars, hyphens, underscores
    cleaned = re.sub(r"[^\w\u4e00-\u9fff\-]", "_", stem)
    cleaned = cleaned[:80]  # truncate long names
    return f"{cleaned}{ext}"


def _row_to_dict(row: Any) -> dict[str, Any]:
    """Convert DB row to response dict with computed url."""
    d = dict(row)
    d["url"] = f"/uploads/{d['scenario_id']}/{d['phase']}/{d['filename']}"
    return d


def _gen_id() -> str:
    return uuid.uuid4().hex[:8]


@router.post("/{scenario_id}/{phase}")
async def upload_images(
    scenario_id: str,
    phase: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """上传一个或多个图片到指定场景的指定环节."""
    if phase not in VALID_PHASES:
        raise HTTPException(
            status_code=400,
            detail=f"无效的环节: {phase}, 允许值: {', '.join(sorted(VALID_PHASES))}",
        )

    if not files:
        raise HTTPException(status_code=400, detail="未提供文件")

    # Validate all files first
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件格式: {ext}, 允许: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            )

    upload_dir = UPLOAD_BASE / scenario_id / phase
    os.makedirs(upload_dir, exist_ok=True)

    created: list[dict[str, Any]] = []
    conn = get_connection()
    try:
        for f in files:
            content = await f.read()
            size = len(content)

            if size > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"文件 {f.filename} 超过大小限制 (最大 {MAX_FILE_SIZE // (1024 * 1024)}MB)",
                )

            sanitized = _sanitize_filename(f.filename or "image.png")
            unique_name = f"{_gen_id()}_{sanitized}"
            file_path = upload_dir / unique_name

            with open(file_path, "wb") as fh:
                fh.write(content)

            image_id = _gen_id()
            conn.execute(
                """INSERT INTO upload_images (id, scenario_id, phase, filename, original_name, size_bytes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (image_id, scenario_id, phase, unique_name, f.filename or "image.png", size),
            )

            created.append({
                "id": image_id,
                "scenario_id": scenario_id,
                "phase": phase,
                "filename": unique_name,
                "original_name": f.filename or "image.png",
                "size_bytes": size,
                "url": f"/uploads/{scenario_id}/{phase}/{unique_name}",
            })

        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"上传失败: {exc}") from exc
    finally:
        conn.close()

    return {"images": created, "count": len(created)}


@router.get("/{scenario_id}/{phase}")
def list_images(scenario_id: str, phase: str) -> dict[str, Any]:
    """列出指定场景和环节的所有图片."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM upload_images WHERE scenario_id = ? AND phase = ? ORDER BY created_at DESC",
            (scenario_id, phase),
        ).fetchall()
        items = [_row_to_dict(r) for r in rows]
        return {"images": items, "count": len(items)}
    finally:
        conn.close()


@router.delete("/{image_id}")
def delete_image(image_id: str) -> dict[str, str]:
    """删除单个图片."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM upload_images WHERE id = ?", (image_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"图片未找到: {image_id}")

        d = dict(row)
        file_path = UPLOAD_BASE / d["scenario_id"] / d["phase"] / d["filename"]

        # Delete file from disk (ignore if already gone)
        try:
            os.remove(file_path)
        except FileNotFoundError:
            pass

        conn.execute("DELETE FROM upload_images WHERE id = ?", (image_id,))
        conn.commit()
        return {"message": f"图片 {d['original_name']} 已删除"}
    finally:
        conn.close()
