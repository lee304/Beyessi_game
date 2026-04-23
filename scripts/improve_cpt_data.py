"""改进贝叶斯CPT表关联度数据.

修复5类问题:
  P3: 完美关联值 1.0 (自引用偏差)
  P5: 最高两值并列 (Viterbi无法选路)
  P4: 永久低关联列 (杀伤链死节点)
  P1: 无差异化行 (归一化后均匀分布)
  P2: 近似均匀分布 (区分度不足)

用法:
  python scripts/improve_cpt_data.py           # 执行修复并导出Excel
  python scripts/improve_cpt_data.py --dry-run  # 仅显示变更不写入
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: pip install openpyxl")
    sys.exit(1)

# ============================================================
# 路径
# ============================================================
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "backend" / "data" / "game_system.db"
OUT_DIR = ROOT / "贝叶斯CPT表"
OUT_DIR.mkdir(exist_ok=True)

PHASE_LABELS = {
    "discover": "发现", "locate": "定位", "track": "跟踪", "aim": "瞄准",
    "engage_attack": "交战(攻)", "engage_defend": "交战(防)", "assess": "评估",
}

TIMESTAMP = time.strftime("%Y%m%d_%H%M%S")

DRY_RUN = "--dry-run" in sys.argv


# ============================================================
# P3 修复: 完美关联值 1.0
# ============================================================
FIXES_P3: dict[str, dict[str, float]] = {
    "discover->locate": {
        # KVB-802/T18无人机侦察 自引用 1.0 → 0.92，差额分配到相关定位手段
        "KVB-802/T18无人机侦察→KVB-802/T18无人机侦察": 0.92,
        "KVB-802/T18无人机侦察→巡飞弹区域封锁与猎歼": 0.70,  # was ~0.66
        "KVB-802/T18无人机侦察→机动式精密测向": 0.18,  # was 0.15
        "KVB-802/T18无人机侦察→电磁信号无源定位": 0.14,  # was 0.11
        # 布设传感器网络 自引用 1.0 → 0.70，差额分配
        "布设传感器网络→布设传感器网络": 0.70,  # was 1.0
        "布设传感器网络→机动式精密测向": 0.35,  # was 0.17
        "布设传感器网络→电子战飞机干扰压制": 0.28,  # was 0.16
        "布设传感器网络→巡飞弹区域封锁与猎歼": 0.25,  # was 0.16
        "布设传感器网络→GPS欺骗诱饵": 0.18,  # was 0.07
    },
    "aim->engage_attack": {
        # 中空长航时察打一体机→长航时察打一体机 = 1.0 自引用
        "中空长航时察打一体机→长航时察打一体机": 0.85,  # was 1.0
        "中空长航时察打一体机→远箱火应召打击": 0.30,  # was ~0.16
        "中空长航时察打一体机→歼16空地打击": 0.28,  # was ~0.19
    },
}

# ============================================================
# P5 修复: 最高两值并列 → 拉开 ≥0.05 差距
# ============================================================
FIXES_P5: dict[str, dict[str, float]] = {
    "engage_attack->assess": {
        # 巡飞弹蜂群区域封锁: FPV终端0.88=巡飞弹末制导0.88
        "巡飞弹蜂群区域封锁→小型FPV/巡飞弹终端观察节点": 0.92,
        "巡飞弹蜂群区域封锁→巡飞弹自身末制导回传": 0.83,
    },
    "discover->locate": {
        # 特战/情报小组: 特战侦察0.92=特战便携0.92
        "特战/情报小组直前侦察→特战侦察": 0.95,
        "特战/情报小组直前侦察→特战便携侦察设备": 0.86,
        # 尖兵系列: 多光谱卫星识别0.85=多光谱卫星侦察0.85
        "尖兵系列技术侦察卫星→多光谱卫星识别": 0.89,
        "尖兵系列技术侦察卫星→多光谱卫星侦察": 0.82,
        # KVB-802 修复后 top2: 0.92 vs 0.90(金雕) → 拉开差距
        "KVB-802/T18无人机侦察→金雕系列无人机": 0.86,  # was 0.89->0.90
    },
    "aim->engage_attack": {
        # 巡飞弹蜂群区域监控: 蜂群区域封锁0.88=无人机蜂群猎杀0.88
        "巡飞弹蜂群区域监控→巡飞弹蜂群区域封锁": 0.92,
        "巡飞弹蜂群区域监控→无人机蜂群猎杀": 0.83,
        # 激光指示引导: 远程精确0.90 ≈ 远箱火0.91 → 拉开
        "激光指示引导精确打击→远程精确打击补给线": 0.93,
        "激光指示引导精确打击→远箱火应召打击": 0.86,
        # KVB-802: 0.63(无人机蜂群) ≈ 0.60(KVB巡飞弹) → 拉开
        "KVB-802/T18无人机侦察→无人机蜂群猎杀": 0.68,
        "KVB-802/T18无人机侦察→巡飞弹蜂群区域封锁": 0.55,
    },
    "aim->engage_defend": {
        # 激光指示引导: 地空0.80=舰空0.80
        "激光指示引导精确打击→地空导弹中段拦截": 0.83,
        "激光指示引导精确打击→舰空导弹中段拦截": 0.75,
        # GPS抗干扰: 阻塞式0.88=诱骗式0.88
        "GPS抗干扰→阻塞式GPS干扰": 0.91,
        "GPS抗干扰→诱骗式GPS干扰": 0.84,
        # KVB-802无人机侦察: max=0.21 < 0.25 → 加强
        "KVB-802/T18无人机侦察→野战末端拦截": 0.38,  # was ~0.11
        "KVB-802/T18无人机侦察→地空导弹中段拦截": 0.30,  # was ~0.17
    },
    "engage_defend->assess": {
        # 高能微波: 多光谱0.75=综合毁伤0.75
        "高能微波照射失能→多光谱卫星毁伤识别": 0.80,
        "高能微波照射失能→综合毁伤评估模型": 0.70,
        # 舰载激光: SAR0.72=综合毁伤0.75
        "舰载高能激光武器末端照射拦截→综合毁伤评估模型": 0.80,
        "舰载高能激光武器末端照射拦截→SAR卫星/无人机成像": 0.68,
        # 高分辨视频卫星(低轨) 列 max=0.21 → 地空拦截→视频卫星BDA
        "地空导弹中段拦截→高分辨视频卫星(低轨)": 0.38,
        "舰空导弹中段拦截→高分辨视频卫星(低轨)": 0.32,
    },
    "locate->track": {
        # 金雕系列: KVB补盲0.89=低空巡弋0.90
        "金雕系列无人机→金雕系列低空巡弋瞰制": 0.93,
        "金雕系列无人机→KVB-802/T18快速补盲侦察": 0.86,
        # 技侦电台定位: max=0.20, std=0.046 → 需要明确主关联
        "技侦电台定位→星链信号模拟诱捕": 0.45,  # 技侦→信号诱捕
        "技侦电台定位→关键通道节点封锁": 0.35,  # 技侦定位→节点封锁
        # GPS欺骗诱饵: top2 0.60≈0.58 → 拉开
        "GPS欺骗诱饵→网电一体攻击": 0.65,   # was 0.58
        "GPS欺骗诱饵→星链信号模拟诱捕": 0.55, # was 0.60
    },
    "track->aim": {
        # 天基视频: 布设地面传感器0.68 ≈ KVB0.67 → 拉开
        "天基视频卫星全域监控→布设地面传感器": 0.72,  # was 0.68
        "天基视频卫星全域监控→KVB-802/T18无人机侦察": 0.62,  # was 0.65
    },
}

# ============================================================
# P4 修复: 永久低关联列 → 为合理源补强
# ============================================================
FIXES_P4: dict[str, dict[str, float]] = {
    "engage_attack->assess": {
        # 高空无人侦察机(max=0.19): 歼16空地打击后可用高空无人机BDA
        "歼16空地打击→高空无人侦察机": 0.55,
        "远程精确打击补给线→高空无人侦察机": 0.40,
        # 高分辨视频卫星(max=0.17): 远程精确打击/常导覆盖→卫星BDA
        "常导覆盖打击→高分辨视频卫星(低轨)": 0.50,
        "远程精确打击补给线→高分辨视频卫星(低轨)": 0.45,
        # 武器命中后爆炸威力回传模型(max=0.18): 高超音速/远箱火后回传
        "高超音速导弹点穴打击→武器命中后爆炸威力回传模型": 0.60,
        "远箱火应召打击→武器命中后爆炸威力回传模型": 0.55,
    },
    "engage_defend->assess": {
        # 多列始终<0.20 — 防御战法与特定评估手段的关联
        # 金雕系列(max=0.18): 地空拦截后用无人机评估
        "地空导弹中段拦截→金雕系列无人机异构机群协同评估": 0.45,
        # 攻击-2(max=0.18): 舰空拦截后用察打无人机确认
        "舰空导弹中段拦截→攻击-2/KVD-002查打一体无人机": 0.40,
        # FPV终端(max=0.16): 野战末端拦截后FPV确认
        "野战末端拦截→小型FPV/巡飞弹终端观察节点": 0.48,
        # 武器命中(max=0.15): 高能微波后回传
        "高能微波照射失能→武器命中后爆炸威力回传模型": 0.40,
        # SOF(max=0.16): 野战末端后前沿侦察确认
        "野战末端拦截→前沿特战侦察员(SOF)": 0.38,
        # 情报员(max=0.17): GPS干扰后人力确认效果
        "阻塞式GPS干扰→埋伏情报员": 0.42,
        "诱骗式GPS干扰→埋伏情报员": 0.38,
        # 巡飞弹末制导(max=0.18): 末端拦截回传
        "野战末端拦截→巡飞弹自身末制导回传": 0.40,
    },
    "aim->engage_attack": {
        # 常导覆盖打击(max=0.14): 激光指示引导→常导
        "激光指示引导精确打击→常导覆盖打击": 0.42,
        "GPS抗干扰→常导覆盖打击": 0.35,
        # 诱饵目标消耗敌弹(max=0.19): GPS抗干扰→诱饵
        "GPS抗干扰→诱饵目标消耗敌弹": 0.38,
        # 智能雷场阻滞机动(max=0.19): 布设地面传感器→智能雷场
        "布设地面传感器→智能雷场阻滞机动": 0.55,
        # 兵种协同清剿(max=0.15): 布设地面传感器→协同清剿
        "布设地面传感器→兵种协同清剿": 0.45,
    },
    "aim->engage_defend": {
        # 高能微波(max=0.15): 巡飞弹蜂群监控→微波
        "巡飞弹蜂群区域监控→高能微波照射失能": 0.42,
        # 舰载激光(max=0.16): 激光指示→舰载激光
        "激光指示引导精确打击→舰载高能激光武器末端照射拦截": 0.38,
    },
    "locate->track": {
        # 城市与丛林环境清剿(max=0.19): 特战侦察→清剿
        "特战侦察→城市与丛林环境清剿": 0.55,
        "特战便携侦察设备→城市与丛林环境清剿": 0.45,
        # 多军种数据链融合(max=0.18): 多光谱卫星→数据链融合
        "多光谱卫星识别→多军种数据链融合": 0.48,
        "多光谱卫星侦察→多军种数据链融合": 0.42,
    },
    "track->aim": {
        # 中空长航时察打一体机(max=0.19): 广域巡逻/天基视频→长航时
        "天基视频卫星全域监控→中空长航时察打一体机": 0.45,
        "广域巡逻→中空长航时察打一体机": 0.50,
        "特种部队直前侦察渗透→中空长航时察打一体机": 0.38,
    },
}

# ============================================================
# P1/P2 修复: 扁平行整行重塑
# ============================================================
# 格式: {edge_key: {row_name: {col_name: new_value, ...}}}
# 仅列出需要修改的单元格，未列出的保持原值
FIXES_P1P2: dict[str, dict[str, dict[str, float]]] = {
    "engage_attack->assess": {
        # 长航时察打一体机(max=0.19,std=0.025) → 主要使用无人机自身BDA和回传
        "长航时察打一体机": {
            "KVB-802/T18炮兵侦察无人机": 0.55,  # 同类无人机评估
            "攻击-2/KVD-002查打一体无人机": 0.48,  # 查打一体自评估
            "巡飞弹自身末制导回传": 0.40,
            "综合毁伤评估模型": 0.35,
        },
        # 舰炮遮断封锁(max=0.16,std=0.031) → 主要用SAR和卫星远距BDA
        "舰炮遮断封锁": {
            "SAR卫星/无人机成像": 0.55,
            "高空无人侦察机": 0.45,
            "综合毁伤评估模型": 0.38,
        },
        # 诱饵目标消耗敌弹(max=0.19,std=0.036) → 用情报/SOF确认诱饵效果
        "诱饵目标消耗敌弹": {
            "埋伏情报员": 0.55,
            "前沿特战侦察员(SOF)": 0.48,
            "技侦手段印证评估(COMINT)": 0.42,
        },
        # 北斗欺骗(max=0.18,std=0.036) → 用COMINT和情报确认欺骗效果
        "北斗欺骗": {
            "技侦手段印证评估(COMINT)": 0.60,
            "埋伏情报员": 0.45,
            "综合毁伤评估模型": 0.35,
        },
        # 兵种协同清剿(max=0.20,std=0.033) → SOF现场/无人机协同评估
        "兵种协同清剿": {
            "前沿特战侦察员(SOF)": 0.58,
            "小型FPV/巡飞弹终端观察节点": 0.50,
            "KVB-802/T18炮兵侦察无人机": 0.42,
            "综合毁伤评估模型": 0.35,
        },
        # 智能雷场阻滞机动(std=0.038) → 传感器和卫星确认地面效果
        "智能雷场阻滞机动": {
            "多光谱卫星毁伤识别": 0.55,
            "SAR卫星/无人机成像": 0.48,
            "综合毁伤评估模型": 0.40,
        },
    },
    "aim->engage_attack": {
        # 识别多光谱伪装(max=0.17) → 伪装识别主要支持精准打击
        "识别多光谱伪装": {
            "特战FPV精准猎杀": 0.55,
            "无人机蜂群猎杀": 0.45,
            "巡飞弹蜂群区域封锁": 0.38,
        },
        # 布设地面传感器(std=0.027)
        # 注意: P4已为此行增加了智能雷场0.55和兵种协同0.45
        # 此处再增加传感器天然支持的目标
        "布设地面传感器": {
            "特战FPV精准猎杀": 0.35,  # 传感器引导FPV
        },
    },
    "aim->engage_defend": {
        # 金雕系列无人机异构机群(max=0.16,std=0.025) → 无人机协同防御
        "金雕系列无人机异构机群": {
            "野战末端拦截": 0.50,  # 无人机引导末端拦截
            "地空导弹中段拦截": 0.38,  # 引导中段拦截
        },
        # 中空长航时察打一体机(max=0.20,std=0.031) → 长航时侦察支持拦截
        "中空长航时察打一体机": {
            "地空导弹中段拦截": 0.48,
            "舰空导弹中段拦截": 0.38,
        },
        # 布设地面传感器 → 传感器支持末端拦截
        # 注意: P4已增加巡飞弹蜂群→高能微波、激光指示→舰载激光
        "布设地面传感器": {
            "野战末端拦截": 0.58,
            "阻塞式GPS干扰": 0.35,
        },
    },
    "track->aim": {
        # 城市与丛林环境清剿(max=0.19,std=0.028) → 近战→近战瞄准
        "城市与丛林环境清剿": {
            "KVB-802/T18无人机侦察": 0.50,  # 城市近距侦察瞄准
            "巡飞弹蜂群区域监控": 0.45,
            "识别多光谱伪装": 0.40,  # 城市伪装识别
        },
        # 特种部队直前侦察渗透(max=0.19) → 直前侦察→精确瞄准
        # 注意: P4已增加→中空长航时0.38
        "特种部队直前侦察渗透": {
            "激光指示引导精确打击": 0.55,  # SOF激光指引
            "KVB-802/T18无人机侦察": 0.45,  # SOF引导无人机
            "识别多光谱伪装": 0.38,  # 直前伪装识别
        },
    },
}


# ============================================================
# 工具函数
# ============================================================

def load_all_cpt(conn: sqlite3.Connection) -> dict[str, dict]:
    """加载所有CPT表, key = 'from_phase->to_phase'."""
    rows = conn.execute("SELECT * FROM cpt_tables ORDER BY from_phase, to_phase").fetchall()
    result = {}
    for r in rows:
        d = dict(r)
        d["associations"] = json.loads(d["associations"]) if isinstance(d["associations"], str) else d["associations"]
        key = f"{d['from_phase']}->{d['to_phase']}"
        result[key] = d
    return result


def parse_matrix(associations: dict[str, float]) -> tuple[list[str], list[str], list[list[float]]]:
    """解析 associations 为 行名/列名/矩阵."""
    src_set: list[str] = []
    tgt_set: list[str] = []
    seen_src: set[str] = set()
    seen_tgt: set[str] = set()
    for key in associations:
        parts = key.split("→")
        if len(parts) != 2:
            continue
        s, t = parts
        if s not in seen_src:
            seen_src.add(s)
            src_set.append(s)
        if t not in seen_tgt:
            seen_tgt.add(t)
            tgt_set.append(t)
    matrix = []
    for src in src_set:
        row = [associations.get(f"{src}→{tgt}", 0.0) for tgt in tgt_set]
        matrix.append(row)
    return src_set, tgt_set, matrix


def apply_fixes(
    cpt_data: dict[str, dict],
    fixes_list: list[tuple[str, dict[str, dict[str, float]]]],
) -> dict[str, list[tuple[str, float, float]]]:
    """应用修复, 返回变更记录 {edge_key: [(assoc_key, old, new), ...]}."""
    changes: dict[str, list[tuple[str, float, float]]] = {}

    for fix_label, fixes in fixes_list:
        for edge_key, cell_fixes in fixes.items():
            if edge_key not in cpt_data:
                print(f"  WARNING: edge {edge_key} not found in DB, skipping {fix_label}")
                continue
            assoc = cpt_data[edge_key]["associations"]
            if edge_key not in changes:
                changes[edge_key] = []

            for assoc_key, new_val in cell_fixes.items():
                old_val = assoc.get(assoc_key, None)
                if old_val is None:
                    # 新增关联
                    assoc[assoc_key] = new_val
                    changes[edge_key].append((assoc_key, 0.0, new_val))
                elif abs(old_val - new_val) > 0.001:
                    assoc[assoc_key] = new_val
                    changes[edge_key].append((assoc_key, old_val, new_val))

    return changes


def apply_p1p2_fixes(
    cpt_data: dict[str, dict],
    fixes: dict[str, dict[str, dict[str, float]]],
) -> dict[str, list[tuple[str, float, float]]]:
    """应用P1/P2整行修复."""
    changes: dict[str, list[tuple[str, float, float]]] = {}

    for edge_key, row_fixes in fixes.items():
        if edge_key not in cpt_data:
            print(f"  WARNING: edge {edge_key} not found, skipping P1/P2")
            continue
        assoc = cpt_data[edge_key]["associations"]
        if edge_key not in changes:
            changes[edge_key] = []

        for row_name, col_fixes in row_fixes.items():
            for col_name, new_val in col_fixes.items():
                assoc_key = f"{row_name}→{col_name}"
                old_val = assoc.get(assoc_key, 0.0)
                if abs(old_val - new_val) > 0.001:
                    assoc[assoc_key] = new_val
                    changes[edge_key].append((assoc_key, old_val, new_val))

    return changes


def validate(cpt_data: dict[str, dict]) -> list[str]:
    """验证5项约束, 返回违规列表."""
    violations: list[str] = []

    for edge_key, cpt in cpt_data.items():
        sources, targets, matrix = parse_matrix(cpt["associations"])

        for i, src in enumerate(sources):
            row = matrix[i]
            if not row:
                continue

            # 1. 无值 >= 1.0
            for j, v in enumerate(row):
                if v >= 1.0:
                    violations.append(f"[{edge_key}] {src}→{targets[j]} = {v:.2f} >= 1.0")

            # 2. 每行 max >= 0.25
            mx = max(row)
            if mx < 0.25:
                violations.append(f"[{edge_key}] 行 '{src}' max={mx:.2f} < 0.25")

            # 3. 每行 std >= 0.05
            mean = sum(row) / len(row)
            std = (sum((v - mean) ** 2 for v in row) / len(row)) ** 0.5
            if std < 0.05:
                violations.append(f"[{edge_key}] 行 '{src}' std={std:.3f} < 0.05")

            # 4. top-2 差距 >= 0.03 (当两者 > 0.30)
            sorted_row = sorted(row, reverse=True)
            if len(sorted_row) >= 2 and sorted_row[0] > 0.30 and sorted_row[1] > 0.30:
                if sorted_row[0] - sorted_row[1] < 0.03:
                    violations.append(
                        f"[{edge_key}] 行 '{src}' top2并列: {sorted_row[0]:.2f}, {sorted_row[1]:.2f}"
                    )

        # 5. 每列至少一个 >= 0.25
        for j, tgt in enumerate(targets):
            col_vals = [matrix[i][j] for i in range(len(sources))]
            if max(col_vals) < 0.25:
                violations.append(f"[{edge_key}] 列 '{tgt}' max={max(col_vals):.2f} < 0.25")

    return violations


def save_to_db(conn: sqlite3.Connection, cpt_data: dict[str, dict]) -> None:
    """更新数据库, 备份旧版本."""
    for edge_key, cpt in cpt_data.items():
        cpt_id = cpt["id"]
        old_version = cpt["version"]

        # 备份当前版本
        conn.execute(
            "INSERT INTO cpt_versions (cpt_id, version, data) VALUES (?, ?, ?)",
            (cpt_id, old_version, json.dumps(dict(cpt), ensure_ascii=False)),
        )

        new_version = old_version + 1
        conn.execute(
            """UPDATE cpt_tables
               SET associations = ?, version = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (json.dumps(cpt["associations"], ensure_ascii=False), new_version, cpt_id),
        )
        cpt["version"] = new_version

    conn.commit()


