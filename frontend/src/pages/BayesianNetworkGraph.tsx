import React, { useEffect, useRef, useMemo } from 'react'
import { KILL_CHAIN_PHASES } from '@/types/killchain'

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface PhaseResult {
  phase: string
  algorithm_id: string
  red_tactics: string[]
  blue_tactics: string[]
  red_matrix: number[][]
  blue_matrix: number[][]
  solve_result: {
    success: boolean
    data: Record<string, unknown> | null
  }
}

interface NetworkEdge {
  from: string
  to: string
  cpt_id: string
  associations: Record<string, number>
}

export interface BayesianNetworkGraphProps {
  /** Ordered phase keys in the chain, e.g. ['discover','locate',...,'assess'] */
  phaseOrder: string[]
  /** Per-phase solve results */
  phaseResults: Record<string, PhaseResult>
  /** CPT edges between phases */
  edges: NetworkEdge[]
  /** Whether to compute and highlight the optimal tactic chain */
  showOptimal: boolean
  /** Max tactics per phase (0 = all) */
  topN?: number
}

/* ------------------------------------------------------------------ */
/*  Constants                                                          */
/* ------------------------------------------------------------------ */

const PHASE_COLORS: Record<string, string> = {
  discover: '#60a5fa', locate: '#4ade80', track: '#fbbf24', aim: '#f472b6',
  engage_attack: '#f87171', engage_defend: '#fb923c', assess: '#a78bfa',
}

const phaseLabel = (key: string) =>
  KILL_CHAIN_PHASES.find(p => p.key === key)?.label ?? key

/* ------------------------------------------------------------------ */
/*  Compute optimal tactic chain via dynamic programming               */
/* ------------------------------------------------------------------ */

interface TacticNode {
  phase: string
  tactic: string
  /** Weight from solve: expected payoff against opponent's equilibrium strategy */
  weight: number
}

interface TacticEdge {
  fromPhase: string
  fromTactic: string
  toPhase: string
  toTactic: string
  cptWeight: number
}

// Note: TacticNode and TacticEdge are kept for documentation of the data flow
// even though the implementation uses inline objects for performance

function extractTacticWeight(pr: PhaseResult, tactic: string): number {
  const data = pr.solve_result.data
  const redMatrix = pr.red_matrix
  const redTactics = pr.red_tactics
  const blueTactics = pr.blue_tactics

  if (!redMatrix || redTactics.length === 0 || blueTactics.length === 0) {
    return 1.0 / Math.max(redTactics.length, 1)
  }

  const tacticIdx = redTactics.indexOf(tactic)
  if (tacticIdx < 0 || tacticIdx >= redMatrix.length) {
    return 1.0 / Math.max(redTactics.length, 1)
  }

  const row = redMatrix[tacticIdx]
  if (!row || row.length === 0) {
    return 1.0 / Math.max(redTactics.length, 1)
  }

  const clamp = (v: number) => Math.max(0, Math.min(1, v))

  // 计算对蓝方策略分布 q 的期望收益
  const epAgainst = (q: number[]): number => {
    let ep = 0
    for (let j = 0; j < blueTactics.length && j < row.length; j++) {
      ep += row[j] * (q[j] ?? 0)
    }
    return clamp(ep)
  }

  // 策略 1: col_strategy (minimax_lp, lemke_howson)
  if (data) {
    const colStrategy = data.col_strategy as Record<string, number> | undefined
    if (colStrategy && typeof colStrategy === 'object') {
      const q = blueTactics.map(bt => colStrategy[bt] ?? 0)
      return epAgainst(q)
    }

    // 策略 2: distribution (correlated_equilibrium)
    const distribution = data.distribution as Array<{
      col_action: string; probability: number
    }> | undefined
    if (distribution && Array.isArray(distribution)) {
      const colMarginals: Record<string, number> = {}
      for (const entry of distribution) {
        const ca = entry.col_action
        colMarginals[ca] = (colMarginals[ca] ?? 0) + entry.probability
      }
      const totalQ = Object.values(colMarginals).reduce((s, v) => s + v, 0)
      if (totalQ > 1e-10) {
        const q = blueTactics.map(bt => (colMarginals[bt] ?? 0) / totalQ)
        return epAgainst(q)
      }
    }

    // 策略 3: game_value + row_strategy (支撑集内 = game_value)
    const gameValue = data.game_value as number | undefined
    const rowStrategy = data.row_strategy as Record<string, number> | undefined
    if (gameValue !== undefined && rowStrategy) {
      if (rowStrategy[tactic] !== undefined && rowStrategy[tactic] > 0) {
        return clamp(gameValue)
      }
      // 非支撑集: 行均值但限制上界为 game_value
      const avg = row.reduce((s, v) => s + v, 0) / row.length
      return clamp(Math.min(avg, gameValue))
    }
  }

  // 兜底: 行均值
  const avg = row.reduce((s, v) => s + v, 0) / row.length
  return clamp(avg)
}

