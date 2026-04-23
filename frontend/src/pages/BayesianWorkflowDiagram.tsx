import React from 'react'

// ============================================================
// 贝叶斯学习迭代工作流流程图
// 圆形环状 SVG 布局，6 步顺序流程，与 currentStep 0-5 联动高亮
// ============================================================

interface Props {
  /** 当前步骤 0-5 */
  currentStep: number
  /** 已完成轮次数 */
  completedRounds: number
  /** 点击步骤回调 */
  onStepClick?: (step: number) => void
}

interface VisualStep {
  id: string
  label: string
  accent: string
  darkFill: string
}

/** 6 步顺序流程 — 与 currentStep 0-5 一一对应 */
const VISUAL_STEPS: VisualStep[] = [
  { id: 'source',          label: '选择数据源',  accent: '#5EB5CC', darkFill: '#164e63' },
  { id: 'load-posterior',   label: '加载后验',    accent: '#a78bfa', darkFill: '#3b1764' },
  { id: 'bayes-update',     label: '贝叶斯更新',  accent: '#fb923c', darkFill: '#7c2d12' },
  { id: 'compute-metrics',  label: '计算指标',    accent: '#22d3ee', darkFill: '#164e63' },
  { id: 'save-version',     label: '保存版本',    accent: '#4ade80', darkFill: '#14532d' },
  { id: 'record-results',   label: '记录结果',    accent: '#f472b6', darkFill: '#831843' },
]

const STEP_COUNT = 6
const CX = 200
const CY = 200
const RING_R = 120
const NODE_R = 26

type VisualState = 'pending' | 'active' | 'completed'

function getVisualState(index: number, currentStep: number): VisualState {
  if (index < currentStep) return 'completed'
  if (index === currentStep) return 'active'
  return 'pending'
}

function getNodePosition(index: number): { x: number; y: number } {
  const angleDeg = -90 + (index * 360) / STEP_COUNT
  const angleRad = (angleDeg * Math.PI) / 180
  return {
    x: CX + RING_R * Math.cos(angleRad),
    y: CY + RING_R * Math.sin(angleRad),
  }
}

function getLabelPosition(index: number): { x: number; y: number } {
  const angleDeg = -90 + (index * 360) / STEP_COUNT
  const angleRad = (angleDeg * Math.PI) / 180
  const labelR = RING_R + NODE_R + 16
  return {
    x: CX + labelR * Math.cos(angleRad),
    y: CY + labelR * Math.sin(angleRad) + 4,
  }
}

function getArcPath(fromIndex: number, toIndex: number): string {
  const fromAngle = (-90 + (fromIndex * 360) / STEP_COUNT) * Math.PI / 180
  const toAngle = (-90 + (toIndex * 360) / STEP_COUNT) * Math.PI / 180
  const offset = Math.atan2(NODE_R + 4, RING_R)
  const startAngle = fromAngle + offset
  const endAngle = toAngle - offset
  const sx = CX + RING_R * Math.cos(startAngle)
  const sy = CY + RING_R * Math.sin(startAngle)
  const ex = CX + RING_R * Math.cos(endAngle)
  const ey = CY + RING_R * Math.sin(endAngle)
  return `M ${sx},${sy} A ${RING_R},${RING_R} 0 0,1 ${ex},${ey}`
}

function getArcColor(fromIndex: number, currentStep: number): string {
  const toIndex = (fromIndex + 1) % STEP_COUNT
  if (fromIndex < currentStep && toIndex <= currentStep) return '#4ade80'
  if (fromIndex === currentStep || toIndex === currentStep) return VISUAL_STEPS[fromIndex].accent
  return '#334155'
}

