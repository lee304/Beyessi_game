# -*- coding: utf-8 -*-
"""分析所有环节战法库矩阵的鞍点情况.

对每个环节的收益矩阵检测:
1. 鞍点是否存在 (maximin vs minimax)
2. 行最小值分布 (哪些战法可能构成纯策略)
3. 占优策略检测
4. 混合策略潜力评估
"""

from __future__ import annotations

import io
import json
import sqlite3
import sys
from pathlib import Path

# Windows 控制台 UTF-8 输出
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import numpy as np

# 添加项目根目录到 path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.data.database import get_connection

# 阶段中文标签
PHASE_LABELS: dict[str, str] = {
    "discover": "发现",
    "locate": "定位",
    "track": "跟踪",
    "aim": "瞄准",
    "engage_attack": "交战(攻)",
    "engage_defend": "交战(防)",
    "assess": "评估",
}


def load_all_tactics_libraries() -> list[dict]:
    """从数据库加载所有战法库."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM tactics_libraries ORDER BY phase, created_at DESC"
        ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            for field in ("red_tactics", "blue_tactics", "matrix"):
                if field in d and isinstance(d[field], str):
                    d[field] = json.loads(d[field])
            results.append(d)
        return results
    finally:
        conn.close()


def analyze_matrix(
    matrix: list[list[float]],
    red_tactics: list[str],
    blue_tactics: list[str],
) -> dict:
    """分析单个收益矩阵的鞍点和占优情况."""
    A = np.array(matrix, dtype=float)
    m, n = A.shape

    # 1. 行最小值和列最大值
    row_mins = A.min(axis=1)           # 每行最小值
    col_maxes = A.max(axis=0)          # 每列最大值
    row_min_cols = A.argmin(axis=1)    # 每行最小值在哪一列

    maximin = float(row_mins.max())    # 行玩家保底 (max of row mins)
    minimax = float(col_maxes.min())   # 列玩家最优 (min of col maxes)
    maximin_row = int(row_mins.argmax())
    minimax_col = int(col_maxes.argmin())

    # 鞍点检测 (允许浮点误差)
    has_saddle_point = abs(maximin - minimax) < 1e-6

    # 实际鞍点: A[i][j] 同时是行最小和列最大
    saddle_points = []
    for i in range(m):
        for j in range(n):
            if abs(A[i, j] - row_mins[i]) < 1e-6 and abs(A[i, j] - col_maxes[j]) < 1e-6:
                saddle_points.append((i, j, float(A[i, j])))

    # 2. 行最小值排序
    row_min_sorted = sorted(
        [(i, float(row_mins[i]), red_tactics[i]) for i in range(m)],
        key=lambda x: x[1],
        reverse=True,
    )

    # Top 行之间差距
    top_gap = row_min_sorted[0][1] - row_min_sorted[1][1] if m > 1 else 0.0

    # 3. 弱占优检测
    dominated_rows = []
    for i in range(m):
        for j in range(m):
            if i == j:
                continue
            if np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                dominated_rows.append((i, j))  # 行i被行j占优
                break

    # 4. 行间/列间方差
    row_means = A.mean(axis=1)
    col_means = A.mean(axis=0)

    return {
        "shape": (m, n),
        "maximin": maximin,
        "minimax": minimax,
        "maximin_row": maximin_row,
        "maximin_tactic": red_tactics[maximin_row],
        "minimax_col": minimax_col,
        "minimax_tactic": blue_tactics[minimax_col],
        "has_saddle_point": has_saddle_point,
        "saddle_points": saddle_points,
        "row_min_sorted": row_min_sorted,
        "top_gap": top_gap,
        "dominated_rows": dominated_rows,
        "row_min_std": float(row_mins.std()),
        "row_mean_std": float(row_means.std()),
        "col_mean_std": float(col_means.std()),
        "overall_mean": float(A.mean()),
        "overall_std": float(A.std()),
    }


def print_analysis(phase: str, lib_name: str, analysis: dict) -> None:
    """打印单个环节的分析结果."""
    label = PHASE_LABELS.get(phase, phase)
    m, n = analysis["shape"]

    print(f"\n{'=' * 70}")
    print(f"  {label}环节 ({phase})  |  {lib_name}")
    print(f"  矩阵大小: {m}红 × {n}蓝")
    print(f"{'=' * 70}")

    # 鞍点
    saddle = "✅ 存在" if analysis["has_saddle_point"] else "❌ 不存在"
    print(f"\n  鞍点: {saddle}")
    print(f"  maximin (行玩家保底) = {analysis['maximin']:.4f}  ← {analysis['maximin_tactic']}")
    print(f"  minimax (列玩家最优) = {analysis['minimax']:.4f}  ← {analysis['minimax_tactic']}")
    gap = analysis["minimax"] - analysis["maximin"]
    print(f"  minimax - maximin = {gap:.4f}  {'(鞍点)' if abs(gap) < 1e-6 else '(有混合策略空间)'}")

    if analysis["saddle_points"]:
        print(f"\n  鞍点位置:")
        for i, j, v in analysis["saddle_points"]:
            print(f"    [{i},{j}] = {v:.4f}")

    # 行最小值排序 (top 5)
    print(f"\n  行最小值排序 (Top 5):")
    print(f"  {'排名':<4} {'行最小值':<10} {'红方战法'}")
    print(f"  {'-' * 50}")
    for rank, (idx, val, name) in enumerate(analysis["row_min_sorted"][:5], 1):
        marker = " ★" if rank == 1 else ""
        print(f"  {rank:<4} {val:<10.4f} {name}{marker}")

    top_gap = analysis["top_gap"]
    print(f"\n  Top-1 与 Top-2 行最小值差距: {top_gap:.4f}")
    if top_gap > 0.03:
        print(f"  ⚠️  差距 > 0.03，LP 极可能产生纯策略")
    elif top_gap > 0.01:
        print(f"  ⚠  差距在 0.01~0.03，LP 可能产生近似纯策略")
    else:
        print(f"  ✅ 差距 < 0.01，LP 大概率产生混合策略")

    # 占优行
    if analysis["dominated_rows"]:
        print(f"\n  被占优的行 ({len(analysis['dominated_rows'])} 个):")
        sorted_rows = analysis["row_min_sorted"]
        tactic_map = {idx: name for idx, _, name in sorted_rows}
        for dominated, dominator in analysis["dominated_rows"][:5]:
            d_name = tactic_map.get(dominated, f"Row{dominated}")
            r_name = tactic_map.get(dominator, f"Row{dominator}")
            print(f"    {d_name} 被 {r_name} 弱占优")

    # 统计指标
    print(f"\n  统计指标:")
    print(f"    行最小值标准差:  {analysis['row_min_std']:.4f}")
    print(f"    行均值标准差:    {analysis['row_mean_std']:.4f}")
    print(f"    列均值标准差:    {analysis['col_mean_std']:.4f}")
    print(f"    整体均值:        {analysis['overall_mean']:.4f}")
    print(f"    整体标准差:      {analysis['overall_std']:.4f}")

    # 混合策略评估
    print(f"\n  混合策略潜力评估:")
    if analysis["has_saddle_point"]:
        print(f"    🔴 存在鞍点 → 纯策略是最优解")
        print(f"    建议: 调整矩阵值使 maximin < minimax")
    elif top_gap > 0.03:
        print(f"    🟡 虽无严格鞍点，但 top 行差距大 → 近似纯策略")
        print(f"    建议: 缩小 top 行之间的行最小值差距")
    else:
        print(f"    🟢 有混合策略空间 → LP 应产生混合策略")


def print_summary(all_analyses: list[tuple[str, str, dict]]) -> None:
    """打印汇总表."""
    print(f"\n\n{'=' * 70}")
    print(f"  汇总")
    print(f"{'=' * 70}")
    print(f"\n  {'环节':<12} {'大小':<8} {'鞍点':<6} {'maximin':<9} {'minimax':<9} {'差距':<8} {'Top差距':<8} {'评估'}")
    print(f"  {'-' * 80}")

    for phase, lib_name, a in all_analyses:
        label = PHASE_LABELS.get(phase, phase)
        m, n = a["shape"]
        saddle = "是" if a["has_saddle_point"] else "否"
        gap = a["minimax"] - a["maximin"]
        top_gap = a["top_gap"]

        if a["has_saddle_point"]:
            verdict = "🔴 纯策略"
        elif top_gap > 0.03:
            verdict = "🟡 近似纯"
        else:
            verdict = "🟢 混合策略"

        print(
            f"  {label:<10} {m}×{n:<5} {saddle:<6} "
            f"{a['maximin']:<9.4f} {a['minimax']:<9.4f} {gap:<8.4f} {top_gap:<8.4f} {verdict}"
        )


def main() -> None:
    print("加载战法库数据...")
    libraries = load_all_tactics_libraries()

    if not libraries:
        print("数据库中没有战法库数据！")
        print("请先通过前端导入战法库或运行 insert_demo_data.py")
        return

    print(f"共找到 {len(libraries)} 个战法库\n")

    # 按环节分组 (每个环节取最新的一个)
    phase_libs: dict[str, dict] = {}
    for lib in libraries:
        phase = lib["phase"]
        if phase not in phase_libs:
            phase_libs[phase] = lib

    all_analyses: list[tuple[str, str, dict]] = []

    for phase in [
        "discover", "locate", "track", "aim",
        "engage_attack", "engage_defend", "assess",
    ]:
        if phase not in phase_libs:
            print(f"\n  ⚠ {PHASE_LABELS.get(phase, phase)}环节: 无战法库数据")
            continue

        lib = phase_libs[phase]
        analysis = analyze_matrix(
            lib["matrix"],
            lib["red_tactics"],
            lib["blue_tactics"],
        )
        print_analysis(phase, lib["name"], analysis)
        all_analyses.append((phase, lib["name"], analysis))

    if all_analyses:
        print_summary(all_analyses)

    # 额外分析: 评估环节的子集情况
    if "assess" in phase_libs:
        print(f"\n\n{'=' * 70}")
        print(f"  附加分析: 评估环节蓝方子集对鞍点的影响")
        print(f"{'=' * 70}")

        lib = phase_libs["assess"]
        A = np.array(lib["matrix"], dtype=float)
        blue_tactics = lib["blue_tactics"]
        red_tactics = lib["red_tactics"]
        m, n = A.shape

        # 检查选择不同数量的蓝方战法时鞍点变化
        print(f"\n  完整矩阵: {m}红 × {n}蓝")

        # 模拟用户选择 8 个蓝方战法的情况
        # 尝试所有可能的 8-蓝方子集中，有多少比例存在鞍点
        from itertools import combinations

        if n >= 8:
            total_combos = 0
            saddle_combos = 0
            mixed_combos = 0

            for cols in combinations(range(n), 8):
                sub_matrix = A[:, list(cols)]
                row_mins = sub_matrix.min(axis=1)
                col_maxes = sub_matrix.max(axis=0)
                maximin = row_mins.max()
                minimax = col_maxes.min()
                total_combos += 1
                if abs(maximin - minimax) < 1e-6:
                    saddle_combos += 1
                else:
                    mixed_combos += 1

            print(f"\n  从 {n} 个蓝方战法中选 8 个的所有组合: {total_combos}")
            print(f"  存在鞍点(纯策略)的组合数: {saddle_combos} ({100*saddle_combos/total_combos:.1f}%)")
            print(f"  无鞍点(混合策略)的组合数: {mixed_combos} ({100*mixed_combos/total_combos:.1f}%)")

            if mixed_combos > 0:
                print(f"\n  ✅ 存在可以产生混合策略的蓝方组合！")
                print(f"  以下是一些能产生混合策略的蓝方战法组合 (前3个):")
                count = 0
                for cols in combinations(range(n), 8):
                    sub_matrix = A[:, list(cols)]
                    row_mins = sub_matrix.min(axis=1)
                    col_maxes = sub_matrix.max(axis=0)
                    maximin = row_mins.max()
                    minimax = col_maxes.min()
                    if abs(maximin - minimax) >= 1e-6:
                        gap = minimax - maximin
                        blue_names = [blue_tactics[c] for c in cols]
                        print(f"\n    组合 {count+1} (gap={gap:.4f}):")
                        for bn in blue_names:
                            print(f"      - {bn}")
                        count += 1
                        if count >= 3:
                            break


if __name__ == "__main__":
    main()
