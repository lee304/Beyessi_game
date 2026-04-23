# -*- coding: utf-8 -*-
"""调整战法库矩阵消除鞍点 — 缩小行最小值差距.

策略:
1. 找到占优行 (行最小值最高的行)
2. 在占优行中找到"最佳反制列" (该行值相对较低的列), 进一步降低这些值
3. 对次优行 (行最小值排名 2-4), 在某些列上提升值
4. 目标: 让 top 行的行最小值差距 < 0.02, 使 LP 产生混合策略
5. 保持整体矩阵的合理性 (值在 [0.30, 0.95] 范围内)

用法:
  python scripts/rebalance_matrix.py              # 预览模式 (不写入数据库)
  python scripts/rebalance_matrix.py --apply       # 应用调整到数据库
"""

from __future__ import annotations

import io
import json
import sys
from copy import deepcopy
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.data.database import get_connection

PHASE_LABELS: dict[str, str] = {
    "discover": "发现",
    "locate": "定位",
    "track": "跟踪",
    "aim": "瞄准",
    "engage_attack": "交战(攻)",
    "engage_defend": "交战(防)",
    "assess": "评估",
}

# 需要调整的环节 (所有7个环节, 不仅限于有鞍点的)
ALL_PHASES = ["discover", "locate", "track", "aim", "engage_attack", "engage_defend", "assess"]

# 调整参数
TARGET_TOP_GAP = 0.015      # 目标: top-1 和 top-2 的行最小值差距 < 此值
MAX_ADJUSTMENT = 0.12       # 单个值的最大调整幅度
VALUE_MIN = 0.30            # 值下限
VALUE_MAX = 0.95            # 值上限
NUM_TOP_ROWS = 4            # 考虑 top N 行进行调整


