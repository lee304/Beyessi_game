# 人因工程 UI 优化设计规格书

**日期：** 2026-03-31
**方案：** A — 人因修正（最小改动，专注字号和配色修正）
**范围：** 排版体系 + 配色体系 + 布局优化 + SourceCodePage 风格统一

---

## 1. 背景与问题诊断

当前系统存在四个人因工程问题：

| 问题 | 具体表现 | 人因原理 |
|------|---------|---------|
| 字号过大 | 24px 基础字号，信息密度低，矩阵/表格需大量滚动 | 违反信息密度原则，增加认知搜索成本 |
| 视觉疲劳 | 纯深蓝底 #0a1628 + 高饱和青 #00d4ff，对比度过高 | 过高亮度对比导致瞳孔频繁调节 |
| 空间分配 | 侧边栏 220px 固定 + 24px 字号，内容区利用率低 | 违反 Fitts' Law，操作目标与内容区距离过远 |
| 风格不一致 | SourceCodePage 用 Catppuccin 色系，其他页面用赛博青色 | 违反一致性原则，增加认知切换成本 |

## 2. 排版体系

基础字号从 24px 降至 14px，建立六级排版阶梯。

| 用途 | 当前 | 优化后 | 行高 | 字重 |
|------|------|--------|------|------|
| 页面标题 (h1) | 32px | 20px | 28px | 600 (semibold) |
| 区域标题 (h2/h3) | 24px | 16px | 24px | 600 (semibold) |
| 正文/菜单/按钮 | 24px | 14px | 22px | 400 (regular) |
| 表格内容/矩阵单元格 | 24px | 13px | 20px | 400 (regular) |
| 标签/徽章/辅助文字 | ~20px | 12px | 16px | 500 (medium) |
| 源代码编辑器 | 24px | 14px | 22px | 400 (monospace) |

**字体族不变**：系统默认 sans-serif + JetBrains Mono / Fira Code / Cascadia Code（代码）。

**Ant Design theme token 修改：**
- `fontSize`: 24 → 14
- 各组件的 `fontSize` 覆盖需同步调整

## 3. 配色体系

保留暗色主题基调，降低饱和度和对比度。

### 3.1 背景色

| 变量 | 当前 | 优化后 | 用途 |
|------|------|--------|------|
| --bg-base | #0a1628 | #1a1f2e | 页面底色 |
| --bg-elevated | #0d1f35 | #151a28 | 侧边栏、卡片背景 |
| --bg-surface | #112240 | #1e2536 | 浮层、Drawer 背景 |
| --bg-overlay | #0a1628cc | #1a1f2ecc | 遮罩层 |

### 3.2 主色与文字色

| 变量 | 当前 | 优化后 | 说明 |
|------|------|--------|------|
| colorPrimary | #00d4ff | #5EB5CC | 降饱和度约 40% |
| --text-primary | #e0e6ed | #d0d7e2 | 微降亮度减少眩光 |
| --text-secondary | #7a8ba0 | #8a95a8 | 提高可读性 |
| --text-muted | #556677 | #6b7280 | 保持层次 |
| --text-accent | #00d4ff | #5EB5CC | 与主色一致 |

### 3.3 边框色

| 变量 | 当前 | 优化后 |
|------|------|--------|
| --border-primary | #1a3a5c | #2a3345 |
| --border-subtle | #112240 | #1e2536 |
| --border-accent | #00d4ff33 | #5EB5CC33 |

### 3.4 状态色

| 变量 | 当前 | 优化后 |
|------|------|--------|
| --color-success | #00e676 | #4ade80 |
| --color-warning | #ffab40 | #fbbf24 |
| --color-danger | #ff5252 | #f87171 |
| --color-info | #40c4ff | #38bdf8 |

### 3.5 Kill Chain 相位色

保留辨识度，微调饱和度：

| 相位 | 当前 | 优化后 |
|------|------|--------|
| 发现 (Discover) | #40a9ff | #60a5fa |
| 定位 (Locate) | #52e08a | #4ade80 |
| 跟踪 (Track) | #ffc53d | #fbbf24 |
| 瞄准 (Aim) | #f759ab | #f472b6 |
| 打击 (Attack) | #ff4d4f | #f87171 |
| 防御 (Defend) | #ff7a45 | #fb923c |
| 评估 (Assess) | #b37feb | #a78bfa |

### 3.6 阴影

| 变量 | 当前 | 优化后 |
|------|------|--------|
| --shadow-card | 0 2px 12px rgba(0,0,0,0.4) | 0 2px 8px rgba(0,0,0,0.3) |
| --shadow-glow | 0 0 12px rgba(0,212,255,0.15) | 移除（去掉 glow 特效） |