/**
 * Get the filtered tactic list for a phase, respecting topN.
 * When topN > 0, returns only the top N tactics by normalized payoff.
 */
function getFilteredTactics(pr: PhaseResult, topN: number): string[] {
  const tactics = pr.red_tactics
  if (topN > 0 && tactics.length > topN) {
    const sorted = [...tactics].sort((a, b) => extractTacticWeight(pr, b) - extractTacticWeight(pr, a))
    return sorted.slice(0, topN)
  }
  return tactics
}

function computeOptimalChain(
  phaseOrder: string[],
  phaseResults: Record<string, PhaseResult>,
  edges: NetworkEdge[],
  topN: number = 0,
): { path: Array<{ phase: string; tactic: string }>; probability: number } | null {
  if (phaseOrder.length === 0) return null

  // Build CPT lookup: `fromPhase:fromTactic:toPhase:toTactic` → weight
  const cptLookup = new Map<string, number>()
  for (const e of edges) {
    for (const [key, val] of Object.entries(e.associations)) {
      const parts = key.split('→')
      if (parts.length === 2) {
        cptLookup.set(`${e.from}:${parts[0]}:${e.to}:${parts[1]}`, val)
      }
    }
  }

  // DP: for each phase, track best probability to reach each tactic
  // dp[tactic] = { prob, prevTactic }
  type DPEntry = { prob: number; prev: string | null }

  let currentDP = new Map<string, DPEntry>()

  // Initialize first phase — use filtered tactics matching the displayed graph
  const firstPhase = phaseOrder[0]
  const firstPR = phaseResults[firstPhase]
  if (!firstPR) return null

  const firstTactics = getFilteredTactics(firstPR, topN)
  for (const tactic of firstTactics) {
    const w = extractTacticWeight(firstPR, tactic)
    currentDP.set(tactic, { prob: w, prev: null })
  }

  // Track full path via backpointers
  const backpointers: Array<Map<string, string | null>> = [
    new Map([...currentDP.entries()].map(([t, e]) => [t, e.prev])),
  ]

  // Process subsequent phases
  for (let i = 1; i < phaseOrder.length; i++) {
    const prevPhase = phaseOrder[i - 1]
    const currPhase = phaseOrder[i]
    const currPR = phaseResults[currPhase]
    if (!currPR) return null

    const nextDP = new Map<string, DPEntry>()

    for (const currTactic of getFilteredTactics(currPR, topN)) {
      const currWeight = extractTacticWeight(currPR, currTactic)
      let bestProb = -1
      let bestPrev: string | null = null

      for (const [prevTactic, prevEntry] of currentDP.entries()) {
        const cptKey = `${prevPhase}:${prevTactic}:${currPhase}:${currTactic}`
        const cptW = cptLookup.get(cptKey) ?? 0.1 // weak connection default if no CPT entry
        const prob = prevEntry.prob * cptW * currWeight
        if (prob > bestProb) {
          bestProb = prob
          bestPrev = prevTactic
        }
      }

      nextDP.set(currTactic, { prob: bestProb, prev: bestPrev })
    }

    backpointers.push(
      new Map([...nextDP.entries()].map(([t, e]) => [t, e.prev])),
    )
    currentDP = nextDP
  }

  // Find best final tactic
  let bestTactic = ''
  let bestProb = -1
  for (const [tactic, entry] of currentDP.entries()) {
    if (entry.prob > bestProb) {
      bestProb = entry.prob
      bestTactic = tactic
    }
  }

  if (!bestTactic) return null

  // Trace back
  const path: Array<{ phase: string; tactic: string }> = []
  let current = bestTactic
  for (let i = phaseOrder.length - 1; i >= 0; i--) {
    path.unshift({ phase: phaseOrder[i], tactic: current })
    if (i > 0) {
      current = backpointers[i].get(current) ?? ''
    }
  }

  return { path, probability: bestProb }
}