def load_tactics_library(phase: str) -> dict | None:
    """加载指定环节的战法库."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at DESC LIMIT 1",
            (phase,),
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        for field in ("red_tactics", "blue_tactics", "matrix"):
            if field in d and isinstance(d[field], str):
                d[field] = json.loads(d[field])
        return d
    finally:
        conn.close()


def check_saddle_point(A: np.ndarray) -> tuple[bool, float, float]:
    """检测鞍点. 返回 (是否有鞍点, maximin, minimax)."""
    row_mins = A.min(axis=1)
    col_maxes = A.max(axis=0)
    maximin = float(row_mins.max())
    minimax = float(col_maxes.min())
    return abs(maximin - minimax) < 1e-6, maximin, minimax


def rebalance_matrix(
    matrix: list[list[float]],
    red_tactics: list[str],
    blue_tactics: list[str],
    phase: str,
) -> tuple[list[list[float]], list[str]]:
    """调整矩阵消除鞍点.

    核心思路:
    鞍点 A[i,j] 同时满足: (1) 是第i行最小值  (2) 是第j列最大值
    要消除鞍点, 需要让某个其他行在鞍点列j上有更大的值 (破坏条件2),
    或者让第i行在某个其他列上有更小的值 (使鞍点不再是行最小值).

    策略:
    1. 找到所有鞍点 A[i,j]
    2. 对每个鞍点: 在列j上提升另一个行的值使其超过 A[i,j] (破坏列最大值条件)
    3. 同时降低占优行在其最小值列的值, 缩小行间差距
    4. 提升次优行的行最小值

    返回 (新矩阵, 调整日志列表).
    """
    A = np.array(matrix, dtype=float)
    m, n = A.shape
    original = A.copy()
    logs: list[str] = []

    row_mins = A.min(axis=1)
    sorted_indices = np.argsort(row_mins)[::-1]

    top_row = sorted_indices[0]
    top_min = float(row_mins[top_row])
    second_min = float(row_mins[sorted_indices[1]]) if m > 1 else top_min

    logs.append(f"当前 top-1: {red_tactics[top_row]} (行min={top_min:.4f})")
    logs.append(f"当前 top-2: {red_tactics[sorted_indices[1]]} (行min={second_min:.4f})")
    logs.append(f"当前差距: {top_min - second_min:.4f}")

    for iteration in range(30):
        row_mins = A.min(axis=1)
        col_maxes = A.max(axis=0)
        maximin = float(row_mins.max())
        minimax = float(col_maxes.min())
        has_saddle = abs(maximin - minimax) < 1e-6

        sorted_idx = np.argsort(row_mins)[::-1]
        top_i = sorted_idx[0]
        second_i = sorted_idx[1] if m > 1 else top_i
        gap = float(row_mins[top_i] - row_mins[second_i])

        # 停止条件: 无鞍点 且 差距足够小
        if not has_saddle and gap <= TARGET_TOP_GAP:
            logs.append(f"第{iteration}轮: 鞍点已消除, 差距={gap:.4f}, 停止")
            break

        # 找鞍点并破坏
        if has_saddle:
            for i in range(m):
                for j in range(n):
                    is_row_min = abs(A[i, j] - row_mins[i]) < 1e-6
                    is_col_max = abs(A[i, j] - col_maxes[j]) < 1e-6
                    if is_row_min and is_col_max:
                        saddle_val = float(A[i, j])
                        # 策略: 找到列j中值第二大的行, 提升其值超过鞍点值
                        col_vals = A[:, j].copy()
                        col_sorted = np.argsort(col_vals)[::-1]
                        # 跳过鞍点行本身, 找次大行
                        for k_idx in col_sorted:
                            if k_idx != i:
                                second_in_col = k_idx
                                break
                        else:
                            continue

                        old_val = float(A[second_in_col, j])
                        # 提升到略高于鞍点值
                        boost = saddle_val - old_val + 0.02
                        new_val = min(VALUE_MAX, old_val + min(boost, MAX_ADJUSTMENT))
                        A[second_in_col, j] = new_val
                        if abs(old_val - new_val) > 0.001:
                            logs.append(
                                f"  破坏鞍点[{i},{j}]: 提升 [{red_tactics[second_in_col]}] "
                                f"vs [{blue_tactics[j]}]: {old_val:.4f} → {new_val:.4f}"
                            )
                        break  # 一次只处理一个鞍点
                else:
                    continue
                break

        # 缩小行最小值差距
        if gap > TARGET_TOP_GAP:
            # 降低 top 行的最小值
            top_min_col = int(np.argmin(A[top_i]))
            old_val = float(A[top_i, top_min_col])
            reduction = min(gap * 0.3, MAX_ADJUSTMENT)
            new_val = max(VALUE_MIN, old_val - reduction)
            A[top_i, top_min_col] = new_val
            if abs(old_val - new_val) > 0.001:
                logs.append(
                    f"  降低 [{red_tactics[top_i]}] vs [{blue_tactics[top_min_col]}]: "
                    f"{old_val:.4f} → {new_val:.4f}"
                )

            # 提升次优行的最小值
            for rank in range(1, min(NUM_TOP_ROWS, m)):
                row_i = sorted_idx[rank]
                row_min_col = int(np.argmin(A[row_i]))
                old_val = float(A[row_i, row_min_col])
                boost = min(gap * 0.15, MAX_ADJUSTMENT * 0.4)
                new_val = min(VALUE_MAX, old_val + boost)
                A[row_i, row_min_col] = new_val
                if abs(old_val - new_val) > 0.001:
                    logs.append(
                        f"  提升 [{red_tactics[row_i]}] vs [{blue_tactics[row_min_col]}]: "
                        f"{old_val:.4f} → {new_val:.4f}"
                    )

    # 检查最终结果
    has_saddle, maximin, minimax = check_saddle_point(A)
    row_mins = A.min(axis=1)
    sorted_idx = np.argsort(row_mins)[::-1]
    final_gap = float(row_mins[sorted_idx[0]] - row_mins[sorted_idx[1]])

    logs.append(f"\n调整后:")
    logs.append(f"  鞍点: {'仍存在' if has_saddle else '已消除'}")
    logs.append(f"  maximin={maximin:.4f}, minimax={minimax:.4f}")
    logs.append(f"  Top差距: {final_gap:.4f}")
    logs.append(f"  top-1: {red_tactics[sorted_idx[0]]} (行min={row_mins[sorted_idx[0]]:.4f})")
    logs.append(f"  top-2: {red_tactics[sorted_idx[1]]} (行min={row_mins[sorted_idx[1]]:.4f})")

    # 统计变化
    diff = np.abs(A - original)
    changed = np.sum(diff > 0.001)
    max_change = float(diff.max())
    logs.append(f"  修改了 {changed} 个值 (共 {m*n}), 最大变化: {max_change:.4f}")

    new_matrix = A.tolist()
    return new_matrix, logs


def break_dominance(
    matrix: list[list[float]],
    red_tactics: list[str],
    blue_tactics: list[str],
) -> tuple[list[list[float]], list[str]]:
    """打破弱占优关系, 使更多策略进入均衡支撑集.

    对每个被占优行, 在占优行表现最差的列上提升被占优行的值,
    使其不再被严格占优.
    """
    A = np.array(matrix, dtype=float)
    m, n = A.shape
    logs: list[str] = []

    for iteration in range(10):
        changed = False
        for i in range(m):
            for j in range(m):
                if i == j:
                    continue
                # 行 j 弱占优行 i ?
                if np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                    # 找到行 j 优势最小的列 (差距最小处)
                    diffs = A[j] - A[i]
                    min_diff_col = int(np.argmin(diffs))
                    # 提升行 i 在该列的值, 使其超过行 j
                    old_val = float(A[i, min_diff_col])
                    boost = float(diffs[min_diff_col]) + 0.02
                    new_val = min(VALUE_MAX, old_val + min(boost, MAX_ADJUSTMENT))
                    if new_val > old_val + 0.001:
                        A[i, min_diff_col] = new_val
                        changed = True
                        logs.append(
                            f"  打破占优: [{red_tactics[i]}] vs [{blue_tactics[min_diff_col]}]: "
                            f"{old_val:.4f} → {new_val:.4f} (不再被 {red_tactics[j]} 占优)"
                        )
                    break  # 每行每轮只处理一个占优关系
        if not changed:
            break

    # 统计
    dom_count = 0
    for i in range(m):
        for j in range(m):
            if i != j and np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                dom_count += 1
                break
    logs.append(f"\n  占优打破后剩余被占优行: {dom_count}/{m}")

    return A.tolist(), logs


def save_to_database(lib_id: str, new_matrix: list[list[float]]) -> None:
    """将调整后的矩阵保存到数据库 (带版本备份)."""
    conn = get_connection()
    try:
        # 读取当前数据
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (lib_id,)
        ).fetchone()
        if row is None:
            print(f"  错误: 战法库 {lib_id} 不存在")
            return

        d = dict(row)
        old_version = d["version"]

        # 备份旧版本
        conn.execute(
            "INSERT INTO tactics_versions (library_id, version, data) VALUES (?, ?, ?)",
            (lib_id, old_version, json.dumps(d, ensure_ascii=False, default=str)),
        )

        # 更新矩阵
        conn.execute(
            """UPDATE tactics_libraries
               SET matrix = ?, version = version + 1, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (json.dumps(new_matrix), lib_id),
        )
        conn.commit()
        print(f"  已保存到数据库 (版本 {old_version} → {old_version + 1})")
    finally:
        conn.close()