# ============================================================
# Excel 导出 (复用 export_cpt_excel.py 的样式)
# ============================================================

def heat_colors(v: float) -> tuple[str, str]:
    if v >= 1.0:   return "D6EAF8", "2471A3"
    if v >= 0.85:  return "D5F5E3", "1E8449"
    if v >= 0.7:   return "E8F8F5", "27AE60"
    if v >= 0.5:   return "FEF9E7", "B7950B"
    if v >= 0.3:   return "FDEBD0", "CA6F1E"
    if v >= 0.15:  return "FADBD8", "CB4335"
    return "F9EBEA", "E74C3C"


def export_excel(cpt_data: dict[str, dict]) -> list[str]:
    """导出所有CPT表为带时间戳的Excel文件."""
    exported: list[str] = []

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

    for edge_key, cpt in cpt_data.items():
        from_phase = cpt["from_phase"]
        to_phase = cpt["to_phase"]
        from_label = PHASE_LABELS.get(from_phase, from_phase)
        to_label = PHASE_LABELS.get(to_phase, to_phase)

        sources, targets, matrix = parse_matrix(cpt["associations"])
        if not sources or not targets:
            continue

        wb = Workbook()
        ws = wb.active
        ws.title = f"{from_label}→{to_label}"

        # Corner
        c = ws.cell(row=1, column=1, value=f"{from_label} ↓ \\ {to_label} →")
        c.font = Font(bold=True, size=10, color="FFFFFF")
        c.fill = corner_fill
        c.alignment = center
        c.border = thin_border

        # Column headers
        for j, tgt in enumerate(targets):
            c = ws.cell(row=1, column=j + 2, value=tgt)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = thin_border

        # Rows
        for i, src in enumerate(sources):
            c = ws.cell(row=i + 2, column=1, value=src)
            c.font = header_font
            c.fill = header_fill
            c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            c.border = thin_border

            for j, val in enumerate(matrix[i]):
                c = ws.cell(row=i + 2, column=j + 2, value=round(val, 4))
                bg, fg = heat_colors(val)
                c.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
                c.font = Font(size=10, color=fg, bold=val >= 0.7)
                c.alignment = center
                c.border = thin_border
                c.number_format = "0.00"

        # Sizing
        ws.column_dimensions["A"].width = 28
        for j in range(len(targets)):
            ws.column_dimensions[get_column_letter(j + 2)].width = 14
        ws.row_dimensions[1].height = 40
        for i in range(len(sources)):
            ws.row_dimensions[i + 2].height = 22
        ws.freeze_panes = "B2"

        filename = f"{TIMESTAMP}_CPT_{from_label}→{to_label}.xlsx"
        filepath = OUT_DIR / filename
        wb.save(str(filepath))
        exported.append(filename)

    return exported


