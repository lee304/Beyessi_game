import React, { useState, useEffect, useCallback, useMemo } from 'react'
import {
  Card, Button, Tabs, Modal, Form, Input, InputNumber, Select,
  Space, Typography, Upload, Spin, Drawer, List, Popconfirm,
  message, Empty, Timeline, Tooltip, Tag,
} from 'antd'
import {
  PlusOutlined, ImportOutlined, ExportOutlined, ReloadOutlined,
  DeleteOutlined, SaveOutlined, HistoryOutlined,
  FileExcelOutlined, FolderOpenOutlined, CloseOutlined,
  InsertRowBelowOutlined, InsertRowRightOutlined,
} from '@ant-design/icons'
import type { UploadProps } from 'antd'
import { cptApi } from '@/services/api'
import { KILL_CHAIN_PHASES, type CptTable } from '@/types/killchain'
import './CptPage.css'

const { Text } = Typography

const PHASE_PAIRS = [
  { from: 'discover', to: 'locate', label: '发现→定位' },
  { from: 'locate', to: 'track', label: '定位→跟踪' },
  { from: 'track', to: 'aim', label: '跟踪→瞄准' },
  { from: 'aim', to: 'engage_attack', label: '瞄准→交战(攻)' },
  { from: 'aim', to: 'engage_defend', label: '瞄准→交战(防)' },
  { from: 'engage_attack', to: 'assess', label: '交战(攻)→评估' },
  { from: 'engage_defend', to: 'assess', label: '交战(防)→评估' },
] as const

/* ------------------------------------------------------------------ */
/*  Heatmap color: strong saturation so values are visually distinct    */
/* ------------------------------------------------------------------ */

const heatBg = (v: number): string => {
  if (v >= 1.0) return 'rgba(64, 196, 255, 0.35)'
  if (v >= 0.85) return 'rgba(0, 230, 118, 0.30)'
  if (v >= 0.7) return 'rgba(0, 230, 118, 0.22)'
  if (v >= 0.5) return 'rgba(255, 215, 64, 0.25)'
  if (v >= 0.3) return 'rgba(255, 171, 64, 0.22)'
  if (v >= 0.15) return 'rgba(255, 82, 82, 0.18)'
  return 'rgba(255, 82, 82, 0.12)'
}

const heatFg = (v: number): string => {
  if (v >= 1.0) return '#80d8ff'
  if (v >= 0.85) return '#69f0ae'
  if (v >= 0.7) return '#a5d6a7'
  if (v >= 0.5) return '#fff176'
  if (v >= 0.3) return '#ffcc80'
  return '#ef9a9a'
}

/* ------------------------------------------------------------------ */
/*  Matrix helpers                                                     */
/* ------------------------------------------------------------------ */

function parseMatrix(associations: Record<string, number>) {
  const srcSet = new Set<string>()
  const tgtSet = new Set<string>()
  for (const key of Object.keys(associations)) {
    const [s, t] = key.split('→')
    if (s) srcSet.add(s)
    if (t) tgtSet.add(t)
  }
  const sources = [...srcSet]
  const targets = [...tgtSet]
  const matrix: number[][] = sources.map(src =>
    targets.map(tgt => associations[`${src}→${tgt}`] ?? 0)
  )
  return { sources, targets, matrix }
}

function buildAssociations(
  sources: string[], targets: string[], matrix: number[][],
): Record<string, number> {
  const result: Record<string, number> = {}
  for (let i = 0; i < sources.length; i++)
    for (let j = 0; j < targets.length; j++)
      result[`${sources[i]}→${targets[j]}`] = matrix[i][j]
  return result
}

/* ------------------------------------------------------------------ */
/*  Component                                                          */
/* ------------------------------------------------------------------ */

