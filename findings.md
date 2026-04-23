# 深度数据真实性审计报告

> 审计日期: 2026-04-02
> 审计范围: 全系统数据层、博弈求解算法、贝叶斯网络最优杀伤链计算
> 严重等级: 🔴 CRITICAL | 🟠 HIGH | 🟡 MEDIUM | 🟢 LOW

---

## 一、总结评分

| 模块 | 真实性评分 | 可靠性评分 | 关键问题数 |
|------|-----------|-----------|-----------|
| 演示数据（战法库/CPT/能力包） | ⭐⭐⭐ 3/5 | ⭐⭐⭐⭐ 4/5 | 2 |
| 博弈求解算法 | ⭐⭐⭐⭐ 4/5 | ⭐⭐⭐⭐ 4/5 | 1 |
| 贝叶斯网络计算 | ⭐⭐ 2/5 | ⭐⭐ 2/5 | **5** |
| 前端数据保真 | ⭐⭐⭐ 3/5 | ⭐⭐⭐ 3/5 | 3 |

---

## 二、演示数据层审计

### 2.1 能力包数据 ✅ 基本合理

**文件**: `insert_demo_data.py:6-72`

5个能力包（重火力打击、电子战压制、隐蔽渗透、无人机集群、综合防空）均涵盖杀伤链6环节，战法命名符合军事术语习惯。

🟢 **合理之处**:
- 每个编组有鲜明的作战特色，战法选择符合编组定位
- 杀伤链环节完整（发现→定位→跟踪→瞄准→交战攻→交战防→评估）
- "T18无人机"、"SAR成像"等术语来自真实装备体系

🟡 **轻微问题**:
- 部分能力包中"连续跟踪"、"精确瞄准"等通用战法被多编组共享，但不同编组的战法有效率应有差异（例如无人机集群的"连续跟踪"应与重火力编组的不同）
- 目前系统未区分：共享战法在不同编组下的能力差异

### 2.2 战法库矩阵数据 🟡 部分存疑

**文件**: `insert_demo_data.py:74-117`

7个战法库，每个为 红方×蓝方 有效率矩阵（值域 0-1）。

🟢 **合理之处**:
- 矩阵值域在 [0.35, 0.92]，未出现极端0或1
- 非对称矩阵，红蓝双方各有优劣势
- 不同环节的矩阵维度不同（3×3 到 5×5），反映了各环节战法数量差异

🟠 **HIGH - 矩阵值缺乏领域标定**:
- 发现环节: "人力情报"对"电子欺骗"的有效率为 0.88，这意味着人力情报几乎不受电子欺骗影响——**合理**，因为人力情报不依赖电子手段
- 但 "雷达扫描"对"电磁静默"的有效率为 0.85——**可疑**！如果蓝方实施电磁静默（不发射信号），雷达扫描（通常需要目标有电磁辐射特征，或是主动雷达需回波）有效率不应这么高。对于有源雷达来说0.85或可接受，但对无源雷达来说就不合理
- "T18无人机"对"地下隐蔽"只有 0.38——**合理**，无人机难以发现地下目标

🟡 **MEDIUM - CPT关联数据不满足概率公理**:

**文件**: `insert_demo_data.py:119-127`

CPT表中 `associations` 存储的是 `{源战法→目标战法: 关联权重}`：
- "雷达扫描→三角定位": 0.85, "雷达扫描→信号源定位": 0.60
- 问题: **同一源战法到不同目标战法的关联权重之和 > 1.0**（0.85 + 0.60 = 1.45）
- 在标准贝叶斯网络中，条件概率 P(目标|源) 的所有目标取值之和应等于1
- **当前CPT值更像"相关度/兼容度"，不是严格的条件概率**
- 这导致后续贝叶斯计算的数学意义产生偏差

### 2.3 CPT覆盖度

🟡 **MEDIUM - CPT覆盖不完整**:
- "人力情报→GPS标记" 出现在 发现→定位 CPT 中（0.90），但 GPS标记 不在定位环节的战法库中
- 定位环节战法库 red_tactics: ["三角定位", "信号源定位", "光电定位", "测向交叉定位"]
- GPS标记 仅出现在隐蔽渗透编组的能力包中
- **后果**: CPT有定义但永远不会被用到（悬空CPT条目）

---

## 三、博弈求解算法审计

### 3.1 收益矩阵构建逻辑 ✅ 正确

**文件**: `backend/api/bayesian_net.py:123-167`

```python
# _build_payoff_matrix: 从战法库按名称索引取值
for rt in red_tactics:
    ri = lib_red.index(rt)
    for bt in blue_tactics:
        bi = lib_blue.index(bt)
        row.append(full_matrix[ri][bi])

# _compute_blue_payoffs:
# zero_sum: blue = -red
# non_zero_sum: blue = 1 - red
```