def print_report(
    all_changes: dict[str, list[tuple[str, float, float]]],
    before_violations: list[str],
    after_violations: list[str],
) -> None:
    """打印变更报告."""
    total = sum(len(v) for v in all_changes.values())
    print(f"\n{'='*60}")
    print(f"CPT 关联度改进报告")
    print(f"{'='*60}")
    print(f"总计修改: {total} 个单元格")

    for edge_key, changes in sorted(all_changes.items()):
        if not changes:
            continue
        print(f"\n--- {edge_key} ({len(changes)} 个变更) ---")
        for assoc_key, old, new in sorted(changes, key=lambda x: abs(x[2] - x[1]), reverse=True):
            delta = new - old
            arrow = "↑" if delta > 0 else "↓"
            print(f"  {assoc_key}: {old:.2f} → {new:.2f} ({arrow}{abs(delta):.2f})")

    print(f"\n--- 验证结果 ---")
    print(f"修复前违规: {len(before_violations)} 项")
    print(f"修复后违规: {len(after_violations)} 项")
    if after_violations:
        print("  仍存在的问题:")
        for v in after_violations:
            print(f"    ⚠ {v}")
    else:
        print("  ✓ 所有5项验证检查通过!")


# ============================================================
# 主流程
# ============================================================

def main() -> None:
    if DRY_RUN:
        print("=== DRY RUN 模式 — 不会写入数据库或文件 ===\n")

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # 1. 加载
    cpt_data = load_all_cpt(conn)
    print(f"已加载 {len(cpt_data)} 张CPT表")

    # 2. 修复前验证
    before_violations = validate(cpt_data)
    print(f"修复前违规: {len(before_violations)} 项")

    # 3. 按顺序应用修复: P3 → P5 → P4 → P1/P2
    all_changes: dict[str, list[tuple[str, float, float]]] = {}

    for fix_label, fixes in [
        ("P3", FIXES_P3),
        ("P5", FIXES_P5),
        ("P4", FIXES_P4),
    ]:
        changes = apply_fixes(cpt_data, [(fix_label, fixes)])
        for k, v in changes.items():
            all_changes.setdefault(k, []).extend(v)
        print(f"  {fix_label}: {sum(len(v) for v in changes.values())} 个单元格")

    p1p2_changes = apply_p1p2_fixes(cpt_data, FIXES_P1P2)
    for k, v in p1p2_changes.items():
        all_changes.setdefault(k, []).extend(v)
    print(f"  P1/P2: {sum(len(v) for v in p1p2_changes.values())} 个单元格")

    # 4. 修复后验证
    after_violations = validate(cpt_data)

    # 5. 报告
    print_report(all_changes, before_violations, after_violations)

    if DRY_RUN:
        print("\n=== DRY RUN 完成, 未写入任何数据 ===")
        conn.close()
        return

    # 6. 写入数据库
    save_to_db(conn, cpt_data)
    print(f"\n数据库已更新 (version +1)")

    # 7. 导出Excel
    exported = export_excel(cpt_data)
    print(f"\n已导出 {len(exported)} 个Excel文件:")
    for f in exported:
        print(f"  {f}")

    conn.close()
    print("\n完成!")


if __name__ == "__main__":
    main()
