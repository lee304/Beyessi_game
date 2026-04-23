import React, { useState, useEffect, useCallback } from 'react'
import {
  Card, Button, Select, Tabs, Table, Tag, Space, Typography,
  Row, Col, Spin, Statistic, Alert,
  message, Empty, Divider, Badge, Modal, Input, InputNumber, Radio,
} from 'antd'
import {
  ThunderboltOutlined, ReloadOutlined, NodeIndexOutlined,
  ArrowRightOutlined, TrophyOutlined, ExperimentOutlined,
  DownloadOutlined, RobotOutlined, CheckCircleOutlined,
  SafetyCertificateOutlined, StarOutlined,
} from '@ant-design/icons'
import { scenarioApi, bayesianApi } from '@/services/api'
import { KILL_CHAIN_PHASES, type Scenario } from '@/types/killchain'
import BayesianNetworkGraph from './BayesianNetworkGraph'
import BayesianLearningPanel from './BayesianLearningPanel'
import ReinforcementLearningPanel from './ReinforcementLearningPanel'

const { Text, Title } = Typography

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
    error: string | null
    computation_time_ms: number
  }
}

interface NetworkNode {
  phase: string
  prior_probability: number
  algorithm_id: string
}

interface KillChain {
  path: Record<string, string>
  tactic_path?: Array<{ phase: string; tactic: string }>
  probability: number
  all_success: boolean
}

interface SolveResponse {
  scenario_id: string
  game_type: string
  phase_results: Record<string, PhaseResult>
  network: { nodes: Record<string, NetworkNode>; edges: Array<{ from: string; to: string; cpt_id: string; associations: Record<string, number> }> }
  kill_chains: KillChain[]
  best_chain: KillChain | null
  errors: Array<{ phase: string; error: string }>
}

const phaseLabel = (key: string) => KILL_CHAIN_PHASES.find(p => p.key === key)?.label ?? key
const phaseColor = (key: string) => KILL_CHAIN_PHASES.find(p => p.key === key)?.color ?? '#8a95a8'

