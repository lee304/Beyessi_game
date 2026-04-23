import React, { useState, useCallback, useEffect, useRef, useMemo } from 'react'
import {
  Card, Button, Space, Typography, Row, Col,
  Alert, Table, Tag, Collapse, InputNumber, Select,
  Divider, Statistic, message, Empty, Modal,
  Descriptions, Progress, Badge, Input, Drawer,
  Tabs, Tooltip, Upload,
} from 'antd'
import {
  RobotOutlined, PlayCircleOutlined, ThunderboltOutlined,
  ArrowRightOutlined, TrophyOutlined, HistoryOutlined,
  DeleteOutlined, EyeOutlined, ReloadOutlined,
  LineChartOutlined, DatabaseOutlined, CheckCircleOutlined,
  InfoCircleOutlined, CodeOutlined, SettingOutlined,
  DownloadOutlined, UploadOutlined, StarOutlined, StarFilled,
  EditOutlined, SaveOutlined, SearchOutlined,
  ExperimentOutlined, FileTextOutlined, SwapOutlined,
} from '@ant-design/icons'
import { rlApi } from '@/services/api'
import { KILL_CHAIN_PHASES } from '@/types/killchain'
import '../pages/SourceCodePage.css'

const { Text, Paragraph } = Typography
const { TextArea } = Input

// ============================================================
// Types
// ============================================================

interface RLSession {
  id: number
  scenario_id: string
  session_name: string
  algorithm: string
  hyperparams: Record<string, unknown>
  best_reward: number
  total_episodes: number
  status: string
  description?: string
  tags?: string[]
  data_source_info?: { source?: string; file_name?: string; label?: string }
  is_bookmarked?: boolean
  created_at: string
  updated_at: string
}

interface TrainResult {
  session_id: number
  total_episodes: number
  best_chain: Record<string, string> | null
  best_reward: number
  convergence_episode: number
  episode_rewards: number[]
  q_table: Record<string, Record<string, number>>
  provenance?: ProvenanceData | null
}

interface CompareResult {
  viterbi_chain: { path: Record<string, string>; probability: number } | null
  rl_chain: { path: Record<string, string>; probability: number } | null
  bayesian_chain: { path: Record<string, string>; probability: number } | null
  divergences: string[]
  phases: string[]
}

interface ProvenanceData {
  reward_source: {
    label: string
    file: string
    description: string
    round: number
    timestamp: string
  }
  network_source: {
    description: string
    phases: Array<{
      phase: string
      tactic_count: number
      algorithm_id: string
      expert_adjustments: number
    }>
    edge_count: number
  }
  expert_coverage: {
    tactic_adjustments: number
    cpt_adjustments: number
    phases_with_expert_data: string[]
  }
}

interface EpisodeEvent {
  episode: number
  total: number
  reward: number
  best_reward: number
  epsilon: number
}

interface DataSource {
  key: string
  label: string
  files: Array<{
    file_name: string
    description: string
    round: number
    timestamp: string
  }>
}

interface DataPreview {
  file_name: string
  description: string
  round: number
  timestamp: string
  tactics_adjustment_count: number
  cpt_adjustment_count: number
  phases_covered: string[]
  sample_adjustments: Record<string, Record<string, { scale: number }>>
}

interface CodeSection {
  name: string
  func_name: string
  start_line: number
  end_line: number
}

// ============================================================
// Helpers
// ============================================================

const phaseLabel = (key: string) =>
  KILL_CHAIN_PHASES.find(p => p.key === key)?.label ?? key

const phaseColor = (key: string) =>
  KILL_CHAIN_PHASES.find(p => p.key === key)?.color ?? '#8a95a8'

function renderChain(
  path: Record<string, string> | null | undefined,
  score?: number,
  color: string = 'green',
) {
  if (!path) return <Text type="secondary">无数据</Text>
  return (
    <Space size={4} wrap>
      {Object.entries(path).map(([phase, tactic], i) => (
        <React.Fragment key={phase}>
          {i > 0 && <ArrowRightOutlined style={{ color: '#8a95a8', fontSize: 10 }} />}
          <Tag color={color} style={{ fontSize: 11 }}>
            {phaseLabel(phase)}: {tactic}
          </Tag>
        </React.Fragment>
      ))}
      {score !== undefined && (
        <>
          <Divider type="vertical" />
          <Text strong style={{ color: '#fbbf24' }}>{score.toFixed(6)}</Text>
        </>
      )}
    </Space>
  )
}

const SERIES_COLORS = ['#52c41a', '#1677ff', '#eb2f96', '#fa8c16', '#722ed1', '#13c2c2', '#f5222d', '#fadb14', '#2f54eb', '#a0d911']

// ============================================================
// Learning Curve SVG — supports multi-series for comparison
// ============================================================

function LearningCurve({
  rewards,
  isLive,
  multiSeries,
}: {
  rewards: number[]
  isLive?: boolean
  multiSeries?: Array<{ name: string; rewards: number[]; color: string }>
}) {
  const allSeries = multiSeries ?? (rewards.length ? [{ name: '当前', rewards, color: '#52c41a' }] : [])
  if (allSeries.every(s => !s.rewards.length)) return null

  const W = 640, H = 220, PAD = 46

  // Find global min/max across all series
  const allValues = allSeries.flatMap(s => s.rewards)
  const minR = Math.min(...allValues)
  const maxR = Math.max(...allValues)
  const range = maxR - minR || 1
  const maxLen = Math.max(...allSeries.map(s => s.rewards.length))

  const toX = (i: number, len: number) => PAD + (i / (len - 1 || 1)) * (W - PAD * 2)
  const toY = (v: number) => H - PAD - ((v - minR) / range) * (H - PAD * 2)

  const downsample = (data: number[]) => {
    if (data.length <= 300) return data
    const step = Math.ceil(data.length / 300)
    return data.filter((_, i) => i % step === 0)
  }

  const movingAvg = (data: number[], windowSize: number) => {
    const result: number[] = []
    for (let i = 0; i < data.length; i++) {
      const start = Math.max(0, i - windowSize + 1)
      const slice = data.slice(start, i + 1)
      result.push(slice.reduce((a, b) => a + b, 0) / slice.length)
    }
    return result
  }

  return (
    <div>
      <svg width={W} height={H} style={{ background: '#fafafa', borderRadius: 6, border: '1px solid #f0f0f0' }}>
        {/* Grid lines */}
        {[0, 0.25, 0.5, 0.75, 1].map(frac => {
          const y = H - PAD - frac * (H - PAD * 2)
          const val = minR + frac * range
          return (
            <g key={frac}>
              <line x1={PAD} y1={y} x2={W - PAD} y2={y} stroke="#e8e8e8" strokeDasharray="3,3" />
              <text x={PAD - 4} y={y + 3} textAnchor="end" fontSize={9} fill="#999">{val.toFixed(2)}</text>
            </g>
          )
        })}
        {/* Render each series */}
        {allSeries.map((series, si) => {
          const data = downsample(series.rewards)
          if (!data.length) return null
          const ws = Math.min(20, Math.floor(data.length / 5) || 1)
          const avg = movingAvg(data, ws)
          const rawD = data.map((v, i) => `${i === 0 ? 'M' : 'L'}${toX(i, data.length).toFixed(1)},${toY(v).toFixed(1)}`).join(' ')
          const avgD = avg.map((v, i) => `${i === 0 ? 'M' : 'L'}${toX(i, data.length).toFixed(1)},${toY(v).toFixed(1)}`).join(' ')

          const lastIdx = data.length - 1
          const lastX = toX(lastIdx, data.length)
          const lastY = toY(avg[lastIdx] ?? data[lastIdx])

          return (
            <g key={si}>
              <path d={rawD} fill="none" stroke={series.color} strokeWidth={1} opacity={0.25} />
              <path d={avgD} fill="none" stroke={series.color} strokeWidth={2} />
              {isLive && si === 0 && data.length > 1 && (
                <circle cx={lastX} cy={lastY} r={4} fill={series.color}>
                  <animate attributeName="opacity" values="1;0.3;1" dur="1s" repeatCount="indefinite" />
                </circle>
              )}
            </g>
          )
        })}
        {/* Axes labels */}
        <text x={W / 2} y={H - 6} textAnchor="middle" fontSize={10} fill="#666">Episode</text>
        <text x={10} y={H / 2} textAnchor="middle" fontSize={10} fill="#666" transform={`rotate(-90,10,${H / 2})`}>Reward</text>
      </svg>
      {/* Legend for multi-series */}
      {allSeries.length > 1 && (
        <Space size={12} style={{ marginTop: 4 }}>
          {allSeries.map((s, i) => (
            <Space key={i} size={4}>
              <div style={{ width: 12, height: 3, background: s.color, borderRadius: 1 }} />
              <Text style={{ fontSize: 11 }}>{s.name}</Text>
            </Space>
          ))}
        </Space>
      )}
    </div>
  )
}