✅ 矩阵索引正确，按战法名称精确查找
✅ 零和/非零和双方收益计算符合博弈论定义

### 3.2 Minimax LP 算法 ✅ 数学正确

**文件**: `backend/categories/c1_static_noncoop_complete/minimax_lp.py`

- 行玩家 LP: max v s.t. A^T p >= v*1, sum(p)=1, p>=0 → 转化为 min -v（标准形式）✅
- 列玩家 LP: min w s.t. A q <= w*1, sum(q)=1, q>=0 ✅
- 对偶LP的构建完全正确，变量边界设置合理
- 近零噪声清理：`np.where(np.abs(row_probs) < 1e-10, 0.0, row_probs)` ✅

### 3.3 Pure Nash 算法 ✅ 数学正确

**文件**: `backend/categories/c1_static_noncoop_complete/pure_nash.py`

- 正确枚举所有 (i,j) 策略组合
- 检查行玩家 best response 和列玩家 best response
- 当 i ∈ BR_row(j) 且 j ∈ BR_col(i) 时标记为Nash均衡 ✅

### 3.4 ranked_strategies 归一化 ✅ 正确

**文件**: `backend/core/solver.py:53-124`

```python
# min-max 归一化到 [0, 1]:
norm[pid] = (payoff[pid] - lo) / (hi - lo) if hi > lo else 1.0
```

✅ 处理了 hi == lo 的退化情况
✅ 按收益排序，提供 rank 序号

🟡 **MEDIUM - 算法输出格式不统一**:
- `minimax_lp` 返回: `row_strategy: {"雷达扫描": 0.6, "卫星侦察": 0.4}` (概率分布)
- `pure_nash` 返回: `row_player: "雷达扫描"` (字符串名称)
- `correlated_eq` 返回: `row_action: "雷达扫描"` (又一个不同的字段名)
- 前端 `BayesianNetworkGraph.tsx:93-127` 必须用3种策略尝试匹配，脆弱且易出错

---

## 四、贝叶斯网络计算审计 🔴 多个严重问题

### 4.1 🔴 CRITICAL - "先验概率"提取逻辑语义错误

**文件**: `backend/api/bayesian_net.py:236-257`

```python
def _extract_phase_probability(phase_result):
    # 优先使用 game_value (零和博弈的博弈值)
    if "game_value" in solve_data:
        val = solve_data["game_value"]
        return max(0.0, min(1.0, val))

    # 其次使用 ranked_strategies 中第一名的 normalized_payoffs
    ranked = solve_data.get("ranked_strategies", [])
    if ranked:
        norm = ranked[0].get("normalized_payoffs", {})
        if norm:
            return max(0.0, min(1.0, sum(norm.values()) / len(norm)))
```

**问题分析**:

1. **game_value ≠ 概率**。零和博弈的 game_value 是期望收益值，取值可以是任意实数（虽然在本系统中因为矩阵值在[0,1]所以game_value也在[0,1]范围内）。但将其解释为"阶段成功概率"是**语义错误**。game_value=0.65 表示"红方在最优混合策略下的期望收益是0.65"，不是"该环节成功概率65%"。

2. **normalized_payoffs 的平均值也不是概率**。归一化收益 = (raw - min) / (max - min)，是相对排名分数，不是概率分布。

3. **对所有环节使用相同的0.5默认值**，忽略了环节间的内在难度差异。

**影响**: 贝叶斯网络所有节点的"先验概率"实际上是收益值而非概率，整个网络的概率语义是错误的。

### 4.2 🔴 CRITICAL - CPT修正逻辑数学不正确

**文件**: `backend/api/bayesian_net.py:317-333`

```python
# CPT 修正: 前一阶段 -> 当前阶段
if i > 0:
    prev_phase = phases_in_scenario[i - 1]
    cpt_key = f"{prev_phase}->{phase}"
    if cpt_key in cpt_lookup:
        associations = cpt_lookup[cpt_key]
        # 取所有关联概率的均值作为修正因子
        avg_cpt = sum(associations.values()) / len(associations)
        base_prob = base_prob * avg_cpt
```

**问题分析**:

1. **取CPT所有关联值的均值是无效操作**。CPT表存储的是 `{源战法→目标战法: 权重}`。取所有这些权重的算术平均值，丢失了"哪个源战法被选择"这一关键信息。在标准贝叶斯网络中，条件概率的使用应基于父节点的具体取值。

2. **乘法修正不符合贝叶斯公式**。正确的贝叶斯网络条件概率计算应是:
   ```
   P(phase_i | phase_{i-1} = selected_tactic) = CPT[selected_tactic][phase_i_tactic]
   ```
   而不是简单地把基础概率乘以CPT均值。

