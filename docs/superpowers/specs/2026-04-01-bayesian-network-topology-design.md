# 贝叶斯网络拓扑图可视化 设计文档

> 日期: 2026-04-01

## 目标

将 SolvePage 中"贝叶斯网络"标签页从当前的 Steps 线性展示，替换为力导向网络拓扑图。风格参照用户提供的参考图：深色背景、圆形节点、带权重连线、力导向布局。

## 数据来源

后端 `/api/bayesian/solve` 返回的 `network` 字段：

```typescript
network: {
  nodes: Record<string, {
    phase: string
    prior_probability: number
    algorithm_id: string
  }>
  edges: Array<{
    from: string
    to: string
    cpt_id: string
    associations: Record<string, number>  // 关联度键值对
  }>
}
```

- 节点 = 杀伤链各阶段（discover, locate, track, aim, engage_attack, engage_defend, assess）
- 边 = CPT 表定义的阶段间关联，`associations` 中的值取均值作为边权重

## 技术选型

使用 `@antv/g6` v5（蚂蚁 AntV 图可视化引擎）：
- 与 Ant Design 生态一致
- 力导向布局（d3-force）开箱即用
- 暗色主题支持
- 节点/边自定义渲染
- 拖拽、缩放、悬停交互内置

## 视觉规范

### 画布
- 背景色：`#1a1f2e`（全局 --bg-base）
- 全宽，高度 500px
- 支持鼠标滚轮缩放、画布拖拽

### 节点
- 形状：圆形，半径 30px
- 填充色：各阶段对应的 kill chain 颜色（discover=#60a5fa, locate=#4ade80, track=#fbbf24, aim=#f472b6, engage_attack=#f87171, engage_defend=#fb923c, assess=#a78bfa）
- 描边：白色半透明 `rgba(255,255,255,0.2)`，2px
- 标签：阶段中文名，白色 12px，节点下方
- 副标签：先验概率值（如 "0.732"），浅灰 11px，标签下方
- 悬停效果：描边变亮 + 光晕阴影
- 可拖拽

### 边
- 类型：直线，带箭头（指向 to 节点）
- 线宽：1-4px，按边权重（associations 均值）映射
- 颜色：`rgba(94, 181, 204, 0.4)` 基础，权重越高越亮
- 标签：权重值（保留 2 位小数），浅灰 10px，边中点
- 悬停效果：高亮变亮

### 布局
- 力导向布局（d3-force）
- 节点间斥力防止重叠
- 边引力按权重调整（权重越大，节点越近）
- 初始布局后可拖拽调整

## 组件结构

### 新建文件
- `frontend/src/pages/BayesianNetworkGraph.tsx` — 独立的图组件

### 修改文件
- `frontend/src/pages/SolvePage.tsx` — 替换 `renderNetwork()` 中的 Steps 为新组件
- `frontend/package.json` — 添加 `@antv/g6` 依赖

## 组件接口

```typescript
interface BayesianNetworkGraphProps {
  nodes: Record<string, {
    phase: string
    prior_probability: number
    algorithm_id: string
  }>
  edges: Array<{
    from: string
    to: string
    cpt_id: string
    associations: Record<string, number>
  }>
}
```

## 交互行为

1. 画布缩放：鼠标滚轮
2. 画布平移：鼠标拖拽空白区域
3. 节点拖拽：鼠标拖拽节点，松开后固定位置
4. 节点悬停：高亮当前节点及其关联边
5. 边悬停：显示完整关联度信息

## 不做的事

- 不做节点点击弹窗（保持简洁）
- 不做动画过渡（首版）
- 不修改后端 API
- 不改变其他标签页（博弈求解、学习迭代）
