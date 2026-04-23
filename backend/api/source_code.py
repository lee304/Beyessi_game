"""源码查看/编辑端点."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter(prefix="/source", tags=["源码"])

# 允许浏览的根目录 (限定在 categories 下)
_CATEGORIES_ROOT = Path(__file__).resolve().parent.parent / "categories"


# ============================================================
# Request 模型
# ============================================================

class WriteFileRequest(BaseModel):
    """写文件请求."""
    model_config = {"frozen": True}

    path: str
    content: str


# ============================================================
# 工具函数
# ============================================================

def _safe_resolve(relative_path: str) -> Path:
    """安全解析路径, 防止目录遍历攻击."""
    resolved = (_CATEGORIES_ROOT / relative_path).resolve()
    if not str(resolved).startswith(str(_CATEGORIES_ROOT)):
        raise HTTPException(status_code=403, detail="禁止访问此路径")
    return resolved


def _build_tree(root: Path, prefix: str = "") -> list[dict[str, Any]]:
    """递归构建文件树."""
    items: list[dict[str, Any]] = []
    if not root.is_dir():
        return items

    entries = sorted(root.iterdir(), key=lambda p: (not p.is_dir(), p.name))
    for entry in entries:
        # 跳过 __pycache__ 和隐藏文件
        if entry.name.startswith((".", "__pycache__")):
            continue

        rel = str(entry.relative_to(_CATEGORIES_ROOT)).replace("\\", "/")
        if entry.is_dir():
            items.append({
                "name": entry.name,
                "path": rel,
                "type": "directory",
                "children": _build_tree(entry, rel),
            })
        else:
            items.append({
                "name": entry.name,
                "path": rel,
                "type": "file",
                "size": entry.stat().st_size,
            })
    return items


# ============================================================
# 端点
# ============================================================

@router.get("/tree")
def get_file_tree() -> dict[str, Any]:
    """获取 backend/categories/ 的文件树."""
    if not _CATEGORIES_ROOT.is_dir():
        raise HTTPException(status_code=404, detail="categories 目录不存在")
    tree = _build_tree(_CATEGORIES_ROOT)
    return {"root": "backend/categories", "tree": tree}


@router.get("/read")
def read_file(path: str = Query(..., description="相对于 categories/ 的文件路径")) -> dict[str, Any]:
    """读取文件内容."""
    resolved = _safe_resolve(path)
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail=f"文件不存在: {path}")
    try:
        content = resolved.read_text(encoding="utf-8")
        return {
            "path": path,
            "content": content,
            "size": len(content),
            "lines": content.count("\n") + 1,
        }
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="文件不是有效的 UTF-8 文本")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"读取文件失败: {exc}")


@router.put("/write")
def write_file(body: WriteFileRequest) -> dict[str, Any]:
    """写入文件内容."""
    resolved = _safe_resolve(body.path)

    # 确保不会创建新目录 (只允许写入已有目录下的文件)
    if not resolved.parent.is_dir():
        raise HTTPException(status_code=400, detail="目标目录不存在")

    # 只允许写入 .py 文件
    if resolved.suffix != ".py":
        raise HTTPException(status_code=400, detail="只允许编辑 .py 文件")

    try:
        resolved.write_text(body.content, encoding="utf-8")
        return {
            "path": body.path,
            "message": "文件已保存",
            "size": len(body.content),
            "lines": body.content.count("\n") + 1,
        }
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"写入文件失败: {exc}")