### 3.7 CPT 热力图配色

保留分级逻辑，调整色调与新主题协调：

| 区间 | 当前色 | 优化后色 |
|------|--------|---------|
| <0.3 | rgba(255,82,82,0.1) | rgba(248,113,113,0.1) |
| 0.3-0.5 | rgba(255,171,64,...) | rgba(251,191,36,...) |
| 0.5-0.7 | rgba(255,215,64,...) | rgba(250,204,21,...) |
| 0.7-0.85 | rgba(0,230,118,...) | rgba(74,222,128,...) |
| 0.85-1.0 | rgba(64,196,255,0.35) | rgba(56,189,248,0.3) |

## 4. 布局优化

### 4.1 侧边栏可折叠

- **展开态：** 200px 宽度（当前 220px → 200px）
- **折叠态：** 64px 宽度，仅显示图标
- **交互：** 用户点击按钮手动切换，状态持久化到 localStorage
- **实现：** Ant Design Layout.Sider 的 `collapsible` + `collapsedWidth={64}` 属性
- **菜单字号：** 展开态 13px，折叠态仅图标

### 4.2 页头精简

- **高度：** 64px → 44px
- **标题字号：** 24px → 15px (semibold)
- **去除：** gradient 背景、text-shadow glow 特效、2px 底部高亮边框
- **替换为：** 纯色背景 #151a28 + 1px 底部边框 #2a3345
- **版本号：** 独立为 11px 辅助文字，紧跟标题后

### 4.3 内容区间距调整

- Card padding：16px → 12px
- 页面内边距：24px → 16px
- 组件间距：保持 Ant Design 默认值（已通过 fontSize 缩小自动调整）

### 4.4 表格/矩阵优化

- 表格字号统一为 13px
- CPT 矩阵单元格尺寸：100×48px → 80×32px
- CPT 角落单元格：240×80px → 180×48px
- CPT 行头宽度：240px → 180px
- 表格行 hover 背景色使用新色值

## 5. SourceCodePage 风格统一

将 SourceCodePage.css 中的 Catppuccin 硬编码色值替换为全局 CSS 变量：

| 元素 | 当前 (Catppuccin) | 统一为 |
|------|-------------------|--------|
| 编辑器背景 | #1e1e2e | var(--bg-base) = #1a1f2e |
| 侧边栏背景 | #181825 | var(--bg-elevated) = #151a28 |
| Tab 栏背景 | #11111b | var(--bg-elevated) = #151a28 |
| 状态栏背景 | #181825 | var(--bg-elevated) = #151a28 |
| 高亮色 | #89b4fa | var(--text-accent) = #5EB5CC |
| 成功色/文件名 | #a6e3a1 | var(--color-success) = #4ade80 |
| 文字色 | #cdd6f4 | var(--text-primary) = #d0d7e2 |
| 次要文字 | #6c7086 | var(--text-secondary) = #8a95a8 |
| 边框色 | #313244 | var(--border-primary) = #2a3345 |
| 滚动条 thumb | #313244 | var(--border-primary) = #2a3345 |
| 代码字号 | 24px | 14px |
| 行号字号 | 隐含 24px | 12px |
| 行高 | 32px | 22px |

## 6. 涉及的文件清单

| 文件 | 改动内容 |
|------|---------|
| frontend/src/main.tsx | Ant Design theme token（fontSize、colorPrimary、组件覆盖） |
| frontend/src/App.css | CSS 变量、页头样式、侧边栏样式、全局字号 |
| frontend/src/App.tsx | Sider collapsible 属性、页头结构精简 |
| frontend/src/pages/CptPage.css | 矩阵单元格尺寸、热力图色值 |
| frontend/src/pages/CptPage.tsx | 矩阵热力图内联色值替换 |
| frontend/src/pages/SourceCodePage.css | 全部硬编码色值 → CSS 变量、字号调整 |
| frontend/src/pages/SourceCodePage.tsx | 内联样式中的硬编码色值替换 |
| frontend/src/pages/TacticsPage.tsx | 热力图内联色值、相位色值替换 |
| frontend/src/pages/CapabilityPage.tsx | 相位色值替换 |
| frontend/src/pages/ScenarioPage.tsx | 相位色值替换 |
| frontend/src/pages/SolvePage.tsx | 相位色值替换 |

## 7. 不涉及的改动

- 不改变页面功能逻辑
- 不重构组件结构（仅调整样式属性）
- 不新增明/暗模式切换
- 不改变路由结构
- 不新增 CSS 文件（在现有文件中修改）
- 不引入新依赖
