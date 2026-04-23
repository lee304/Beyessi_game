"""生成《基于贝叶斯强化学习的杀伤链构建——创新点对比分析》Excel表格"""

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

wb = Workbook()

# ============================================================
# Sheet 1: 综合对比分析表
# ============================================================
ws1 = wb.active
ws1.title = "综合对比分析"

# 表头
headers = [
    "对比维度", "子维度",
    "本系统\n（贝叶斯强化学习杀伤链）",
    "Palantir Maven/Gotham",
    "Anduril Lattice",
    "学术BN杀伤链模型",
    "RL+博弈论方法",
    "GAT-DFS图搜索",
    "传统人工杀伤链分析",
]

# 数据行: (大维度, 子维度, 本系统, Palantir, Anduril, 学术BN, RL+博弈, GAT-DFS, 传统)
data = [
    ("一、方法论融合", "博弈论建模",
     "✅ 23种算法，8类博弈全覆盖（静态/动态×合作/非合作×完全/不完全信息）",
     "❌ 无博弈论建模", "❌ 无博弈论建模", "❌ 无对抗建模",
     "⚠️ 单一博弈模型（如Stackelberg）", "❌ 无博弈论", "❌ 无形式化建模"),
    ("一、方法论融合", "贝叶斯网络推理",
     "✅ CPT条件概率关联 + Viterbi DP最优链求解",
     "❌ 深度学习黑箱替代", "❌ 无概率推理", "✅ 概率图模型推理",
     "❌ 无贝叶斯网络", "❌ 无概率推理", "❌ 无概率建模"),
    ("一、方法论融合", "强化学习优化",
     "✅ Q-Learning + 专家奖励增强 + ε-贪心探索",
     "❌ 无强化学习", "❌ 无强化学习", "❌ 无学习优化",
     "✅ PPO/DQN策略优化", "❌ 无强化学习", "❌ 无自动优化"),
    ("一、方法论融合", "三方法融合程度",
     "✅ 博弈→BN→RL有机串联，三层闭环",
     "单一方法（DL）", "单一方法（规则引擎）", "单一方法（BN）",
     "双方法（RL+博弈）", "单一方法（GNN）", "无方法论支撑"),

    ("二、杀伤链建模", "链结构完整性",
     "✅ 7环节完整链（发现→定位→跟踪→瞄准→交战攻→交战防→评估）",
     "⚠️ 隐式链（关注速度压缩）", "⚠️ 隐式链（传感器到射手）",
     "✅ 显式链式结构", "❌ 无链结构建模", "✅ 图结构搜索", "⚠️ 人工定义固定链"),
    ("二、杀伤链建模", "环节间关联建模",
     "✅ CPT条件概率表量化环节转移概率",
     "❌ 无显式关联", "❌ 无显式关联", "⚠️ 简单条件概率",
     "❌ 无环节关联", "⚠️ 图注意力权重", "❌ 经验判断"),
    ("二、杀伤链建模", "搜索空间处理",
     "✅ 399万+候选链→Top-K智能搜索（Viterbi+RL双路径）",
     "N/A（不做链搜索）", "N/A", "⚠️ 穷举或启发式",
     "⚠️ RL探索但无结构约束", "✅ 图搜索剪枝", "❌ 人工枚举有限方案"),

    ("三、对抗推理能力", "红蓝对抗建模",
     "✅ 每环节独立博弈，收益矩阵量化对抗效果",
     "❌ 无对手建模", "❌ 无对手建模", "❌ 无对抗考虑",
     "⚠️ 简化对手模型", "❌ 无对抗", "⚠️ 定性分析"),
    ("三、对抗推理能力", "对手策略推断",
     "✅ 混合策略Nash均衡，不假设对手固定行为",
     "❌ 无", "❌ 无", "❌ 无",
     "⚠️ 假设对手策略已知", "❌ 无", "❌ 主观假设"),
    ("三、对抗推理能力", "动态博弈支持",
     "✅ 序贯决策、信号博弈、不完全信息动态博弈（C5-C8）",
     "❌ 无", "❌ 无", "❌ 静态模型",
     "⚠️ 重复博弈", "❌ 无", "❌ 无"),

    ("四、知识迭代能力", "先验构建方式",
     "✅ 博弈均衡策略→自动生成节点权重（无需人工标注）",
     "N/A", "N/A", "❌ 专家手动赋值",
     "N/A", "N/A", "❌ 完全人工经验"),
    ("四、知识迭代能力", "证据更新机制",
     "✅ 6步贝叶斯学习工作流，支持多轮迭代",
     "❌ 无迭代更新", "❌ 无迭代更新", "❌ 静态一次性",
     "❌ 无证据更新", "❌ 无", "❌ 无"),
    ("四、知识迭代能力", "多源数据融合",
     "✅ 仿真器数据 + 专家研讨厅评分双通道",
     "⚠️ 多传感器融合（不同层面）", "✅ 多传感器融合", "❌ 单一数据源",
     "❌ 单一数据源", "❌ 单一数据源", "⚠️ 多专家但无形式化"),
    ("四、知识迭代能力", "后验更新模式",
     "✅ 高斯似然贝叶斯模式 + 线性插值快速模式可选",
     "N/A", "N/A", "❌ 无更新",
     "❌ 无", "❌ 无", "❌ 无"),
    ("四、知识迭代能力", "版本回溯",
     "✅ 每轮自动备份战法库+CPT表，支持任意轮次回溯",
     "❌ 无", "❌ 无", "❌ 无",
     "❌ 无", "❌ 无", "❌ 无"),

    ("五、可解释性", "决策透明度",
     "✅ 概率链路全程可追溯（节点权重+边权重+链得分）",
     "❌ 深度学习黑箱", "❌ 黑箱决策", "✅ 概率可解释",
     "⚠️ Q值表可查但难解读", "⚠️ 注意力权重", "✅ 人工可解释但无量化"),
    ("五、可解释性", "结果验证机制",
     "✅ 三方法交叉验证（Viterbi vs RL vs Bayesian推断）",
     "❌ 无交叉验证", "❌ 无", "❌ 单一结果",
     "❌ 单一结果", "❌ 单一结果", "❌ 无验证机制"),
    ("五、可解释性", "分歧诊断",
     "✅ 自动识别三方法结果分歧环节，定位不确定性来源",
     "❌ 无", "❌ 无", "❌ 无",
     "❌ 无", "❌ 无", "❌ 无"),

    ("六、工程化与可用性", "全流程闭环",
     "✅ 数据导入→博弈建模→网络构建→迭代学习→RL训练→结果导出",
     "⚠️ 闭环但不可配置", "⚠️ 闭环但封闭", "❌ 仅推理环节",
     "❌ 仅训练环节", "❌ 仅搜索环节", "❌ 人工串联"),
    ("六、工程化与可用性", "实时训练可视化",
     "✅ SSE实时推送训练进度+收敛曲线",
     "❌ 无训练过程", "❌ 无", "❌ 无",
     "⚠️ 离线训练日志", "❌ 无", "N/A"),
    ("六、工程化与可用性", "交互式可视化",
     "✅ 贝叶斯网络拓扑图+收益矩阵热力图+杀伤链概率排序",
     "⚠️ 作战COP地图", "✅ 3D态势感知", "❌ 无可视化",
     "❌ 无", "❌ 无", "⚠️ 静态图表"),
    ("六、工程化与可用性", "会话管理与复现",
     "✅ RL训练暂停/续训/对比/导出，完整实验复现",
     "❌ 无", "❌ 无", "❌ 无",
     "⚠️ 基础checkpoint", "❌ 无", "❌ 无"),
    ("六、工程化与可用性", "数据接入门槛",
     "✅ Excel批量导入导出战法库+CPT表",
     "❌ 需专用接口", "❌ 需专用接口", "❌ 需编程",
     "❌ 需编程", "❌ 需编程", "✅ 低门槛但无标准化"),

    ("七、理论创新性", "核心创新",
     "博弈均衡驱动先验 + 三层闭环 + 多源迭代 + 专家奖励RL + 三方法互校",
     "速度压缩（20秒链）", "自主C2决策", "概率杀伤链建模",
     "RL+博弈策略优化", "图神经网络链搜索", "经验驱动"),
    ("七、理论创新性", "方法论贡献",
     "✅ 首次实现\"对抗-推理-学习\"三层有机融合",
     "工程贡献为主", "工程贡献为主", "单一方法论",
     "双方法融合", "单一方法论", "无方法论贡献"),
    ("七、理论创新性", "适用场景广度",
     "✅ 8类博弈×7环节×多战法组合",
     "特定作战场景", "特定硬件平台", "通用但浅层",
     "特定博弈类型", "特定图结构", "特定经验领域"),
]