const BayesianWorkflowDiagram: React.FC<Props> = ({ currentStep, completedRounds, onStepClick }) => {
  return (
    <div style={{ width: '100%', maxWidth: 420, margin: '0 auto' }}>
      <svg viewBox="0 0 400 400" width="100%" style={{ display: 'block' }}>
        <defs>
          <filter id="cw-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="4" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* 背景 */}
        <rect x="0" y="0" width="400" height="400" rx="16" fill="#0f172a" />

        {/* 连接弧线 */}
        {Array.from({ length: STEP_COUNT }).map((_, i) => {
          const color = getArcColor(i, currentStep)
          const isActive = color !== '#334155'
          return (
            <g key={`arc-${i}`}>
              <path
                d={getArcPath(i, (i + 1) % STEP_COUNT)}
                fill="none"
                stroke={color}
                strokeWidth={isActive ? 2 : 1.5}
                strokeDasharray="8,5"
                opacity={isActive ? 0.8 : 0.35}
              >
                {isActive && (
                  <animate
                    attributeName="stroke-dashoffset"
                    from="0"
                    to="-26"
                    dur="2s"
                    repeatCount="indefinite"
                  />
                )}
              </path>
            </g>
          )
        })}

        {/* 中心区域 */}
        <circle cx={CX} cy={CY} r={52} fill="rgba(94,181,204,0.05)" stroke="rgba(94,181,204,0.12)" strokeWidth={1} />
        <text
          x={CX} y={CY - 16}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="#64748b"
          fontSize="12"
          fontFamily="sans-serif"
        >
          迭代轮次
        </text>
        <text
          x={CX} y={CY + 14}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="#5EB5CC"
          fontSize="38"
          fontWeight="700"
          fontFamily="sans-serif"
        >
          {completedRounds}
        </text>

        {/* 节点 */}
        {VISUAL_STEPS.map((step, i) => {
          const pos = getNodePosition(i)
          const labelPos = getLabelPosition(i)
          const state = getVisualState(i, currentStep)
          const isClickable = onStepClick && i <= currentStep
          const number = i + 1

          const fillColor = state === 'pending' ? '#1e293b' : step.darkFill
          const strokeColor = state === 'pending' ? '#475569' : step.accent
          const textColor = state === 'pending' ? '#64748b' : '#f1f5f9'
          const labelColor = state === 'pending' ? '#475569' : step.accent
          const nodeOpacity = state === 'pending' ? 0.55 : 1

          return (
            <g
              key={step.id}
              style={{ cursor: isClickable ? 'pointer' : 'default' }}
              onClick={() => isClickable && onStepClick?.(i)}
              opacity={nodeOpacity}
            >
              {/* 活跃状态脉冲光环 */}
              {state === 'active' && (
                <circle
                  cx={pos.x} cy={pos.y} r={NODE_R + 4}
                  fill="none"
                  stroke={step.accent}
                  strokeWidth={2}
                  opacity={0}
                >
                  <animate attributeName="r" from={NODE_R + 2} to={NODE_R + 12} dur="1.5s" repeatCount="indefinite" />
                  <animate attributeName="opacity" from="0.5" to="0" dur="1.5s" repeatCount="indefinite" />
                </circle>
              )}

              {/* 发光效果 */}
              {state === 'active' && (
                <circle
                  cx={pos.x} cy={pos.y} r={NODE_R + 2}
                  fill="none"
                  stroke={step.accent}
                  strokeWidth={3}
                  filter="url(#cw-glow)"
                  opacity={0.5}
                />
              )}

              {/* 节点圆形 */}
              <circle
                cx={pos.x} cy={pos.y} r={NODE_R}
                fill={fillColor}
                stroke={strokeColor}
                strokeWidth={state === 'active' ? 2.5 : 2}
              />

              {/* 编号 */}
              <text
                x={pos.x} y={pos.y + 1}
                textAnchor="middle"
                dominantBaseline="central"
                fill={textColor}
                fontSize="16"
                fontWeight="700"
                fontFamily="sans-serif"
              >
                {number}
              </text>

              {/* 标签 */}
              <text
                x={labelPos.x} y={labelPos.y}
                textAnchor="middle"
                dominantBaseline="middle"
                fill={labelColor}
                fontSize="11"
                fontFamily="sans-serif"
                fontWeight={state === 'active' ? '600' : '400'}
              >
                {step.label}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export default BayesianWorkflowDiagram
