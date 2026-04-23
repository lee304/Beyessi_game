import React, { useState, useEffect, useCallback } from 'react'
import {
  Card, Button, List, Input, Select, Tag, Table, Alert,
  Space, Typography, Row, Col, Popconfirm, Spin, Tooltip,
  message, Empty,
} from 'antd'
import {
  PlusOutlined, DeleteOutlined, EditOutlined, ReloadOutlined,
  ExperimentOutlined, SaveOutlined, CloseOutlined, ApartmentOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import { scenarioApi, solveApi, capabilityApi, phaseBlueTacticsApi } from '@/services/api'
import type { GameTree } from '@/types/core'
import GameTreeEditor from './GameTreeEditor'
import {
  KILL_CHAIN_PHASES,
  SCENARIO_PHASES,
  type Scenario, type KillChainPhase,
  type CapabilityPackage, type PhaseTactics,
  type GameMode, type CooperationType, type UtilityType, type InformationType,
  type EngageMode,
} from '@/types/killchain'

const { Text } = Typography

interface AlgorithmInfo {
  readonly id: string
  readonly name: string
  readonly name_en: string
  readonly category: string
  readonly description: string
  readonly input_schema: Record<string, unknown>
}

interface PhaseConfigDraft {
  red_tactics: string[]
  blue_tactics: string[]
  algorithm_id: string
  algorithm_params: Record<string, unknown>
  tactics_library_id: string
  game_mode: GameMode
  cooperation_type: CooperationType
  utility_type: UtilityType
  information_type: InformationType
  game_tree: GameTree | null
}

const PHASE_ICONS: Record<string, string> = {
  discover: '🔍', locate: '📍', track: '📡', aim: '🎯',
  engage_attack: '⚔️', engage_defend: '🛡️', engage: '⚔️', assess: '📊',
}

const ENGAGE_MODE_OPTIONS = [
  { value: 'attack', label: '攻' },
  { value: 'defend', label: '防' },
]

const GAME_MODE_OPTIONS = [
  { value: 'static', label: '静态博弈' },
  { value: 'dynamic', label: '动态博弈' },
]
const COOPERATION_OPTIONS = [
  { value: 'cooperative', label: '合作博弈' },
  { value: 'non_cooperative', label: '非合作博弈' },
]
const UTILITY_OPTIONS = [
  { value: 'zero_sum', label: '零和' },
  { value: 'non_zero_sum', label: '非零和' },
]
const INFORMATION_OPTIONS = [
  { value: 'complete', label: '完全信息' },
  { value: 'incomplete', label: '不完全信息' },
]

/**
 * Filter algorithms by (game_mode, cooperation_type, information_type).
 */
const matchesCategory = (
  category: string,
  gameMode: GameMode,
  cooperationType: CooperationType,
  informationType: InformationType,
): boolean => {
  const cat = category.toLowerCase()
  const modeMatch = gameMode === 'static' ? cat.includes('static') : cat.includes('dynamic')
  const coopMatch = cooperationType === 'cooperative' ? cat.includes('_coop_') : cat.includes('_noncoop_')
  const infoMatch = informationType === 'complete' ? cat.endsWith('_complete') : cat.endsWith('_incomplete')
  return modeMatch && coopMatch && infoMatch
}

interface PhaseRow {
  key: string
  label: string
  color: string
  icon: string
}

/** Extract PhaseTactics from a capability package for a given phase key. */
const getPkgPhaseTactics = (pkg: CapabilityPackage, phaseKey: string): PhaseTactics => {
  const val = pkg.kill_chain[phaseKey as KillChainPhase]
  if (val && typeof val === 'object' && !Array.isArray(val)) {
    return val as PhaseTactics
  }
  if (Array.isArray(val)) {
    return { red_tactics: val as string[], blue_tactics: [] }
  }
  return { red_tactics: [], blue_tactics: [] }
}

const ScenarioPage: React.FC = () => {
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  const [algorithms, setAlgorithms] = useState<AlgorithmInfo[]>([])

  // Capability packages for auto-aggregation
  const [capPackages, setCapPackages] = useState<CapabilityPackage[]>([])

  // Shared blue tactics (independent of capability packages)
  const [sharedBlueTactics, setSharedBlueTactics] = useState<Record<string, string[]>>({})

  const [engageMode, setEngageMode] = useState<EngageMode>('attack')
  const engagePhaseKey = engageMode === 'attack' ? 'engage_attack' : 'engage_defend'
  const resolvePhaseKey = (rowKey: string) => rowKey === 'engage' ? engagePhaseKey : rowKey

  const [editMode, setEditMode] = useState(false)
  const [formName, setFormName] = useState('')
  const [formDesc, setFormDesc] = useState('')
  const [phasesConfig, setPhasesConfig] = useState<Record<string, PhaseConfigDraft>>({})
  const [treeEditorPhase, setTreeEditorPhase] = useState<string | null>(null)
  const selectedScenario = scenarios.find(s => s.id === selectedId) ?? null

  /** Aggregate tactics: red = union of all capability packages, blue = shared from phase_blue_tactics. */
  const aggregatedTactics = useCallback((): Record<string, { red: string[]; blue: string[] }> => {
    const result: Record<string, { red: string[]; blue: string[] }> = {}
    for (const phase of KILL_CHAIN_PHASES) {
      const redSet = new Set<string>()
      for (const pkg of capPackages) {
        const pt = getPkgPhaseTactics(pkg, phase.key)
        for (const t of pt.red_tactics) redSet.add(t)
      }
      result[phase.key] = { red: Array.from(redSet), blue: sharedBlueTactics[phase.key] ?? [] }
    }
    return result
  }, [capPackages, sharedBlueTactics])

  const loadData = useCallback(async () => {
    setLoading(true)
    try {
      const [scenRes, algoRes, capRes, blueRes] = await Promise.all([
        scenarioApi.list(),
        solveApi.algorithms(),
        capabilityApi.list(),
        phaseBlueTacticsApi.list(),
      ])
      setScenarios(scenRes.data.scenarios ?? scenRes.data ?? [])
      setAlgorithms(algoRes.data.algorithms ?? algoRes.data ?? [])
      setCapPackages((capRes.data.capabilities ?? capRes.data ?? []) as CapabilityPackage[])
      setSharedBlueTactics(blueRes.data.phases ?? {})
    } catch {
      message.error('加载数据失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadData() }, [loadData])


  const initPhasesConfig = (): Record<string, PhaseConfigDraft> => {
    const config: Record<string, PhaseConfigDraft> = {}
    for (const phase of KILL_CHAIN_PHASES) {
      config[phase.key] = {
        red_tactics: [], blue_tactics: [],
        algorithm_id: algorithms[0]?.id ?? 'pure_nash',
        algorithm_params: {}, tactics_library_id: '',
        game_mode: 'static',
        cooperation_type: 'non_cooperative',
        utility_type: 'zero_sum',
        information_type: 'complete',
        game_tree: null,
      }
    }
    return config
  }

  /** Apply aggregated tactics from ALL capability packages to phasesConfig. */
  const applyAllCapabilities = useCallback((config: Record<string, PhaseConfigDraft>): Record<string, PhaseConfigDraft> => {
    const agg = aggregatedTactics()
    const updated = { ...config }
    for (const phase of KILL_CHAIN_PHASES) {
      const tactics = agg[phase.key]
      if (tactics && updated[phase.key]) {
        updated[phase.key] = {
          ...updated[phase.key],
          red_tactics: tactics.red,
          blue_tactics: tactics.blue,
        }
      }
    }
    return updated
  }, [aggregatedTactics])

  const handleCreate = () => {
    setSelectedId(null)
    setEditMode(true)
    setFormName(''); setFormDesc('')
    const config = initPhasesConfig()
    setPhasesConfig(applyAllCapabilities(config))
  }

  const handleEdit = (s: Scenario) => {
    setSelectedId(s.id)
    setEditMode(true)
    setFormName(s.name); setFormDesc(s.description)

    // Detect which engage mode was saved
    const hasAttack = !!s.phases_config?.['engage_attack' as KillChainPhase]
    const hasDefend = !!s.phases_config?.['engage_defend' as KillChainPhase]
    setEngageMode(hasDefend && !hasAttack ? 'defend' : 'attack')

    const config: Record<string, PhaseConfigDraft> = {}
    for (const phase of KILL_CHAIN_PHASES) {
      const pc = s.phases_config?.[phase.key as KillChainPhase]
      config[phase.key] = pc
        ? {
            ...pc,
            red_tactics: [...pc.red_tactics],
            blue_tactics: [...pc.blue_tactics],
            algorithm_params: { ...pc.algorithm_params },
            game_mode: pc.game_mode ?? 'static',
            cooperation_type: pc.cooperation_type ?? 'non_cooperative',
            utility_type: pc.utility_type ?? 'zero_sum',
            information_type: pc.information_type ?? 'complete',
            game_tree: pc.game_tree ?? null,
          }
        : {
            red_tactics: [], blue_tactics: [],
            algorithm_id: 'pure_nash', algorithm_params: {}, tactics_library_id: '',
            game_mode: 'static', cooperation_type: 'non_cooperative', utility_type: 'zero_sum',
            information_type: 'complete', game_tree: null,
          }
    }
    setPhasesConfig(config)
  }

  const handleCancel = () => { setEditMode(false) }

  const updatePhaseField = (phaseKey: string, field: string, value: unknown) => {
    const resolved = resolvePhaseKey(phaseKey)
    setPhasesConfig(prev => {
      const current = prev[resolved]
      const updated = { ...current, [field]: value }

      // When any constraint field changes, check if current algorithm still matches
      if (field === 'game_mode' || field === 'cooperation_type' || field === 'information_type') {
        const gm = (field === 'game_mode' ? value : current.game_mode) as GameMode
        const ct = (field === 'cooperation_type' ? value : current.cooperation_type) as CooperationType
        const it = (field === 'information_type' ? value : current.information_type) as InformationType
        const currentAlgo = algorithms.find(a => a.id === current.algorithm_id)
        if (currentAlgo && !matchesCategory(currentAlgo.category, gm, ct, it)) {
          const firstMatch = algorithms.find(a => matchesCategory(a.category, gm, ct, it))
          updated.algorithm_id = firstMatch?.id ?? ''
        }
      }

      return { ...prev, [resolved]: updated }
    })
  }

  const handleSave = async () => {
    if (!formName.trim()) { message.warning('请输入场景名称'); return }
    setSaving(true)
    try {
      const activePhaseKeys = ['discover', 'locate', 'track', 'aim', engagePhaseKey, 'assess']

      const filledConfig: Record<string, PhaseConfigDraft> = {}
      for (const phaseKey of activePhaseKeys) {
        filledConfig[phaseKey] = { ...phasesConfig[phaseKey] }
      }
      // Infer game_type from phase utility_type consensus
      const utilityTypes = activePhaseKeys.map(k => phasesConfig[k]?.utility_type ?? 'zero_sum')
      const allZeroSum = utilityTypes.every(t => t === 'zero_sum')
      const gameType = allZeroSum ? 'zero_sum' : 'non_zero_sum'

      const payload = {
        name: formName,
        description: formDesc,
        game_type: gameType,
        phases_config: filledConfig,
      }
      if (selectedId) {
        await scenarioApi.update(selectedId, payload)
        message.success('场景已更新')
      } else {
        await scenarioApi.create(payload)
        message.success('场景已创建')
      }
      setEditMode(false)
      loadData()
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await scenarioApi.delete(id)
      message.success('已删除')
      if (selectedId === id) { setSelectedId(null); setEditMode(false) }
      loadData()
    } catch {
      message.error('删除失败')
    }
  }

  // ---- Table data ----
  const tableData: PhaseRow[] = SCENARIO_PHASES.map(p => ({
    key: p.key, label: p.label, color: p.color,
    icon: PHASE_ICONS[p.key === 'engage' ? engagePhaseKey : p.key] ?? '⚔️',
  }))

  const getPC = (phaseKey: string) => {
    const resolved = resolvePhaseKey(phaseKey)
    return editMode
      ? phasesConfig[resolved]
      : selectedScenario?.phases_config?.[resolved as KillChainPhase]
  }

  // ---- Table columns ----
  const columns: ColumnsType<PhaseRow> = [
    {
      title: '环节',
      dataIndex: 'label',
      key: 'phase',
      width: 150,
      fixed: 'left',
      render: (_, row) => (
        <Space>
          <span style={{ fontSize: 16 }}>{row.icon}</span>
          <Text strong style={{ color: row.color, fontSize: 14, whiteSpace: 'nowrap' }}>{row.label}</Text>
          {row.key === 'engage' && (
            <Select
              size="small"
              style={{ width: 65 }}
              value={engageMode}
              onChange={(v: EngageMode) => setEngageMode(v)}
              options={ENGAGE_MODE_OPTIONS}
            />
          )}
        </Space>
      ),
    },
    {
      title: '博弈模式',
      key: 'game_mode',
      width: 140,
      render: (_, row) => {
        const pc = getPC(row.key)
        if (editMode) {
          return (
            <Select
              size="small"
              style={{ width: '100%' }}
              value={pc?.game_mode ?? 'static'}
              onChange={v => updatePhaseField(row.key, 'game_mode', v)}
              options={GAME_MODE_OPTIONS}
            />
          )
        }
        const val = pc?.game_mode
        const opt = GAME_MODE_OPTIONS.find(o => o.value === val)
        return opt
          ? <Tag color={val === 'static' ? 'blue' : 'orange'}>{opt.label}</Tag>
          : <Text type="secondary">—</Text>
      },
    },
    {
      title: '合作类型',
      key: 'cooperation_type',
      width: 140,
      render: (_, row) => {
        const pc = getPC(row.key)
        if (editMode) {
          return (
            <Select
              size="small"
              style={{ width: '100%' }}
              value={pc?.cooperation_type ?? 'non_cooperative'}
              onChange={v => updatePhaseField(row.key, 'cooperation_type', v)}
              options={COOPERATION_OPTIONS}
            />
          )
        }
        const val = pc?.cooperation_type
        const opt = COOPERATION_OPTIONS.find(o => o.value === val)
        return opt
          ? <Tag color={val === 'cooperative' ? 'green' : 'volcano'}>{opt.label}</Tag>
          : <Text type="secondary">—</Text>
      },
    },
    {
      title: '效用函数',
      key: 'utility_type',
      width: 130,
      render: (_, row) => {
        const pc = getPC(row.key)
        if (editMode) {
          return (
            <Select
              size="small"
              style={{ width: '100%' }}
              value={pc?.utility_type ?? 'zero_sum'}
              onChange={v => updatePhaseField(row.key, 'utility_type', v)}
              options={UTILITY_OPTIONS}
            />
          )
        }
        const val = pc?.utility_type
        const opt = UTILITY_OPTIONS.find(o => o.value === val)
        return opt
          ? <Tag color={val === 'zero_sum' ? 'red' : 'cyan'}>{opt.label}</Tag>
          : <Text type="secondary">—</Text>
      },
    },
    {
      title: '信息类型',
      key: 'information_type',
      width: 140,
      render: (_, row) => {
        const pc = getPC(row.key)
        if (editMode) {
          return (
            <Select
              size="small"
              style={{ width: '100%' }}
              value={pc?.information_type ?? 'complete'}
              onChange={v => updatePhaseField(row.key, 'information_type', v)}
              options={INFORMATION_OPTIONS}
            />
          )
        }
        const val = pc?.information_type
        const opt = INFORMATION_OPTIONS.find(o => o.value === val)
        return opt
          ? <Tag color={val === 'complete' ? 'geekblue' : 'gold'}>{opt.label}</Tag>
          : <Text type="secondary">—</Text>
      },
    },
    {
      title: '求解算法',
      key: 'algorithm',
      width: 200,
      render: (_, row) => {
        const pc = getPC(row.key)
        const gm = pc?.game_mode ?? 'static'
        const ct = pc?.cooperation_type ?? 'non_cooperative'
        const it = pc?.information_type ?? 'complete'
        const filtered = algorithms.filter(a => matchesCategory(a.category, gm, ct, it))
        if (editMode) {
          return (
            <Select
              size="small"
              style={{ width: '100%' }}
              value={pc?.algorithm_id && filtered.some(a => a.id === pc.algorithm_id) ? pc.algorithm_id : undefined}
              onChange={v => updatePhaseField(row.key, 'algorithm_id', v)}
              showSearch
              optionFilterProp="label"
              placeholder={filtered.length > 0 ? '选择算法' : '无匹配算法'}
              options={filtered.map(a => ({ value: a.id, label: a.name }))}
              notFoundContent="当前分类下无可用算法"
            />
          )
        }
        const algo = algorithms.find(a => a.id === pc?.algorithm_id)
        return algo
          ? <Tag color="purple">{algo.name}</Tag>
          : <Text type="secondary">—</Text>
      },
    },
    {
      title: '博弈树',
      key: 'game_tree',
      width: 130,
      render: (_, row) => {
        const pc = getPC(row.key)
        const needsTree = pc && pc.game_mode === 'dynamic' && pc.cooperation_type === 'non_cooperative'
        if (!needsTree) return <Text type="secondary">—</Text>
        const hasTree = pc.game_tree && pc.game_tree.nodes && Object.keys(pc.game_tree.nodes).length > 0
        if (editMode) {
          return (
            <Button
              size="small"
              type={hasTree ? 'default' : 'dashed'}
              icon={<ApartmentOutlined />}
              onClick={() => setTreeEditorPhase(resolvePhaseKey(row.key))}
            >
              {hasTree ? '编辑博弈树' : '配置博弈树'}
            </Button>
          )
        }
        return hasTree
          ? <Tag color="green">已配置</Tag>
          : <Tag color="warning">未配置</Tag>
      },
    },
  ]
  const forceColumns: ColumnsType<PhaseRow> = [
    {
      title: '环节',
      dataIndex: 'label',
      key: 'phase',
      width: 150,
      fixed: 'left',
      render: (_, row) => (
        <Space>
          <span style={{ fontSize: 16 }}>{row.icon}</span>
          <Text strong style={{ color: row.color, fontSize: 14, whiteSpace: 'nowrap' }}>
            {row.key === 'engage' ? `${row.label}(${engageMode === 'attack' ? '攻' : '防'})` : row.label}
          </Text>
        </Space>
      ),
    },
    {
      title: <Text strong style={{ color: 'var(--color-danger)' }}>红方战法</Text>,
      key: 'red',
      render: (_, row) => {
        const resolved = resolvePhaseKey(row.key)
        const pc = editMode ? phasesConfig[resolved] : selectedScenario?.phases_config?.[resolved as KillChainPhase]
        const redTactics = pc?.red_tactics ?? []
        if (redTactics.length === 0) {
          return <Text type="secondary">暂无</Text>
        }
        return (
          <Space size={[6, 6]} wrap>
            {redTactics.map((t, i) => <Tag key={i} color="red" style={{ fontSize: 12 }}>{t}</Tag>)}
          </Space>
        )
      },
    },
    {
      title: <Text strong style={{ color: 'var(--color-info)' }}>蓝方战法（可编辑）</Text>,
      key: 'blue',
      render: (_, row) => {
        const resolved = resolvePhaseKey(row.key)
        const pc = editMode ? phasesConfig[resolved] : selectedScenario?.phases_config?.[resolved as KillChainPhase]
        const blueTactics = pc?.blue_tactics ?? []
        if (blueTactics.length === 0) {
          return <Text type="secondary">暂无</Text>
        }
        return (
          <Space size={[6, 6]} wrap>
            {blueTactics.map((t, i) => <Tag key={i} color="blue" style={{ fontSize: 12 }}>{t}</Tag>)}
          </Space>
        )
      },
    },
  ]

  const renderForceOverview = () => (
    <Card size="small" title="各环节红蓝方兵力配置总览">
      <Table<PhaseRow>
        columns={forceColumns}
        dataSource={tableData}
        pagination={false}
        bordered
        size="middle"
      />
    </Card>
  )

  // ---- Capability info (auto-aggregated, not selectable) ----
  const renderCapabilityInfo = () => {
    if (!editMode) return null
    return (
      <Alert
        type="info"
        showIcon
        message={`已自动关联全部 ${capPackages.length} 个能力包。红方战法 = 所有能力包红方战法合集，蓝方战法 = 包内固定（各包统一）。`}
        style={{ marginBottom: 0 }}
      />
    )
  }

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Toolbar */}
        <Card size="small">
          <Row justify="space-between" align="middle">
            <Col>
              <Space>
                <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>新增博弈场景</Button>
                <Button icon={<ReloadOutlined />} onClick={loadData}>刷新</Button>
              </Space>
            </Col>
            <Col>
              {editMode && (
                <Space>
                  <Button icon={<CloseOutlined />} onClick={handleCancel}>取消</Button>
                  <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleSave}>
                    {selectedId ? '保存修改' : '创建场景'}
                  </Button>
                </Space>
              )}
            </Col>
          </Row>
        </Card>

        <Row gutter={16}>
          {/* Scenario List */}
          <Col span={5}>
            <Card title={`场景列表 (${scenarios.length})`} size="small" style={{ minHeight: 640, overflow: 'auto' }}>
              {scenarios.length === 0 ? (
                <Empty description="暂无博弈场景" image={Empty.PRESENTED_IMAGE_SIMPLE} />
              ) : (
                <List
                  dataSource={scenarios}
                  renderItem={(s) => (
                    <List.Item
                      style={{
                        cursor: 'pointer',
                        background: selectedId === s.id && !editMode ? 'rgba(94, 181, 204, 0.08)' : undefined,
                        borderRadius: 6, padding: '8px 10px', marginBottom: 4,
                      }}
                      onClick={() => { setSelectedId(s.id); setEditMode(false) }}
                      actions={[
                        <Tooltip title="编辑" key="edit">
                          <EditOutlined onClick={e => { e.stopPropagation(); handleEdit(s) }} />
                        </Tooltip>,
                        <Popconfirm key="del" title="确定删除？" onConfirm={() => handleDelete(s.id)}>
                          <Tooltip title="删除">
                            <DeleteOutlined onClick={e => e.stopPropagation()} style={{ color: 'var(--color-danger)' }} />
                          </Tooltip>
                        </Popconfirm>,
                      ]}
                    >
                      <List.Item.Meta
                        avatar={<ExperimentOutlined style={{ fontSize: 14, color: 'var(--text-accent)' }} />}
                        title={<Text>{s.name}</Text>}
                        description={
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            {s.description || '无描述'}
                          </Text>
                        }
                      />
                    </List.Item>
                  )}
                />
              )}
            </Card>
          </Col>

          {/* Main config area */}
          <Col span={19}>
            {editMode || selectedScenario ? (
              <Space direction="vertical" style={{ width: '100%' }} size="middle">
                {/* Basic info: name + description only */}
                <Card size="small" title="基本信息">
                  <Row gutter={24} align="top">
                    <Col span={10}>
                      <div style={{ marginBottom: 4 }}><Text strong>场景名称</Text></div>
                      {editMode ? (
                        <Input value={formName} onChange={e => setFormName(e.target.value)} placeholder="如：红蓝对抗场景A" />
                      ) : (
                        <Text>{selectedScenario?.name}</Text>
                      )}
                    </Col>
                    <Col span={14}>
                      <div style={{ marginBottom: 4 }}><Text strong>描述</Text></div>
                      {editMode ? (
                        <Input value={formDesc} onChange={e => setFormDesc(e.target.value)} placeholder="场景描述（可选）" />
                      ) : (
                        <Text type="secondary">{selectedScenario?.description || '无描述'}</Text>
                      )}
                    </Col>
                  </Row>
                </Card>

                {/* Capability package selector */}
                {renderCapabilityInfo()}

                {/* Phase config table */}
                <Card size="small" title="杀伤链各环节配置">
                  <Table<PhaseRow>
                    columns={columns}
                    dataSource={tableData}
                    pagination={false}
                    bordered
                    size="middle"
                    scroll={{ x: 'max-content' }}
                  />
                </Card>

                {/* Force overview below table */}
                {renderForceOverview()}
              </Space>
            ) : (
              <Card style={{ minHeight: 640, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Empty description="请选择一个场景查看，或点击「新增博弈场景」创建" />
              </Card>
            )}
          </Col>
        </Row>
      </Space>

      {/* Game Tree Editor Drawer */}
      {treeEditorPhase && (
        <GameTreeEditor
          open={!!treeEditorPhase}
          phaseLabel={
            KILL_CHAIN_PHASES.find(p => p.key === treeEditorPhase)?.label
            ?? SCENARIO_PHASES.find(p => p.key === treeEditorPhase)?.label
            ?? treeEditorPhase
          }
          initialTree={phasesConfig[treeEditorPhase]?.game_tree ?? null}
          showInfoSet={phasesConfig[treeEditorPhase]?.information_type === 'incomplete'}
          redTactics={phasesConfig[treeEditorPhase]?.red_tactics ?? []}
          blueTactics={phasesConfig[treeEditorPhase]?.blue_tactics ?? []}
          onSave={(gt) => {
            updatePhaseField(treeEditorPhase, 'game_tree', gt)
            setTreeEditorPhase(null)
          }}
          onClose={() => setTreeEditorPhase(null)}
        />
      )}
    </Spin>
  )
}

export default ScenarioPage