# 样式定义
header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
header_fill = PatternFill(start_color="2B579A", end_color="2B579A", fill_type="solid")
dim_font = Font(name="微软雅黑", bold=True, size=10)
dim_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
cell_font = Font(name="微软雅黑", size=10)
self_fill = PatternFill(start_color="E8F5E9", end_color="E8F5E9", fill_type="solid")
thin_border = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)
wrap_align = Alignment(wrap_text=True, vertical="center", horizontal="left")
center_align = Alignment(wrap_text=True, vertical="center", horizontal="center")

# 写表头
for col_idx, h in enumerate(headers, 1):
    cell = ws1.cell(row=1, column=col_idx, value=h)
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = center_align
    cell.border = thin_border

# 写数据
for row_idx, row_data in enumerate(data, 2):
    for col_idx, val in enumerate(row_data, 1):
        cell = ws1.cell(row=row_idx, column=col_idx, value=val)
        cell.font = cell_font
        cell.alignment = wrap_align
        cell.border = thin_border
        # 本系统列高亮
        if col_idx == 3:
            cell.fill = self_fill

# 合并大维度单元格
current_dim = None
merge_start = None
for row_idx, row_data in enumerate(data, 2):
    dim = row_data[0]
    if dim != current_dim:
        if current_dim is not None and merge_start < row_idx - 1:
            ws1.merge_cells(start_row=merge_start, start_column=1,
                            end_row=row_idx - 1, end_column=1)
        current_dim = dim
        merge_start = row_idx
