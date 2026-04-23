# -*- coding: utf-8 -*-
"""将数据库中调整后的战法库矩阵导出为 Excel 文件.

用法:
  python scripts/export_rebalanced_excel.py
  # 输出到 战法库/rebalanced/ 目录
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from backend.data.database import get_connection

PHASE_ORDER = [
    "discover", "locate", "track", "aim",
    "engage_attack", "engage_defend", "assess",
]

PHASE_FILENAMES: dict[str, str] = {
    "discover": "图8-1_发现环节红蓝对抗战法库",
    "locate": "图8-2_定位环节红蓝对抗战法库",
    "track": "图8-3_跟踪环节红蓝对抗战法库",
    "aim": "图8-4_瞄准环节红蓝对抗战法库",
    "engage_attack": "图8-5_交战环节红攻蓝防对抗战法库",
    "engage_defend": "图8-6_交战环节红防蓝攻对抗战法库",
    "assess": "图8-7_评估环节红蓝对抗战法库",
}

PHASE_LABELS: dict[str, str] = {
    "discover": "发现",
    "locate": "定位",
    "track": "跟踪",
    "aim": "瞄准",
    "engage_attack": "交战(攻)",
    "engage_defend": "交战(防)",
    "assess": "评估",
}


def load_all_libraries() -> dict[str, dict]:
    """从数据库加载所有战法库 (每个环节取最新)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM tactics_libraries ORDER BY phase, created_at DESC"
        ).fetchall()
        libs: dict[str, dict] = {}
        for r in rows:
            d = dict(r)
            phase = d["phase"]
            if phase in libs:
                continue
            for field in ("red_tactics", "blue_tactics", "matrix"):
                if field in d and isinstance(d[field], str):
                    d[field] = json.loads(d[field])
            libs[phase] = d
        return libs
    finally:
        conn.close()


def export_phase(lib: dict, output_path: str) -> None:
    """将单个环节的战法库导出为 Excel."""
    red_tactics: list[str] = lib["red_tactics"]
    blue_tactics: list[str] = lib["blue_tactics"]
    matrix: list[list[float]] = lib["matrix"]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "战法库"

    # 样式
    header_font = Font(bold=True, size=11)
    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # A1: 空 (红方\蓝方 标注)
    ws.cell(row=1, column=1, value="红方 ↓ \\ 蓝方 →")
    ws.cell(row=1, column=1).font = header_font
    ws.cell(row=1, column=1).alignment = center
    ws.cell(row=1, column=1).fill = header_fill
    ws.cell(row=1, column=1).border = thin_border

    # 第一行: 蓝方战法名称
    for j, bt in enumerate(blue_tactics):
        cell = ws.cell(row=1, column=j + 2, value=bt)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center
        cell.border = thin_border

    # 数据行
    for i, rt in enumerate(red_tactics):
        # 红方战法名称
        cell = ws.cell(row=i + 2, column=1, value=rt)
        cell.font = Font(bold=True, size=11)
        cell.fill = red_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = thin_border

        # 矩阵值
        for j in range(len(blue_tactics)):
            val = matrix[i][j] if i < len(matrix) and j < len(matrix[i]) else 0.5
            cell = ws.cell(row=i + 2, column=j + 2, value=round(val, 4))
            cell.alignment = center
            cell.border = thin_border
            cell.number_format = "0.0000"

    # 列宽
    ws.column_dimensions["A"].width = 30
    for j in range(len(blue_tactics)):
        col_letter = get_column_letter(j + 2)
        ws.column_dimensions[col_letter].width = 16

    wb.save(output_path)


def main() -> None:
    output_dir = PROJECT_ROOT / "战法库" / "rebalanced"
    output_dir.mkdir(parents=True, exist_ok=True)

    libs = load_all_libraries()
    if not libs:
        print("数据库中没有战法库数据!")
        return

    print(f"导出目录: {output_dir}\n")

    for phase in PHASE_ORDER:
        if phase not in libs:
            print(f"  {PHASE_LABELS.get(phase, phase)}: 无数据, 跳过")
            continue

        lib = libs[phase]
        filename = PHASE_FILENAMES.get(phase, phase) + ".xlsx"
        output_path = str(output_dir / filename)

        m = len(lib["red_tactics"])
        n = len(lib["blue_tactics"])
        version = lib.get("version", "?")

        export_phase(lib, output_path)
        print(f"  {PHASE_LABELS.get(phase, phase):<10} {m}×{n}  version={version}  → {filename}")

    print(f"\n导出完成! 共 {len(libs)} 个文件 → {output_dir}")


if __name__ == "__main__":
    main()
