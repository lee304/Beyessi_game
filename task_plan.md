# Task Plan: 智能博弈模型系统 v0.1 Web演示界面

## Goal
构建一套完整的 Web 演示界面，包含6大功能面板，实现从能力包输入、战法库管理、博弈场景配置、智能求解、贝叶斯学习到强化学习的全链路闭环。

## Architecture Decision

### 技术栈
- **前端**: React 18 + TypeScript + Ant Design 5 (中文友好、表格/表单组件丰富)
- **后端**: 现有 FastAPI + 新增 API 端点
- **数据持久化**: SQLite (本地文件, v0.1 演示足够) + JSON 文件导入导出
- **构建**: Vite
- **状态管理**: Zustand (轻量)

### 项目结构
```
智能博弈模型系统/
├── backend/                    # 已有 FastAPI
│   ├── api/                   # 已有 + 新增 API
│   │   ├── solve.py           # 已有
│   │   ├── capability.py      # 新增: 能力包 CRUD
│   │   ├── tactics.py         # 新增: 战法库 CRUD
│   │   ├── cpt.py             # 新增: CPT表 CRUD
│   │   ├── scenario.py        # 新增: 博弈场景配置
│   │   ├── bayesian_net.py    # 新增: 贝叶斯网络求解
│   │   ├── source_code.py     # 新增: 源码查看/编辑
│   │   └── rl.py              # 新增: 强化学习
│   ├── categories/            # 已有 23 算法
│   ├── core/                  # 已有核心模块
│   ├── data/                  # 新增: SQLite + JSON 数据
│   └── models/                # 新增: 数据模型
├── frontend/                  # 新增完整前端
│   ├── src/
│   │   ├── pages/             # 6大功能面板页面
│   │   ├── components/        # 可复用组件
│   │   ├── stores/            # Zustand 状态
│   │   ├── services/          # API 调用层
│   │   └── types/             # 已有 + 扩展 TS 类型
│   ├── package.json
│   └── vite.config.ts
```

## 6大功能面板分解

### Panel 1: 能力包输入解析
- 导入/导出 JSON 能力包
- 展示杀伤链6环节(发现/定位/跟踪/瞄准/交战/评估)的战法
- 能力包 CRUD + 一键导入/导出
- 汇总各环节战法清单

### Panel 2: 博弈场景配置
- 定义红/蓝双方资源(从能力包关联)
- 选择博弈类型(零和/非零和)
- 配置收益函数来源(战法库)
- 选择博弈算法 + 配置算法参数
- 算法参数需匹配现有23个solver的input_schema

### Panel 3: 战法库管理
- 杀伤链6环节 × 7个战法库(交战有攻防2个)
- 每个战法库 = 二维矩阵(红方策略×蓝方策略→有效率)
- CRUD + 一键导入/导出 + 版本管理

### Panel 4: 贝叶斯CPT表管理
- 环节间战法关联度矩阵
- CRUD + 一键导入/导出 + 版本管理

### Panel 5: 智能博弈模型求解 (核心)
- (5.1) 各环节博弈求解: 动态索引战法库→形成博弈矩阵→调用算法→返回多策略参考
- (5.2) 贝叶斯网络构建: 各环节结果→图节点, CPT表→边, 找最优杀伤链
- (5.3) 贝叶斯学习迭代: 先验→后验更新, 多轮迭代, 与仿真器交互, 版本备份
- (5.4) 强化学习: 杀伤链奖励学习, 接入研讨厅打分

### Panel 6: 博弈模型源代码
- 实时查看后端算法源码
- 在线编辑/修改

---

## Phases (分阶段实施)

### Phase 1: 后端数据模型与API [status: complete]
建立 SQLite 数据库模型，实现所有新 API 端点
- 能力包模型 + CRUD API
- 战法库模型 + CRUD + 版本管理 API
- CPT表模型 + CRUD + 版本管理 API
- 博弈场景配置模型 + API
- 贝叶斯网络求解 API
- 源码查看/编辑 API
- 强化学习 API

### Phase 2: 前端项目骨架 [status: complete]
- 初始化 Vite + React + TypeScript + Ant Design
- 路由 + 布局 + 6面板 Tab 导航
- API 调用层 + Zustand stores
- 全局样式 + 中文配置

### Phase 3: Panel 1 - 能力包输入解析 [status: complete]
- 能力包列表/卡片视图
- JSON 导入/导出
- 杀伤链环节展示
- 战法汇总面板

### Phase 4: Panel 3 - 战法库管理 [status: complete]
- 7个战法库 Tab 切换 (发现/定位/跟踪/瞄准/交战攻/交战防/评估)
- 二维矩阵编辑器 (类似Excel)
- 导入/导出 + 版本历史

### Phase 5: Panel 4 - 贝叶斯CPT表管理 [status: complete]
- 环节间关联矩阵编辑器
- 导入/导出 + 版本管理

### Phase 6: Panel 2 - 博弈场景配置 [status: complete]
- 红蓝双方战法资源配置
- 博弈类型选择
- 算法选择 + 参数配置面板
- 预览生成的博弈矩阵

### Phase 7: Panel 5 - 智能博弈模型求解 [status: complete]
- 5.1 各环节博弈求解 + 结果可视化
- 5.2 贝叶斯网络图构建 + 最优杀伤链高亮
- 5.3 贝叶斯学习迭代 + 版本备份
- 5.4 强化学习模块

### Phase 8: Panel 6 - 博弈模型源代码 [status: complete]
- 代码浏览器 (Monaco Editor)
- 实时编辑 + 保存

### Phase 9: 集成测试与优化 [status: complete]
- 全流程测试
- 性能优化
- 错误处理完善

## 关键数据模型

### 能力包 (CapabilityPackage)
```json
{
  "id": "cap_001",
  "name": "标准作战能力包A",
  "kill_chain": {
    "discover": ["雷达扫描", "卫星侦察", "T18无人机"],
    "locate": ["三角定位", "信号源定位"],
    "track": ["连续跟踪", "间歇跟踪"],
    "aim": ["精确瞄准", "区域瞄准"],
    "engage_attack": ["精确打击", "火力覆盖"],
    "engage_defend": ["电子干扰", "机动规避"],
    "assess": ["毁伤评估", "二次侦察"]
  }
}
```

### 战法库 (TacticsLibrary)
```json
{
  "id": "tl_discover_v1",
  "phase": "discover",
  "version": 1,
  "red_tactics": ["雷达扫描", "卫星侦察", "T18无人机"],
  "blue_tactics": ["电磁静默", "充气假目标", "烟雾遮蔽"],
  "matrix": [[0.85, 0.63, 0.72], [0.78, 0.55, 0.68], [0.92, 0.63, 0.45]]
}
```

### CPT表 (BayesianCPT)
```json
{
  "id": "cpt_discover_locate",
  "from_phase": "discover",
  "to_phase": "locate",
  "version": 1,
  "associations": {
    "雷达扫描→三角定位": 0.85,
    "卫星侦察→三角定位": 0.72,
    "T18无人机→信号源定位": 0.68
  }
}
```

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| (none yet) | | |