# 最后一组
if merge_start < len(data) + 1:
    ws1.merge_cells(start_row=merge_start, start_column=1,
                    end_row=len(data) + 1, end_column=1)

# 大维度列样式
for row_idx, row_data in enumerate(data, 2):
    cell = ws1.cell(row=row_idx, column=1)
    cell.font = dim_font
    cell.fill = dim_fill
    cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")

# 列宽
col_widths = [16, 16, 42, 22, 22, 20, 22, 18, 22]
for i, w in enumerate(col_widths, 1):
    ws1.column_dimensions[get_column_letter(i)].width = w

# 冻结首行
ws1.freeze_panes = "A2"

# ============================================================
# Sheet 2: 创新点凝练表
# ============================================================
ws2 = wb.create_sheet("创新点凝练")

innovation_headers = ["序号", "创新点", "核心内容", "对比优势（本系统 vs 现有最优）"]
innovations = [
    (1, "博弈均衡驱动的贝叶斯先验自动构建",
     "用23种博弈算法的均衡策略自动生成BN节点权重，替代传统人工标注",
     "现有BN杀伤链模型依赖专家手动赋值（主观性强、耗时长），本系统实现客观化、自动化"),
    (2, "\"对抗-推理-学习\"三层认知闭环",
     "博弈论建模对抗→BN推理最优链→RL学习改进，三层有机串联形成闭环",
     "现有系统最多覆盖两层（如RL+博弈无BN，BN+链无对抗），本系统首次实现三层融合"),
    (3, "多源证据贝叶斯迭代更新",
     "仿真器数据+专家研讨厅评分双通道输入，高斯似然/线性插值两种后验更新模式",
     "传统方法单一数据源、一次性建模，本系统支持多轮迭代逐步逼近真实分布"),
    (4, "领域知识注入的强化学习奖励设计",
     "Q-Learning奖励 = 链路基础得分 × 专家战法评分 × 专家CPT评分",
     "传统RL奖励设计缺乏领域知识，易陷入局部最优；本系统将专家经验编码为奖励信号"),
    (5, "三方法交叉验证与分歧诊断",
     "Viterbi DP链、Q-Learning贪心策略链、贝叶斯推断链三路对比，自动定位分歧环节",
     "单一方法无法自我验证，本系统通过三方法互校提升决策可信度和鲁棒性"),
    (6, "大规模搜索空间的智能压缩",
     "399万+候选杀伤链→Viterbi O(n²)+RL探索双路径→Top-K最优链",
     "穷举不可行，启发式无最优保证；本系统兼顾全局最优性（Viterbi）和探索性（RL）"),
]

# 表头
for col_idx, h in enumerate(innovation_headers, 1):
    cell = ws2.cell(row=1, column=col_idx, value=h)
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = center_align
    cell.border = thin_border

# 数据
for row_idx, row_data in enumerate(innovations, 2):
    for col_idx, val in enumerate(row_data, 1):
        cell = ws2.cell(row=row_idx, column=col_idx, value=val)
        cell.font = cell_font
        cell.alignment = wrap_align
        cell.border = thin_border
        if col_idx == 1:
            cell.alignment = center_align

# 列宽
ws2.column_dimensions["A"].width = 6
ws2.column_dimensions["B"].width = 30
ws2.column_dimensions["C"].width = 50
ws2.column_dimensions["D"].width = 55

ws2.freeze_panes = "A2"

# ============================================================
# 保存
# ============================================================
output_path = r"e:\Agent_LEE\Beyssian_Game\智能博弈模型系统\docs\基于贝叶斯强化学习的杀伤链构建_创新点对比分析.xlsx"
wb.save(output_path)
print(f"已生成: {output_path}")