// ============================================================
// Q-Value Heatmap
// ============================================================

function QValueHeatmap({
  qTable, phases, bestChain,
}: {
  qTable: Record<string, Record<string, number>>
  phases: string[]
  bestChain: Record<string, string> | null
}) {
  const phaseData: Array<{ phase: string; tactics: Array<{ name: string; qValue: number }> }> = []

  let prevTactic = '__START__'
  for (let idx = 0; idx < phases.length; idx++) {
    const phase = phases[idx]
    const stateKey = `${idx}:${prevTactic}`
    const qValues = qTable[stateKey] ?? {}
    const tactics = Object.entries(qValues)
      .map(([name, qValue]) => ({ name, qValue }))
      .sort((a, b) => b.qValue - a.qValue)

    phaseData.push({ phase, tactics })

    if (bestChain && bestChain[phase]) {
      prevTactic = bestChain[phase]
    } else if (tactics.length > 0) {
      prevTactic = tactics[0].name
    }
  }

  const allQ = phaseData.flatMap(p => p.tactics.map(t => t.qValue))
  const minQ = Math.min(...allQ, 0)
  const maxQ = Math.max(...allQ, 0.01)
  const rangeQ = maxQ - minQ || 1

  const getColor = (q: number) => {
    const norm = (q - minQ) / rangeQ
    const g = Math.round(120 + norm * 135)
    return `rgb(${Math.round(240 - norm * 100)}, ${g}, ${Math.round(240 - norm * 140)})`
  }

  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ borderCollapse: 'collapse', fontSize: 11, width: '100%' }}>
        <thead>
          <tr>
            <th style={{ padding: '4px 8px', borderBottom: '2px solid #d9d9d9', textAlign: 'left' }}>环节</th>
            <th style={{ padding: '4px 8px', borderBottom: '2px solid #d9d9d9', textAlign: 'left' }}>战法</th>
            <th style={{ padding: '4px 8px', borderBottom: '2px solid #d9d9d9', textAlign: 'right', width: 80 }}>Q值</th>
            <th style={{ padding: '4px 8px', borderBottom: '2px solid #d9d9d9', textAlign: 'left', width: 120 }}>强度</th>
          </tr>
        </thead>
        <tbody>
          {phaseData.map(({ phase, tactics }) =>
            tactics.map((t, ti) => {
              const isBest = bestChain?.[phase] === t.name
              return (
                <tr
                  key={`${phase}-${t.name}`}
                  style={{
                    background: isBest ? '#f6ffed' : undefined,
                    borderLeft: isBest ? '3px solid #52c41a' : '3px solid transparent',
                  }}
                >
                  {ti === 0 && (
                    <td
                      rowSpan={tactics.length}
                      style={{
                        padding: '4px 8px',
                        borderBottom: '1px solid #f0f0f0',
                        fontWeight: 600,
                        color: phaseColor(phase),
                        verticalAlign: 'top',
                      }}
                    >
                      {phaseLabel(phase)}
                    </td>
                  )}
                  <td style={{ padding: '2px 8px', borderBottom: '1px solid #f0f0f0' }}>
                    {t.name}
                    {isBest && <Tag color="green" style={{ marginLeft: 4, fontSize: 10 }}>最优</Tag>}
                  </td>
                  <td style={{ padding: '2px 8px', borderBottom: '1px solid #f0f0f0', textAlign: 'right', fontFamily: 'monospace' }}>
                    {t.qValue.toFixed(4)}
                  </td>
                  <td style={{ padding: '2px 8px', borderBottom: '1px solid #f0f0f0' }}>
                    <div style={{
                      width: `${Math.max(4, ((t.qValue - minQ) / rangeQ) * 100)}%`,
                      height: 14,
                      background: getColor(t.qValue),
                      borderRadius: 2,
                    }} />
                  </td>
                </tr>
              )
            })
          )}
        </tbody>
      </table>
    </div>
  )
}

// ============================================================
// Data Provenance Panel
// ============================================================

