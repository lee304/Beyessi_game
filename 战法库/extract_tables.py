# -*- coding: utf-8 -*-
"""从 docx 附录一提取7张战法矩阵表，替换红N/蓝N为具体名称，输出为 Excel."""

import os
from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

# ============================================================
# 7 张表对应的红蓝战法名称（按文档段落顺序提取）
# ============================================================

# 表0: 发现环节 (15红 x 16蓝)
DISCOVER_RED = [
    "KVB-802/T18无人机侦察",
    "金雕光电型无人机侦察",
    "金雕SAR型无人机侦察",
    "特战/情报小组直前侦察",
    "热源锁定可疑区域",
    "GPS电磁干扰",
    "巡飞弹蜂群",
    "攻击-2/KVD-002察打无人机",
    "无侦-7高空无人侦察机",
    "布设传感器网络",
    "BZK-005高空远程无人侦察机",
    "尖兵系列技术侦察卫星",
    "攻击-11隐身无人机",
    "监控关键基础设施与物流",
    "启用合成孔径雷达(SAR)卫星",
]

DISCOVER_BLUE = [
    "越野渗透机动",
    "多车交替佯动",
    "定期阵地变换",
    "无人机反制",
    "声学诱饵部署",
    "充气假目标",
    "丛林/建筑隐蔽",
    "反射伪装网覆盖隐蔽",
    "民用车辆伪装",
    "通信静默",
    "定向传输",
    "跳频加密",
    "热信号管理",
    "诱饵信号发射",
    "快速发射与撤离",
    "夜间与恶劣天气机动",
]

# 表1: 定位环节 (14红 x 18蓝)
LOCATE_RED = [
    "反炮兵雷达",
    "特战侦察",
    "金雕系列无人机",
    "技侦电台定位",
    "特战便携侦察设备",
    "KVB-802/T18无人机侦察",
    "巡飞弹区域封锁与猎歼",
    "机动式精密测向",
    "多光谱卫星识别",
    "电子战飞机干扰压制",
    "多光谱卫星侦察",
    "GPS欺骗诱饵",
    "电磁信号无源定位",
    "布设传感器网络",
]

LOCATE_BLUE = [
    "预设分散式阵地",
    "快速撤出转移",
    "假目标干扰",
    "地形遮蔽",
    "雷达反射器干扰",
    "伪装网与背景融合",
    "降低雷达扫射面积",
    "雷达静默",
    "声学特征隐匿",
    "主动雷达干扰",
    "反无线电测向",
    "热源遮蔽与消散",
    "痕迹消除",
    "GPS抗干扰",
    "电子攻击与欺骗",
    "随机转向撤离",
    "拒止无人机侦察",
    "反炮兵雷达规避机动",
]

# 表2: 跟踪环节 (13红 x 23蓝)
TRACK_RED = [
    "天基视频卫星全域监控",
    "KVB-802/T18快速补盲侦察",
    "金雕系列低空巡弋瞰制",
    "SAR穿透伪装锁定",
    "雷达节点封锁",
    "巡飞弹蜂群区域围控",
    "广域巡逻",
    "城市与丛林环境清剿",
    "网电一体攻击",
    "关键通道节点封锁",
    "特种部队直前侦察渗透",
    "多军种数据链融合",
    "星链信号模拟诱捕",
]

TRACK_BLUE = [
    "利用地形掩护",
    "频繁变更位置",
    "公路高速机动",
    "借助友邻防空力量",
    "交替发射欺骗",
    "伪装网覆盖",
    "控制热信号排放",
    "不规则机动路线",
    "公路网交替转移",
    "部署诱饵目标",
    "分散部署单位",
    "夜间行动",
    "反无线电测向",
    "热源遮蔽与消散",
    "痕迹消除",
    "反无线电测向(通信安全)",
    "低空无人机屏障",
    "协同友军单位掩护",
    "民用卡车伴行",
    "雷达反射截面积(RCS)降低",
    "声学特征控制",
    "使用烟幕遮蔽",
    "通信静默",
]

# 表3: 瞄准环节 (8红 x 16蓝)
AIM_RED = [
    "识别多光谱伪装",
    "激光指示引导精确打击",
    "布设地面传感器",
    "KVB-802/T18无人机侦察",
    "金雕系列无人机异构机群",
    "中空长航时察打一体机",
    "巡飞弹蜂群区域监控",
    "GPS抗干扰",
]

