# 智能博弈模型系统

通用博弈论算法求解平台，覆盖 8 类博弈场景、24 种经典算法，集成贝叶斯网络推理、强化学习训练和杀伤链分析。

## 系统架构

```
┌─────────────────────────────────────────────────────┐
│                   前端 (React + Ant Design)           │
│  能力包管理 │ 战法库 │ CPT表 │ 场景配置 │ 模型求解    │
└──────────────────────┬──────────────────────────────┘
                       │ HTTP /api
┌──────────────────────┴──────────────────────────────┐
│                  后端 (FastAPI + uvicorn)             │
│  API 路由 │ 算法注册表 │ 贝叶斯推理 │ Q-Learning     │
│                       │                              │
│              8 类博弈 × 24 种算法                      │
└──────────────────────┬──────────────────────────────┘
                       │
              SQLite (WAL 模式)
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 19, TypeScript, Ant Design 6, Vite, zustand, @antv/g6 |
| 后端 | Python 3.11+, FastAPI, uvicorn, Pydantic v2 |
| 算法 | NumPy, SciPy, NetworkX |
| 数据 | SQLite (WAL), openpyxl (Excel 导入导出) |
| 部署 | nginx + systemd (生产) |

## 功能概览

### 数据管理

- **能力包管理** — 按杀伤链 7 个环节组织红蓝双方战法
- **战法库管理** — 红蓝战法收益矩阵编辑、版本控制、Excel 批量导入导出
- **贝叶斯 CPT 表** — 环节间条件概率表管理、热力图可视化、版本控制
- **场景配置** — 博弈场景创建、博弈树可视化编辑

### 模型求解

- **博弈求解** — 24 种算法覆盖所有博弈类型，一键求解
- **贝叶斯网络** — 网络图可视化、最优杀伤链概率计算与排序
- **贝叶斯学习** — 6 步迭代工作流，支持证据更新后验概率
- **强化学习** — Q-Learning 训练、超参数调优、会话管理与对比、SSE 实时训练流

### 可视化

- 贝叶斯网络拓扑图（节点收益 + 边权重）
- 收益矩阵热力图
- 杀伤链概率排序
- 博弈树画布编辑器

## 博弈算法分类

系统按 **时间维度 × 合作维度 × 信息维度** 将博弈划分为 8 类：

| 分类 | 类型 | 算法数 | 算法 |
|------|------|--------|------|
| C1 | 静态 + 非合作 + 完全信息 | 5 | 纯策略 Nash、Support Enum、Lemke-Howson、Minimax LP、相关均衡 |
| C2 | 静态 + 非合作 + 不完全信息 | 2 | Harsanyi 变换、BNE 类型展开 |
| C3 | 静态 + 合作 + 完全信息 | 3 | Shapley 值、Core LP、Nucleolus |
| C4 | 静态 + 合作 + 不完全信息 | 3 | 贝叶斯 Shapley、贝叶斯 Core、IC 机制 |
| C5 | 动态 + 非合作 + 完全信息 | 2 | 逆向归纳、Minimax Alpha-Beta |
| C6 | 动态 + 非合作 + 不完全信息 | 3 | CFR、完美贝叶斯均衡、信号博弈 |
| C7 | 动态 + 合作 + 完全信息 | 3 | 团队 DP、动态 Core、动态 Shapley |
| C8 | 动态 + 合作 + 不完全信息 | 3 | Dec-POMDP、PBVI、VCG 机制 |

所有算法遵循统一的 `Solver` 协议，通过 `@AlgorithmRegistry.register` 装饰器自动注册，输出标准化的 `SolverResult`（含排序策略和计算耗时）。

## 杀伤链模型

系统围绕 7 环节杀伤链建模：

```
发现 → 定位 → 跟踪 → 瞄准 → 交战(攻) → 交战(防) → 评估
```

每个环节对应一组红蓝战法及收益矩阵，环节之间通过 CPT（条件概率表）关联，最终形成完整的贝叶斯网络进行推理求解。

## 项目结构

```
├── backend/
│   ├── main.py                  # FastAPI 入口，CORS、自动数据加载
│   ├── api/                     # API 路由模块
│   │   ├── router.py            # 路由聚合
│   │   ├── bayesian_net.py      # 贝叶斯网络求解 & 杀伤链导出
│   │   ├── bayesian_learning.py # 贝叶斯学习迭代
│   │   ├── reinforcement_learning.py  # Q-Learning 训练 (SSE)
│   │   ├── capability.py        # 能力包 CRUD
│   │   ├── tactics.py           # 战法库 CRUD + Excel
│   │   ├── cpt.py               # CPT 表 CRUD + Excel
│   │   ├── scenario.py          # 场景管理
│   │   └── ...
│   ├── categories/              # 8 类博弈算法实现
│   │   ├── c1_static_noncoop_complete/
│   │   ├── c2_static_noncoop_incomplete/
│   │   ├── c3_static_coop_complete/
│   │   ├── c4_static_coop_incomplete/
│   │   ├── c5_dynamic_noncoop_complete/
│   │   ├── c6_dynamic_noncoop_incomplete/
│   │   ├── c7_dynamic_coop_complete/
│   │   └── c8_dynamic_coop_incomplete/
│   ├── core/                    # 核心框架
│   │   ├── solver.py            # Solver 协议 & SolverResult
│   │   ├── registry.py          # 算法注册表
│   │   ├── matrix_utils.py      # 收益矩阵工具
│   │   └── tree_utils.py        # 博弈树工具
│   └── data/
│       ├── database.py          # SQLite DDL & 连接管理
│       └── game_system.db       # 数据库文件
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # 路由配置
│   │   ├── pages/               # 6 个功能页面
│   │   ├── services/api.ts      # Axios API 客户端
│   │   ├── types/               # TypeScript 类型定义
│   │   └── utils/               # 工具函数
│   ├── package.json
│   └── vite.config.ts           # 开发代理配置
├── deploy/
│   ├── deploy.sh                # 服务器一键部署脚本
│   ├── nginx.conf               # nginx 反代配置
│   └── game-theory.service      # systemd 服务文件
├── 战法库/                       # 战法 Excel 数据源
├── 贝叶斯CPT表/                  # CPT Excel 数据源
├── 能力包/                       # 能力包 JSON 数据源
├── pyproject.toml               # Python 依赖 & 工具配置
└── start.bat / start.ps1        # 本地开发一键启动
```

## 快速开始

### 环境要求

- Python >= 3.11
- Node.js >= 18
- npm

### 本地开发

```bash
# 方式一：一键启动 (Windows)
start.bat        # 或 start.ps1