3. **仅考虑相邻阶段**。代码只看 `i-1 → i` 的CPT，忽略了非相邻依赖（如 瞄准→交战攻 和 瞄准→交战防 的共同父节点）。

### 4.3 🔴 CRITICAL - 杀伤链概率计算模型错误

**文件**: `backend/api/bayesian_net.py:301-366`

```python
# 生成所有成功/失败组合
for combo in product([True, False], repeat=n):
    chain_prob = 1.0
    for j, phase in enumerate(phases_in_scenario):
        p = phase_probs[phase]
        if combo[j]:
            chain_prob *= p
        else:
            chain_prob *= (1.0 - p)
```

**问题分析**:

1. **这不是贝叶斯网络推理，而是独立伯努利试验的联合概率**。代码假设每个环节是独立的二值事件（成功/失败），概率相乘。但贝叶斯网络的核心价值在于**条件依赖关系**——环节之间不是独立的。

2. **链概率 = ∏ p_i 或 ∏ (1-p_i)** 是最简单的串联系统可靠性模型，不需要贝叶斯网络。系统声称使用"贝叶斯网络"，但实际只是独立概率乘积。

3. **"最佳链"被定义为全部成功那条**（line 362: `if c["all_success"]`）。这始终是同一条路径，没有策略选择的差异。

4. **枚举 2^n 组合**（line 339: `product([True, False], repeat=n)`）是指数级复杂度。7个环节 = 128条链，尚可接受，但概念上冗余——因为"全部成功"的概率始终 = ∏ p_i，不需要枚举。

### 4.4 🟠 HIGH - 贝叶斯学习迭代公式不正确

**文件**: `backend/api/bayesian_net.py:456-474`

```python
# 贝叶斯更新: posterior ∝ likelihood * prior
likelihood = avg_cpt * nodes[prev_phase]["prior_probability"]
posterior = prior + learning_rate * (likelihood - prior)
```

**问题分析**:

1. **这不是贝叶斯更新，是指数移动平均（EMA）**。贝叶斯更新公式为:
   ```
   posterior = (likelihood × prior) / evidence
   ```
   而代码实现的是:
   ```
   posterior = prior + lr × (likelihood − prior)
   ```
   这是强化学习中的时序差分更新 TD(0)，不是贝叶斯推理。

2. **likelihood 的定义不正确**。`likelihood = avg_cpt × prev_node_prob`，将条件概率均值乘以前一阶段概率，这不符合似然函数的定义。

3. **无实际观测数据**。贝叶斯更新需要"观测"（evidence），但代码中没有新的观测输入——它只是用CPT表和前一轮概率做线性插值。

### 4.5 🟠 HIGH - 前端最优杀伤链与后端最优链概念不同

**后端** (`bayesian_net.py:359-363`):
- 最佳链 = 7个环节全部成功的那条路径
- 概率 = ∏ phase_probs[i]（所有环节概率乘积）
- **不涉及具体战法选择**，只关心环节级别

**前端** (`BayesianNetworkGraph.tsx:146-243`):
- 最优链 = DP遍历每个环节的每个战法，选择 node_weight × cpt_weight 乘积最大的路径
- **涉及具体战法选择**（如 雷达扫描→三角定位→连续跟踪→...）
- 概率 = ∏ (tactic_payoff × cpt_transition_weight)

**这是两个完全不同的"最优链"**! 后端计算的是环节级成功概率乘积，前端计算的是战法级收益×转移权重乘积。用户可能会混淆。

---

## 五、前端数据保真审计

### 5.1 🟠 HIGH - BayesianNetworkGraph 的 red_matrix 提取失败

**文件**: `frontend/src/pages/BayesianNetworkGraph.tsx:80`

```typescript
const redMatrix = data.red_matrix as number[][] | undefined
```

`data` 来自 `pr.solve_result.data`，是算法的输出结果（如 minimax_lp 返回的 `{game_value, row_strategy, col_strategy, ranked_strategies}`）。但 `red_matrix` 不在算法输出中，它在 `PhaseResult` 的顶层。

**后端**: `bayesian_net.py:220-233` 将 `red_matrix` 放在 `PhaseResult` 顶层，而非 `solve_result.data` 内部。

**SolvePage.tsx:22-24** 的 `PhaseResult` 接口正确定义了 `red_matrix` 在顶层。但 `BayesianNetworkGraph.tsx:73` 的 `extractTacticWeight` 接收的是 `PhaseResult`，应该访问 `pr.red_matrix` 而非 `pr.solve_result.data.red_matrix`。

**实际后果**: Strategy 1 (red_matrix) **永远失败**，所有战法权重由 Strategy 2 或 3（ranked_strategies）提供，或退化为均匀分布 1/n。

### 5.2 🟡 MEDIUM - CPT默认值 0.01 过于激进