AIM_BLUE = [
    "短停-射击-机动循环",
    "不规则机动",
    "打击敌方侦察单元",
    "建立机动走廊",
    "实施雷达干扰和欺骗",
    "施放烟幕",
    "分布式作战与交替掩护",
    "利用火力遮蔽区",
    "民用环境隐蔽",
    "快速发射-断电",
    "制造背景杂波",
    "DIGAR抗干扰套件",
    "声学遮蔽",
    "夜间行动",
    "背景融合与痕迹消除",
    "灯光与反射控制",
]

# 表4: 交战环节红攻蓝防 (14红攻 x 10蓝防)
ENGAGE_ATK_RED = [
    "长航时察打一体机",
    "特战FPV精准猎杀",
    "歼16空地打击",
    "巡飞弹蜂群区域封锁",
    "远程精确打击补给线",
    "高超音速导弹点穴打击",
    "无人机蜂群猎杀",
    "常导覆盖打击",
    "远箱火应召打击",
    "舰炮遮断封锁",
    "诱饵目标消耗敌弹",
    "智能雷场阻滞机动",
    "北斗欺骗",
    "兵种协同清剿",
]

ENGAGE_ATK_BLUE_DEF = [
    "反炮兵雷达引导打击远箱火",
    "反无干扰设备",
    "防空穿越机",
    "肩扛式防空导弹打击无人机",
    "野战防空系统打击无人机",
    "中远程地空导弹拦截飞机",
    "中远程地空导弹拦截弹药",
    "阻塞式卫星导航干扰",
    "诱骗式GPS干扰",
    "通信干扰",
]

# 表5: 交战环节红防蓝攻 (7红防 x 9蓝攻)
ENGAGE_DEF_RED = [
    "地空导弹中段拦截",
    "舰空导弹中段拦截",
    "野战末端拦截",
    "阻塞式GPS干扰",
    "诱骗式GPS干扰",
    "高能微波照射失能",
    "舰载高能激光武器末端照射拦截",
]

ENGAGE_DEF_BLUE_ATK = [
    "跨海打击战略要地",
    "打击兵力集结地",
    "技侦及情报引导打击",
    "配合反舰导弹打击渡海船团",
    "打击登陆换乘区",
    "打击登陆场",
    "低伸弹道快速打击",
    "集中饱和打击",
    "分散渗透聚合打击",
]

# 表6: 评估环节 (14红 x 15蓝)
# 注意: 评估环节文档中蓝方战法在前, 红方在后
ASSESS_BLUE = [
    "打击评估节点",
    "利用打击-评估-再打击的时间差",
    "调频对抗",
    "发起主动电子攻击",
    "箔条云干扰",
    "电磁频谱欺诈",
    "制造迷雾战场",
    "多类型诱饵混用",
    "高频率机动与转移",
    "构建幽灵阵地",
    "弹性与分布式后勤",
    "实施以评反评",
    "利用地形或者气象进行掩护",
    "民用车辆伪装",
    "烟幕迷障",
]

ASSESS_RED = [
    "KVB-802/T18炮兵侦察无人机",
    "金雕系列无人机异构机群协同评估",
    "攻击-2/KVD-002查打一体无人机",
    "小型FPV/巡飞弹终端观察节点",
    "高空无人侦察机",
    "高分辨视频卫星(低轨)",
    "多光谱卫星毁伤识别",
    "武器命中后爆炸威力回传模型",
    "SAR卫星/无人机成像",
    "前沿特战侦察员(SOF)",
    "埋伏情报员",
    "技侦手段印证评估(COMINT)",
    "巡飞弹自身末制导回传",
    "14.综合毁伤评估模型",
]

# ============================================================
# 表配置: (表索引, 文件名, sheet名, 红方名列表, 蓝方名列表, 左上角标题)
# ============================================================
TABLE_CONFIG = [
    (0, "图8-1_发现环节红蓝对抗战法库", "发现环节", DISCOVER_RED, DISCOVER_BLUE, "红方战法\\蓝方战法"),
    (1, "图8-2_定位环节红蓝对抗战法库", "定位环节", LOCATE_RED, LOCATE_BLUE, "红方战法\\蓝方战法"),
    (2, "图8-3_跟踪环节红蓝对抗战法库", "跟踪环节", TRACK_RED, TRACK_BLUE, "红方战法\\蓝方战法"),
    (3, "图8-4_瞄准环节红蓝对抗战法库", "瞄准环节", AIM_RED, AIM_BLUE, "红方战法\\蓝方战法"),
    (4, "图8-5_交战环节红攻蓝防对抗战法库", "交战(红攻蓝防)", ENGAGE_ATK_RED, ENGAGE_ATK_BLUE_DEF, "红方进攻战法\\蓝方防御战法"),
    (5, "图8-6_交战环节红防蓝攻对抗战法库", "交战(红防蓝攻)", ENGAGE_DEF_RED, ENGAGE_DEF_BLUE_ATK, "红方防御战法\\蓝方进攻战法"),
    (6, "图8-7_评估环节红蓝对抗战法库", "评估环节", ASSESS_RED, ASSESS_BLUE, "红方战法\\蓝方战法"),
]

