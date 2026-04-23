import React, { useState, useCallback, useEffect } from 'react'
import {
  Card, Button, Select, Space, Typography, Row, Col,
  Alert, Table, Tag, Collapse, InputNumber, Steps,
  Divider, Tooltip, Badge, Checkbox, Modal, Statistic,
  message, Empty, Spin, Radio,
} from 'antd'
import {
  CloudDownloadOutlined, SyncOutlined, SaveOutlined,
  DatabaseOutlined, ExperimentOutlined, CheckCircleOutlined,
  ArrowRightOutlined, InfoCircleOutlined, FunctionOutlined,
  ThunderboltOutlined, HistoryOutlined, TrophyOutlined,
  EyeOutlined, PlayCircleOutlined, RollbackOutlined,
  CaretUpOutlined, CaretDownOutlined,
  BarChartOutlined, FileTextOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { bayesianLearningApi } from '@/services/api'
import { KILL_CHAIN_PHASES } from '@/types/killchain'
import BayesianWorkflowDiagram from './BayesianWorkflowDiagram'

const { Text } = Typography

// ============================================================
// Step badge config — 与圆形工作流图 1-6 编号对应
// ============================================================

interface StepBadgeConfig {
  number: number
  label: string
  accent: string
  darkFill: string
}

/** 逻辑步骤 0-5 → 圆形图编号 1-6 */
const STEP_BADGE: Record<number, StepBadgeConfig> = {
  0: { number: 1, label: '选择数据源',  accent: '#5EB5CC', darkFill: '#164e63' },
  1: { number: 2, label: '加载后验',    accent: '#a78bfa', darkFill: '#3b1764' },
  2: { number: 3, label: '贝叶斯更新',  accent: '#fb923c', darkFill: '#7c2d12' },
  3: { number: 4, label: '计算指标',    accent: '#22d3ee', darkFill: '#164e63' },
  4: { number: 5, label: '保存版本',    accent: '#4ade80', darkFill: '#14532d' },
  5: { number: 6, label: '记录结果',    accent: '#f472b6', darkFill: '#831843' },
}

/** 生成带编号的 Card 标题 */
const stepTitle = (logicalStep: number, icon: React.ReactNode, suffix?: string) => {
  const cfg = STEP_BADGE[logicalStep]
  return (
    <Space size={8}>
      <span
        style={{
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
          width: 22, height: 22, borderRadius: '50%',
          background: cfg.darkFill, border: `1.5px solid ${cfg.accent}`,
          color: cfg.accent, fontSize: 12, fontWeight: 700, lineHeight: 1,
        }}
      >
        {cfg.number}
      </span>
      {icon}
      <span>{cfg.label}{suffix ? ` — ${suffix}` : ''}</span>
    </Space>
  )
}

/** 当前步骤高亮的 Card 样式 */
const activeCardStyle = (logicalStep: number, currentStep: number): React.CSSProperties => {
  if (logicalStep === currentStep) {
    // 当前活跃步骤 — 强高亮
    const cfg = STEP_BADGE[logicalStep]
    return {
      border: `1.5px solid ${cfg.accent}`,
      boxShadow: `0 0 12px ${cfg.accent}33, inset 0 0 8px ${cfg.accent}11`,
    }
  }
  if (logicalStep < currentStep) {
    // 已完成步骤 — 淡绿色边框
    return {
      border: '1.5px solid #4ade8044',
      opacity: 0.85,
    }
  }
  // 未到达步骤 — 默认
  return {}
}

// ============================================================
// Types
// ============================================================

interface DataSource {
  key: string
  label: string
  exists: boolean
  file_count: number
  files: Array<{
    file_name: string
    description: string
    round: number
    timestamp: string
  }>
}

interface TacticsChange {
  phase: string
  tactic: string
  old_payoff: number
  new_payoff: number
  scale: number
  change: number
  note: string
}

interface CptChange {
  edge: string
  association: string
  old_value: number
  new_value: number
  change: number
}

interface InferenceStep {
  tactic?: string
  association?: string
  prior: number
  posterior: number
  inferred: number
  change: number
  formula: string
}

interface KillChain {
  path: Record<string, string>
  probability: number
}

interface VersionChange {
  phase?: string
  edge?: string
  name: string
  old_version: number
  new_version: number
}

interface HistoryRound {
  round_number: number
  data_source: string
  data_file: string
  learning_rate: number
  prior_best_chain: KillChain | null
  posterior_best_chain: KillChain | null
  inferred_best_chain: KillChain | null
  inference_result: {
    node_steps: Array<{ phase: string; steps: InferenceStep[] }>
    edge_steps: Array<{ edge: string; steps: InferenceStep[] }>
  }
  tactics_versions: VersionChange[]
  cpt_versions: VersionChange[]
  created_at: string
}

interface Props {
  scenarioId: string
  onNetworkUpdated?: () => void
}

// ============================================================
// Helpers
// ============================================================

const phaseLabel = (key: string) =>
  KILL_CHAIN_PHASES.find(p => p.key === key)?.label ?? key
const phaseColor = (key: string) =>
  KILL_CHAIN_PHASES.find(p => p.key === key)?.color ?? '#8a95a8'

const SOURCE_LABELS: Record<string, string> = {
  simulator: '仿真器数据',
  seminar: '综合集成研讨厅',
}

const renderChain = (chain: KillChain | null, label: string, color: string) => {
  if (!chain) return <Text type="secondary">无</Text>
  return (
    <Space size={4} wrap>
      <Tag color={color} style={{ fontWeight: 600 }}>{label}</Tag>
      {Object.entries(chain.path).map(([phase, tactic], i) => (
        <React.Fragment key={phase}>
          {i > 0 && <ArrowRightOutlined style={{ color: '#8a95a8', fontSize: 10 }} />}
          <Tag color={phaseColor(phase)} style={{ fontSize: 11 }}>
            {phaseLabel(phase)}: {tactic}
          </Tag>
        </React.Fragment>
      ))}
      <Text strong style={{ color, fontSize: 12 }}>
        得分: {chain.probability.toFixed(6)}
      </Text>
    </Space>
  )
}

// ============================================================
// Component
// ============================================================

const BayesianLearningPanel: React.FC<Props> = ({ scenarioId, onNetworkUpdated }) => {
  const [dataSources, setDataSources] = useState<DataSource[]>([])
  const [selectedSource, setSelectedSource] = useState<string>('')
  const [selectedFile, setSelectedFile] = useState<string>('')
  const [learningRate, setLearningRate] = useState(0.3)
  const [evidenceStrength, setEvidenceStrength] = useState(0.15)
  const [inferenceMode, setInferenceMode] = useState<'linear' | 'bayesian'>('linear')

  const [loadingSources, setLoadingSources] = useState(false)
  const [previewing, setPreviewing] = useState(false)
  const [computing, setComputing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [loadingHistory, setLoadingHistory] = useState(false)

  // Preview data
  const [previewData, setPreviewData] = useState<{
    tactics_changes: TacticsChange[]
    cpt_changes: CptChange[]
    description: string
    file_name: string
  } | null>(null)

  // Inference result (read-only, no DB writes)
  const [inferenceResult, setInferenceResult] = useState<{
    prior_best_chain: KillChain | null
    inferred_best_chain: KillChain | null
    inference: {
      node_steps: Array<{ phase: string; steps: InferenceStep[] }>
      edge_steps: Array<{ edge: string; steps: InferenceStep[] }>
    }
  } | null>(null)

  // Save options & result
  const [saveTactics, setSaveTactics] = useState(true)
  const [saveCpt, setSaveCpt] = useState(true)
  const [saveResult, setSaveResult] = useState<{
    round_number: number
    update_results: {
      tactics_updated: VersionChange[]
      cpt_updated: VersionChange[]
    }
    posterior_best_chain: KillChain | null
  } | null>(null)
  const [saveSkipped, setSaveSkipped] = useState(false)

  // History
  const [history, setHistory] = useState<HistoryRound[]>([])

  const [currentStep, setCurrentStep] = useState(0)
  // null = show all panels up to currentStep; number = only show that step's panel
  const [focusedStep, setFocusedStep] = useState<number | null>(null)

  const resetWorkflow = () => {
    setPreviewData(null)
    setInferenceResult(null)
    setSaveResult(null)
    setSaveSkipped(false)
    setCurrentStep(0)
    setFocusedStep(null)
  }

  // Load sources
  const loadSources = useCallback(async () => {
    setLoadingSources(true)
    try {
      const res = await bayesianLearningApi.sources()
      setDataSources(res.data.sources ?? [])
    } catch {
      message.error('加载数据源列表失败')
    } finally {
      setLoadingSources(false)
    }
  }, [])

  // Load history
  const loadHistory = useCallback(async () => {
    if (!scenarioId) return
    setLoadingHistory(true)
    try {
      const res = await bayesianLearningApi.history(scenarioId)
      setHistory(res.data.rounds ?? [])
    } catch {
      // silently fail
    } finally {
      setLoadingHistory(false)
    }
  }, [scenarioId])

  useEffect(() => { loadSources(); loadHistory() }, [loadSources, loadHistory])

  useEffect(() => { resetWorkflow() }, [scenarioId])

  const selectedSourceObj = dataSources.find(s => s.key === selectedSource)

  // Step 1: Preview changes
  const handlePreview = async () => {
    if (!selectedSource) { message.warning('请选择数据源'); return }
    setPreviewing(true)
    try {
      const res = await bayesianLearningApi.importPreview({
        source: selectedSource,
        file_name: selectedFile || undefined,
      })
      setPreviewData(res.data)
      setCurrentStep(1)
      message.success(`预览完成: ${res.data.tactics_count} 项战法变化, ${res.data.cpt_count} 项CPT变化`)
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : '预览失败')
    } finally {
      setPreviewing(false)
    }
  }

  // Step 2: Compute inference (read-only, no DB writes)
  const handleComputeInference = async () => {
    if (!scenarioId || !selectedSource) return
    setComputing(true)
    setCurrentStep(2)  // 进入贝叶斯更新步骤
    try {
      const res = await bayesianLearningApi.computeInference({
        scenario_id: scenarioId,
        source: selectedSource,
        file_name: selectedFile || undefined,
        learning_rate: learningRate,
        inference_mode: inferenceMode,
        evidence_strength: evidenceStrength,
      })
      setInferenceResult(res.data)
      setCurrentStep(3)  // 更新完成 → 计算指标
      message.success('贝叶斯推断计算完成')
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : '推断计算失败')
    } finally {
      setComputing(false)
    }
  }

  // Step 3: Persist update (optional)
  const handlePersist = async () => {
    if (!scenarioId || !selectedSource) return
    setSaving(true)
    try {
      const res = await bayesianLearningApi.persistUpdate({
        scenario_id: scenarioId,
        source: selectedSource,
        file_name: selectedFile || undefined,
        learning_rate: learningRate,
        inference_mode: inferenceMode,
        evidence_strength: evidenceStrength,
        save_tactics: saveTactics,
        save_cpt: saveCpt,
      })
      setSaveResult(res.data)
      setSaveSkipped(false)
      setCurrentStep(5)
      message.success(`第 ${res.data.round_number} 轮已保存为新版本`)
      loadHistory()
      onNetworkUpdated?.()
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleSkipSave = () => {
    setSaveSkipped(true)
    setSaveResult(null)
    setCurrentStep(5)
  }

  // Start next iteration — reset workflow but preserve source/rate selections
  const startNextIteration = () => {
    setPreviewData(null)
    setInferenceResult(null)
    setSaveResult(null)
    setSaveSkipped(false)
    setCurrentStep(0)
    loadSources()
    loadHistory()
  }

  // Rollback to a previous round's parameter versions
  const handleRollback = (round: HistoryRound) => {
    Modal.confirm({
      title: `确认回滚到第 ${round.round_number} 轮之前的参数？`,
      content: '将恢复战法库和CPT表到该轮更新前的版本，当前版本会自动备份。',
      okText: '确认回滚',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          const res = await bayesianLearningApi.rollback({
            scenario_id: scenarioId,
            round_number: round.round_number,
          })
          message.success(`回滚成功，共恢复 ${res.data.total_restored} 项参数`)
          resetWorkflow()
          loadHistory()
          onNetworkUpdated?.()
        } catch (e: unknown) {
          message.error(e instanceof Error ? e.message : '回滚失败')
        }
      },
    })
  }

  // Derive next round number from history
  const nextRoundNumber = history.length + 1

  // ---- Render sections ----

  const renderSourceSelection = () => (
    <Card
      size="small"
      title={stepTitle(0, <CloudDownloadOutlined />)}
      style={activeCardStyle(0, currentStep)}
    >
      <Space direction="vertical" style={{ width: '100%' }} size={12}>
        <Alert
          type="info" showIcon
          message="选择从「仿真器数据」或「综合集成研讨厅」导入后验信息，更新战法库收益矩阵与CPT关联度。"
        />
        <Row gutter={16} align="bottom">
          <Col span={7}>
            <div style={{ marginBottom: 4 }}><Text strong>数据源</Text></div>
            <Select
              style={{ width: '100%' }}
              placeholder="选择数据源"
              value={selectedSource || undefined}
              onChange={v => {
                setSelectedSource(v)
                setSelectedFile('')
                resetWorkflow()
              }}
              loading={loadingSources}
              options={dataSources.map(s => ({
                value: s.key,
                label: `${s.label} (${s.file_count}个文件)`,
                disabled: !s.exists,
              }))}
            />
          </Col>
          <Col span={9}>
            <div style={{ marginBottom: 4 }}><Text strong>数据文件</Text></div>
            <Select
              style={{ width: '100%' }}
              placeholder={selectedSourceObj?.files.length ? '选择文件（默认最新）' : '请先选择数据源'}
              value={selectedFile || undefined}
              onChange={v => { setSelectedFile(v); resetWorkflow() }}
              allowClear
              disabled={!selectedSource}
              options={(selectedSourceObj?.files ?? []).map(f => ({
                value: f.file_name,
                label: `${f.file_name}${f.description ? ` — ${f.description}` : ''}`,
              }))}
            />
          </Col>
          {inferenceMode === 'linear' && (
          <Col span={4}>
            <div style={{ marginBottom: 4 }}><Text strong>学习率 α</Text></div>
            <Space>
              <InputNumber
                min={0.05} max={0.95} step={0.05} precision={2}
                value={learningRate}
                onChange={v => setLearningRate(v ?? 0.3)}
                style={{ width: 80 }}
              />
              <Tooltip title="α越大后验数据影响越大">
                <InfoCircleOutlined style={{ color: 'var(--text-secondary)' }} />
              </Tooltip>
            </Space>
          </Col>
          )}
          {inferenceMode === 'bayesian' && (
          <Col span={4}>
            <div style={{ marginBottom: 4 }}><Text strong>证据强度 σ</Text></div>
            <Space>
              <InputNumber
                min={0.01} max={1.0} step={0.05} precision={2}
                value={evidenceStrength}
                onChange={v => setEvidenceStrength(v ?? 0.15)}
                style={{ width: 80 }}
              />
              <Tooltip title="σ越小证据越强, 后验更新幅度越大">
                <InfoCircleOutlined style={{ color: 'var(--text-secondary)' }} />
              </Tooltip>
            </Space>
          </Col>
          )}
          <Col span={4}>
            <Space>
              <Button
                icon={<EyeOutlined />}
                onClick={handlePreview}
                loading={previewing}
                disabled={!selectedSource}
              >
                预览变化
              </Button>
            </Space>
          </Col>
        </Row>
        <Row style={{ marginTop: 12 }}>
          <Col>
            <div style={{ marginBottom: 4 }}><Text strong>推断模式</Text></div>
            <Radio.Group
              value={inferenceMode}
              onChange={e => { setInferenceMode(e.target.value); resetWorkflow() }}
              size="small"
              optionType="button"
              buttonStyle="solid"
            >
              <Radio.Button value="linear">
                <Tooltip title="P(θ|D) = P(θ)×(1-α) + P(D|θ)×α — 加权平滑，α 控制更新幅度">
                  线性插值
                </Tooltip>
              </Radio.Button>
              <Radio.Button value="bayesian">
                <Tooltip title="P(θ|D) = P(D|θ)·P(θ) / Z — 高斯似然贝叶斯推断, σ 控制证据强度">
                  贝叶斯推断
                </Tooltip>
              </Radio.Button>
            </Radio.Group>
          </Col>
        </Row>
      </Space>
    </Card>
  )

  const renderPreview = () => {
    if (!previewData) return null
    const { tactics_changes, cpt_changes } = previewData

    const tacticsCols: ColumnsType<TacticsChange> = [
      { title: '环节', dataIndex: 'phase', key: 'phase', width: 80,
        render: (v: string) => <Tag color={phaseColor(v)}>{phaseLabel(v)}</Tag> },
      { title: '战法', dataIndex: 'tactic', key: 'tactic', width: 200,
        render: (v: string) => <Text strong style={{ fontSize: 12 }}>{v}</Text> },
      { title: '当前均值', dataIndex: 'old_payoff', key: 'old', width: 90,
        render: (v: number) => <Tag color="blue">{v.toFixed(4)}</Tag> },
      { title: '调整系数', dataIndex: 'scale', key: 'scale', width: 90,
        render: (v: number) => {
          const c = v > 1 ? '#4ade80' : v < 1 ? '#f87171' : '#8a95a8'
          return <Text style={{ color: c, fontWeight: 600 }}>×{v.toFixed(2)}</Text>
        } },
      { title: '新均值', dataIndex: 'new_payoff', key: 'new', width: 90,
        render: (v: number) => <Tag color="green">{v.toFixed(4)}</Tag> },
      { title: '变化', dataIndex: 'change', key: 'change', width: 80,
        render: (v: number) => {
          const c = v > 0 ? '#4ade80' : v < 0 ? '#f87171' : '#8a95a8'
          return <Text style={{ color: c, fontSize: 12 }}>{v >= 0 ? '+' : ''}{v.toFixed(4)}</Text>
        } },
      { title: '说明', dataIndex: 'note', key: 'note',
        render: (v: string) => <Text type="secondary" style={{ fontSize: 11 }}>{v}</Text> },
    ]

    const cptCols: ColumnsType<CptChange> = [
      { title: '边', dataIndex: 'edge', key: 'edge', width: 160,
        render: (v: string) => {
          const parts = v.split('->')
          return (
            <Space size={2}>
              <Tag color={phaseColor(parts[0])} style={{ fontSize: 11 }}>{phaseLabel(parts[0])}</Tag>
              <ArrowRightOutlined style={{ fontSize: 10 }} />
              <Tag color={phaseColor(parts[1])} style={{ fontSize: 11 }}>{phaseLabel(parts[1])}</Tag>
            </Space>
          )
        } },
      { title: '关联', dataIndex: 'association', key: 'assoc',
        render: (v: string) => <Text style={{ fontSize: 11 }}>{v}</Text> },
      { title: '当前', dataIndex: 'old_value', key: 'old', width: 80,
        render: (v: number) => <Tag color="blue">{v.toFixed(4)}</Tag> },
      { title: '新值', dataIndex: 'new_value', key: 'new', width: 80,
        render: (v: number) => <Tag color="green">{v.toFixed(4)}</Tag> },
      { title: '变化', dataIndex: 'change', key: 'change', width: 80,
        render: (v: number) => {
          const c = v > 0 ? '#4ade80' : v < 0 ? '#f87171' : '#8a95a8'
          return <Text style={{ color: c, fontSize: 12 }}>{v >= 0 ? '+' : ''}{v.toFixed(4)}</Text>
        } },
    ]

    return (
      <Card
        size="small"
        title={stepTitle(1, <DatabaseOutlined />, previewData.description)}
        style={activeCardStyle(1, currentStep)}
        extra={
          <Button
            type="primary"
            icon={<ThunderboltOutlined />}
            loading={computing}
            disabled={!previewData}
            size="large"
            onClick={handleComputeInference}
          >
            更新贝叶斯网络参数
          </Button>
        }
      >
        <Space direction="vertical" style={{ width: '100%' }} size={8}>
          {/* Tactics changes */}
          {tactics_changes.length > 0 && (
            <>
              <Text strong>战法库收益矩阵变化 ({tactics_changes.length}项)</Text>
              <Table
                size="small" bordered pagination={{ pageSize: 10, size: 'small' }}
                dataSource={tactics_changes.map((t, i) => ({ key: i, ...t }))}
                columns={tacticsCols}
                scroll={{ y: 300 }}
              />
            </>
          )}

          {/* CPT changes */}
          {cpt_changes.length > 0 && (
            <>
              <Divider style={{ margin: '8px 0' }} />
              <Text strong>CPT关联度变化 ({cpt_changes.length}项)</Text>
              <Table
                size="small" bordered pagination={{ pageSize: 10, size: 'small' }}
                dataSource={cpt_changes.map((c, i) => ({ key: i, ...c }))}
                columns={cptCols}
                scroll={{ y: 300 }}
              />
            </>
          )}
        </Space>
      </Card>
    )
  }

  const renderInferenceResult = () => {
    if (!inferenceResult) return null
    const { inference, prior_best_chain } = inferenceResult
    const alpha = learningRate

    return (
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Formula banner */}
        <Card size="small" style={{ background: 'linear-gradient(135deg, rgba(96,165,250,0.08), rgba(74,222,128,0.08))' }}>
          <Space direction="vertical" size={4} style={{ width: '100%' }}>
            <div style={{ textAlign: 'center' }}>
              <Text style={{ fontSize: 18, fontFamily: 'monospace', fontWeight: 700, color: '#e2e8f0' }}>
                {inferenceMode === 'bayesian'
                  ? 'P(θ|D) = P(D|θ; σ) · P(θ) / Z'
                  : 'P(θ|D) = P(θ) × (1 - α) + P(D|θ) × α'}
              </Text>
            </div>
            <div style={{ textAlign: 'center' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                <Tag color="blue">P(θ) = 先验(当前网络参数)</Tag>
                <Tag color="orange">{inferenceMode === 'bayesian'
                  ? `P(D|θ) = 似然度(高斯似然, σ=${evidenceStrength})`
                  : 'P(D|θ) = 后验(导入数据调整后)'}</Tag>
                <Tag color="green">P(θ|D) = 推断结果</Tag>
                {inferenceMode === 'bayesian'
                  ? <Tag>Z = 归一化常数</Tag>
                  : <Tag>α = {alpha}</Tag>}
                <Tag color="purple">{inferenceMode === 'bayesian' ? '贝叶斯推断' : '线性插值'}</Tag>
              </Text>
            </div>
          </Space>
        </Card>

        {/* Prior best chain */}
        {prior_best_chain && (
          <Card size="small" title={<Space><TrophyOutlined style={{ color: '#60a5fa' }} /><span>当前先验最优杀伤链</span></Space>}>
            {renderChain(prior_best_chain, '先验', '#60a5fa')}
          </Card>
        )}

        {/* Node inference — formula visualization */}
        <Card
          size="small"
          title={stepTitle(2, <FunctionOutlined />, '节点战法收益推断')}
          style={activeCardStyle(2, currentStep)}
        >
          <Collapse
            size="small"
            defaultActiveKey={inference.node_steps.length > 0 ? ['n0'] : []}
            items={inference.node_steps.map((group, idx) => ({
              key: `n${idx}`,
              label: (
                <Space>
                  <Tag color={phaseColor(group.phase)}>{phaseLabel(group.phase)}</Tag>
                  <Text type="secondary">{group.steps.length}个战法推断</Text>
                </Space>
              ),
              children: (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                  {group.steps.map((step, si) => {
                    const changeColor = step.change > 0 ? '#4ade80' : step.change < 0 ? '#f87171' : '#8a95a8'
                    const isBayesian = inferenceMode === 'bayesian'
                    const priorPart = isBayesian ? step.posterior * step.prior : step.prior * (1 - alpha)
                    const postPart = isBayesian ? (1 - step.posterior) * (1 - step.prior) : step.posterior * alpha
                    const normalizer = isBayesian ? priorPart + postPart : 0
                    return (
                      <div key={si} style={{
                        flex: '1 1 420px', maxWidth: 520, padding: '10px 14px',
                        borderRadius: 8, border: '1px solid rgba(255,255,255,0.06)',
                        background: 'rgba(255,255,255,0.02)',
                      }}>
                        <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 6 }}>
                          {step.tactic}
                        </Text>
                        <div style={{ fontFamily: 'monospace', fontSize: 12, lineHeight: 1.8 }}>
                          {isBayesian ? (
                            <>
                              <div>
                                <Text type="secondary">P(θ|D)</Text>
                                {' = '}
                                <Text style={{ color: '#fbbf24' }}>P(D|θ)</Text>
                                {' × '}
                                <Text style={{ color: '#60a5fa' }}>P(θ)</Text>
                                {' / Z'}
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#fbbf24' }}>{step.posterior.toFixed(4)}</Text>
                                {' × '}
                                <Text style={{ color: '#60a5fa' }}>{step.prior.toFixed(4)}</Text>
                                {' / ('}
                                <Text style={{ color: '#fbbf24' }}>{step.posterior.toFixed(4)}</Text>
                                {'×'}
                                <Text style={{ color: '#60a5fa' }}>{step.prior.toFixed(4)}</Text>
                                {' + '}
                                <Text style={{ color: '#fbbf24' }}>{(1 - step.posterior).toFixed(4)}</Text>
                                {'×'}
                                <Text style={{ color: '#60a5fa' }}>{(1 - step.prior).toFixed(4)}</Text>
                                {')'}
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#fbbf24' }}>{priorPart.toFixed(4)}</Text>
                                {' / '}
                                <Text>{normalizer.toFixed(4)}</Text>
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#4ade80', fontWeight: 700 }}>{step.inferred.toFixed(4)}</Text>
                              </div>
                            </>
                          ) : (
                            <>
                              <div>
                                <Text type="secondary">P(θ|D)</Text>
                                {' = '}
                                <Text style={{ color: '#60a5fa' }}>P(θ)</Text>
                                {' × (1-α) + '}
                                <Text style={{ color: '#fbbf24' }}>P(D|θ)</Text>
                                {' × α'}
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#60a5fa' }}>{step.prior.toFixed(4)}</Text>
                                {` × ${(1 - alpha).toFixed(2)} + `}
                                <Text style={{ color: '#fbbf24' }}>{step.posterior.toFixed(4)}</Text>
                                {` × ${alpha.toFixed(2)}`}
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#60a5fa' }}>{priorPart.toFixed(4)}</Text>
                                {' + '}
                                <Text style={{ color: '#fbbf24' }}>{postPart.toFixed(4)}</Text>
                              </div>
                              <div>
                                {'       = '}
                                <Text style={{ color: '#4ade80', fontWeight: 700 }}>{step.inferred.toFixed(4)}</Text>
                              </div>
                            </>
                          )}
                        </div>
                        <div style={{ marginTop: 4 }}>
                          <Tag color="blue">先验: {step.prior.toFixed(4)}</Tag>
                          <ArrowRightOutlined style={{ fontSize: 10, margin: '0 4px' }} />
                          <Tag color="green">推断: {step.inferred.toFixed(4)}</Tag>
                          <Text style={{ fontSize: 11, color: changeColor, marginLeft: 4 }}>
                            ({step.change >= 0 ? '+' : ''}{step.change.toFixed(4)})
                          </Text>
                        </div>
                      </div>
                    )
                  })}
                </div>
              ),
            }))}
          />
        </Card>

        {/* Edge inference */}
        {inference.edge_steps.length > 0 && (
          <Card
            size="small"
            title={stepTitle(2, <FunctionOutlined />, '边关联度推断')}
            style={activeCardStyle(2, currentStep)}
          >
            <Collapse
              size="small"
              items={inference.edge_steps.map((group, idx) => {
                const parts = group.edge.split('->')
                return {
                  key: `e${idx}`,
                  label: (
                    <Space>
                      <Tag color={phaseColor(parts[0])}>{phaseLabel(parts[0])}</Tag>
                      <ArrowRightOutlined />
                      <Tag color={phaseColor(parts[1])}>{phaseLabel(parts[1])}</Tag>
                      <Text type="secondary">{group.steps.length}条变化</Text>
                    </Space>
                  ),
                  children: (
                    <Table
                      size="small" bordered pagination={false}
                      dataSource={group.steps.map((s, i) => ({ key: i, ...s }))}
                      columns={[
                        { title: '关联', dataIndex: 'association', key: 'assoc', width: 220,
                          render: (v: string) => <Text style={{ fontSize: 11 }}>{v}</Text> },
                        { title: '先验', dataIndex: 'prior', key: 'prior', width: 80,
                          render: (v: number) => <Tag color="blue">{v.toFixed(4)}</Tag> },
                        { title: '后验', dataIndex: 'posterior', key: 'post', width: 80,
                          render: (v: number) => <Tag color="orange">{v.toFixed(4)}</Tag> },
                        { title: '计算过程', dataIndex: 'formula', key: 'formula',
                          render: (v: string) => <Text code style={{ fontSize: 11 }}>{v}</Text> },
                        { title: '推断值', dataIndex: 'inferred', key: 'inf', width: 100,
                          render: (v: number, r: InferenceStep) => {
                            const c = r.change > 0 ? '#4ade80' : r.change < 0 ? '#f87171' : '#8a95a8'
                            return (
                              <Space size={4}>
                                <Tag color="green" style={{ fontWeight: 700 }}>{v.toFixed(4)}</Tag>
                                <Text style={{ fontSize: 11, color: c }}>{r.change >= 0 ? '+' : ''}{r.change.toFixed(4)}</Text>
                              </Space>
                            )
                          } },
                      ] satisfies ColumnsType<InferenceStep>}
                    />
                  ),
                }
              })}
            />
          </Card>
        )}
      </Space>
    )
  }

  const renderSaveOptions = () => {
    if (currentStep < 4) return null

    // Show save options (step 4: 保存版本)
    return (
      <Card
        size="small"
        title={stepTitle(4, <SaveOutlined />, '可选')}
        style={activeCardStyle(4, currentStep)}
      >
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          <Alert
            type="info" showIcon
            message="选择是否将推断后的参数写入战法库和CPT表，自动备份当前版本为历史版本。"
          />
          <div>
            <Checkbox checked={saveTactics} onChange={e => setSaveTactics(e.target.checked)}>
              <Space direction="vertical" size={0}>
                <Text strong>保存到战法库</Text>
                <Text type="secondary" style={{ fontSize: 12 }}>将更新后的收益矩阵写入战法库，自动备份当前版本</Text>
              </Space>
            </Checkbox>
          </div>
          <div>
            <Checkbox checked={saveCpt} onChange={e => setSaveCpt(e.target.checked)}>
              <Space direction="vertical" size={0}>
                <Text strong>保存到CPT表管理</Text>
                <Text type="secondary" style={{ fontSize: 12 }}>将更新后的关联度写入CPT表，自动备份当前版本</Text>
              </Space>
            </Checkbox>
          </div>
          <Row justify="end" gutter={12}>
            <Col>
              <Button onClick={handleSkipSave}>跳过</Button>
            </Col>
            <Col>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={saving}
                disabled={!saveTactics && !saveCpt}
                onClick={handlePersist}
              >
                保存为新版本
              </Button>
            </Col>
          </Row>
        </Space>
      </Card>
    )
  }

  // Step 3: 计算指标 — 推断完成后显示先验/推断最优杀伤链对比
  const renderComputeMetrics = () => {
    if (!inferenceResult) return null
    const { prior_best_chain, inferred_best_chain } = inferenceResult
    const priorProb = prior_best_chain?.probability ?? 0
    const inferredProb = inferred_best_chain?.probability ?? 0
    const delta = inferredProb - priorProb
    const pctChange = priorProb > 0 ? (delta / priorProb) * 100 : 0

    return (
      <Card
        size="small"
        title={stepTitle(3, <BarChartOutlined />, '推断指标对比')}
        style={activeCardStyle(3, currentStep)}
      >
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          {/* 概率对比统计 */}
          <Row gutter={16}>
            <Col span={8}>
              <Statistic
                title="先验最优链概率"
                value={priorProb}
                precision={6}
                prefix={<TrophyOutlined style={{ color: '#60a5fa' }} />}
                valueStyle={{ color: '#60a5fa', fontSize: 18 }}
              />
            </Col>
            <Col span={8}>
              <Statistic
                title="推断后最优链概率"
                value={inferredProb}
                precision={6}
                prefix={<ThunderboltOutlined style={{ color: '#fbbf24' }} />}
                valueStyle={{ color: '#fbbf24', fontSize: 18 }}
              />
            </Col>
            <Col span={8}>
              <Statistic
                title="变化幅度"
                value={pctChange}
                precision={2}
                suffix="%"
                prefix={delta >= 0
                  ? <CaretUpOutlined style={{ color: '#4ade80' }} />
                  : <CaretDownOutlined style={{ color: '#f87171' }} />}
                valueStyle={{ color: delta >= 0 ? '#4ade80' : '#f87171', fontSize: 18 }}
              />
            </Col>
          </Row>

          <Divider style={{ margin: '4px 0' }} />

          {/* 杀伤链对比 */}
          {prior_best_chain && renderChain(prior_best_chain, '先验最优链', '#60a5fa')}
          {inferred_best_chain && renderChain(inferred_best_chain, '推断最优链', '#fbbf24')}
          {!inferred_best_chain && <Text type="secondary">推断最优链不可用</Text>}

          <Alert
            type="info" showIcon
            message="推断已完成，可进入下一步保存版本或跳过。保存后将生成后验最优链用于后续迭代。"
          />
          {currentStep === 3 && (
            <Row justify="end">
              <Button
                type="primary"
                icon={<SaveOutlined />}
                onClick={() => setCurrentStep(4)}
              >
                进入保存版本
              </Button>
            </Row>
          )}
        </Space>
      </Card>
    )
  }

  // Step 5: 记录结果 — 保存/跳过后显示结果 + 下一轮按钮
  const renderRecordResults = () => {
    if (currentStep < 5) return null
    const nextIterBtn = (
      <Button
        type="primary"
        icon={<PlayCircleOutlined />}
        size="large"
        onClick={startNextIteration}
        style={{ background: '#059669', borderColor: '#059669', marginTop: 12 }}
      >
        开始第 {nextRoundNumber} 轮迭代
      </Button>
    )

    if (saveResult) {
      return (
        <Card size="small" title={stepTitle(5, <FileTextOutlined />, '保存完成')} style={activeCardStyle(5, currentStep)}>
          <Alert
            type="success" showIcon icon={<CheckCircleOutlined />}
            message={`第 ${saveResult.round_number} 轮已保存为新版本`}
            description={
              <Space direction="vertical" size={4}>
                {saveResult.update_results.tactics_updated.map((t, i) => (
                  <Text key={i} style={{ fontSize: 12 }}>
                    战法库: {t.name} v{t.old_version} → v{t.new_version}
                  </Text>
                ))}
                {saveResult.update_results.cpt_updated.map((c, i) => (
                  <Text key={i} style={{ fontSize: 12 }}>
                    CPT表: {c.name} v{c.old_version} → v{c.new_version}
                  </Text>
                ))}
                {saveResult.posterior_best_chain && renderChain(saveResult.posterior_best_chain, '后验最优链', '#4ade80')}
              </Space>
            }
          />
          <div style={{ textAlign: 'center', marginTop: 8 }}>{nextIterBtn}</div>
        </Card>
      )
    }
    if (saveSkipped) {
      return (
        <Card size="small" title={stepTitle(5, <FileTextOutlined />, '已跳过')} style={activeCardStyle(5, currentStep)}>
          <Alert type="info" showIcon message="已跳过保存，推断结果仅供参考，未写入数据库" />
          <div style={{ textAlign: 'center', marginTop: 8 }}>{nextIterBtn}</div>
        </Card>
      )
    }
    return null
  }

  // Round-over-round comparison after save
  const renderRoundComparison = () => {
    if (currentStep !== 5 || !saveResult?.posterior_best_chain) return null
    const currentScore = saveResult.posterior_best_chain.probability
    // Find the previous round's score (history is sorted ASC, last entry is the round we just saved)
    const prevRound = history.length >= 2 ? history[history.length - 2] : null
    const prevScore = prevRound?.posterior_best_chain?.probability ?? null

    return (
      <Card size="small" title={<Space><TrophyOutlined style={{ color: '#fbbf24' }} /><span>本轮迭代效果</span></Space>}>
        <Row gutter={24} align="middle" justify="center">
          {prevScore !== null && (
            <>
              <Col>
                <Statistic
                  title={`第 ${prevRound!.round_number} 轮得分`}
                  value={prevScore}
                  precision={6}
                  valueStyle={{ fontSize: 18, color: '#60a5fa' }}
                />
              </Col>
              <Col>
                {currentScore > prevScore
                  ? <CaretUpOutlined style={{ fontSize: 28, color: '#4ade80' }} />
                  : currentScore < prevScore
                    ? <CaretDownOutlined style={{ fontSize: 28, color: '#f87171' }} />
                    : <ArrowRightOutlined style={{ fontSize: 20, color: '#8a95a8' }} />}
              </Col>
            </>
          )}
          <Col>
            <Statistic
              title={`第 ${saveResult.round_number} 轮得分`}
              value={currentScore}
              precision={6}
              valueStyle={{ fontSize: 18, color: '#4ade80', fontWeight: 700 }}
            />
          </Col>
          {prevScore !== null && (
            <Col>
              <Statistic
                title="变化"
                value={currentScore - prevScore}
                precision={6}
                prefix={currentScore >= prevScore ? '+' : ''}
                valueStyle={{
                  fontSize: 16,
                  color: currentScore > prevScore ? '#4ade80' : currentScore < prevScore ? '#f87171' : '#8a95a8',
                }}
              />
            </Col>
          )}
        </Row>
      </Card>
    )
  }

  // SVG sparkline for history trend
  const renderSparkline = () => {
    if (history.length < 2) return null
    const scores = history.map(r => r.posterior_best_chain?.probability ?? 0)
    const minVal = Math.min(...scores)
    const maxVal = Math.max(...scores)
    const range = maxVal - minVal || 1
    const W = 320
    const H = 48
    const padX = 12
    const padY = 6
    const plotW = W - padX * 2
    const plotH = H - padY * 2

    const points = scores.map((v, i) => {
      const x = padX + (i / (scores.length - 1)) * plotW
      const y = padY + plotH - ((v - minVal) / range) * plotH
      return `${x},${y}`
    })

    return (
      <div style={{ marginBottom: 8 }}>
        <Text type="secondary" style={{ fontSize: 11, marginRight: 8 }}>得分趋势:</Text>
        <svg width={W} height={H} style={{ verticalAlign: 'middle' }}>
          <polyline
            points={points.join(' ')}
            fill="none"
            stroke="#4ade80"
            strokeWidth={2}
            strokeLinejoin="round"
          />
          {scores.map((v, i) => {
            const x = padX + (i / (scores.length - 1)) * plotW
            const y = padY + plotH - ((v - minVal) / range) * plotH
            return (
              <Tooltip key={i} title={`第${i + 1}轮: ${v.toFixed(6)}`}>
                <circle cx={x} cy={y} r={3.5} fill="#4ade80" stroke="#1a1a2e" strokeWidth={1.5} style={{ cursor: 'pointer' }} />
              </Tooltip>
            )
          })}
        </svg>
      </div>
    )
  }

  const renderHistory = () => {
    if (history.length === 0 && !loadingHistory) return null

    return (
      <Card
        size="small"
        title={<Space><HistoryOutlined /><span>迭代历史记录 ({history.length}轮)</span></Space>}
        extra={<Button size="small" icon={<SyncOutlined />} onClick={loadHistory}>刷新</Button>}
      >
        <Spin spinning={loadingHistory}>
          {history.length === 0 ? (
            <Empty description="暂无迭代记录" image={Empty.PRESENTED_IMAGE_SIMPLE} />
          ) : (
            <>
              {renderSparkline()}
              <Collapse
                size="small"
                items={history.map((round) => ({
                  key: round.round_number,
                  label: (
                    <Space>
                      <Badge count={`第${round.round_number}轮`} style={{ backgroundColor: '#5EB5CC' }} />
                      <Tag>{SOURCE_LABELS[round.data_source] ?? round.data_source}</Tag>
                      <Text type="secondary" style={{ fontSize: 12 }}>{round.data_file}</Text>
                      <Text type="secondary" style={{ fontSize: 12 }}>α={round.learning_rate}</Text>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {new Date(round.created_at).toLocaleString('zh-CN')}
                      </Text>
                      {round.posterior_best_chain && (
                        <Text style={{ fontSize: 11, color: '#fbbf24' }}>
                          后验最优: {round.posterior_best_chain.probability.toFixed(6)}
                        </Text>
                      )}
                    </Space>
                  ),
                  children: (
                    <Space direction="vertical" style={{ width: '100%' }} size={8}>
                      {renderChain(round.prior_best_chain, '先验链', '#60a5fa')}
                      {renderChain(round.posterior_best_chain, '后验链', '#4ade80')}
                      {renderChain(round.inferred_best_chain, '推断链', '#fbbf24')}
                      {round.tactics_versions.length > 0 && (
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          版本变更: {round.tactics_versions.map((t: VersionChange) =>
                            `${t.name} v${t.old_version}→v${t.new_version}`
                          ).join(', ')}
                        </Text>
                      )}
                      <div style={{ marginTop: 4 }}>
                        <Button
                          size="small"
                          icon={<RollbackOutlined />}
                          danger
                          onClick={(e) => { e.stopPropagation(); handleRollback(round) }}
                        >
                          回滚到此轮之前
                        </Button>
                      </div>
                    </Space>
                  ),
                }))}
              />
            </>
          )}
        </Spin>
      </Card>
    )
  }

  // 流程图节点点击 → 聚焦到对应步骤面板（再次点击取消聚焦）
  const handleDiagramStepClick = (step: number) => {
    setFocusedStep(prev => prev === step ? null : step)
  }

  // 判断某个步骤面板是否应该显示
  const shouldShowStep = (step: number) => {
    if (focusedStep !== null) return focusedStep === step
    return true // 无聚焦时显示所有
  }

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      {/* 迭代工作流流程图 */}
      <Card size="small" bodyStyle={{ padding: '8px 12px' }}>
        <BayesianWorkflowDiagram
          currentStep={currentStep}
          completedRounds={history.length}
          onStepClick={handleDiagramStepClick}
        />
        {focusedStep !== null && (
          <div style={{ textAlign: 'center', marginTop: 4 }}>
            <Button size="small" type="link" onClick={() => setFocusedStep(null)}>
              显示全部面板
            </Button>
          </div>
        )}
      </Card>

      {/* Round indicator + Progress steps */}
      <Card size="small">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8 }}>
          <Badge
            count={`第 ${nextRoundNumber} 轮迭代`}
            style={{ backgroundColor: currentStep === 5 ? '#059669' : '#5EB5CC', fontSize: 13, padding: '0 8px' }}
          />
          {history.length > 0 && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              已完成 {history.length} 轮
            </Text>
          )}
        </div>
        <Steps
          current={currentStep}
          size="small"
          onChange={handleDiagramStepClick}
          items={[
            { title: `1. ${STEP_BADGE[0].label}`, icon: <CloudDownloadOutlined style={{ color: currentStep === 0 ? STEP_BADGE[0].accent : undefined }} /> },
            { title: `2. ${STEP_BADGE[1].label}`, description: previewData ? `${previewData.tactics_changes.length}战法 + ${previewData.cpt_changes.length}CPT` : '', icon: <EyeOutlined style={{ color: currentStep === 1 ? STEP_BADGE[1].accent : undefined }} /> },
            { title: `3. ${STEP_BADGE[2].label}`, description: inferenceResult ? `${inferenceResult.inference.node_steps.reduce((s, g) => s + g.steps.length, 0)}个推断` : '', icon: <ExperimentOutlined style={{ color: currentStep === 2 ? STEP_BADGE[2].accent : undefined }} /> },
            { title: `4. ${STEP_BADGE[3].label}`, icon: <BarChartOutlined style={{ color: currentStep === 3 ? STEP_BADGE[3].accent : undefined }} /> },
            { title: `5. ${STEP_BADGE[4].label}`, icon: <SaveOutlined style={{ color: currentStep === 4 ? STEP_BADGE[4].accent : undefined }} /> },
            { title: `6. ${STEP_BADGE[5].label}`, description: saveResult ? `第${saveResult.round_number}轮` : saveSkipped ? '已跳过' : '', icon: <FileTextOutlined style={{ color: currentStep === 5 ? STEP_BADGE[5].accent : undefined }} /> },
          ]}
        />
      </Card>

      {/* Step 0: 选择数据源 */}
      {shouldShowStep(0) && renderSourceSelection()}

      {/* Step 1: 加载后验 */}
      {shouldShowStep(1) && renderPreview()}

      {/* Step 2: 贝叶斯更新 */}
      {shouldShowStep(2) && renderInferenceResult()}

      {/* Step 3: 计算指标 */}
      {shouldShowStep(3) && renderComputeMetrics()}

      {/* Step 4: 保存版本 */}
      {shouldShowStep(4) && renderSaveOptions()}

      {/* Step 5: 记录结果 */}
      {shouldShowStep(5) && renderRecordResults()}

      {/* Round comparison (after save) */}
      {shouldShowStep(5) && renderRoundComparison()}

      {/* History — always visible */}
      {(focusedStep === null || focusedStep === 5) && renderHistory()}
    </Space>
  )
}

export default BayesianLearningPanel