const SolvePage: React.FC = () => {
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('')
  const [loading, setLoading] = useState(false)
  const [solving, setSolving] = useState(false)

  const [solveResult, setSolveResult] = useState<SolveResponse | null>(null)
  const [activeTab, setActiveTab] = useState('solve')
  const [showOptimalChain, setShowOptimalChain] = useState(false)

  // Export modal state
  const [exportModalOpen, setExportModalOpen] = useState(false)
  const [exportMode, setExportMode] = useState<'all' | 'topN'>('topN')
  const [exportTopN, setExportTopN] = useState(100)
  const [exportFilename, setExportFilename] = useState('')
  const [exporting, setExporting] = useState(false)

  const loadScenarios = useCallback(async () => {
    setLoading(true)
    try {
      const res = await scenarioApi.list()
      setScenarios(res.data.scenarios ?? res.data ?? [])
    } catch {
      message.error('加载场景列表失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadScenarios() }, [loadScenarios])

  const handleSolve = async (scenarioIdOverride?: string) => {
    const effectiveId = scenarioIdOverride ?? selectedScenarioId
    if (!effectiveId) {
      message.warning('请先选择博弈场景')
      return
    }
    setSolving(true)
    try {
      const res = await bayesianApi.solve(effectiveId)
      setSolveResult(res.data)
      message.success('求解完成')
    } catch (e: unknown) {
      const errMsg = e instanceof Error ? e.message : '求解失败'
      message.error(errMsg)
    } finally {
      setSolving(false)
    }
  }

  /**
   * 导出杀伤链 — 全部计算在后端完成，前端只传参数。
   */
  const handleExportKillChains = async () => {
    if (!selectedScenarioId) return

    const topN = exportMode === 'topN' ? exportTopN : 0
    const filename = exportFilename.trim() || undefined

    setExporting(true)
    try {
      const res = await bayesianApi.exportKillChains(selectedScenarioId, topN, filename)
      const { total_exported, total_possible, filepath } = res.data
      message.success(`已导出 ${total_exported.toLocaleString()} / ${total_possible.toLocaleString()} 条杀伤链至: ${filepath}`)
      setExportModalOpen(false)
    } catch {
      message.error('导出失败')
    } finally {
      setExporting(false)
    }
  }

  // Render phase solve result
  const renderPhaseResult = (phaseKey: string, result: PhaseResult) => {
    const data = result.solve_result.data
    const ranked = (data?.ranked_strategies ?? []) as Array<{
      rank: number
      strategy: Record<string, unknown>
      payoffs: Record<string, number>
      normalized_payoffs: Record<string, number>
    }>

    // Extract algorithm-level solve results
    const gameValue = data?.game_value as number | undefined
    const optimalRowStrategy = data?.row_strategy as Record<string, number> | undefined
    const optimalColStrategy = data?.col_strategy as Record<string, number> | undefined
    const equilibria = data?.equilibria as Array<Record<string, unknown>> | undefined
    const hasPureNash = data?.has_pure_nash as boolean | undefined

    // Heatmap color for matrix cells
    const cellColor = (v: number) => {
      if (v >= 0.7) return { bg: 'rgba(74, 222, 128, 0.15)', fg: '#4ade80' }
      if (v >= 0.4) return { bg: 'rgba(251, 191, 36, 0.12)', fg: '#fbbf24' }
      return { bg: 'rgba(248, 113, 113, 0.10)', fg: '#f87171' }
    }

    // Render a mixed strategy distribution as inline bar + probabilities
    const renderMixedStrategy = (strategy: Record<string, unknown>, label: string, color: string) => {
      if (!strategy || typeof strategy !== 'object') return null
      // Filter out non-numeric keys like 'type', 'description'
      const entries = Object.entries(strategy).filter(([, v]) => typeof v === 'number') as [string, number][]
      if (entries.length === 0) return null
      const total = entries.reduce((s, [, v]) => s + v, 0)
      return (
        <div style={{ marginBottom: 8 }}>
          <Text strong style={{ fontSize: 12, color, marginRight: 8 }}>{label}</Text>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 4 }}>
            {entries.map(([name, prob]) => {
              const pct = total > 0 ? (prob / total) * 100 : 0
              return (
                <Tag key={name} style={{ fontSize: 11, position: 'relative', overflow: 'hidden' }}>
                  <div style={{
                    position: 'absolute', left: 0, top: 0, bottom: 0,
                    width: `${pct}%`, background: color, opacity: 0.15,
                  }} />
                  <span style={{ position: 'relative' }}>
                    {name}: <strong>{(prob * 100).toFixed(1)}%</strong>
                  </span>
                </Tag>
              )
            })}
          </div>
        </div>
      )
    }

    // Compute expected payoff for a mixed strategy vs opponent's mixed strategy
    const computeExpectedPayoff = (
      rowStrat: Record<string, number>,
      colStrat: Record<string, number>,
    ): number | null => {
      const redTactics = result.red_tactics
      const blueTactics = result.blue_tactics
      const matrix = result.red_matrix
      if (!redTactics.length || !blueTactics.length || !matrix.length) return null

      let ep = 0
      for (let i = 0; i < redTactics.length; i++) {
        const rp = rowStrat[redTactics[i]] ?? 0
        if (rp === 0) continue
        for (let j = 0; j < blueTactics.length; j++) {
          const cp = colStrat[blueTactics[j]] ?? 0
          if (cp === 0) continue
          ep += rp * cp * (matrix[i]?.[j] ?? 0)
        }
      }
      return ep
    }

    return (
      <Card
        size="small"
        style={{ marginBottom: 16 }}
        title={
          <Space>
            <Tag color={result.solve_result.success ? 'success' : 'error'}>
              {result.solve_result.success ? '求解成功' : '求解失败'}
            </Tag>
            <Text type="secondary">算法: {result.algorithm_id}</Text>
            <Text type="secondary">耗时: {result.solve_result.computation_time_ms.toFixed(1)}ms</Text>
            <Text type="secondary">
              矩阵: {result.red_tactics.length}×{result.blue_tactics.length}
            </Text>
          </Space>
        }
      >
        {/* ====== Solve Result Summary ====== */}
        {result.solve_result.success && (
          <Card
            size="small"
            type="inner"
            style={{ marginBottom: 16, background: 'linear-gradient(135deg, rgba(96,165,250,0.06), rgba(74,222,128,0.06))' }}
            title={<Space><StarOutlined style={{ color: '#fbbf24' }} /><span>求解结果摘要</span></Space>}
          >
            <Row gutter={24}>
              {/* Game Value */}
              {gameValue !== undefined && (
                <Col>
                  <Statistic
                    title="博弈值 (Game Value)"
                    value={gameValue}
                    precision={6}
                    valueStyle={{ fontSize: 18, color: '#fbbf24', fontWeight: 700 }}
                  />
                </Col>
              )}
              {/* Pure Nash existence */}
              {hasPureNash !== undefined && (
                <Col>
                  <Statistic
                    title="纯策略纳什均衡"
                    value={hasPureNash ? `存在 (${equilibria?.length ?? 0}个)` : '不存在'}
                    valueStyle={{ fontSize: 16, color: hasPureNash ? '#4ade80' : '#f87171' }}
                  />
                </Col>
              )}
              {/* Support size */}
              {optimalRowStrategy && (
                <Col>
                  <Statistic
                    title="红方支撑集大小"
                    value={Object.keys(optimalRowStrategy).length}
                    suffix={`/ ${result.red_tactics.length}`}
                    valueStyle={{ fontSize: 16, color: '#60a5fa' }}
                  />
                </Col>
              )}
              {optimalColStrategy && (
                <Col>
                  <Statistic
                    title="蓝方支撑集大小"
                    value={Object.keys(optimalColStrategy).length}
                    suffix={`/ ${result.blue_tactics.length}`}
                    valueStyle={{ fontSize: 16, color: '#60a5fa' }}
                  />
                </Col>
              )}
            </Row>

            {/* Minimax explanation */}
            {gameValue !== undefined && optimalRowStrategy && (
              <Alert
                type="info"
                showIcon
                style={{ marginTop: 12, marginBottom: 8 }}
                message={
                  Object.keys(optimalRowStrategy).length === 1
                    ? `极小极大鞍点: 红方使用该纯策略可保证最坏情况收益不低于 ${gameValue.toFixed(4)}（行最小值最大的行），蓝方最优应对为列最大值最小的列。注意：鞍点策略 ≠ 占优策略——其他行在部分列可能有更高值，但最差情况比此行更差。`
                    : `博弈值 ${gameValue.toFixed(4)} 为极小极大均衡期望收益: 红方通过混合策略保证期望收益不低于此值，蓝方无法压低此收益。`
                }
              />
            )}

            {/* Optimal strategies */}
            {optimalRowStrategy && renderMixedStrategy(optimalRowStrategy, '红方最优混合策略:', '#f87171')}
            {optimalColStrategy && renderMixedStrategy(optimalColStrategy, '蓝方最优混合策略:', '#60a5fa')}

            {/* Pure Nash Equilibria */}
            {equilibria && equilibria.length > 0 && (
              <div style={{ marginTop: 8 }}>
                <Text strong style={{ fontSize: 12, marginBottom: 4, display: 'block' }}>纳什均衡点:</Text>
                <Space size={4} wrap>
                  {equilibria.map((eq, i) => (
                    <Tag key={i} color="green" style={{ fontSize: 11 }}>
                      ({String(eq.row_player)}, {String(eq.col_player)}) → 收益: ({Number(eq.payoff_a ?? 0).toFixed(4)}, {Number(eq.payoff_b ?? 0).toFixed(4)})
                    </Tag>
                  ))}
                </Space>
              </div>
            )}
          </Card>
        )}

        {/* ====== Payoff Matrix ====== */}
        <div style={{ marginBottom: 16 }}>
          <Text strong style={{ fontSize: 13, marginBottom: 8, display: 'block' }}>
            收益矩阵 <Text type="secondary" style={{ fontWeight: 400 }}>（红方↓ / 蓝方→）</Text>
          </Text>
          <div style={{ overflowX: 'auto' }}>
            <table style={{
              borderCollapse: 'collapse',
              fontSize: 13,
              whiteSpace: 'nowrap',
              width: '100%',
            }}>
              <thead>
                <tr>
                  <th style={{
                    position: 'sticky', left: 0, zIndex: 2,
                    background: 'var(--bg-surface)', padding: '8px 12px',
                    borderBottom: '2px solid var(--border-primary)',
                    borderRight: '2px solid var(--border-primary)',
                    textAlign: 'left', minWidth: 160, color: 'var(--text-secondary)',
                  }}>
                    红方 ↓ \ 蓝方 →
                  </th>
                  {result.blue_tactics.map((bt, j) => (
                    <th key={j} style={{
                      padding: '8px 10px',
                      borderBottom: '2px solid var(--border-primary)',
                      borderRight: '1px solid var(--border-subtle)',
                      textAlign: 'center', minWidth: 90,
                      color: '#60a5fa', fontWeight: 500, fontSize: 12,
                    }}>
                      {bt}
                    </th>
                  ))}
                  <th style={{
                    padding: '8px 10px',
                    borderBottom: '2px solid var(--border-primary)',
                    borderLeft: '2px solid var(--border-primary)',
                    textAlign: 'center', minWidth: 80,
                    color: '#fbbf24', fontWeight: 700, fontSize: 12,
                  }}>
                    行最小值
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.red_tactics.map((rt, i) => (
                  <tr key={i}>
                    <td style={{
                      position: 'sticky', left: 0, zIndex: 1,
                      background: i % 2 === 0 ? 'var(--bg-surface)' : 'var(--bg-overlay)',
                      padding: '6px 12px',
                      borderRight: '2px solid var(--border-primary)',
                      borderBottom: '1px solid var(--border-subtle)',
                      fontWeight: 500, color: '#f87171', fontSize: 12,
                    }}>
                      {rt}
                    </td>
                    {result.red_matrix[i].map((v, j) => {
                      const c = cellColor(v)
                      const rowMin = Math.min(...result.red_matrix[i])
                      const isSaddleCell = gameValue !== undefined && Math.abs(v - rowMin) < 1e-8 && Math.abs(rowMin - gameValue) < 1e-4
                      return (
                        <td key={j} style={{
                          padding: '6px 10px', textAlign: 'center',
                          borderRight: '1px solid var(--border-subtle)',
                          borderBottom: '1px solid var(--border-subtle)',
                          background: isSaddleCell ? 'rgba(251, 191, 36, 0.18)' : c.bg,
                          color: isSaddleCell ? '#fbbf24' : c.fg,
                          fontWeight: isSaddleCell ? 700 : (v >= 0.7 ? 700 : 400), fontSize: 13,
                          outline: isSaddleCell ? '2px solid #fbbf24' : undefined,
                        }}>
                          {v.toFixed(4)}
                        </td>
                      )
                    })}
                    {(() => {
                      const rowMin = Math.min(...result.red_matrix[i])
                      const allRowMins = result.red_matrix.map(row => Math.min(...row))
                      const maximin = Math.max(...allRowMins)
                      const isMaximin = Math.abs(rowMin - maximin) < 1e-8
                      return (
                        <td style={{
                          padding: '6px 10px', textAlign: 'center',
                          borderLeft: '2px solid var(--border-primary)',
                          borderBottom: '1px solid var(--border-subtle)',
                          background: isMaximin ? 'rgba(251, 191, 36, 0.15)' : undefined,
                          color: isMaximin ? '#fbbf24' : '#8a95a8',
                          fontWeight: isMaximin ? 700 : 400, fontSize: 13,
                        }}>
                          {rowMin.toFixed(4)}{isMaximin ? ' ★' : ''}
                        </td>
                      )
                    })()}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* ====== Strategy Ranking (Fixed) ====== */}
        {ranked.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <Text strong style={{ fontSize: 13, marginBottom: 8, display: 'block' }}>
              策略推荐（按博弈求解结果排序）
            </Text>
            <Table
              size="small"
              bordered
              pagination={false}
              dataSource={ranked.map(r => ({ key: r.rank, ...r }))}
              columns={[
                {
                  title: '#', dataIndex: 'rank', key: 'rank', width: 50,
                  render: (rank: number) => (
                    <Badge count={rank} style={{
                      backgroundColor: rank === 1 ? '#f87171' : rank === 2 ? '#fbbf24' : '#60a5fa',
                    }} />
                  ),
                },
                {
                  title: '类型', key: 'type', width: 140,
                  render: (_: unknown, record: { strategy: Record<string, unknown> }) => {
                    const s = record.strategy
                    const typeLabel: Record<string, string> = {
                      optimal_mixed: 'LP最优混合策略',
                      pure_row: '纯策略',
                      pure_nash: '纯策略纳什均衡',
                      nash_equilibrium: '纳什均衡',
                      correlated: '相关均衡',
                    }
                    const t = String(s?.type ?? '')
                    const color = t === 'optimal_mixed' ? 'red' : t === 'pure_nash' || t === 'nash_equilibrium' ? 'green' : 'blue'
                    return (
                      <Tag color={color} style={{ fontSize: 11 }}>
                        {typeLabel[t] ?? String(s?.description ?? t)}
                      </Tag>
                    )
                  },
                },
                {
                  title: '红方策略分布', key: 'row_strat', width: 280,
                  render: (_: unknown, record: { strategy: Record<string, unknown> }) => {
                    const rs = record.strategy?.row_strategy as Record<string, number> | undefined
                    if (!rs || typeof rs !== 'object') return <Text type="secondary">-</Text>
                    const entries = Object.entries(rs).filter(([, v]) => typeof v === 'number') as [string, number][]
                    return (
                      <Space size={2} wrap>
                        {entries.map(([name, prob]) => (
                          <Tag key={name} style={{ fontSize: 11, borderColor: prob >= 0.5 ? '#f87171' : undefined }}>
                            {name}: <strong>{(prob * 100).toFixed(1)}%</strong>
                          </Tag>
                        ))}
                      </Space>
                    )
                  },
                },
                {
                  title: '红方收益', dataIndex: 'payoffs', key: 'payoffs', width: 120,
                  sorter: (a: Record<string, unknown>, b: Record<string, unknown>) =>
                    ((a.payoffs as Record<string, number>)?.row_player ?? 0) - ((b.payoffs as Record<string, number>)?.row_player ?? 0),
                  defaultSortOrder: 'descend' as const,
                  render: (p: Record<string, number>) => {
                    const v = p?.row_player ?? 0
                    const c = v >= 0.5 ? '#4ade80' : v >= 0.3 ? '#fbbf24' : '#f87171'
                    return <Text style={{ color: c, fontWeight: 700, fontSize: 14 }}>{v.toFixed(4)}</Text>
                  },
                },
                {
                  title: '归一化', dataIndex: 'normalized_payoffs', key: 'norm', width: 100,
                  sorter: (a: Record<string, unknown>, b: Record<string, unknown>) =>
                    ((a.normalized_payoffs as Record<string, number>)?.row_player ?? 0) - ((b.normalized_payoffs as Record<string, number>)?.row_player ?? 0),
                  render: (p: Record<string, number>) => {
                    const v = p?.row_player ?? 0
                    return (
                      <Tag color={v >= 0.7 ? 'green' : v >= 0.4 ? 'gold' : 'red'} style={{ fontSize: 12 }}>
                        {(v * 100).toFixed(1)}%
                      </Tag>
                    )
                  },
                },
              ]}
            />
          </div>
        )}

        {/* ====== Result Verification ====== */}
        {result.solve_result.success && optimalRowStrategy && optimalColStrategy && (
          <Card
            size="small"
            type="inner"
            style={{ background: 'rgba(74,222,128,0.04)', borderColor: 'rgba(74,222,128,0.2)' }}
            title={<Space><SafetyCertificateOutlined style={{ color: '#4ade80' }} /><span>求解结果验证</span></Space>}
          >
            {(() => {
              const ep = computeExpectedPayoff(optimalRowStrategy, optimalColStrategy)
              // Check each pure row strategy vs optimal col
              const pureChecks = result.red_tactics.map((rt, i) => {
                const pureRow: Record<string, number> = { [rt]: 1.0 }
                const pureEp = computeExpectedPayoff(pureRow, optimalColStrategy)
                return { tactic: rt, expected: pureEp, index: i }
              })
              // Check each pure col strategy vs optimal row
              const colChecks = result.blue_tactics.map((bt, j) => {
                const pureCol: Record<string, number> = { [bt]: 1.0 }
                const colEp = computeExpectedPayoff(optimalRowStrategy, pureCol)
                return { tactic: bt, expected: colEp, index: j }
              })

              const allRowLeq = pureChecks.every(c => c.expected !== null && ep !== null && c.expected <= ep + 0.0001)
              const allColGeq = colChecks.every(c => c.expected !== null && ep !== null && c.expected >= ep - 0.0001)
              const isVerified = ep !== null && allRowLeq && allColGeq

              return (
                <Space direction="vertical" style={{ width: '100%' }} size={12}>
                  {/* Optimality check */}
                  <Row gutter={24} align="middle">
                    <Col>
                      <Statistic
                        title="最优策略期望收益 (红方)"
                        value={ep ?? 0}
                        precision={6}
                        valueStyle={{ fontSize: 16, color: '#4ade80', fontWeight: 700 }}
                      />
                    </Col>
                    {gameValue !== undefined && (
                      <Col>
                        <Statistic
                          title="算法博弈值"
                          value={gameValue}
                          precision={6}
                          valueStyle={{ fontSize: 16, color: '#fbbf24', fontWeight: 700 }}
                        />
                      </Col>
                    )}
                    {gameValue !== undefined && ep !== null && (
                      <Col>
                        <Statistic
                          title="偏差"
                          value={Math.abs(ep - gameValue)}
                          precision={8}
                          valueStyle={{
                            fontSize: 14,
                            color: Math.abs(ep - gameValue) < 0.001 ? '#4ade80' : '#f87171',
                          }}
                        />
                      </Col>
                    )}
                    <Col>
                      <Tag
                        color={isVerified ? 'success' : 'warning'}
                        icon={isVerified ? <CheckCircleOutlined /> : undefined}
                        style={{ fontSize: 13, padding: '4px 12px' }}
                      >
                        {isVerified ? '验证通过: 满足最优性条件' : '验证异常: 最优性条件不满足'}
                      </Tag>
                    </Col>
                  </Row>

                  {/* Pure strategy deviations check */}
                  <div>
                    <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
                      红方纯策略偏离检验（均应 ≤ 博弈值，否则最优策略可改进）:
                    </Text>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                      {pureChecks.map(c => {
                        const ok = c.expected !== null && ep !== null && c.expected <= ep + 0.0001
                        return (
                          <Tag key={c.index} color={ok ? 'default' : 'error'} style={{ fontSize: 11 }}>
                            {c.tactic}: {c.expected?.toFixed(4) ?? '-'} {ok ? '≤' : '>'} {ep?.toFixed(4) ?? '-'} {ok ? '✓' : '✗'}
                          </Tag>
                        )
                      })}
                    </div>
                  </div>

                  <div>
                    <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
                      蓝方纯策略偏离检验（均应 ≥ 博弈值，否则蓝方策略可改进）:
                    </Text>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                      {colChecks.map(c => {
                        const ok = c.expected !== null && ep !== null && c.expected >= ep - 0.0001
                        return (
                          <Tag key={c.index} color={ok ? 'default' : 'error'} style={{ fontSize: 11 }}>
                            {c.tactic}: {c.expected?.toFixed(4) ?? '-'} {ok ? '≥' : '<'} {ep?.toFixed(4) ?? '-'} {ok ? '✓' : '✗'}
                          </Tag>
                        )
                      })}
                    </div>
                  </div>
                </Space>
              )
            })()}
          </Card>
        )}

      </Card>
    )
  }

  // Render Bayesian network visualization + learning panel below
  const renderNetworkAndLearning = () => {
    if (!solveResult?.phase_results) return <Empty description="请先执行求解" />

    // Derive phase order from solve results
    const PHASE_ORDER_ALL = ['discover', 'locate', 'track', 'aim', 'engage_attack', 'engage_defend', 'assess']
    const phaseOrder = PHASE_ORDER_ALL.filter(p => p in solveResult.phase_results)

    return (
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Full Bayesian network */}
        <Card
          size="small"
          title="杀伤链贝叶斯网络拓扑（完整）"
          extra={
            <Space>
              <Button
                icon={<DownloadOutlined />}
                onClick={() => {
                  setExportFilename('')
                  setExportMode('topN')
                  setExportTopN(100)
                  setExportModalOpen(true)
                }}
                size="small"
              >
                导出杀伤链
              </Button>
              <Button
                type={showOptimalChain ? 'primary' : 'default'}
                icon={<TrophyOutlined />}
                onClick={() => setShowOptimalChain(prev => !prev)}
                size="small"
              >
                {showOptimalChain ? '取消高亮' : '一键最优链'}
              </Button>
            </Space>
          }
        >
          <BayesianNetworkGraph
            phaseOrder={phaseOrder}
            phaseResults={solveResult.phase_results}
            edges={solveResult.network?.edges ?? []}
            showOptimal={showOptimalChain}
          />
        </Card>

        {/* Filtered Bayesian network - top 4 tactics per phase */}
        <Card
          size="small"
          title="杀伤链贝叶斯网络拓扑（精简 - 各环节收益前4名）"
          extra={
            <Button
              type={showOptimalChain ? 'primary' : 'default'}
              icon={<TrophyOutlined />}
              onClick={() => setShowOptimalChain(prev => !prev)}
              size="small"
            >
              {showOptimalChain ? '取消高亮' : '一键最优链'}
            </Button>
          }
        >
          <BayesianNetworkGraph
            phaseOrder={phaseOrder}
            phaseResults={solveResult.phase_results}
            edges={solveResult.network?.edges ?? []}
            showOptimal={showOptimalChain}
            topN={4}
          />
        </Card>

        {/* Bayesian Learning Iteration Panel — directly below network graphs */}
        <Divider>
          <Space>
            <ExperimentOutlined />
            <Text strong>贝叶斯学习迭代</Text>
          </Space>
        </Divider>

        {selectedScenarioId ? (
          <BayesianLearningPanel scenarioId={selectedScenarioId} onNetworkUpdated={handleSolve} />
        ) : (
          <Empty description="请先选择场景" />
        )}

        {/* Best kill chain */}
        {solveResult.best_chain && (
          <Card size="small" title={<><TrophyOutlined style={{ color: '#fbbf24' }} /> 最优杀伤链（最高综合得分）</>}>
            <Space size={4}>
              {Object.entries(solveResult.best_chain.path).map(([phase, tactic], i) => (
                <React.Fragment key={phase}>
                  {i > 0 && <ArrowRightOutlined style={{ color: '#8a95a8' }} />}
                  <Tag color="success">
                    {phaseLabel(phase)}: {tactic}
                  </Tag>
                </React.Fragment>
              ))}
              <Divider type="vertical" />
              <Statistic
                title="链得分"
                value={solveResult.best_chain.probability}
                precision={6}
                valueStyle={{ fontSize: 16, color: '#fbbf24' }}
              />
            </Space>
          </Card>
        )}

        {/* Top kill chains */}
        <Card size="small" title="杀伤链得分排名 (Top 10)">
          <Table
            size="small"
            bordered
            pagination={false}
            dataSource={(solveResult.kill_chains ?? []).slice(0, 10).map((c, i) => ({ key: i, ...c }))}
            columns={[
              { title: '排名', key: 'rank', width: 50, render: (_: unknown, __: unknown, i: number) => i + 1 },
              {
                title: '路径', dataIndex: 'path', key: 'path',
                render: (path: Record<string, string>) => (
                  <Space size={2} wrap>
                    {Object.entries(path).map(([p, tactic]) => (
                      <Tag key={p} color="green" style={{ fontSize: 11 }}>
                        {phaseLabel(p)}: {tactic}
                      </Tag>
                    ))}
                  </Space>
                ),
              },
              {
                title: '得分', dataIndex: 'probability', key: 'prob', width: 120,
                render: (v: number) => <Text strong>{v.toFixed(6)}</Text>,
              },
            ]}
          />
        </Card>

      </Space>
    )
  }

  return (
    <Spin spinning={loading || solving}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Control Panel */}
        <Card size="small">
          <Row gutter={16} align="middle">
            <Col span={10}>
              <Space>
                <Text strong>选择博弈场景:</Text>
                <Select
                  style={{ width: 300 }}
                  value={selectedScenarioId || undefined}
                  onChange={v => { setSelectedScenarioId(v); setSolveResult(null); handleSolve(v) }}
                  placeholder="请选择场景"
                  options={scenarios.map(s => ({
                    value: s.id,
                    label: `${s.name} (${s.game_type === 'zero_sum' ? '零和' : '非零和'})`,
                  }))}
                />
              </Space>
            </Col>
            <Col span={14}>
              <Space>
                <Button
                  type="primary"
                  size="large"
                  icon={<ThunderboltOutlined />}
                  loading={solving}
                  onClick={() => handleSolve()}
                  disabled={!selectedScenarioId}
                >
                  执行博弈求解
                </Button>
                <Button icon={<ReloadOutlined />} onClick={() => { loadScenarios(); if (selectedScenarioId) handleSolve() }}>刷新场景</Button>
              </Space>
            </Col>
          </Row>
        </Card>

        {/* Errors */}
        {solveResult?.errors && solveResult.errors.length > 0 && (
          <Alert
            type="warning"
            message="部分环节求解失败"
            description={
              <ul style={{ margin: 0, paddingLeft: 20 }}>
                {solveResult.errors.map((e, i) => (
                  <li key={i}>{phaseLabel(e.phase)}: {e.error}</li>
                ))}
              </ul>
            }
          />
        )}

        {/* Main Tabs */}
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: 'solve',
              label: <><ThunderboltOutlined /> 各环节博弈求解</>,
              children: solveResult ? (
                <Space direction="vertical" style={{ width: '100%' }}>
                  {Object.entries(solveResult.phase_results).map(([phase, result]) => (
                    <div key={phase}>
                      <Title level={5} style={{ color: phaseColor(phase) }}>
                        {phaseLabel(phase)}
                      </Title>
                      {renderPhaseResult(phase, result)}
                    </div>
                  ))}
                </Space>
              ) : (
                <Empty description="请选择场景后点击「执行博弈求解」" />
              ),
            },
            {
              key: 'network',
              label: <><NodeIndexOutlined /> 贝叶斯杀伤链网络</>,
              children: renderNetworkAndLearning(),
            },
            {
              key: 'rl',
              label: <><RobotOutlined /> 强化学习策略优化</>,
              children: selectedScenarioId ? (
                <ReinforcementLearningPanel scenarioId={selectedScenarioId} />
              ) : (
                <Empty description="请先选择场景" />
              ),
            },
          ]}
        />
      </Space>

      {/* Export kill chains modal */}
      <Modal
        title="导出杀伤链"
        open={exportModalOpen}
        onCancel={() => setExportModalOpen(false)}
        onOk={handleExportKillChains}
        confirmLoading={exporting}
        okText={exporting ? '导出中...' : '导出'}
        cancelText="取消"
      >
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <div>
            <Text strong>文件名称:</Text>
            <Input
              style={{ marginTop: 4 }}
              placeholder="留空则自动生成"
              value={exportFilename}
              onChange={e => setExportFilename(e.target.value)}
              suffix=".json"
            />
          </div>
          <div>
            <Text strong>导出范围:</Text>
            <div style={{ marginTop: 4 }}>
              <Radio.Group value={exportMode} onChange={e => setExportMode(e.target.value)}>
                <Space direction="vertical">
                  <Radio value="topN">
                    <Space>
                      前
                      <InputNumber
                        min={1}
                        max={100000}
                        value={exportTopN}
                        onChange={v => { if (v) { setExportTopN(v); setExportMode('topN') } }}
                        style={{ width: 100 }}
                      />
                      条（按得分降序）
                    </Space>
                  </Radio>
                  <Radio value="all">全部杀伤链</Radio>
                </Space>
              </Radio.Group>
            </div>
          </div>
        </Space>
      </Modal>
    </Spin>
  )
}

export default SolvePage