# ============================================================
# 样式定义
# ============================================================
HEADER_FONT = Font(name="微软雅黑", bold=True, size=10)
DATA_FONT = Font(name="微软雅黑", size=10)
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT_WHITE = Font(name="微软雅黑", bold=True, size=10, color="FFFFFF")
RED_HEADER_FILL = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
RED_FONT_WHITE = Font(name="微软雅黑", bold=True, size=10, color="FFFFFF")
THIN_BORDER = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)

GREEN_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
YELLOW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
RED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)


def value_fill(val: float) -> PatternFill:
    """根据数值返回填充色: 绿(>=0.7), 黄(0.4~0.7), 红(<0.4)."""
    if val >= 0.7:
        return GREEN_FILL
    if val >= 0.4:
        return YELLOW_FILL
    return RED_FILL


def create_excel(doc_table, red_names: list[str], blue_names: list[str],
                 corner_title: str, sheet_name: str, output_path: str) -> None:
    """将 docx 表格写入 Excel, 替换红N/蓝N为具体名称."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name

    num_red = len(doc_table.rows) - 1  # 去掉表头行
    num_blue = len(doc_table.columns) - 1  # 去掉首列

    # 写左上角
    cell = ws.cell(row=1, column=1, value=corner_title)
    cell.font = HEADER_FONT
    cell.alignment = CENTER
    cell.border = THIN_BORDER
    cell.fill = PatternFill(start_color="D9E2F3", end_color="D9E2F3", fill_type="solid")

    # 写蓝方表头 (列标题)
    for ci in range(num_blue):
        name = blue_names[ci] if ci < len(blue_names) else f"蓝{ci+1}"
        cell = ws.cell(row=1, column=ci + 2, value=name)
        cell.font = HEADER_FONT_WHITE
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    # 写红方行标题 + 数据
    for ri in range(num_red):
        row_cells = doc_table.rows[ri + 1].cells
        # 红方名称
        name = red_names[ri] if ri < len(red_names) else f"红{ri+1}"
        cell = ws.cell(row=ri + 2, column=1, value=name)
        cell.font = RED_FONT_WHITE
        cell.fill = RED_HEADER_FILL
        cell.alignment = LEFT_WRAP
        cell.border = THIN_BORDER

        # 数值
        for ci in range(num_blue):
            raw = row_cells[ci + 1].text.strip()
            try:
                val = float(raw)
            except ValueError:
                val = 0.0
            cell = ws.cell(row=ri + 2, column=ci + 2, value=val)
            cell.font = DATA_FONT
            cell.alignment = CENTER
            cell.border = THIN_BORDER
            cell.fill = value_fill(val)
            cell.number_format = "0.00"

    # 列宽调整
    ws.column_dimensions["A"].width = 32
    for ci in range(num_blue):
        col_letter = get_column_letter(ci + 2)
        ws.column_dimensions[col_letter].width = 8

    # 冻结首行首列
    ws.freeze_panes = "B2"

    wb.save(output_path)
    print(f"  -> {output_path}")


def main() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    docx_path = os.path.join(base_dir, "(无水印)红蓝对抗研究报告.docx")
    output_dir = os.path.join(base_dir, "20260330")
    os.makedirs(output_dir, exist_ok=True)

    doc = Document(docx_path)
    tables = doc.tables
    print(f"文档共 {len(tables)} 张表格")

    for table_idx, filename, sheet_name, red_names, blue_names, corner in TABLE_CONFIG:
        if table_idx >= len(tables):
            print(f"  [跳过] 表{table_idx} 不存在")
            continue
        t = tables[table_idx]
        actual_red = len(t.rows) - 1
        actual_blue = len(t.columns) - 1
        print(f"\n表{table_idx} ({sheet_name}): {actual_red}红 x {actual_blue}蓝")
        print(f"  配置: {len(red_names)}红 x {len(blue_names)}蓝")
        if actual_red != len(red_names):
            print(f"  [警告] 红方数量不匹配: 表中{actual_red} vs 配置{len(red_names)}")
        if actual_blue != len(blue_names):
            print(f"  [警告] 蓝方数量不匹配: 表中{actual_blue} vs 配置{len(blue_names)}")

        out_path = os.path.join(output_dir, f"{filename}.xlsx")
        create_excel(t, red_names, blue_names, corner, sheet_name, out_path)

    print("\n全部完成!")


if __name__ == "__main__":
    main()
