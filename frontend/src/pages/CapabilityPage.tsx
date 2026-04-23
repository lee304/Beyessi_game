import React, { useState, useEffect, useCallback } from 'react'
import {
  Card, Button, List, Tag, Tabs, Modal, Form, Input, Select, Alert,
  Space, Typography, Row, Col, Popconfirm, Upload, Spin, message, Empty, Divider, Badge,
} from 'antd'
import {
  PlusOutlined, ImportOutlined, ExportOutlined, ReloadOutlined,
  DeleteOutlined, EditOutlined, FileTextOutlined, FolderOpenOutlined,
  ThunderboltOutlined, SaveOutlined,
} from '@ant-design/icons'
import type { UploadProps } from 'antd'
import { capabilityApi, tacticsApi, phaseBlueTacticsApi } from '@/services/api'
import { KILL_CHAIN_PHASES, type CapabilityPackage, type KillChainPhase, type PhaseTactics } from '@/types/killchain'

const { Text } = Typography
const { TextArea } = Input

const CapabilityPage: React.FC = () => {
  const [packages, setPackages] = useState<CapabilityPackage[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [summary, setSummary] = useState<Record<string, PhaseTactics>>({})
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [editingPkg, setEditingPkg] = useState<CapabilityPackage | null>(null)
  const [form] = Form.useForm()

  // Tactics options from tactics library, keyed by phase
  const [tacticsOptions, setTacticsOptions] = useState<Record<string, { red: string[]; blue: string[] }>>({})

  // Shared blue tactics (independent of capability packages)
  const [sharedBlueTactics, setSharedBlueTactics] = useState<Record<string, string[]>>({})
  const [blueTacticsLoading, setBlueTacticsLoading] = useState(false)
  // Per-phase editing state: which phase is currently being edited
  const [editingPhase, setEditingPhase] = useState<string | null>(null)
  const [editingBlueValues, setEditingBlueValues] = useState<string[]>([])
  // Per-phase red tactics editing state (per-package, independent of blue)
  const [editingRedPhase, setEditingRedPhase] = useState<string | null>(null)
  const [editingRedValues, setEditingRedValues] = useState<string[]>([])

  const selectedPkg = packages.find(p => p.id === selectedId) ?? null

  const loadTacticsOptions = useCallback(async () => {
    const results: Record<string, { red: string[]; blue: string[] }> = {}
    const requests = KILL_CHAIN_PHASES.map(async (phase) => {
      try {
        const res = await tacticsApi.options(phase.key)
        results[phase.key] = {
          red: res.data.red_tactics ?? [],
          blue: res.data.blue_tactics ?? [],
        }
      } catch {
        results[phase.key] = { red: [], blue: [] }
      }
    })
    await Promise.all(requests)
    setTacticsOptions(results)
  }, [])

  const loadBlueTactics = useCallback(async () => {
    try {
      const res = await phaseBlueTacticsApi.list()
      setSharedBlueTactics(res.data.phases ?? {})
    } catch {
      // silent — will show empty
    }
  }, [])

  const loadData = useCallback(async () => {
    setLoading(true)
    try {
      const [pkgRes, sumRes] = await Promise.all([
        capabilityApi.list(),
        capabilityApi.summary(),
      ])
      setPackages(pkgRes.data.capabilities ?? pkgRes.data ?? [])
      setSummary(sumRes.data.summary ?? sumRes.data ?? {})
    } catch {
      message.error('加载能力包数据失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadData(); loadTacticsOptions(); loadBlueTactics() }, [loadData, loadTacticsOptions, loadBlueTactics])

  // Reset red tactics editing state when switching packages
  useEffect(() => { setEditingRedPhase(null) }, [selectedId])

  /** Randomly sample blue tactics for all phases, save to backend, and refresh. */
  const handleSampleBlueTactics = async () => {
    setBlueTacticsLoading(true)
    try {
      const res = await phaseBlueTacticsApi.sample(8)
      setSharedBlueTactics(res.data.phases ?? {})
      // Also refresh summary since blue tactics changed
      const sumRes = await capabilityApi.summary()
      setSummary(sumRes.data.summary ?? sumRes.data ?? {})
      message.success('已随机抽取各环节蓝方战法（8个/环节）')
    } catch {
      message.error('抽取蓝方战法失败')
    } finally {
      setBlueTacticsLoading(false)
    }
  }

  /** Save edited blue tactics for a specific phase. */
  const handleSaveBluePhase = async (phase: string, tactics: string[]) => {
    try {
      await phaseBlueTacticsApi.update(phase, tactics)
      setSharedBlueTactics(prev => ({ ...prev, [phase]: tactics }))
      setEditingPhase(null)
      // Refresh summary
      const sumRes = await capabilityApi.summary()
      setSummary(sumRes.data.summary ?? sumRes.data ?? {})
      message.success('蓝方战法已更新')
    } catch {
      message.error('更新失败')
    }
  }

  /** Save edited red tactics for a specific phase of the selected package. */
  const handleSaveRedPhase = async (phase: string, tactics: string[]) => {
    if (!selectedPkg) return
    try {
      const updatedKillChain: Record<string, PhaseTactics> = {}
      for (const p of KILL_CHAIN_PHASES) {
        const existing = getPhaseTactics(selectedPkg, p.key)
        updatedKillChain[p.key] = p.key === phase
          ? { red_tactics: tactics, blue_tactics: [] }
          : { red_tactics: [...existing.red_tactics], blue_tactics: [] }
      }
      await capabilityApi.update(selectedPkg.id, { kill_chain: updatedKillChain })
      setEditingRedPhase(null)
      await loadData()
      message.success('红方战法已更新')
    } catch {
      message.error('更新红方战法失败')
    }
  }

  const handleCreate = () => {
    setEditingPkg(null)
    form.resetFields()
    setModalOpen(true)
  }

  const handleEdit = (pkg: CapabilityPackage) => {
    setEditingPkg(pkg)
    setEditingRedPhase(null)
    const fields: Record<string, unknown> = {
      name: pkg.name,
      description: pkg.description,
    }
    for (const p of KILL_CHAIN_PHASES) {
      const val = pkg.kill_chain[p.key]
      if (val && typeof val === 'object' && !Array.isArray(val)) {
        fields[`${p.key}_red`] = val.red_tactics ?? []
      } else if (Array.isArray(val)) {
        fields[`${p.key}_red`] = val
      } else {
        fields[`${p.key}_red`] = []
      }
    }
    form.setFieldsValue(fields)
    setModalOpen(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      const kill_chain: Record<string, PhaseTactics> = {}
      for (const phase of KILL_CHAIN_PHASES) {
        kill_chain[phase.key] = {
          red_tactics: values[`${phase.key}_red`] ?? [],
          blue_tactics: [],
        }
      }
      const payload = { name: values.name, description: values.description ?? '', kill_chain }

      if (editingPkg) {
        await capabilityApi.update(editingPkg.id, payload)
        message.success('能力包已更新')
      } else {
        await capabilityApi.create(payload)
        message.success('能力包已创建')
      }
      setModalOpen(false)
      setEditingRedPhase(null)
      loadData()
    } catch {
      message.error('提交失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await capabilityApi.delete(id)
      message.success('已删除')
      if (selectedId === id) setSelectedId(null)
      loadData()
    } catch {
      message.error('删除失败')
    }
  }

  const readJsonFile = (file: File): Promise<unknown[]> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = (e) => {
        try {
          const data = JSON.parse(e.target?.result as string)
          resolve(Array.isArray(data) ? data : [data])
        } catch {
          reject(new Error(`${file.name}: JSON 格式错误`))
        }
      }
      reader.onerror = () => reject(new Error(`${file.name}: 读取失败`))
      reader.readAsText(file)
    })

  const handleImport: UploadProps['beforeUpload'] = (file) => {
    readJsonFile(file).then(async (arr) => {
      await capabilityApi.import(arr)
      message.success(`成功导入 ${arr.length} 个能力包`)
      loadData()
    }).catch(() => {
      message.error('导入失败，请检查 JSON 格式')
    })
    return false
  }

  const folderImportedRef = React.useRef(false)

  const handleFolderImport: UploadProps['beforeUpload'] = (_file, fileList) => {
    if (folderImportedRef.current) return false
    folderImportedRef.current = true
    setTimeout(() => { folderImportedRef.current = false }, 500)

    const jsonFiles = fileList.filter(f => f.name.endsWith('.json'))
    if (jsonFiles.length === 0) {
      message.warning('文件夹中没有找到 JSON 文件')
      return false
    }
    Promise.all(jsonFiles.map(f => readJsonFile(f as unknown as File)))
      .then(async (results) => {
        const all = results.flat()
        await capabilityApi.import(all)
        message.success(`成功从 ${jsonFiles.length} 个文件中导入 ${all.length} 个能力包`)
        loadData()
      })
      .catch((err) => {
        message.error(`导入失败: ${err.message}`)
      })
    return false
  }

  const handleExport = async () => {
    try {
      const res = await capabilityApi.export()
      const exportData = res.data.capabilities ?? res.data ?? []
      const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `capability_packages_${Date.now()}.json`
      a.click()
      URL.revokeObjectURL(url)
      message.success('导出成功')
    } catch {
      message.error('导出失败')
    }
  }

  /** Get tactics for a phase from the selected package (red only). */
  const getPhaseTactics = (pkg: CapabilityPackage, phaseKey: string): PhaseTactics => {
    const val = pkg.kill_chain[phaseKey as KillChainPhase]
    if (val && typeof val === 'object' && !Array.isArray(val)) {
      return { red_tactics: val.red_tactics ?? [], blue_tactics: [] }
    }
    if (Array.isArray(val)) {
      return { red_tactics: val as string[], blue_tactics: [] }
    }
    return { red_tactics: [], blue_tactics: [] }
  }

  /** Get summary tactics for a phase. Red from packages, blue from shared. */
  const getSummaryTactics = (phaseKey: string): PhaseTactics => {
    const val = summary[phaseKey]
    const red: string[] = val && typeof val === 'object' && 'red_tactics' in val
      ? (val as PhaseTactics).red_tactics as string[]
      : Array.isArray(val) ? val as unknown as string[] : []
    const blue = sharedBlueTactics[phaseKey] ?? []
    return { red_tactics: red, blue_tactics: blue }
  }

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Toolbar */}
        <Card size="small">
          <Space wrap>
            <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>新增能力包</Button>
            <Upload accept=".json" showUploadList={false} beforeUpload={handleImport}>
              <Button icon={<ImportOutlined />}>导入文件</Button>
            </Upload>
            <Upload accept=".json" showUploadList={false} directory beforeUpload={handleFolderImport}>
              <Button icon={<FolderOpenOutlined />}>导入文件夹</Button>
            </Upload>
            <Button icon={<ExportOutlined />} onClick={handleExport}>一键导出</Button>
            <Button icon={<ReloadOutlined />} onClick={loadData}>刷新</Button>
          </Space>
        </Card>

        {/* Main: List + Detail */}
        <Row gutter={16}>
          <Col span={9}>
            <Card title={`能力包列表 (${packages.length})`} size="small" style={{ height: 520, overflow: 'auto' }}>
              {packages.length === 0 ? (
                <Empty description="暂无能力包" />
              ) : (
                <List
                  dataSource={packages}
                  renderItem={(pkg) => (
                    <List.Item
                      style={{
                        cursor: 'pointer',
                        background: selectedId === pkg.id ? 'rgba(94, 181, 204, 0.08)' : undefined,
                        borderRadius: 6,
                        padding: '8px 12px',
                        marginBottom: 4,
                      }}
                      onClick={() => setSelectedId(pkg.id)}
                      actions={[
                        <EditOutlined key="edit" onClick={(e) => { e.stopPropagation(); handleEdit(pkg) }} />,
                        <Popconfirm key="del" title="确定删除此能力包？" onConfirm={() => handleDelete(pkg.id)}>
                          <DeleteOutlined onClick={(e) => e.stopPropagation()} style={{ color: 'var(--color-danger)' }} />
                        </Popconfirm>,
                      ]}
                    >
                      <List.Item.Meta
                        avatar={<FileTextOutlined style={{ fontSize: 16, color: 'var(--text-accent)' }} />}
                        title={pkg.name}
                        description={
                          <Space direction="vertical" size={0}>
                            <Text type="secondary">{pkg.description || '无描述'}</Text>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {new Date(pkg.created_at).toLocaleDateString('zh-CN')}
                            </Text>
                          </Space>
                        }
                      />
                    </List.Item>
                  )}
                />
              )}
            </Card>
          </Col>

          <Col span={15}>
            <Card title="能力包详情" size="small" style={{ height: 520, overflow: 'auto' }}>
              {selectedPkg ? (
                <Tabs
                  items={KILL_CHAIN_PHASES.map(phase => {
                    const pt = getPhaseTactics(selectedPkg, phase.key)
                    const blueList = sharedBlueTactics[phase.key] ?? []
                    const totalCount = pt.red_tactics.length + blueList.length
                    return {
                      key: phase.key,
                      label: (
                        <span>
                          <Badge
                            count={totalCount}
                            size="small"
                            style={{ backgroundColor: phase.color }}
                          >
                            <span style={{ marginRight: 8 }}>{phase.label}</span>
                          </Badge>
                        </span>
                      ),
                      children: (
                        <div style={{ minHeight: 200, padding: '8px 0' }}>
                          <Space direction="vertical" size={12} style={{ width: '100%' }}>
                            {/* Red tactics — per-package, editable */}
                            <div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                                <Text strong style={{ color: 'var(--color-danger)', fontSize: 13 }}>红方战法（本环节·可编辑）</Text>
                                {editingRedPhase !== phase.key && (
                                  <Button
                                    type="link"
                                    size="small"
                                    icon={<EditOutlined />}
                                    onClick={() => {
                                      setEditingRedPhase(phase.key)
                                      setEditingRedValues([...pt.red_tactics])
                                    }}
                                  >
                                    编辑
                                  </Button>
                                )}
                              </div>
                              {editingRedPhase === phase.key ? (
                                <Space direction="vertical" style={{ width: '100%' }} size={8}>
                                  <Select
                                    mode="multiple"
                                    style={{ width: '100%' }}
                                    value={editingRedValues}
                                    onChange={setEditingRedValues}
                                    placeholder={
                                      (tacticsOptions[phase.key]?.red ?? []).length > 0
                                        ? '从战法库中选取红方战法'
                                        : '战法库中暂无红方战法'
                                    }
                                    options={(tacticsOptions[phase.key]?.red ?? []).map(t => ({ value: t, label: t }))}
                                    showSearch
                                    optionFilterProp="label"
                                  />
                                  <Space>
                                    <Button
                                      type="primary"
                                      size="small"
                                      icon={<SaveOutlined />}
                                      onClick={() => handleSaveRedPhase(phase.key, editingRedValues)}
                                    >
                                      保存
                                    </Button>
                                    <Button size="small" onClick={() => setEditingRedPhase(null)}>取消</Button>
                                  </Space>
                                </Space>
                              ) : (
                                pt.red_tactics.length > 0 ? (
                                  <Space wrap size={[8, 8]}>
                                    {pt.red_tactics.map((tactic, i) => (
                                      <Tag key={i} color="red" style={{ fontSize: 12, padding: '2px 8px' }}>
                                        {tactic}
                                      </Tag>
                                    ))}
                                  </Space>
                                ) : (
                                  <Text type="secondary" style={{ fontSize: 12 }}>暂无红方战法，点击编辑配置</Text>
                                )
                              )}
                            </div>
                              {/* Blue tactics — shared, editable */}
                              <div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                                  <Text strong style={{ color: 'var(--color-info)', fontSize: 13 }}>蓝方战法（可编辑）</Text>
                                  {editingPhase !== phase.key && (
                                    <Button
                                      type="link"
                                      size="small"
                                      icon={<EditOutlined />}
                                      onClick={() => {
                                        setEditingPhase(phase.key)
                                        setEditingBlueValues([...(sharedBlueTactics[phase.key] ?? [])])
                                      }}
                                    >
                                      编辑
                                    </Button>
                                  )}
                                </div>
                                {editingPhase === phase.key ? (
                                  <Space direction="vertical" style={{ width: '100%' }} size={8}>
                                    <Select
                                      mode="multiple"
                                      style={{ width: '100%' }}
                                      value={editingBlueValues}
                                      onChange={setEditingBlueValues}
                                      placeholder="选择蓝方战法"
                                      options={(tacticsOptions[phase.key]?.blue ?? []).map(t => ({ value: t, label: t }))}
                                      showSearch
                                      optionFilterProp="label"
                                    />
                                    <Space>
                                      <Button
                                        type="primary"
                                        size="small"
                                        icon={<SaveOutlined />}
                                        onClick={() => handleSaveBluePhase(phase.key, editingBlueValues)}
                                      >
                                        保存
                                      </Button>
                                      <Button size="small" onClick={() => setEditingPhase(null)}>取消</Button>
                                    </Space>
                                  </Space>
                                ) : (
                                  blueList.length > 0 ? (
                                    <Space wrap size={[8, 8]}>
                                      {blueList.map((tactic, i) => (
                                        <Tag key={i} color="blue" style={{ fontSize: 12, padding: '2px 8px' }}>
                                          {tactic}
                                        </Tag>
                                      ))}
                                    </Space>
                                  ) : (
                                    <Text type="secondary" style={{ fontSize: 12 }}>暂无蓝方战法，点击编辑配置</Text>
                                  )
                                )}
                              </div>
                          </Space>
                        </div>
                      ),
                    }
                  })}
                />
              ) : (
                <Empty description="请选择一个能力包查看详情" />
              )}
            </Card>
          </Col>
        </Row>

        {/* Shared blue tactics configuration */}
        <Card
          title="各环节蓝方战法配置（全局共享）"
          size="small"
          extra={
            <Button
              type="primary"
              ghost
              size="small"
              icon={<ThunderboltOutlined />}
              loading={blueTacticsLoading}
              onClick={handleSampleBlueTactics}
            >
              随机抽取蓝方战法（8个/环节）
            </Button>
          }
        >
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message="蓝方战法独立于能力包，各环节配置的蓝方战法与该环节所有能力包共享。点击各环节的「编辑」按钮可修改。"
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {KILL_CHAIN_PHASES.map(phase => {
              const tactics = sharedBlueTactics[phase.key] ?? []
              return (
                <div
                  key={phase.key}
                  style={{
                    background: '#151a28',
                    border: `1px solid ${phase.color}40`,
                    borderLeft: `3px solid ${phase.color}`,
                    borderRadius: 8,
                    padding: '8px 16px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0, minWidth: 90 }}>
                    <Tag color={phase.color} style={{ fontSize: 12, fontWeight: 600, margin: 0 }}>
                      {phase.label}
                    </Tag>
                    <Badge
                      count={tactics.length}
                      style={{ backgroundColor: tactics.length > 0 ? phase.color : '#4a5d73' }}
                    />
                  </div>
                  <div style={{ flex: 1, display: 'flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}>
                    {tactics.length > 0 ? (
                      tactics.map((t, i) => (
                        <Tag key={i} color="blue" style={{ fontSize: 11, margin: 0 }}>{t}</Tag>
                      ))
                    ) : (
                      <Text type="secondary" style={{ fontSize: 12 }}>暂无</Text>
                    )}
                  </div>
                  <Button
                    type="link"
                    size="small"
                    icon={<EditOutlined />}
                    onClick={() => {
                      setEditingPhase(phase.key)
                      setEditingBlueValues([...tactics])
                    }}
                  />
                </div>
              )
            })}
          </div>
        </Card>

        {/* Kill Chain Summary — vertical rows */}
        <Card title="杀伤链战法汇总（所有能力包）" size="small">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
            {KILL_CHAIN_PHASES.map((phase, idx) => {
              const pt = getSummaryTactics(phase.key)
              const totalCount = pt.red_tactics.length + pt.blue_tactics.length
              return (
                <React.Fragment key={phase.key}>
                  {idx > 0 && (
                    <div style={{ display: 'flex', justifyContent: 'flex-start', paddingLeft: 52 }}>
                      <div style={{
                        width: 2, height: 16,
                        background: 'linear-gradient(180deg, rgba(94,181,204,0.3), rgba(94,181,204,0.6))',
                        position: 'relative',
                      }}>
                        <div style={{
                          position: 'absolute', bottom: -3, left: -3, width: 0, height: 0,
                          borderLeft: '4px solid transparent',
                          borderRight: '4px solid transparent',
                          borderTop: '6px solid rgba(94,181,204,0.6)',
                        }} />
                      </div>
                    </div>
                  )}
                  <div style={{
                    background: '#151a28',
                    border: `1px solid ${phase.color}40`,
                    borderLeft: `3px solid ${phase.color}`,
                    borderRadius: 8,
                    padding: '10px 16px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 16,
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0, minWidth: 90 }}>
                      <Tag color={phase.color} style={{ fontSize: 12, fontWeight: 600, margin: 0 }}>
                        {phase.label}
                      </Tag>
                      <Badge
                        count={totalCount}
                        style={{ backgroundColor: totalCount > 0 ? phase.color : '#4a5d73' }}
                      />
                    </div>
                    {totalCount === 0 ? (
                      <Text type="secondary" style={{ fontSize: 12 }}>暂无</Text>
                    ) : (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flex: 1, flexWrap: 'wrap' }}>
                        {pt.red_tactics.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}>
                            {pt.red_tactics.map((t, i) => (
                              <Tag key={`r${i}`} color="red" style={{ fontSize: 11, margin: 0 }}>{t}</Tag>
                            ))}
                          </div>
                        )}
                        {pt.blue_tactics.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}>
                            {pt.blue_tactics.map((t, i) => (
                              <Tag key={`b${i}`} color="blue" style={{ fontSize: 11, margin: 0 }}>{t}</Tag>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </React.Fragment>
              )
            })}
          </div>
        </Card>
      </Space>

      {/* Create/Edit Modal — only red tactics */}
      <Modal
        title={editingPkg ? '编辑能力包' : '新增能力包'}
        open={modalOpen}
        onOk={handleSubmit}
        onCancel={() => setModalOpen(false)}
        width={900}
        okText="确定"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="如：标准作战能力包A" />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <TextArea rows={2} placeholder="能力包描述（可选）" />
          </Form.Item>

          {/* 红方战法按环节配置 */}
          <Divider>
            <Text strong style={{ color: '#ff5252' }}>红方战法配置（按环节变化）</Text>
          </Divider>

          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
            message="蓝方战法已独立管理，不在能力包中配置。请在「各环节蓝方战法配置」区域编辑蓝方战法。"
          />

          {KILL_CHAIN_PHASES.map(phase => {
            const opts = tacticsOptions[phase.key] ?? { red: [], blue: [] }
            return (
              <Form.Item
                key={`${phase.key}_red`}
                name={`${phase.key}_red`}
                label={<Text style={{ color: phase.color }}>{phase.label} — 红方战法</Text>}
                style={{ marginBottom: 8 }}
              >
                <Select
                  mode="multiple"
                  placeholder={opts.red.length > 0 ? '从战法库中选取红方战法' : '战法库中暂无红方战法'}
                  options={opts.red.map(t => ({ value: t, label: t }))}
                  showSearch
                  optionFilterProp="label"
                />
              </Form.Item>
            )
          })}
        </Form>
      </Modal>

      {/* Inline blue tactics edit modal (triggered from phase edit button) */}
      <Modal
        title={`编辑蓝方战法 — ${KILL_CHAIN_PHASES.find(p => p.key === editingPhase)?.label ?? ''}`}
        open={editingPhase !== null}
        onOk={() => editingPhase && handleSaveBluePhase(editingPhase, editingBlueValues)}
        onCancel={() => setEditingPhase(null)}
        width={600}
        okText="保存"
        cancelText="取消"
      >
        <Select
          mode="multiple"
          style={{ width: '100%' }}
          value={editingBlueValues}
          onChange={setEditingBlueValues}
          placeholder="选择蓝方战法"
          options={(tacticsOptions[editingPhase ?? '']?.blue ?? []).map(t => ({ value: t, label: t }))}
          showSearch
          optionFilterProp="label"
        />
      </Modal>
    </Spin>
  )
}

export default CapabilityPage
