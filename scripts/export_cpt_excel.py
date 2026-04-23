"""导出贝叶斯CPT表为Excel文件."""
import sqlite3
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: pip install openpyxl")
    sys.exit(1)

DB_PATH = Path(__file__).resolve().parent.parent / "backend" / "data" / "game_system.db"
OUT_DIR = Path(__file__).resolve().parent.parent / "贝叶斯CPT表"
OUT_DIR.mkdir(exist_ok=True)

PHASE_LABELS = {
    "discover": "发现", "locate": "定位", "track": "跟踪", "aim": "瞄准",
    "engage_attack": "交战(攻)", "engage_defend": "交战(防)", "assess": "评估",
}

# Heatmap colors (bg, font) matching frontend
def heat_colors(v):
    if v >= 1.0:   return "D6EAF8", "2471A3"
    if v >= 0.85:  return "D5F5E3", "1E8449"
    if v >= 0.7:   return "E8F8F5", "27AE60"
    if v >= 0.5:   return "FEF9E7", "B7950B"
    if v >= 0.3:   return "FDEBD0", "CA6F1E"
    if v >= 0.15:  return "FADBD8", "CB4335"
    return "F9EBEA", "E74C3C"


def parse_matrix(associations):
    src_set, tgt_set = [], []
    seen_src, seen_tgt = set(), set()
    for key in associations:
        s, t = key.split("→")
        if s not in seen_src:
            seen_src.add(s)
            src_set.append(s)
        if t not in seen_tgt:
            seen_tgt.add(t)
            tgt_set.append(t)
    matrix = []
    for src in src_set:
        row = []
        for tgt in tgt_set:
            row.append(associations.get(f"{src}→{tgt}", 0.0))
        matrix.append(row)
    return src_set, tgt_set, matrix


def export_cpt(row_data):
    name = row_data["name"]
    from_phase = row_data["from_phase"]
    to_phase = row_data["to_phase"]
    associations = json.loads(row_data["associations"]) if isinstance(row_data["associations"], str) else row_data["associations"]

    if not associations:
        print(f"  SKIP {name}: no associations")
        return

    sources, targets, matrix = parse_matrix(associations)
    from_label = PHASE_LABELS.get(from_phase, from_phase)
    to_label = PHASE_LABELS.get(to_phase, to_phase)

    wb = Workbook()
    ws = wb.active
    ws.title = f"{from_label}→{to_label}"

    # Styles
    header_font = Font(bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
    corner_fill = PatternFill(start_color="1A5276", end_color="1A5276", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="BDC3C7"),
        right=Side(style="thin", color="BDC3C7"),
        top=Side(style="thin", color="BDC3C7"),
        bottom=Side(style="thin", color="BDC3C7"),
    )
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # Corner cell
    c = ws.cell(row=1, column=1, value=f"{from_label} ↓ \\ {to_label} →")
    c.font = Font(bold=True, size=10, color="FFFFFF")
    c.fill = corner_fill
    c.alignment = center
    c.border = thin_border

    # Column headers (targets)
    for j, tgt in enumerate(targets):
        c = ws.cell(row=1, column=j + 2, value=tgt)
        c.font = header_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = thin_border

    # Row headers + data
    row_header_fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
    for i, src in enumerate(sources):
        # Row header
        c = ws.cell(row=i + 2, column=1, value=src)
        c.font = header_font
        c.fill = row_header_fill
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c.border = thin_border

        # Data cells
        for j, val in enumerate(matrix[i]):
            c = ws.cell(row=i + 2, column=j + 2, value=round(val, 4))
            bg, fg = heat_colors(val)
            c.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
            c.font = Font(size=10, color=fg, bold=val >= 0.7)
            c.alignment = center
            c.border = thin_border
            c.number_format = "0.00"

    # Column widths
    ws.column_dimensions["A"].width = 28
    for j in range(len(targets)):
        col_letter = get_column_letter(j + 2)
        ws.column_dimensions[col_letter].width = 14

    # Row heights
    ws.row_dimensions[1].height = 40
    for i in range(len(sources)):
        ws.row_dimensions[i + 2].height = 22

    # Freeze panes
    ws.freeze_panes = "B2"

    filename = f"CPT_{from_label}→{to_label}.xlsx"
    filepath = OUT_DIR / filename
    wb.save(str(filepath))
    print(f"  {filename} ({len(sources)}×{len(targets)})")


# Main
conn = sqlite3.connect(str(DB_PATH))
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM cpt_tables ORDER BY from_phase, to_phase").fetchall()
conn.close()

print(f"Exporting {len(rows)} CPT tables...")
for r in rows:
    export_cpt(dict(r))
print("Done")