**文件**: `BayesianNetworkGraph.tsx:203`

```typescript
const cptW = cptLookup.get(cptKey) ?? 0.01
```

当CPT中没有定义某对战法之间的关联时，默认使用 0.01。这意味着:
- 未定义关联的路径概率被压低100倍
- 可能导致"最优链"只选择CPT中有定义的路径，而非真正最优的路径
- 使用 1.0（中性值）或至少 0.1 更合理

### 5.3 🟡 MEDIUM - 浮点精度问题

**文件**: `SolvePage.tsx:296`

```typescript
{(v * 100).toFixed(1)}%
```

JavaScript 浮点乘法会引入误差:
- 0.123456 × 100 = 12.345600000000001（非精确）
- `.toFixed(1)` → "12.3%"

虽然对用户展示影响不大，但与后端原始数据存在微小偏差。

---

## 六、发现的问题汇总

| # | 严重等级 | 模块 | 问题描述 | 文件:行号 |
|---|---------|------|----------|-----------|
| 1 | 🔴 CRITICAL | 贝叶斯网络 | game_value/normalized_payoff 被当作"概率"使用，语义错误 | bayesian_net.py:246-255 |
| 2 | 🔴 CRITICAL | 贝叶斯网络 | CPT修正取所有关联权重均值，丢失战法选择信息 | bayesian_net.py:328-331 |
| 3 | 🔴 CRITICAL | 贝叶斯网络 | 杀伤链概率计算是独立伯努利乘积，不是贝叶斯推理 | bayesian_net.py:339-354 |
| 4 | 🟠 HIGH | 贝叶斯迭代 | "贝叶斯更新"实际是TD(0)时序差分，非贝叶斯公式 | bayesian_net.py:471-474 |
| 5 | 🟠 HIGH | 贝叶斯网络 | 前端和后端"最优杀伤链"是两个完全不同的概念 | BayesianNetworkGraph.tsx vs bayesian_net.py |
| 6 | 🟠 HIGH | 前端 | red_matrix 提取位置错误，Strategy 1 永远失败 | BayesianNetworkGraph.tsx:80 |
| 7 | 🟡 MEDIUM | 数据 | CPT值不满足概率公理（同源战法权重和>1） | insert_demo_data.py:120 |
| 8 | 🟡 MEDIUM | 数据 | CPT中有悬空条目（GPS标记不在战法库中） | insert_demo_data.py:120 |
| 9 | 🟡 MEDIUM | 算法 | 23个算法输出格式不统一，前端需3种策略匹配 | BayesianNetworkGraph.tsx:93-127 |
| 10 | 🟡 MEDIUM | 前端 | CPT未匹配时默认0.01过于激进 | BayesianNetworkGraph.tsx:203 |
| 11 | 🟡 MEDIUM | 数据 | 战法库矩阵部分值缺乏领域标定依据 | insert_demo_data.py:79 |
| 12 | 🟢 LOW | 前端 | 浮点乘法精度问题 | SolvePage.tsx:296 |

---

## 七、修复建议（按优先级）

### P0 — 立即修复

**1. 修正贝叶斯网络的概率语义**
- 将 `_extract_phase_probability` 改为明确的"环节能力评分"而非"概率"
- 或者：引入真正的先验概率定义（基于历史数据、专家评估、或蒙特卡洛仿真）
- 在UI中将标签从"先验概率"改为"环节收益评分"以避免误导

**2. 修正杀伤链计算模型**
- 如果保持当前简化模型：承认是"串联系统收益乘积"而非"贝叶斯网络推理"
- 如果要真正的贝叶斯推理：
  - 将CPT表规范化为真正的条件概率分布（每行和=1）
  - 使用变量消除或信念传播算法
  - 节点表示战法选择的离散随机变量，而非二值"成功/失败"

**3. 修正 BayesianNetworkGraph 的 red_matrix 提取**
```typescript
// 当前 (错误):
const redMatrix = data.red_matrix as number[][] | undefined
// 修正: 从 PhaseResult 顶层获取
const redMatrix = (pr as any).red_matrix as number[][] | undefined
```
注意 SolvePage 传入的 phaseResults 中 PhaseResult 接口已包含 red_matrix。

### P1 — 近期修复

**4. 统一算法输出格式**
- 所有算法应在 ranked_strategies 中使用统一的字段名
- 建议: 统一使用 `row_player`/`col_player` 作为策略标识

**5. 规范化CPT表**
- 添加验证: 同一源战法到所有目标战法的权重和应归一化到1.0
- 在API层添加自动归一化逻辑

**6. 修正贝叶斯迭代公式**
- 如果保持当前设计：改名为"增量学习迭代"，去掉"贝叶斯"
- 如果要真正的贝叶斯更新：引入观测数据（仿真结果），使用共轭先验