const CptPage: React.FC = () => {
  const [activePair, setActivePair] = useState(0)
  const [tables, setTables] = useState<CptTable[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  const [sources, setSources] = useState<string[]>([])
  const [targets, setTargets] = useState<string[]>([])
  const [matrix, setMatrix] = useState<number[][]>([])

  const [modalOpen, setModalOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [versions, setVersions] = useState<Array<{ version: number; created_at: string }>>([])
  const [form] = Form.useForm()

  // Excel folder import drawer
  const [excelDrawerOpen, setExcelDrawerOpen] = useState(false)
  const [excelFiles, setExcelFiles] = useState<Array<{ name: string; size_bytes: number; modified: number }>>([])
  const [excelLoading, setExcelLoading] = useState(false)

  // Row/column add modal
  const [addModalOpen, setAddModalOpen] = useState(false)
  const [addType, setAddType] = useState<'row' | 'col'>('row')
  const [addForm] = Form.useForm()

  const currentPair = PHASE_PAIRS[activePair]
  const selectedTable = tables.find(t => t.id === selectedId) ?? null

  const loadTables = useCallback(async () => {
    setLoading(true)
    try {
      const res = await cptApi.list()
      const all = (res.data.cpt_tables ?? res.data ?? []) as CptTable[]
      const filtered = all.filter(
        t => t.from_phase === currentPair.from && t.to_phase === currentPair.to
      )
      setTables(filtered)
      // Auto-select first table
      if (filtered.length > 0 && !filtered.find(t => t.id === selectedId)) {
        const first = filtered[0]
        setSelectedId(first.id)
        const parsed = parseMatrix(first.associations)
        setSources(parsed.sources)
        setTargets(parsed.targets)
        setMatrix(parsed.matrix)
      }
    } catch {
      message.error('加载CPT表失败')
    } finally {
      setLoading(false)
    }
  }, [currentPair, selectedId])

  useEffect(() => { loadTables() }, [loadTables])

  useEffect(() => {
    setSelectedId(null)
    setSources([])
    setTargets([])
    setMatrix([])
  }, [activePair])

  const selectTable = (table: CptTable) => {
    setSelectedId(table.id)
    const parsed = parseMatrix(table.associations)
    setSources(parsed.sources)
    setTargets(parsed.targets)
    setMatrix(parsed.matrix)
  }

  const handleCellChange = useCallback((ri: number, ci: number, value: number) => {
    setMatrix(prev => {
      const next = prev.map(row => [...row])
      next[ri][ci] = value
      return next
    })
  }, [])

  const handleSave = async () => {
    if (!selectedId) return
    setSaving(true)
    try {
      const associations = buildAssociations(sources, targets, matrix)
      await cptApi.update(selectedId, { associations })
      message.success('保存成功')
      loadTables()
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleCreate = () => {
    form.resetFields()
    form.setFieldsValue({ from_phase: currentPair.from, to_phase: currentPair.to })
    setModalOpen(true)
  }

  const handleSubmitCreate = async () => {
    try {
      const values = await form.validateFields()
      await cptApi.create({
        name: values.name,
        from_phase: values.from_phase,
        to_phase: values.to_phase,
        associations: {},
      })
      message.success('CPT表已创建')
      setModalOpen(false)
      loadTables()
    } catch {
      message.error('创建失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await cptApi.delete(id)
      message.success('已删除')
      if (selectedId === id) {
        setSelectedId(null)
        setSources([])
        setTargets([])
        setMatrix([])
      }
      loadTables()
    } catch {
      message.error('删除失败')
    }
  }

  const handleImport: UploadProps['beforeUpload'] = (file) => {
    const reader = new FileReader()
    reader.onload = async (e) => {
      try {
        const data = JSON.parse(e.target?.result as string)
        const arr = Array.isArray(data) ? data : [data]
        await cptApi.import(arr)
        message.success(`成功导入 ${arr.length} 个CPT表`)
        loadTables()
      } catch {
        message.error('导入失败')
      }
    }
    reader.readAsText(file)
    return false
  }

  const handleExport = async () => {
    try {
      const res = await cptApi.export()
      const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `cpt_tables_${Date.now()}.json`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      message.error('导出失败')
    }
  }

  /* -- Excel import/export handlers -- */

  const handleImportExcel: UploadProps['beforeUpload'] = (file) => {
    (async () => {
      try {
        const res = await cptApi.importExcelUpload(file)
        const { action, name } = res.data as { action: string; name: string }
        message.success(`${action === 'updated' ? '更新' : '新建'} CPT表: ${name}`)
        loadTables()
      } catch {
        message.error('Excel导入失败')
      }
    })()
    return false
  }

  const handleExportExcel = async () => {
    if (!selectedId) return
    try {
      const res = await cptApi.exportExcel(selectedId)
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `CPT_${selectedTable?.name ?? 'export'}.xlsx`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      message.error('导出Excel失败')
    }
  }

  const handleShowExcelFolder = async () => {
    setExcelLoading(true)
    setExcelDrawerOpen(true)
    try {
      const res = await cptApi.excelFiles()
      setExcelFiles(res.data.files ?? [])
    } catch {
      message.error('获取本地文件列表失败')
    } finally {
      setExcelLoading(false)
    }
  }

  const handleImportExcelFile = async (filename: string) => {
    try {
      const res = await cptApi.importExcelFolder(filename)
      const d = res.data as { imported: number; updated: number; errors: string[] }
      message.success(`导入完成: 新建 ${d.imported}, 更新 ${d.updated}`)
      loadTables()
    } catch {
      message.error('导入失败')
    }
  }

  const handleImportAllExcelFiles = async () => {
    try {
      const res = await cptApi.importExcelFolder()
      const d = res.data as { imported: number; updated: number; errors: string[] }
      message.success(`批量导入完成: 新建 ${d.imported}, 更新 ${d.updated}`)
      if (d.errors.length > 0) {
        message.warning(`${d.errors.length} 个文件导入失败`)
      }
      loadTables()
    } catch {
      message.error('批量导入失败')
    }
  }

  /* -- Row/Column CRUD handlers -- */

  const openAddModal = (type: 'row' | 'col') => {
    setAddType(type)
    addForm.resetFields()
    setAddModalOpen(true)
  }

  const handleAddSubmit = async () => {
    try {
      const { name } = await addForm.validateFields()
      const trimmed = name.trim()
      if (!trimmed) return
      if (trimmed.includes('→')) {
        message.error('名称不能包含 "→" 字符')
        return
      }
      if (addType === 'row') {
        if (sources.includes(trimmed)) {
          message.error('该行名称已存在')
          return
        }
        setSources(prev => [...prev, trimmed])
        setMatrix(prev => [...prev, new Array(targets.length).fill(0.0)])
      } else {
        if (targets.includes(trimmed)) {
          message.error('该列名称已存在')
          return
        }
        setTargets(prev => [...prev, trimmed])
        setMatrix(prev => prev.map(row => [...row, 0.0]))
      }
      setAddModalOpen(false)
      message.success(`已添加${addType === 'row' ? '行' : '列'}: ${trimmed}`)
    } catch {
      // validation failed
    }
  }

  const handleDeleteRow = (idx: number) => {
    setSources(prev => prev.filter((_, i) => i !== idx))
    setMatrix(prev => prev.filter((_, i) => i !== idx))
  }

  const handleDeleteCol = (idx: number) => {
    setTargets(prev => prev.filter((_, i) => i !== idx))
    setMatrix(prev => prev.map(row => row.filter((_, i) => i !== idx)))
  }

  const handleShowVersions = async () => {
    if (!selectedId) return
    try {
      const res = await cptApi.versions(selectedId)
      setVersions(res.data.versions ?? res.data ?? [])
      setDrawerOpen(true)
    } catch {
      message.error('获取版本历史失败')
    }
  }

  const phaseLabel = (key: string) => KILL_CHAIN_PHASES.find(p => p.key === key)?.label ?? key

  const dimensionText = useMemo(() => {
    if (!sources.length || !targets.length) return ''
    return `${sources.length} × ${targets.length} = ${sources.length * targets.length}`
  }, [sources, targets])

  return (
    <Spin spinning={loading}>
      <div className="cpt-page">
        {/* ===== Top bar: tabs + table selector + actions ===== */}
        <Card size="small" className="cpt-topbar">
          <div className="cpt-topbar-inner">
            <Tabs
              activeKey={String(activePair)}
              onChange={k => { setActivePair(Number(k)) }}
              items={PHASE_PAIRS.map((p, i) => ({ key: String(i), label: p.label }))}
              style={{ marginBottom: 0 }}
            />
            <div className="cpt-topbar-actions">
              {tables.length > 0 && (
                <Select
                  value={selectedId ?? undefined}
                  onChange={id => {
                    const t = tables.find(x => x.id === id)
                    if (t) selectTable(t)
                  }}
                  style={{ width: 220 }}
                  size="small"
                  options={tables.map(t => ({
                    value: t.id,
                    label: `${t.name} (v${t.version})`,
                  }))}
                />
              )}
              {selectedTable && (
                <>
                  <Button size="small" icon={<HistoryOutlined />} onClick={handleShowVersions}>版本</Button>
                  <Button size="small" icon={<DeleteOutlined />} danger
                    onClick={() => handleDelete(selectedTable.id)}>删除</Button>
                  <Button type="primary" size="small" icon={<SaveOutlined />}
                    loading={saving} onClick={handleSave}>保存</Button>
                </>
              )}
              <div className="cpt-topbar-sep" />
              <Button size="small" icon={<PlusOutlined />} onClick={handleCreate}>新增</Button>
              <Upload accept=".json" showUploadList={false} beforeUpload={handleImport}>
                <Button size="small" icon={<ImportOutlined />}>导入</Button>
              </Upload>
              <Upload accept=".xlsx" showUploadList={false} beforeUpload={handleImportExcel}>
                <Button size="small" icon={<FileExcelOutlined />}>导入Excel</Button>
              </Upload>
              <Button size="small" icon={<FolderOpenOutlined />} onClick={handleShowExcelFolder}>加载本地</Button>
              {selectedTable && (
                <Button size="small" icon={<ExportOutlined />} onClick={handleExportExcel}>导出Excel</Button>
              )}
              <Button size="small" icon={<ExportOutlined />} onClick={handleExport}>导出JSON</Button>
              <Button size="small" icon={<ReloadOutlined />} onClick={loadTables} />
            </div>
          </div>
        </Card>

        {/* ===== Matrix info bar ===== */}
        {selectedTable && sources.length > 0 && (
          <div className="cpt-info-bar">
            <Tag color="blue">{phaseLabel(currentPair.from)} (行 {sources.length})</Tag>
            <span className="cpt-info-arrow">→</span>
            <Tag color="green">{phaseLabel(currentPair.to)} (列 {targets.length})</Tag>
            <Tag>{dimensionText} 条关联</Tag>
            <Button size="small" icon={<InsertRowBelowOutlined />}
              onClick={() => openAddModal('row')}>添加行</Button>
            <Button size="small" icon={<InsertRowRightOutlined />}
              onClick={() => openAddModal('col')}>添加列</Button>
            <div className="cpt-legend">
              <span className="cpt-legend-item" style={{ background: 'rgba(255, 82, 82, 0.18)', color: '#ef9a9a' }}>&lt;0.3</span>
              <span className="cpt-legend-item" style={{ background: 'rgba(255, 171, 64, 0.22)', color: '#ffcc80' }}>0.3</span>
              <span className="cpt-legend-item" style={{ background: 'rgba(255, 215, 64, 0.25)', color: '#fff176' }}>0.5</span>
              <span className="cpt-legend-item" style={{ background: 'rgba(0, 230, 118, 0.22)', color: '#a5d6a7' }}>0.7</span>
              <span className="cpt-legend-item" style={{ background: 'rgba(0, 230, 118, 0.30)', color: '#69f0ae' }}>0.85</span>
              <span className="cpt-legend-item" style={{ background: 'rgba(64, 196, 255, 0.35)', color: '#80d8ff' }}>1.0</span>
            </div>
          </div>
        )}

        {/* ===== Matrix table ===== */}
        {selectedTable && sources.length > 0 ? (
          <div className="cpt-matrix-wrap">
            <table className="cpt-matrix">
              <thead>
                <tr>
                  <th className="cpt-corner">
                    <div className="cpt-corner-from">{phaseLabel(currentPair.from)} ↓</div>
                    <div className="cpt-corner-to">{phaseLabel(currentPair.to)} →</div>
                    <div className="cpt-corner-line" />
                  </th>
                  {targets.map((tgt, j) => (
                    <th key={j} className="cpt-col-header">
                      <Tooltip title={tgt} placement="top">
                        <span>{tgt}</span>
                      </Tooltip>
                      <Popconfirm
                        title={`删除列 "${tgt}"?`}
                        onConfirm={() => handleDeleteCol(j)}
                        okText="删除"
                        cancelText="取消"
                      >
                        <span className="cpt-col-delete"><CloseOutlined /></span>
                      </Popconfirm>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sources.map((src, i) => (
                  <tr key={i}>
                    <td className="cpt-row-header">
                      <Tooltip title={src} placement="right">
                        <span>{src}</span>
                      </Tooltip>
                      <Popconfirm
                        title={`删除行 "${src}"?`}
                        onConfirm={() => handleDeleteRow(i)}
                        okText="删除"
                        cancelText="取消"
                      >
                        <span className="cpt-row-delete"><CloseOutlined /></span>
                      </Popconfirm>
                    </td>
                    {targets.map((tgt, j) => {
                      const val = matrix[i]?.[j] ?? 0
                      const isSelf = src === tgt
                      return (
                        <td
                          key={j}
                          className={`cpt-cell${isSelf ? ' cpt-cell-self' : ''}`}
                          style={{ background: heatBg(val) }}
                        >
                          {isSelf ? (
                            <span className="cpt-cell-self-val">{val.toFixed(2)}</span>
                          ) : (
                            <InputNumber
                              min={0} max={1} step={0.01} precision={2}
                              value={val}
                              size="small"
                              variant="borderless"
                              className="cpt-cell-input"
                              style={{ color: heatFg(val), fontWeight: val >= 0.7 ? 600 : 400 }}
                              onChange={v => handleCellChange(i, j, v ?? 0)}
                            />
                          )}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Card style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <Empty description={tables.length === 0 ? '当前环节暂无CPT表，请新增' : '请选择一个CPT表'} />
          </Card>
        )}
      </div>

      {/* Create Modal */}
      <Modal
        title="新增CPT表"
        open={modalOpen}
        onOk={handleSubmitCreate}
        onCancel={() => setModalOpen(false)}
        width={480}
        okText="创建"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="如：发现→定位 CPT表v1" />
          </Form.Item>
          <Form.Item name="from_phase" label="源环节" rules={[{ required: true }]}>
            <Select options={KILL_CHAIN_PHASES.map(p => ({ value: p.key, label: p.label }))} />
          </Form.Item>
          <Form.Item name="to_phase" label="目标环节" rules={[{ required: true }]}>
            <Select options={KILL_CHAIN_PHASES.map(p => ({ value: p.key, label: p.label }))} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Version History Drawer */}
      <Drawer
        title="版本历史"
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        width={360}
      >
        {versions.length === 0 ? (
          <Empty description="暂无历史版本" />
        ) : (
          <Timeline
            items={versions.map(v => ({
              children: (
                <Space direction="vertical" size={2}>
                  <Text strong>版本 {v.version}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {new Date(v.created_at).toLocaleString('zh-CN')}
                  </Text>
                </Space>
              ),
            }))}
          />
        )}
      </Drawer>

      {/* Excel Folder Drawer */}
      <Drawer
        title="本地CPT表文件"
        open={excelDrawerOpen}
        onClose={() => setExcelDrawerOpen(false)}
        width={480}
        extra={
          <Button size="small" type="primary" onClick={handleImportAllExcelFiles}>
            全部导入
          </Button>
        }
      >
        <Spin spinning={excelLoading}>
          {excelFiles.length === 0 ? (
            <Empty description="目录中没有 .xlsx 文件" />
          ) : (
            <List
              size="small"
              dataSource={excelFiles}
              renderItem={item => (
                <List.Item
                  actions={[
                    <Button
                      key="import"
                      size="small"
                      type="link"
                      onClick={() => handleImportExcelFile(item.name)}
                    >
                      导入
                    </Button>,
                  ]}
                >
                  <List.Item.Meta
                    title={<Text style={{ fontSize: 13 }}>{item.name}</Text>}
                    description={
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {(item.size_bytes / 1024).toFixed(1)} KB
                      </Text>
                    }
                  />
                </List.Item>
              )}
            />
          )}
        </Spin>
      </Drawer>

      {/* Add Row/Column Modal */}
      <Modal
        title={addType === 'row' ? '添加行 (源战法)' : '添加列 (目标战法)'}
        open={addModalOpen}
        onOk={handleAddSubmit}
        onCancel={() => setAddModalOpen(false)}
        width={400}
        okText="添加"
        cancelText="取消"
      >
        <Form form={addForm} layout="vertical">
          <Form.Item
            name="name"
            label="战法名称"
            rules={[{ required: true, message: '请输入战法名称' }]}
          >
            <Input placeholder="输入战法名称" autoFocus />
          </Form.Item>
        </Form>
      </Modal>
    </Spin>
  )
}

export default CptPage