# 方式二：手动启动
# 后端
python -m venv .venv
.venv\Scripts\activate       # Linux: source .venv/bin/activate
pip install -e .
uvicorn backend.main:app --reload --port 5000

# 前端
cd frontend
npm install
npm run dev
```

启动后访问：
- 前端：http://localhost:3000
- API 文档：http://localhost:5000/docs

### 服务器部署

```bash
# 传输项目到服务器 /opt/game-theory 后执行：
sudo bash deploy/deploy.sh
```

脚本自动完成：系统依赖安装 → Python 虚拟环境 → 前端构建 → nginx 配置 → systemd 服务启动。

详见 [部署方案](deploy/) 目录下的配置文件。

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `CORS_ORIGINS` | `http://localhost:3000,...` | 允许的前端源，逗号分隔 |
| `EXTERNAL_DATA_ROOT` | `../Beyes_game_v2` | 外部数据目录（战法库、能力包、CPT表的父目录） |

## API 端点

| 前缀 | 说明 |
|------|------|
| `GET /api/algorithms` | 列出所有已注册算法 |
| `POST /api/solve` | 执行博弈求解 |
| `/api/capabilities` | 能力包 CRUD |
| `/api/tactics` | 战法库 CRUD + Excel 导入导出 |
| `/api/cpt` | CPT 表 CRUD + Excel 导入导出 |
| `/api/scenarios` | 场景管理 |
| `/api/bayesian/*` | 贝叶斯网络求解、杀伤链导出 |
| `/api/bayesian-learning/*` | 贝叶斯学习迭代 |
| `/api/rl/*` | Q-Learning 训练 (含 SSE 流) |
| `/api/phase-blue-tactics` | 共享蓝方战法管理 |
| `/api/uploads/*` | 图片上传 |

完整 API 文档：启动后端后访问 `/docs` (Swagger UI)。

## 数据初始化

后端首次启动时，如果数据库表为空，会自动从 `EXTERNAL_DATA_ROOT` 目录加载：

1. **战法库** — 从 `战法库/*.xlsx` 解析红蓝战法和收益矩阵
2. **共享蓝方战法** — 从战法库中为每个环节随机抽取 8 个蓝方战法
3. **能力包** — 从 `能力包/*.json` 加载编组能力包
4. **CPT 表** — 从 `贝叶斯CPT表/*.xlsx` 加载条件概率表

也可通过 `python insert_demo_data.py` 插入演示数据。

## 许可证

内部项目，仅供授权使用。