/* ------------------------------------------------------------------ */
/*  Canvas rendering (pure DOM, no G6 dependency for this view)        */
/* ------------------------------------------------------------------ */

const NODE_W = 160
const NODE_H = 56
const LAYER_GAP_X = 200
const NODE_GAP_Y = 6
const PADDING_TOP = 65
const PADDING_LEFT = 30
const FONT_FAMILY = "system-ui, -apple-system, 'Microsoft YaHei', 'PingFang SC', sans-serif"

const BayesianNetworkGraph: React.FC<BayesianNetworkGraphProps> = ({
  phaseOrder, phaseResults, edges, showOptimal, topN = 0,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  // Compute optimal chain — always on the FULL network (topN=0) so that
  // the filtered (topN=4) view highlights the same globally-optimal path.
  const optimalChain = useMemo(() => {
    if (!showOptimal) return null
    return computeOptimalChain(phaseOrder, phaseResults, edges, 0)
  }, [phaseOrder, phaseResults, edges, showOptimal])

  // Build optimal set for highlighting
  const optimalSet = useMemo(() => {
    const set = new Set<string>()
    if (optimalChain) {
      for (const node of optimalChain.path) {
        set.add(`${node.phase}:${node.tactic}`)
      }
      for (let i = 0; i < optimalChain.path.length - 1; i++) {
        const from = optimalChain.path[i]
        const to = optimalChain.path[i + 1]
        set.add(`edge:${from.phase}:${from.tactic}:${to.phase}:${to.tactic}`)
      }
    }
    return set
  }, [optimalChain])

  // Build CPT lookup for edge drawing
  const cptLookup = useMemo(() => {
    const map = new Map<string, number>()
    for (const e of edges) {
      for (const [key, val] of Object.entries(e.associations)) {
        const parts = key.split('→')
        if (parts.length === 2) {
          map.set(`${e.from}:${parts[0]}:${e.to}:${parts[1]}`, val)
        }
      }
    }
    return map
  }, [edges])

  useEffect(() => {
    const canvas = canvasRef.current
    const container = containerRef.current
    if (!canvas || !container) return

    const ctx = canvas.getContext('2d')
    if (!ctx) return

    // Compute layout
    const layers: Array<{ phase: string; tactics: string[]; x: number }> = []
    let maxTactics = 0
    for (const phase of phaseOrder) {
      const pr = phaseResults[phase]
      if (!pr) continue
      const tactics = getFilteredTactics(pr, topN)
      // When filtered (topN>0), ensure the optimal chain tactic for this phase
      // is included so the golden path is always visible.
      if (optimalChain && topN > 0) {
        const optNode = optimalChain.path.find(n => n.phase === phase)
        if (optNode && !tactics.includes(optNode.tactic)) {
          tactics.push(optNode.tactic)
        }
      }
      maxTactics = Math.max(maxTactics, tactics.length)
      layers.push({ phase, tactics, x: 0 })
    }

    // Canvas size
    const totalW = PADDING_LEFT * 2 + layers.length * (NODE_W + LAYER_GAP_X) - LAYER_GAP_X
    const totalH = PADDING_TOP + maxTactics * (NODE_H + NODE_GAP_Y) + 60
    const dpr = window.devicePixelRatio || 1
    canvas.width = totalW * dpr
    canvas.height = totalH * dpr
    canvas.style.width = `${totalW}px`
    canvas.style.height = `${totalH}px`
    ctx.scale(dpr, dpr)

    // Reset all context state to defaults before rendering
    ctx.globalAlpha = 1
    ctx.shadowColor = 'transparent'
    ctx.shadowBlur = 0

    // Clear
    ctx.fillStyle = '#1a1f2e'
    ctx.fillRect(0, 0, totalW, totalH)

    // Compute node positions
    const nodePositions = new Map<string, { x: number; y: number; w: number; h: number }>()

    for (let li = 0; li < layers.length; li++) {
      const layer = layers[li]
      const x = PADDING_LEFT + li * (NODE_W + LAYER_GAP_X)
      layer.x = x

      // Phase header
      const color = PHASE_COLORS[layer.phase] ?? '#8a95a8'
      ctx.fillStyle = color
      ctx.font = `bold 15px ${FONT_FAMILY}`
      ctx.textAlign = 'center'
      ctx.fillText(phaseLabel(layer.phase), x + NODE_W / 2, 30)

      // Tactic nodes
      const layerH = layer.tactics.length * (NODE_H + NODE_GAP_Y) - NODE_GAP_Y
      const startY = PADDING_TOP + (maxTactics * (NODE_H + NODE_GAP_Y) - NODE_GAP_Y - layerH) / 2

      for (let ti = 0; ti < layer.tactics.length; ti++) {
        const tactic = layer.tactics[ti]
        const y = startY + ti * (NODE_H + NODE_GAP_Y)
        const key = `${layer.phase}:${tactic}`
        nodePositions.set(key, { x, y, w: NODE_W, h: NODE_H })

        const isOptimal = optimalSet.has(key)

        // Get tactic payoff
        const pr = phaseResults[layer.phase]
        const tacticWeight = extractTacticWeight(pr, tactic)

        // Node background
        if (isOptimal) {
          ctx.shadowColor = '#fbbf24'
          ctx.shadowBlur = 12
          ctx.fillStyle = 'rgba(251, 191, 36, 0.25)'
        } else {
          ctx.shadowColor = 'transparent'
          ctx.shadowBlur = 0
          ctx.fillStyle = 'rgba(255, 255, 255, 0.06)'
        }
        ctx.beginPath()
        ctx.roundRect(x, y, NODE_W, NODE_H, 6)
        ctx.fill()

        // Node border
        ctx.shadowColor = 'transparent'
        ctx.shadowBlur = 0
        ctx.strokeStyle = isOptimal ? '#fbbf24' : 'rgba(255, 255, 255, 0.12)'
        ctx.lineWidth = isOptimal ? 2 : 1
        ctx.stroke()

        // Node text - tactic name (top line)
        // Clear all shadow and fill before drawing text
        ctx.shadowColor = 'transparent'
        ctx.shadowBlur = 0
        ctx.fillStyle = isOptimal ? '#fbbf24' : '#e2e8f0'
        ctx.font = `${isOptimal ? 'bold ' : '500 '}13px ${FONT_FAMILY}`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'top'

        // Truncate text
        let label = tactic
        while (ctx.measureText(label).width > NODE_W - 16 && label.length > 4) {
          label = label.slice(0, -2) + '…'
        }
        ctx.fillText(label, x + NODE_W / 2, y + 8)

        // Payoff label (bottom line) - draw after tactic name
        ctx.fillStyle = isOptimal ? '#fbbf24' : '#9ca3b4'
        ctx.font = `11px ${FONT_FAMILY}`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'bottom'
        ctx.fillText(`期望收益: ${tacticWeight.toFixed(3)}`, x + NODE_W / 2, y + NODE_H - 8)
      }
    }

    // Draw edges between adjacent layers
    for (let li = 0; li < layers.length - 1; li++) {
      const fromLayer = layers[li]
      const toLayer = layers[li + 1]

      for (const fromTactic of fromLayer.tactics) {
        for (const toTactic of toLayer.tactics) {
          const cptKey = `${fromLayer.phase}:${fromTactic}:${toLayer.phase}:${toTactic}`
          const weight = cptLookup.get(cptKey)
          if (weight === undefined || weight < 0.05) continue // skip very weak edges

          const fromPos = nodePositions.get(`${fromLayer.phase}:${fromTactic}`)
          const toPos = nodePositions.get(`${toLayer.phase}:${toTactic}`)
          if (!fromPos || !toPos) continue

          const edgeKey = `edge:${fromLayer.phase}:${fromTactic}:${toLayer.phase}:${toTactic}`
          const isOptimal = optimalSet.has(edgeKey)

          const x1 = fromPos.x + fromPos.w
          const y1 = fromPos.y + fromPos.h / 2
          const x2 = toPos.x
          const y2 = toPos.y + toPos.h / 2

          ctx.beginPath()
          // Bezier curve
          const cpx = (x1 + x2) / 2
          ctx.moveTo(x1, y1)
          ctx.bezierCurveTo(cpx, y1, cpx, y2, x2, y2)

          if (isOptimal) {
            ctx.strokeStyle = '#fbbf24'
            ctx.lineWidth = 3
            ctx.globalAlpha = 1
          } else {
            const alpha = 0.08 + weight * 0.25
            ctx.strokeStyle = `rgba(94, 181, 204, ${alpha})`
            ctx.lineWidth = 0.5 + weight * 2
            ctx.globalAlpha = 1
          }
          ctx.stroke()

          // Arrow head for optimal edges
          if (isOptimal) {
            const angle = Math.atan2(y2 - y1, x2 - x1)
            const arrowLen = 8
            ctx.beginPath()
            ctx.moveTo(x2, y2)
            ctx.lineTo(x2 - arrowLen * Math.cos(angle - 0.3), y2 - arrowLen * Math.sin(angle - 0.3))
            ctx.moveTo(x2, y2)
            ctx.lineTo(x2 - arrowLen * Math.cos(angle + 0.3), y2 - arrowLen * Math.sin(angle + 0.3))
            ctx.strokeStyle = '#fbbf24'
            ctx.lineWidth = 2
            ctx.stroke()
          }

          // Edge weight label — show on optimal edges or strong edges (>= 0.3)
          if (isOptimal || weight >= 0.3) {
            const midX = (x1 + x2) / 2
            const midY = (y1 + y2) / 2
            const labelText = weight.toFixed(2)

            // Clear shadow and set up for background pill
            ctx.shadowColor = 'transparent'
            ctx.shadowBlur = 0
            ctx.globalAlpha = 1

            // Background pill
            ctx.font = `10px ${FONT_FAMILY}`
            const tw = ctx.measureText(labelText).width
            const pw = tw + 8
            const ph = 16
            ctx.fillStyle = isOptimal ? 'rgba(251, 191, 36, 0.2)' : 'rgba(26, 31, 46, 0.85)'
            ctx.beginPath()
            ctx.roundRect(midX - pw / 2, midY - ph / 2, pw, ph, 3)
            ctx.fill()

            // Label text
            ctx.fillStyle = isOptimal ? '#fbbf24' : '#9ca3b4'
            ctx.textAlign = 'center'
            ctx.textBaseline = 'middle'
            ctx.fillText(labelText, midX, midY)
          }
        }
      }
    }

    ctx.globalAlpha = 1

    // Draw optimal chain probability label
    if (optimalChain) {
      const label = `最优链概率: ${optimalChain.probability.toExponential(4)}`
      ctx.fillStyle = '#fbbf24'
      ctx.font = `bold 14px ${FONT_FAMILY}`
      ctx.textAlign = 'right'
      ctx.textBaseline = 'top'
      ctx.fillText(label, totalW - PADDING_LEFT, 10)
    }

  }, [phaseOrder, phaseResults, edges, cptLookup, optimalSet, optimalChain, topN])

  // Compute scroll dimensions (must match canvas logic)
  const totalW = PADDING_LEFT * 2 + phaseOrder.length * (NODE_W + LAYER_GAP_X) - LAYER_GAP_X
  let maxTactics = 0
  for (const phase of phaseOrder) {
    const pr = phaseResults[phase]
    if (pr) {
      let count = pr.red_tactics.length
      if (topN > 0 && count > topN) count = topN
      maxTactics = Math.max(maxTactics, count)
    }
  }
  const totalH = PADDING_TOP + maxTactics * (NODE_H + NODE_GAP_Y) + 60

  return (
    <div
      ref={containerRef}
      style={{
        width: '100%',
        overflowX: 'auto',
        overflowY: 'auto',
        maxHeight: 700,
        borderRadius: 6,
        border: '1px solid var(--border-primary)',
        background: '#1a1f2e',
      }}
    >
      <canvas
        ref={canvasRef}
        style={{ display: 'block', width: totalW, height: totalH }}
      />
    </div>
  )
}

export { extractTacticWeight }
export default BayesianNetworkGraph