function DataProvenancePanel({ provenance }: { provenance: ProvenanceData }) {
  const { reward_source, network_source, expert_coverage } = provenance
  return (
    <Card
      size="small"
      title={<><DatabaseOutlined /> 数据溯源 — 训练数据来源追溯</>}
      style={{ background: '#fafffe', border: '1px solid #b7eb8f' }}
    >
      <Space direction="vertical" style={{ width: '100%' }} size="small">
        <Descriptions
          size="small" column={2} bordered
          title={<Text strong><Badge status="success" /> 奖励信号来源</Text>}
        >
          <Descriptions.Item label="数据源">{reward_source.label}</Descriptions.Item>
          <Descriptions.Item label="文件">{reward_source.file}</Descriptions.Item>
          <Descriptions.Item label="说明" span={2}>{reward_source.description}</Descriptions.Item>
          <Descriptions.Item label="轮次">第 {reward_source.round} 轮</Descriptions.Item>
          <Descriptions.Item label="时间">{reward_source.timestamp}</Descriptions.Item>
        </Descriptions>

        <Descriptions
          size="small" column={1} bordered
          title={<Text strong><Badge status="processing" /> 网络权重来源</Text>}
        >
          <Descriptions.Item label="计算方式">{network_source.description}</Descriptions.Item>
          <Descriptions.Item label="CPT边数">{network_source.edge_count} 条转移关联</Descriptions.Item>
        </Descriptions>

        <Table
          size="small" bordered pagination={false}
          dataSource={network_source.phases.map(p => ({ key: p.phase, ...p }))}
          columns={[
            {
              title: '环节', dataIndex: 'phase', key: 'phase', width: 80,
              render: (v: string) => <Tag color={phaseColor(v)}>{phaseLabel(v)}</Tag>,
            },
            { title: '求解算法', dataIndex: 'algorithm_id', key: 'algo', width: 150 },
            { title: '战法数量', dataIndex: 'tactic_count', key: 'tc', width: 80 },
            {
              title: '专家评分', dataIndex: 'expert_adjustments', key: 'ea', width: 80,
              render: (v: number) => v > 0
                ? <Badge count={v} style={{ backgroundColor: '#52c41a' }} />
                : <Text type="secondary">0</Text>,
            },
          ]}
        />

        <Alert
          type="success" icon={<CheckCircleOutlined />} showIcon
          message={
            <Space>
              <Text>专家评分覆盖:</Text>
              <Tag color="green">{expert_coverage.tactic_adjustments} 条战法评分</Tag>
              <Tag color="blue">{expert_coverage.cpt_adjustments} 条CPT调整</Tag>
              <Tag color="purple">
                覆盖 {expert_coverage.phases_with_expert_data.length} 个环节:
                {' '}{expert_coverage.phases_with_expert_data.map(phaseLabel).join('、')}
              </Tag>
            </Space>
          }
        />
      </Space>
    </Card>
  )
}

// ============================================================
// DataSourceSelector — Feature A
// ============================================================

function DataSourceSelector({
  source, setSource,
  fileName, setFileName,
  disabled,
}: {
  source: string
  setSource: (v: string) => void
  fileName: string | null
  setFileName: (v: string | null) => void
  disabled: boolean
}) {
  const [sources, setSources] = useState<DataSource[]>([])
  const [loading, setLoading] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [preview, setPreview] = useState<DataPreview | null>(null)
  const [previewing, setPreviewing] = useState(false)

  useEffect(() => {
    setLoading(true)
    rlApi.dataSources().then(res => {
      setSources(res.data.sources ?? [])
    }).catch(() => {
      // fallback
    }).finally(() => setLoading(false))
  }, [])

  const selectedSource = sources.find(s => s.key === source)

  const handlePreview = async () => {
    setPreviewing(true)
    try {
      const res = await rlApi.dataPreview({ source, file_name: fileName ?? undefined })
      setPreview(res.data)
      setPreviewOpen(true)
    } catch {
      message.error('预览失败')
    } finally {
      setPreviewing(false)
    }
  }

  return (
    <>
      <Card size="small" title={<><DatabaseOutlined /> 训练数据选择</>}>
        <Row gutter={16} align="middle">
          <Col>
            <Space size="small">
              <Text>数据源:</Text>
              <Select
                style={{ width: 180 }}
                value={source}
                onChange={v => { setSource(v); setFileName(null) }}
                disabled={disabled}
                loading={loading}
                options={sources.map(s => ({
                  value: s.key,
                  label: `${s.label} (${s.files.length} 个文件)`,
                }))}
              />
            </Space>
          </Col>
          <Col>
            <Space size="small">
              <Text>数据文件:</Text>
              <Select
                style={{ width: 260 }}
                value={fileName ?? undefined}
                onChange={v => setFileName(v ?? null)}
                allowClear
                placeholder="最新文件 (默认)"
                disabled={disabled}
                options={(selectedSource?.files ?? []).map(f => ({
                  value: f.file_name,
                  label: `${f.file_name}${f.description ? ` — ${f.description}` : ''}`,
                }))}
              />
            </Space>
          </Col>
          <Col>
            <Button
              icon={<EyeOutlined />}
              onClick={handlePreview}
              loading={previewing}
              disabled={disabled}
              size="small"
            >
              预览数据
            </Button>
          </Col>
        </Row>
      </Card>

      <Modal
        title="训练数据预览"
        open={previewOpen}
        onCancel={() => setPreviewOpen(false)}
        footer={null}
        width={600}
      >
        {preview && (
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Descriptions size="small" bordered column={2}>
              <Descriptions.Item label="文件名">{preview.file_name}</Descriptions.Item>
              <Descriptions.Item label="轮次">第 {preview.round} 轮</Descriptions.Item>
              <Descriptions.Item label="说明" span={2}>{preview.description}</Descriptions.Item>
              <Descriptions.Item label="战法评分数">{preview.tactics_adjustment_count}</Descriptions.Item>
              <Descriptions.Item label="CPT调整数">{preview.cpt_adjustment_count}</Descriptions.Item>
            </Descriptions>
            <div>
              <Text strong>覆盖环节: </Text>
              {preview.phases_covered.map(p => (
                <Tag key={p} color={phaseColor(p)}>{phaseLabel(p)}</Tag>
              ))}
            </div>
            {Object.keys(preview.sample_adjustments).length > 0 && (
              <Card size="small" title="评分样例 (前3个环节, 各前5条)">
                {Object.entries(preview.sample_adjustments).map(([phase, tactics]) => (
                  <div key={phase} style={{ marginBottom: 8 }}>
                    <Tag color={phaseColor(phase)}>{phaseLabel(phase)}</Tag>
                    <Space size={4} wrap style={{ marginTop: 2 }}>
                      {Object.entries(tactics).map(([name, adj]) => (
                        <Tag key={name} style={{ fontSize: 11 }}>
                          {name}: <Text strong>{adj.scale.toFixed(2)}x</Text>
                        </Tag>
                      ))}
                    </Space>
                  </div>
                ))}
              </Card>
            )}
          </Space>
        )}
      </Modal>
    </>
  )
}

// ============================================================
// SessionManager — Feature B
// ============================================================