def main() -> None:
    apply_mode = "--apply" in sys.argv
    analyze_only = "--analyze-only" in sys.argv

    if analyze_only:
        print("=" * 60)
        print("  模式: 仅分析 (输出占优统计和混合策略潜力)")
        print("=" * 60)

        for phase in ALL_PHASES:
            label = PHASE_LABELS.get(phase, phase)
            lib = load_tactics_library(phase)
            if lib is None:
                print(f"\n  {label}: 无数据")
                continue

            A = np.array(lib["matrix"], dtype=float)
            m, n = A.shape
            has_saddle, maximin, minimax = check_saddle_point(A)
            row_mins = A.min(axis=1)
            sorted_idx = np.argsort(row_mins)[::-1]
            gap = float(row_mins[sorted_idx[0]] - row_mins[sorted_idx[1]]) if m > 1 else 0.0

            # 占优行统计
            dom_rows = 0
            for i in range(m):
                for j in range(m):
                    if i != j and np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                        dom_rows += 1
                        break

            # 占优列统计 (列玩家最小化红方收益)
            dom_cols = 0
            for ci in range(n):
                for cj in range(n):
                    if ci != cj and np.all(A[:, cj] <= A[:, ci]) and np.any(A[:, cj] < A[:, ci]):
                        dom_cols += 1
                        break

            if has_saddle:
                verdict = "纯策略(鞍点)"
            elif gap > 0.03:
                verdict = "近似纯"
            elif dom_rows > m * 0.6:
                verdict = "占优退化"
            else:
                verdict = "混合策略"

            print(f"\n  {label:<10} {m}×{n}  鞍点:{'是' if has_saddle else '否'}  "
                  f"gap:{gap:.4f}  占优行:{dom_rows}/{m}  占优列:{dom_cols}/{n}  → {verdict}")

        return

    if apply_mode:
        print("=" * 60)
        print("  模式: 应用调整 (将写入数据库)")
        print("=" * 60)
    else:
        print("=" * 60)
        print("  模式: 预览 (不写入数据库)")
        print("  使用 --apply 参数应用调整")
        print("  使用 --analyze-only 仅查看分析")
        print("=" * 60)

    for phase in ALL_PHASES:
        label = PHASE_LABELS.get(phase, phase)
        lib = load_tactics_library(phase)

        if lib is None:
            print(f"\n  跳过 {label}: 无数据")
            continue

        print(f"\n{'─' * 60}")
        print(f"  {label}环节 ({phase})")
        print(f"  矩阵: {len(lib['red_tactics'])}红 × {len(lib['blue_tactics'])}蓝")
        print(f"{'─' * 60}")

        A = np.array(lib["matrix"], dtype=float)
        has_saddle, maximin, minimax = check_saddle_point(A)
        row_mins = A.min(axis=1)
        sorted_idx = np.argsort(row_mins)[::-1]
        gap = float(row_mins[sorted_idx[0]] - row_mins[sorted_idx[1]]) if A.shape[0] > 1 else 0.0

        needs_saddle_fix = has_saddle or gap > TARGET_TOP_GAP
        needs_dominance_fix = False
        m = A.shape[0]
        dom_count = 0
        for i in range(m):
            for j in range(m):
                if i != j and np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                    dom_count += 1
                    break
        if dom_count > m * 0.4:
            needs_dominance_fix = True

        if not needs_saddle_fix and not needs_dominance_fix:
            print(f"  无鞍点, 差距({gap:.4f}) <= 目标, 占优行({dom_count}/{m}) 可接受, 跳过")
            continue

        current_matrix = lib["matrix"]

        # 步骤 1: 消除鞍点和缩小 top-gap
        if needs_saddle_fix:
            current_matrix, logs = rebalance_matrix(
                current_matrix,
                lib["red_tactics"],
                lib["blue_tactics"],
                phase,
            )
            for line in logs:
                print(f"  {line}")

        # 步骤 2: 打破占优关系
        if needs_dominance_fix:
            print(f"\n  --- 打破占优关系 (被占优行: {dom_count}/{m}) ---")
            current_matrix, dom_logs = break_dominance(
                current_matrix,
                lib["red_tactics"],
                lib["blue_tactics"],
            )
            for line in dom_logs:
                print(f"  {line}")

        if apply_mode:
            save_to_database(lib["id"], current_matrix)

    # 调整后重新检测
    if apply_mode:
        print(f"\n\n{'=' * 60}")
        print("  调整后检测")
        print(f"{'=' * 60}")
        for phase in ALL_PHASES:
            label = PHASE_LABELS.get(phase, phase)
            lib = load_tactics_library(phase)
            if lib is None:
                continue
            A = np.array(lib["matrix"], dtype=float)
            m = A.shape[0]
            has_saddle, maximin, minimax = check_saddle_point(A)
            row_mins = A.min(axis=1)
            sorted_idx = np.argsort(row_mins)[::-1]
            gap = float(row_mins[sorted_idx[0]] - row_mins[sorted_idx[1]]) if m > 1 else 0.0
            dom_count = 0
            for i in range(m):
                for j in range(m):
                    if i != j and np.all(A[j] >= A[i]) and np.any(A[j] > A[i]):
                        dom_count += 1
                        break
            status = "鞍点" if has_saddle else ("近似纯" if gap > 0.03 else "混合策略")
            print(f"  {label:<10} 鞍点:{'是' if has_saddle else '否'}  gap:{gap:.4f}  占优:{dom_count}/{m}  → {status}")


if __name__ == "__main__":
    main()