function SessionManager({
  scenarioId,
  sessions,
  loadingSessions,
  onReload,
  onLoadSession,
  onDeleteSession,
}: {
  scenarioId: string
  sessions: RLSession[]
  loadingSessions: boolean
  onReload: () => void
  onLoadSession: (id: number) => void
  onDeleteSession: (id: number) => void
}) {
  const [editDrawerOpen, setEditDrawerOpen] = useState(false)
  const [editingSession, setEditingSession] = useState<RLSession | null>(null)
  const [editName, setEditName] = useState('')
  const [editDesc, setEditDesc] = useState('')
  const [editTags, setEditTags] = useState<string[]>([])
  const [saving, setSaving] = useState(false)

  // Compare
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [compareOpen, setCompareOpen] = useState(false)
  const [compareData, setCompareData] = useState<Array<{
    id: number; session_name: string; best_reward: number;
    total_episodes: number; episode_rewards: number[];
    best_chain: Record<string, string> | null; hyperparams: Record<string, unknown>
  }>>([])
  const [comparing, setComparing] = useState(false)

  const handleEdit = (s: RLSession) => {
    setEditingSession(s)
    setEditName(s.session_name || '')
    setEditDesc(s.description || '')
    setEditTags(s.tags || [])
    setEditDrawerOpen(true)
  }

  const handleSaveMeta = async () => {
    if (!editingSession) return
    setSaving(true)
    try {
      await rlApi.updateSessionMeta(editingSession.id, {
        session_name: editName,
        description: editDesc,
        tags: editTags,
      })
      message.success('已保存')
      setEditDrawerOpen(false)
      onReload()
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleToggleBookmark = async (s: RLSession) => {
    try {
      await rlApi.updateSessionMeta(s.id, { is_bookmarked: !s.is_bookmarked })
      onReload()
    } catch {
      message.error('操作失败')
    }
  }

  const handleExport = async (id: number) => {
    try {
      const res = await rlApi.exportSession(id)
      const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `rl_session_${id}.json`
      a.click()
      URL.revokeObjectURL(url)
      message.success('导出成功')
    } catch {
      message.error('导出失败')
    }
  }

  const handleImport = async (file: File) => {
    try {
      const text = await file.text()
      const data = JSON.parse(text)
      await rlApi.importSession(data)
      message.success('导入成功')
      onReload()
    } catch {
      message.error('导入失败 — 请检查文件格式')
    }
    return false
  }

  const handleCompare = async () => {
    if (selectedIds.length < 2) {
      message.warning('请至少选择 2 个会话')
      return
    }
    setComparing(true)
    try {
      const res = await rlApi.compareSessions(selectedIds)
      setCompareData(res.data.sessions ?? [])
      setCompareOpen(true)
    } catch {
      message.error('对比失败')
    } finally {
      setComparing(false)
    }
  }

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {/* Toolbar */}
      <Row justify="space-between" align="middle">
        <Col>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={onReload} loading={loadingSessions} size="small">刷新</Button>
            <Upload
              accept=".json"
              showUploadList={false}
              beforeUpload={handleImport}
            >
              <Button icon={<UploadOutlined />} size="small">导入会话</Button>
            </Upload>
          </Space>
        </Col>
        <Col>
          <Space>
            <Text type="secondary">{selectedIds.length} 个已选</Text>
            <Button
              icon={<SwapOutlined />}
              onClick={handleCompare}
              loading={comparing}
              disabled={selectedIds.length < 2}
              size="small"
            >
              对比所选
            </Button>
          </Space>
        </Col>
      </Row>

      {/* Sessions Table */}
      {sessions.length === 0 ? (
        <Empty description="暂无训练记录" image={Empty.PRESENTED_IMAGE_SIMPLE} />
      ) : (
        <Table
          size="small"
          bordered
          pagination={false}
          rowSelection={{
            selectedRowKeys: selectedIds,
            onChange: keys => setSelectedIds(keys as number[]),
          }}
          rowKey="id"
          dataSource={sessions}
          columns={[
            {
              title: '', width: 36, key: 'bookmark',
              render: (_: unknown, r: RLSession) => (
                <span style={{ cursor: 'pointer' }} onClick={() => handleToggleBookmark(r)}>
                  {r.is_bookmarked
                    ? <StarFilled style={{ color: '#fbbf24' }} />
                    : <StarOutlined style={{ color: '#d9d9d9' }} />}
                </span>
              ),
            },
            {
              title: 'ID', dataIndex: 'id', key: 'id', width: 50,
              render: (v: number) => <Tag>#{v}</Tag>,
            },
            {
              title: '名称', key: 'name', width: 160,
              render: (_: unknown, r: RLSession) => (
                <Text>{r.session_name || <Text type="secondary" italic>未命名</Text>}</Text>
              ),
            },
            { title: '算法', dataIndex: 'algorithm', key: 'algo', width: 90 },
            { title: 'Episodes', dataIndex: 'total_episodes', key: 'ep', width: 80 },
            {
              title: '最优奖励', dataIndex: 'best_reward', key: 'reward', width: 100,
              render: (v: number) => <Text strong style={{ color: '#52c41a' }}>{v.toFixed(4)}</Text>,
            },
            {
              title: '标签', key: 'tags', width: 120,
              render: (_: unknown, r: RLSession) => (
                <Space size={2} wrap>
                  {(r.tags ?? []).map(t => <Tag key={t} style={{ fontSize: 10 }}>{t}</Tag>)}
                </Space>
              ),
            },
            {
              title: '数据源', key: 'ds', width: 100,
              render: (_: unknown, r: RLSession) => (
                <Text type="secondary" style={{ fontSize: 11 }}>
                  {r.data_source_info?.label || '-'}
                </Text>
              ),
            },
            {
              title: '时间', dataIndex: 'created_at', key: 'time', width: 140,
              render: (v: string) => <Text type="secondary" style={{ fontSize: 11 }}>{v}</Text>,
            },
            {
              title: '操作', key: 'ops', width: 200,
              render: (_: unknown, r: RLSession) => (
                <Space size={4}>
                  <Button size="small" icon={<EyeOutlined />} onClick={() => onLoadSession(r.id)}>加载</Button>
                  <Button size="small" icon={<EditOutlined />} onClick={() => handleEdit(r)}>编辑</Button>
                  <Button size="small" icon={<DownloadOutlined />} onClick={() => handleExport(r.id)}>导出</Button>
                  <Button size="small" icon={<DeleteOutlined />} danger onClick={() => onDeleteSession(r.id)}>删除</Button>
                </Space>
              ),
            },
          ]}
        />
      )}

      {/* Edit Drawer */}
      <Drawer
        title={`编辑会话 #${editingSession?.id}`}
        open={editDrawerOpen}
        onClose={() => setEditDrawerOpen(false)}
        width={400}
        extra={
          <Button type="primary" icon={<SaveOutlined />} onClick={handleSaveMeta} loading={saving}>
            保存
          </Button>
        }
      >
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <div>
            <Text strong>会话名称</Text>
            <Input
              value={editName}
              onChange={e => setEditName(e.target.value)}
              placeholder="输入名称..."
              style={{ marginTop: 4 }}
            />
          </div>
          <div>
            <Text strong>描述</Text>
            <TextArea
              value={editDesc}
              onChange={e => setEditDesc(e.target.value)}
              placeholder="训练目的、实验说明..."
              rows={4}
              style={{ marginTop: 4 }}
            />
          </div>
          <div>
            <Text strong>标签</Text>
            <Select
              mode="tags"
              style={{ width: '100%', marginTop: 4 }}
              value={editTags}
              onChange={setEditTags}
              placeholder="输入标签后回车..."
            />
          </div>
          {editingSession && (
            <Descriptions size="small" bordered column={1} title="超参数 (只读)">
              {Object.entries(editingSession.hyperparams).map(([k, v]) => (
                <Descriptions.Item key={k} label={k}>
                  {String(v)}
                </Descriptions.Item>
              ))}
            </Descriptions>
          )}
        </Space>
      </Drawer>

      {/* Compare Modal */}
      <Modal
        title="多会话对比"
        open={compareOpen}
        onCancel={() => setCompareOpen(false)}
        footer={null}
        width={720}
      >
        {compareData.length > 0 && (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <LearningCurve
              rewards={[]}
              multiSeries={compareData.map((s, i) => ({
                name: s.session_name || `#${s.id}`,
                rewards: s.episode_rewards,
                color: SERIES_COLORS[i % SERIES_COLORS.length],
              }))}
            />
            <Table
              size="small"
              bordered
              pagination={false}
              dataSource={compareData.map(s => ({ key: s.id, ...s }))}
              columns={[
                { title: 'ID', dataIndex: 'id', key: 'id', width: 50, render: (v: number) => `#${v}` },
                { title: '名称', dataIndex: 'session_name', key: 'name', width: 120 },
                { title: 'Episodes', dataIndex: 'total_episodes', key: 'ep', width: 80 },
                {
                  title: '最优奖励', dataIndex: 'best_reward', key: 'reward', width: 100,
                  render: (v: number) => <Text strong style={{ color: '#52c41a' }}>{v.toFixed(4)}</Text>,
                },
                {
                  title: '最优链', key: 'chain',
                  render: (_: unknown, r: { best_chain: Record<string, string> | null }) =>
                    r.best_chain ? renderChain(r.best_chain) : <Text type="secondary">-</Text>,
                },
              ]}
            />
          </Space>
        )}
      </Modal>
    </Space>
  )
}

// ============================================================
// AlgorithmCodeEditor — Feature C
// ============================================================

function AlgorithmCodeEditor() {
  const [code, setCode] = useState('')
  const [originalCode, setOriginalCode] = useState('')
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [sections, setSections] = useState<CodeSection[]>([])
  const [syntaxError, setSyntaxError] = useState<{ error: string; line: number | null } | null>(null)
  const [cursorLine, setCursorLine] = useState(1)

  const codeRef = useRef<HTMLTextAreaElement>(null)
  const gutterRef = useRef<HTMLDivElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  const handleScroll = useCallback(() => {
    if (gutterRef.current && containerRef.current) {
      gutterRef.current.style.transform = `translateY(-${containerRef.current.scrollTop}px)`
    }
  }, [])

  const loadCode = useCallback(async () => {
    setLoading(true)
    setSyntaxError(null)
    try {
      const res = await rlApi.readCode()
      setCode(res.data.content)
      setOriginalCode(res.data.content)
      setSections(res.data.sections ?? [])
    } catch {
      message.error('加载代码失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadCode() }, [loadCode])

  const handleSave = useCallback(async () => {
    setSaving(true)
    setSyntaxError(null)
    try {
      const res = await rlApi.writeCode(code)
      if (res.data.success) {
        setOriginalCode(code)
        message.success('保存成功')
      } else {
        setSyntaxError({ error: res.data.error, line: res.data.line ?? null })
        message.error(`语法错误: ${res.data.error}`)
      }
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }, [code])

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault()
        if (code !== originalCode) handleSave()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [code, originalCode, handleSave])

  const isModified = code !== originalCode
  const lines = useMemo(() => code.split('\n'), [code])

  const handleCodeClick = useCallback(() => {
    if (!codeRef.current) return
    const pos = codeRef.current.selectionStart
    setCursorLine(code.slice(0, pos).split('\n').length)
  }, [code])

  const handleCodeChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setCode(e.target.value)
    setSyntaxError(null)
    const pos = e.target.selectionStart
    setCursorLine(e.target.value.slice(0, pos).split('\n').length)
  }, [])

  const scrollToLine = (lineNum: number) => {
    if (!containerRef.current || !codeRef.current) return
    const lineHeight = 20
    containerRef.current.scrollTop = (lineNum - 1) * lineHeight
    setCursorLine(lineNum)
  }

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="small">
      {/* Toolbar */}
      <Card size="small">
        <Row justify="space-between" align="middle">
          <Col>
            <Space>
              <Text strong>代码段跳转:</Text>
              <Select
                style={{ width: 300 }}
                placeholder="选择代码段..."
                onChange={(v: string) => {
                  const sec = sections.find(s => s.func_name === v)
                  if (sec) scrollToLine(sec.start_line)
                }}
                options={sections.map(s => ({
                  value: s.func_name,
                  label: `${s.name} (L${s.start_line}-${s.end_line})`,
                }))}
              />
            </Space>
          </Col>
          <Col>
            <Space>
              {isModified && <Badge status="warning" text="已修改" />}
              <Button icon={<ReloadOutlined />} onClick={loadCode} size="small" disabled={loading}>
                重新加载
              </Button>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                onClick={handleSave}
                loading={saving}
                disabled={!isModified}
                size="small"
              >
                保存 (Ctrl+S)
              </Button>
            </Space>
          </Col>
        </Row>
      </Card>

      {syntaxError && (
        <Alert
          type="error"
          showIcon
          closable
          message={`语法错误${syntaxError.line ? ` (第 ${syntaxError.line} 行)` : ''}`}
          description={syntaxError.error}
          onClose={() => setSyntaxError(null)}
        />
      )}

      {/* Code Editor */}
      <div style={{ position: 'relative', border: '1px solid #d9d9d9', borderRadius: 6, overflow: 'hidden' }}>
        {loading && (
          <div style={{
            position: 'absolute', inset: 0, zIndex: 10,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: 'rgba(255,255,255,0.8)',
          }}>
            加载中...
          </div>
        )}
        <div
          ref={containerRef}
          onScroll={handleScroll}
          style={{
            display: 'flex',
            height: 600,
            overflow: 'auto',
            position: 'relative',
            background: '#fafafa',
          }}
        >
          {/* Gutter */}
          <div
            ref={gutterRef}
            style={{
              position: 'sticky',
              left: 0,
              zIndex: 2,
              minWidth: 50,
              background: '#f5f5f5',
              borderRight: '1px solid #e8e8e8',
              padding: '8px 0',
              userSelect: 'none',
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            {lines.map((_, i) => (
              <span
                key={i}
                style={{
                  display: 'block',
                  padding: '0 8px 0 4px',
                  fontSize: 12,
                  fontFamily: 'Consolas, Monaco, monospace',
                  lineHeight: '20px',
                  textAlign: 'right',
                  color: cursorLine === i + 1 ? '#1677ff' : (syntaxError?.line === i + 1 ? '#ff4d4f' : '#999'),
                  background: syntaxError?.line === i + 1 ? '#fff1f0' : (cursorLine === i + 1 ? '#e6f4ff' : 'transparent'),
                }}
              >
                {i + 1}
              </span>
            ))}
          </div>
          {/* Textarea */}
          <textarea
            ref={codeRef}
            value={code}
            onChange={handleCodeChange}
            onClick={handleCodeClick}
            onKeyUp={handleCodeClick}
            spellCheck={false}
            wrap="off"
            style={{
              flex: 1,
              border: 'none',
              outline: 'none',
              resize: 'none',
              padding: '8px 12px',
              fontSize: 12,
              fontFamily: 'Consolas, Monaco, monospace',
              lineHeight: '20px',
              background: 'transparent',
              minHeight: '100%',
              tabSize: 4,
            }}
          />
        </div>
        {/* Status Bar */}
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          padding: '2px 12px',
          background: '#f0f0f0',
          borderTop: '1px solid #e8e8e8',
          fontSize: 11,
          color: '#666',
        }}>
          <Space size={16}>
            <span>行 {cursorLine}</span>
            <span>共 {lines.length} 行</span>
            {isModified && <span style={{ color: '#fa8c16' }}>已修改</span>}
          </Space>
          <Space size={16}>
            <span>Python</span>
            <span>UTF-8</span>
            <span>reinforcement_learning.py</span>
          </Space>
        </div>
      </div>

      <Alert
        type="info"
        showIcon
        message="代码编辑说明"
        description="修改此文件将直接影响 RL 训练逻辑。保存前会自动进行 Python 语法检查。修改后需要重新执行训练才能生效。"
      />
    </Space>
  )
}

// ============================================================
// Main Component
// ============================================================

interface Props {
  scenarioId: string
}

const ReinforcementLearningPanel: React.FC<Props> = ({ scenarioId }) => {
  // Sub tab
  const [activeSubTab, setActiveSubTab] = useState('config')

  // Training data source
  const [source, setSource] = useState('seminar')
  const [fileName, setFileName] = useState<string | null>(null)

  // Training config
  const [numEpisodes, setNumEpisodes] = useState(500)
  const [learningRate, setLearningRate] = useState(0.1)
  const [discountFactor, setDiscountFactor] = useState(0.95)
  const [epsilonStart, setEpsilonStart] = useState(1.0)
  const [epsilonEnd, setEpsilonEnd] = useState(0.05)

  // SSE training state
  const [training, setTraining] = useState(false)
  const [trainResult, setTrainResult] = useState<TrainResult | null>(null)
  const [liveRewards, setLiveRewards] = useState<number[]>([])
  const [liveProgress, setLiveProgress] = useState<EpisodeEvent | null>(null)
  const [statusMessage, setStatusMessage] = useState('')
  const [provenance, setProvenance] = useState<ProvenanceData | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  // Sessions
  const [sessions, setSessions] = useState<RLSession[]>([])
  const [loadingSessions, setLoadingSessions] = useState(false)

  // Comparison
  const [comparing, setComparing] = useState(false)
  const [comparison, setComparison] = useState<CompareResult | null>(null)

  // Continue training
  const [continuing, setContinuing] = useState(false)
  const [additionalEpisodes, setAdditionalEpisodes] = useState(200)

  // Load sessions
  const loadSessions = useCallback(async () => {
    setLoadingSessions(true)
    try {
      const res = await rlApi.sessions(scenarioId)
      setSessions(res.data)
    } catch {
      // ignore
    } finally {
      setLoadingSessions(false)
    }
  }, [scenarioId])

  useEffect(() => {
    loadSessions()
  }, [loadSessions])

  useEffect(() => {
    return () => { abortRef.current?.abort() }
  }, [])

  // SSE Streaming Train
  const handleTrainStream = useCallback(async () => {
    setTraining(true)
    setTrainResult(null)
    setComparison(null)
    setLiveRewards([])
    setLiveProgress(null)
    setProvenance(null)
    setStatusMessage('正在连接...')

    const abort = new AbortController()
    abortRef.current = abort

    const body = JSON.stringify({
      scenario_id: scenarioId,
      source,
      file_name: fileName ?? undefined,
      num_episodes: numEpisodes,
      learning_rate: learningRate,
      discount_factor: discountFactor,
      epsilon_start: epsilonStart,
      epsilon_end: epsilonEnd,
      epsilon_decay: 0.995,
    })

    try {
      const resp = await fetch(rlApi.trainStreamUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        signal: abort.signal,
      })

      if (!resp.ok || !resp.body) {
        throw new Error(`HTTP ${resp.status}`)
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      const collectedRewards: number[] = []

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const jsonStr = line.slice(6).trim()
          if (!jsonStr) continue

          try {
            const evt = JSON.parse(jsonStr)

            switch (evt.type) {
              case 'status':
                setStatusMessage(evt.message)
                break

              case 'provenance':
                setProvenance(evt.data)
                break

              case 'episode': {
                const ep = evt as EpisodeEvent & { type: string }
                collectedRewards.push(ep.reward)
                setLiveRewards([...collectedRewards])
                setLiveProgress(ep)
                setStatusMessage(`训练中: ${ep.episode}/${ep.total} (ε=${ep.epsilon})`)
                break
              }

              case 'complete':
                setTrainResult({
                  session_id: evt.session_id,
                  total_episodes: evt.total_episodes,
                  best_chain: evt.best_chain,
                  best_reward: evt.best_reward,
                  convergence_episode: 0,
                  episode_rewards: collectedRewards,
                  q_table: evt.q_table,
                  provenance: evt.provenance,
                })
                if (evt.provenance) setProvenance(evt.provenance)
                setStatusMessage('')
                setActiveSubTab('result')
                message.success(
                  `训练完成 — ${evt.total_episodes} episodes, 最优奖励: ${evt.best_reward.toFixed(4)}`
                )
                loadSessions()
                break

              case 'error':
                message.error(evt.message)
                setStatusMessage('')
                break
            }
          } catch {
            // ignore malformed JSON
          }
        }
      }
    } catch (err: unknown) {
      if ((err as Error).name !== 'AbortError') {
        const msg = err instanceof Error ? err.message : '训练失败'
        message.error(msg)
      }
    } finally {
      setTraining(false)
      abortRef.current = null
    }
  }, [scenarioId, source, fileName, numEpisodes, learningRate, discountFactor, epsilonStart, epsilonEnd, loadSessions])

  const handleStopTrain = useCallback(() => {
    abortRef.current?.abort()
    setTraining(false)
    setStatusMessage('已停止')
  }, [])

  const handleContinue = async () => {
    if (!trainResult) return
    setContinuing(true)
    try {
      const res = await rlApi.continueTrain({
        session_id: trainResult.session_id,
        additional_episodes: additionalEpisodes,
      })
      setTrainResult({ ...res.data, provenance: trainResult.provenance })
      setLiveRewards(res.data.episode_rewards)
      message.success(`追加训练完成 — 总计 ${res.data.total_episodes} episodes`)
      loadSessions()
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '继续训练失败'
      message.error(msg)
    } finally {
      setContinuing(false)
    }
  }

  const handleCompare = async () => {
    if (!trainResult) return
    setComparing(true)
    try {
      const res = await rlApi.compare(trainResult.session_id)
      setComparison(res.data)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '对比失败'
      message.error(msg)
    } finally {
      setComparing(false)
    }
  }

  const handleLoadSession = async (sessionId: number) => {
    try {
      const res = await rlApi.session(sessionId)
      const s = res.data
      setTrainResult({
        session_id: s.id,
        total_episodes: s.total_episodes,
        best_chain: s.best_chain,
        best_reward: s.best_reward,
        convergence_episode: 0,
        episode_rewards: s.episode_rewards,
        q_table: s.q_table,
      })
      setLiveRewards(s.episode_rewards)
      setProvenance(null)
      setComparison(null)
      setActiveSubTab('result')
      message.success('已加载训练会话')
    } catch {
      message.error('加载失败')
    }
  }

  const handleDeleteSession = (sessionId: number) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除训练会话 #${sessionId} 吗？`,
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await rlApi.deleteSession(sessionId)
          message.success('已删除')
          loadSessions()
          if (trainResult?.session_id === sessionId) {
            setTrainResult(null)
            setComparison(null)
          }
        } catch {
          message.error('删除失败')
        }
      },
    })
  }

  const getPhases = (): string[] => {
    const qt = trainResult?.q_table
    if (!qt) return []
    const indices = new Set<number>()
    for (const key of Object.keys(qt)) {
      const idx = parseInt(key.split(':')[0], 10)
      if (!isNaN(idx)) indices.add(idx)
    }
    const PHASE_ORDER = ['discover', 'locate', 'track', 'aim', 'engage_attack', 'engage_defend', 'assess']
    const sorted = [...indices].sort((a, b) => a - b)
    return sorted.map(i => PHASE_ORDER[i]).filter(Boolean)
  }

  const displayRewards = training ? liveRewards : (trainResult?.episode_rewards ?? [])

  // ==========================================
  // Tab: 训练配置与执行
  // ==========================================
  const renderConfigTab = () => (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {/* Data Source Selection */}
      <DataSourceSelector
        source={source}
        setSource={setSource}
        fileName={fileName}
        setFileName={setFileName}
        disabled={training}
      />

      {/* Hyperparameters */}
      <Card size="small" title={<><SettingOutlined /> 超参数配置</>}>
        <Space direction="vertical" style={{ width: '100%' }} size="small">
          <Row gutter={16} align="middle">
            <Col>
              <Space size="small">
                <Tooltip title="每轮生成一条完整杀伤链并更新 Q 表。轮数越多收敛越充分，但训练时间更长。建议 300~2000。">
                  <Text style={{ cursor: 'help', borderBottom: '1px dashed #8a95a8' }}>训练轮数:</Text>
                </Tooltip>
                <InputNumber min={50} max={5000} step={100} value={numEpisodes} onChange={v => v && setNumEpisodes(v)} size="small" disabled={training} />
              </Space>
            </Col>
            <Col>
              <Space size="small">
                <Tooltip title="Q 值更新步长。控制每次经验对 Q 值的修正幅度。越大学得越快但可能震荡不稳定，越小收敛更平滑但更慢。建议 0.05~0.3。">
                  <Text style={{ cursor: 'help', borderBottom: '1px dashed #8a95a8' }}>学习率 α:</Text>
                </Tooltip>
                <InputNumber min={0.01} max={1.0} step={0.01} value={learningRate} onChange={v => v && setLearningRate(v)} size="small" disabled={training} />
              </Space>
            </Col>
            <Col>
              <Space size="small">
                <Tooltip title="Monte Carlo 反向更新时对未来奖励的折扣系数。0.95 表示前端环节仍重视后续环节结果；越低则越偏重当前环节的直接收益。建议 0.9~0.99。">
                  <Text style={{ cursor: 'help', borderBottom: '1px dashed #8a95a8' }}>折扣因子 γ:</Text>
                </Tooltip>
                <InputNumber min={0.5} max={0.99} step={0.01} value={discountFactor} onChange={v => v && setDiscountFactor(v)} size="small" disabled={training} />
              </Space>
            </Col>
            <Col>
              <Space size="small">
                <Tooltip title="ε-greedy 策略的初始探索率。1.0 = 训练开始时 100% 随机选择战法（纯探索），随后按 ×0.995 逐轮衰减至 ε 终止值。">
                  <Text style={{ cursor: 'help', borderBottom: '1px dashed #8a95a8' }}>ε 起始:</Text>
                </Tooltip>
                <InputNumber min={0.1} max={1.0} step={0.1} value={epsilonStart} onChange={v => v && setEpsilonStart(v)} size="small" disabled={training} />
              </Space>
            </Col>
            <Col>
              <Space size="small">
                <Tooltip title="ε 衰减到此值后不再下降，保留最低随机探索比例，防止陷入局部最优。0.05 = 训练后期仍有 5% 概率随机尝试非最优战法。">
                  <Text style={{ cursor: 'help', borderBottom: '1px dashed #8a95a8' }}>ε 终止:</Text>
                </Tooltip>
                <InputNumber min={0.01} max={0.5} step={0.01} value={epsilonEnd} onChange={v => v && setEpsilonEnd(v)} size="small" disabled={training} />
              </Space>
            </Col>
          </Row>
          <Row>
            <Col>
              <Space>
                <Button
                  type="primary"
                  icon={<PlayCircleOutlined />}
                  loading={training}
                  onClick={handleTrainStream}
                  disabled={training}
                >
                  {training ? '训练中...' : '开始训练 (实时)'}
                </Button>
                {training && (
                  <Button danger onClick={handleStopTrain}>
                    停止训练
                  </Button>
                )}
              </Space>
            </Col>
          </Row>

          {training && liveProgress && (
            <div>
              <Progress
                percent={Math.round((liveProgress.episode / liveProgress.total) * 100)}
                status="active"
                format={() => `${liveProgress.episode}/${liveProgress.total}`}
              />
              <Space>
                <Text type="secondary">{statusMessage}</Text>
                <Text>当前奖励: <Text strong>{liveProgress.reward.toFixed(4)}</Text></Text>
                <Text>最优: <Text strong style={{ color: '#52c41a' }}>{liveProgress.best_reward.toFixed(4)}</Text></Text>
              </Space>
            </div>
          )}
          {training && !liveProgress && statusMessage && (
            <Alert type="info" icon={<InfoCircleOutlined />} showIcon message={statusMessage} />
          )}
        </Space>
      </Card>

      {/* Live Learning Curve during training */}
      {training && displayRewards.length > 0 && (
        <Card size="small" title={<Space><LineChartOutlined /><Badge status="processing" /> 实时学习曲线</Space>}>
          <LearningCurve rewards={displayRewards} isLive />
        </Card>
      )}

      <Alert
        type="info"
        showIcon
        message="Q-learning 强化学习 (SSE 实时推送)"
        description={
          <>
            基于专家评分作为奖励信号，通过 ε-greedy 探索策略学习最优杀伤链。
            训练过程逐 episode 实时推送，可观察学习曲线的实时变化。
            <br />
            <Text type="secondary">
              状态 = (环节, 上一战法)，动作 = 当前环节选择的战法，
              奖励 = 链得分 × 专家评分加成 × CPT调整加成
            </Text>
          </>
        }
      />
    </Space>
  )

  // ==========================================
  // Tab: 训练结果
  // ==========================================
  const renderResultTab = () => (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {/* Learning Curve (final) */}
      {displayRewards.length > 0 && !training && (
        <Card size="small" title={<Space><LineChartOutlined /> 学习曲线 (绿色=移动平均)</Space>}>
          <LearningCurve rewards={displayRewards} />
        </Card>
      )}

      {/* Data Provenance */}
      {provenance && <DataProvenancePanel provenance={provenance} />}

      {/* Training Result */}
      {trainResult && !training && (
        <Card
          size="small"
          title={<><TrophyOutlined /> 训练结果 — 会话 #{trainResult.session_id}</>}
          extra={
            <Space>
              <InputNumber
                min={50} max={2000} step={50}
                value={additionalEpisodes}
                onChange={v => v && setAdditionalEpisodes(v)}
                size="small"
                style={{ width: 80 }}
              />
              <Button icon={<ReloadOutlined />} onClick={handleContinue} loading={continuing} size="small">
                继续训练
              </Button>
              <Button icon={<EyeOutlined />} onClick={handleCompare} loading={comparing} size="small">
                策略对比
              </Button>
            </Space>
          }
        >
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Row gutter={24}>
              <Col>
                <Statistic title="最优奖励" value={trainResult.best_reward} precision={4} valueStyle={{ color: '#52c41a' }} />
              </Col>
              <Col>
                <Statistic title="总训练轮数" value={trainResult.total_episodes} />
              </Col>
            </Row>
            <div>
              <Text strong><TrophyOutlined style={{ color: '#fbbf24' }} /> RL 最优杀伤链:</Text>
              <div style={{ marginTop: 4 }}>
                {renderChain(trainResult.best_chain)}
              </div>
            </div>
            {trainResult.q_table && Object.keys(trainResult.q_table).length > 0 && (
              <div>
                <Text strong>Q 值热力图:</Text>
                <div style={{ marginTop: 4 }}>
                  <QValueHeatmap
                    qTable={trainResult.q_table}
                    phases={getPhases()}
                    bestChain={trainResult.best_chain}
                  />
                </div>
              </div>
            )}
          </Space>
        </Card>
      )}

      {!trainResult && !training && (
        <Empty description="请先在「训练配置」Tab 中执行训练，或在「参数管理」Tab 中加载已有会话" />
      )}

      {/* Comparison */}
      {comparison && (
        <Card size="small" title={<><ThunderboltOutlined /> 策略对比 — Viterbi vs RL vs 贝叶斯推断</>}>
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            {comparison.divergences.length > 0 && (
              <Alert
                type="warning" showIcon
                message={`${comparison.divergences.length} 个环节存在策略分歧`}
                description={comparison.divergences.map(phaseLabel).join('、')}
              />
            )}
            <Table
              size="small" bordered pagination={false}
              dataSource={[
                { key: 'viterbi' as const, method: 'Viterbi DP (博弈论)', chain: comparison.viterbi_chain, color: 'blue' as const },
                { key: 'rl' as const, method: 'Q-learning (强化学习)', chain: comparison.rl_chain, color: 'green' as const },
                { key: 'bayesian' as const, method: '贝叶斯推断', chain: comparison.bayesian_chain, color: 'gold' as const },
              ]}
              columns={[
                {
                  title: '方法', dataIndex: 'method', key: 'method', width: 180,
                  render: (v: string, r) => <Tag color={r.color}>{v}</Tag>,
                },
                {
                  title: '最优杀伤链', key: 'chain',
                  render: (_: unknown, r) =>
                    r.chain ? renderChain(r.chain.path, r.chain.probability, r.color) : <Text type="secondary">无数据</Text>,
                },
                {
                  title: '得分', key: 'score', width: 120,
                  render: (_: unknown, r) =>
                    r.chain ? <Text strong>{r.chain.probability.toFixed(6)}</Text> : '-',
                },
              ]}
            />
            <div>
              <Text strong>各环节选择对比:</Text>
              <Table
                size="small" bordered pagination={false}
                dataSource={comparison.phases.map(phase => ({
                  key: phase, phase,
                  viterbi: comparison.viterbi_chain?.path?.[phase] ?? '-',
                  rl: comparison.rl_chain?.path?.[phase] ?? '-',
                  bayesian: comparison.bayesian_chain?.path?.[phase] ?? '-',
                  divergent: comparison.divergences.includes(phase),
                }))}
                columns={[
                  {
                    title: '环节', dataIndex: 'phase', key: 'phase', width: 80,
                    render: (v: string) => <Tag color={phaseColor(v)}>{phaseLabel(v)}</Tag>,
                  },
                  {
                    title: 'Viterbi', dataIndex: 'viterbi', key: 'viterbi',
                    render: (v: string, r: { divergent: boolean }) => (
                      <Text style={{ background: r.divergent ? '#fff7e6' : undefined, padding: '0 4px' }}>{v}</Text>
                    ),
                  },
                  {
                    title: 'Q-learning', dataIndex: 'rl', key: 'rl',
                    render: (v: string, r: { divergent: boolean }) => (
                      <Text style={{ background: r.divergent ? '#f6ffed' : undefined, padding: '0 4px' }}>{v}</Text>
                    ),
                  },
                  {
                    title: '贝叶斯推断', dataIndex: 'bayesian', key: 'bayesian',
                    render: (v: string, r: { divergent: boolean }) => (
                      <Text style={{ background: r.divergent ? '#fffbe6' : undefined, padding: '0 4px' }}>{v}</Text>
                    ),
                  },
                ]}
              />
            </div>
          </Space>
        </Card>
      )}
    </Space>
  )

  // ==========================================
  // Render
  // ==========================================
  return (
    <Tabs
      activeKey={activeSubTab}
      onChange={setActiveSubTab}
      type="card"
      items={[
        {
          key: 'config',
          label: <><SettingOutlined /> 训练配置</>,
          children: renderConfigTab(),
        },
        {
          key: 'params',
          label: <><HistoryOutlined /> 参数管理 {sessions.length > 0 && <Badge count={sessions.length} size="small" style={{ marginLeft: 4 }} />}</>,
          children: (
            <SessionManager
              scenarioId={scenarioId}
              sessions={sessions}
              loadingSessions={loadingSessions}
              onReload={loadSessions}
              onLoadSession={handleLoadSession}
              onDeleteSession={handleDeleteSession}
            />
          ),
        },
        {
          key: 'code',
          label: <><CodeOutlined /> 算法架构</>,
          children: <AlgorithmCodeEditor />,
        },
        {
          key: 'result',
          label: <><ExperimentOutlined /> 训练结果 {trainResult && <Badge status="success" />}</>,
          children: renderResultTab(),
        },
      ]}
    />
  )
}

export default ReinforcementLearningPanel
