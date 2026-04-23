import React, { useState, useEffect, useCallback } from 'react'
import {
  Card, Button, Tabs, List, Modal, Form, Input, InputNumber, Select,
  Table, Space, Typography, Row, Col, Popconfirm, Upload, Spin, Drawer,
  message, Empty, Badge, Timeline, Tooltip,
} from 'antd'
import {
  PlusOutlined, ImportOutlined, ExportOutlined, ReloadOutlined,
  DeleteOutlined, SaveOutlined, HistoryOutlined, UndoOutlined,
  PlusCircleOutlined, MinusCircleOutlined, FileExcelOutlined,
} from '@ant-design/icons'
import type { UploadProps } from 'antd'
import { tacticsApi } from '@/services/api'
import { KILL_CHAIN_PHASES, type TacticsLibrary, type KillChainPhase } from '@/types/killchain'

const { Text } = Typography

const cellColor = (v: number): string => {
  if (v >= 0.7) return 'rgba(0, 230, 118, 0.15)'
  if (v >= 0.4) return 'rgba(255, 171, 64, 0.12)'
  return 'rgba(255, 82, 82, 0.10)'
}

const cellBorderColor = (v: number): string => {
  if (v >= 0.7) return 'rgba(0, 230, 118, 0.3)'
  if (v >= 0.4) return 'rgba(255, 171, 64, 0.25)'
  return 'rgba(255, 82, 82, 0.2)'
}

const TacticsPage: React.FC = () => {
  const [activePhase, setActivePhase] = useState<KillChainPhase>('discover')
  const [libraries, setLibraries] = useState<TacticsLibrary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  // Editable state for the selected library
  const [editRedTactics, setEditRedTactics] = useState<string[]>([])
  const [editBlueTactics, setEditBlueTactics] = useState<string[]>([])
  const [editMatrix, setEditMatrix] = useState<number[][]>([])

  const [modalOpen, setModalOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [versions, setVersions] = useState<Array<{ version: number; created_at: string; data: unknown }>>([])
  const [form] = Form.useForm()

  const selectedLib = libraries.find(l => l.id === selectedId) ?? null

  const loadLibraries = useCallback(async () => {
    setLoading(true)
    try {
      const res = await tacticsApi.list(activePhase)
      setLibraries(res.data.tactics ?? res.data ?? [])
    } catch {
      message.error('加载战法库失败')
    } finally {
      setLoading(false)
    }
  }, [activePhase])

  useEffect(() => { loadLibraries() }, [loadLibraries])

  useEffect(() => {
    setSelectedId(null)
    setEditMatrix([])
    setEditRedTactics([])
    setEditBlueTactics([])
  }, [activePhase])

  const selectLibrary = (lib: TacticsLibrary) => {
    setSelectedId(lib.id)
    setEditRedTactics([...lib.red_tactics])
    setEditBlueTactics([...lib.blue_tactics])
    setEditMatrix(lib.matrix.map(row => [...row]))
  }

  const handleCellChange = (rowIdx: number, colIdx: number, value: number | null) => {
    setEditMatrix(prev => {
      const next = prev.map(row => [...row])
      next[rowIdx][colIdx] = value ?? 0
      return next
    })
  }

  const handleAddRow = () => {
    const name = prompt('请输入红方战法名称:')
    if (!name) return
    setEditRedTactics(prev => [...prev, name])
    setEditMatrix(prev => [...prev, new Array(editBlueTactics.length).fill(0.5)])
  }

  const handleAddCol = () => {
    const name = prompt('请输入蓝方战法名称:')
    if (!name) return
    setEditBlueTactics(prev => [...prev, name])
    setEditMatrix(prev => prev.map(row => [...row, 0.5]))
  }

  const handleRemoveRow = (idx: number) => {
    setEditRedTactics(prev => prev.filter((_, i) => i !== idx))
    setEditMatrix(prev => prev.filter((_, i) => i !== idx))
  }

  const handleRemoveCol = (idx: number) => {
    setEditBlueTactics(prev => prev.filter((_, i) => i !== idx))
    setEditMatrix(prev => prev.map(row => row.filter((_, i) => i !== idx)))
  }

  const handleSave = async () => {
    if (!selectedId) return
    setSaving(true)
    try {
      await tacticsApi.update(selectedId, {
        red_tactics: editRedTactics,
        blue_tactics: editBlueTactics,
        matrix: editMatrix,
      })
      message.success('保存成功（已自动备份版本）')
      loadLibraries()
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleCreate = () => {
    form.resetFields()
    form.setFieldsValue({ phase: activePhase })
    setModalOpen(true)
  }

  const handleSubmitCreate = async () => {
    try {
      const values = await form.validateFields()
      const redArr = (values.red_tactics_str as string).split(/[,，]/).map((s: string) => s.trim()).filter(Boolean)
      const blueArr = (values.blue_tactics_str as string).split(/[,，]/).map((s: string) => s.trim()).filter(Boolean)
      await tacticsApi.create({
        name: values.name,
        phase: values.phase,
        red_tactics: redArr,
        blue_tactics: blueArr,
        matrix: redArr.map(() => blueArr.map(() => 0.5)),
      })
      message.success('战法库已创建')
      setModalOpen(false)
      loadLibraries()
    } catch {
      message.error('创建失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await tacticsApi.delete(id)
      message.success('已删除')
      if (selectedId === id) {
        setSelectedId(null)
        setEditMatrix([])
      }
      loadLibraries()
    } catch {
      message.error('删除失败')
    }
  }

  const handleImport: UploadProps['beforeUpload'] = (file) => {
    const doImport = async () => {
      try {
        const res = await tacticsApi.importExcelUpload(file as unknown as File, activePhase)
        const data = res.data
        message.success(`成功导入 ${data.imported} 个战法库`)
        loadLibraries()
      } catch {
        message.error('导入失败，请检查 Excel 文件格式')
      }
    }
    doImport()
    return false
  }

  const handleExport = async () => {
    try {
      const res = await tacticsApi.exportExcel(activePhase)
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      const phaseLabel: Record<string, string> = {
        discover: '发现', locate: '定位', track: '跟踪',
        aim: '瞄准', engage_attack: '红攻蓝防',
        engage_defend: '红防蓝攻', assess: '评估',
      }
      a.download = `${phaseLabel[activePhase] ?? activePhase}环节战法库.xlsx`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      message.error('导出失败')
    }
  }

  const [excelFolders, setExcelFolders] = useState<Array<{ name: string; xlsx_count: number }>>([])
  const [excelModalOpen, setExcelModalOpen] = useState(false)
  const [importingExcel, setImportingExcel] = useState(false)

  const handleOpenExcelImport = async () => {
    try {
      const res = await tacticsApi.excelFolders()
      const folders = res.data.folders ?? []
      if (folders.length === 0) {
        message.warning('战法库目录下没有包含 Excel 文件的子文件夹')
        return
      }
      setExcelFolders(folders)
      setExcelModalOpen(true)
    } catch {
      message.error('获取 Excel 文件夹列表失败')
    }
  }

  const handleImportExcelFolder = (folderName: string) => {
    Modal.confirm({
      title: '确认从 Excel 覆盖战法库？',
      content: (
        <span>
          此操作将用 <strong>{folderName}</strong> 中的 Excel 数据
          <strong style={{ color: '#ff4d4f' }}>覆盖</strong>
          数据库中对应阶段的现有矩阵值。
          <br />
          当前数据将自动备份为历史版本，可通过"版本历史"恢复。
        </span>
      ),
      okText: '确认覆盖',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        setImportingExcel(true)
        try {
          const res = await tacticsApi.importExcelFolder(folderName)
          const data = res.data
          const msg = data.updated > 0 && data.inserted > 0
            ? `已更新 ${data.updated} 个、新增 ${data.inserted} 个战法库`
            : data.updated > 0
            ? `已用 Excel 数据覆盖更新 ${data.updated} 个战法库`
            : `成功新增 ${data.inserted} 个战法库`
          message.success(msg)
          setExcelModalOpen(false)
          loadLibraries()
        } catch (err: unknown) {
          const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
          message.error(detail ?? '导入失败')
        } finally {
          setImportingExcel(false)
        }
      },
    })
  }

  const handleShowVersions = async () => {
    if (!selectedId) return
    try {
      const res = await tacticsApi.versions(selectedId)
      setVersions(res.data.versions ?? res.data ?? [])
      setDrawerOpen(true)
    } catch {
      message.error('获取版本历史失败')
    }
  }

  const handleRestore = async (ver: number) => {
    if (!selectedId) return
    try {
      await tacticsApi.restore(selectedId, ver)
      message.success(`已恢复到版本 ${ver}`)
      setDrawerOpen(false)
      loadLibraries()
      // Reload selected
      const res = await tacticsApi.get(selectedId)
      selectLibrary(res.data)
    } catch {
      message.error('恢复失败')
    }
  }

  // Build table columns for matrix editor
  const matrixColumns = [
    {
      title: <Text strong style={{ fontSize: 13 }}>红方↓ / 蓝方→</Text>,
      dataIndex: 'redTactic',
      key: 'redTactic',
      width: 140,
      fixed: 'left' as const,
      render: (text: string, _: unknown, idx: number) => (
        <Space>
          <Text strong style={{ fontSize: 13 }}>{text}</Text>
          <Tooltip title="删除此行">
            <MinusCircleOutlined
              style={{ color: 'var(--color-danger)', cursor: 'pointer', fontSize: 14 }}
              onClick={() => handleRemoveRow(idx)}
            />
          </Tooltip>
        </Space>
      ),
    },
    ...editBlueTactics.map((bt, colIdx) => ({
      title: (
        <Space size={2}>
          <Text style={{ fontSize: 12 }}>{bt}</Text>
          <Tooltip title="删除此列">
            <MinusCircleOutlined
              style={{ color: 'var(--color-danger)', cursor: 'pointer', fontSize: 12 }}
              onClick={() => handleRemoveCol(colIdx)}
            />
          </Tooltip>
        </Space>
      ),
      dataIndex: `col_${colIdx}`,
      key: `col_${colIdx}`,
      width: 100,
      render: (_: unknown, __: unknown, rowIdx: number) => {
        const val = editMatrix[rowIdx]?.[colIdx] ?? 0
        return (
          <InputNumber
            min={0} max={1} step={0.01} precision={2}
            value={val}
            size="small"
            style={{
              width: 72,
              background: cellColor(val),
              border: `1px solid ${cellBorderColor(val)}`,
            }}
            onChange={(v) => handleCellChange(rowIdx, colIdx, v)}
          />
        )
      },
    })),
  ]

  const matrixData = editRedTactics.map((rt, i) => ({
    key: i,
    redTactic: rt,
    ...Object.fromEntries(editBlueTactics.map((_, j) => [`col_${j}`, editMatrix[i]?.[j] ?? 0])),
  }))

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Phase Tabs */}
        <Card size="small">
          <Tabs
            activeKey={activePhase}
            onChange={(k) => setActivePhase(k as KillChainPhase)}
            items={KILL_CHAIN_PHASES.map(p => ({
              key: p.key,
              label: <span style={{ color: p.color }}>{p.label}</span>,
            }))}
          />
        </Card>

        {/* Toolbar */}
        <Card size="small">
          <Space wrap>
            <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>新增战法库</Button>
            <Upload accept=".xlsx" showUploadList={false} beforeUpload={handleImport}>
              <Button icon={<ImportOutlined />}>一键导入</Button>
            </Upload>
            <Button icon={<FileExcelOutlined />} onClick={handleOpenExcelImport} style={{ color: '#217346' }}>加载Excel战法库</Button>
            <Button icon={<ExportOutlined />} onClick={handleExport}>一键导出</Button>
            <Button icon={<ReloadOutlined />} onClick={loadLibraries}>刷新</Button>
          </Space>
        </Card>

        {/* Main: List + Matrix */}
        <Row gutter={16} style={{ height: 'calc(100vh - 220px)' }}>
          <Col span={6} style={{ height: '100%' }}>
            <Card title="战法库列表" size="small" style={{ height: '100%', overflow: 'auto' }}>
              {libraries.length === 0 ? (
                <Empty description="暂无战法库" image={Empty.PRESENTED_IMAGE_SIMPLE} />
              ) : (
                <List
                  dataSource={libraries}
                  renderItem={(lib) => (
                    <List.Item
                      style={{
                        cursor: 'pointer',
                        background: selectedId === lib.id ? 'rgba(94, 181, 204, 0.08)' : undefined,
                        borderRadius: 6,
                        padding: '6px 10px',
                        marginBottom: 4,
                      }}
                      onClick={() => selectLibrary(lib)}
                      actions={[
                        <Popconfirm key="del" title="确定删除？" onConfirm={() => handleDelete(lib.id)}>
                          <DeleteOutlined onClick={e => e.stopPropagation()} style={{ color: 'var(--color-danger)' }} />
                        </Popconfirm>,
                      ]}
                    >
                      <List.Item.Meta
                        title={<Text>{lib.name}</Text>}
                        description={
                          <Space size={4}>
                            <Badge count={`v${lib.version}`} style={{ backgroundColor: '#87d068' }} />
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {lib.red_tactics.length}×{lib.blue_tactics.length}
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

          <Col span={18} style={{ height: '100%' }}>
            <Card
              title={selectedLib ? `矩阵编辑 — ${selectedLib.name}` : '矩阵编辑器'}
              size="small"
              style={{ height: '100%', overflow: 'auto' }}
              extra={
                selectedLib && (
                  <Space>
                    <Button size="small" icon={<PlusCircleOutlined />} onClick={handleAddRow}>添加红方战法</Button>
                    <Button size="small" icon={<PlusCircleOutlined />} onClick={handleAddCol}>添加蓝方战法</Button>
                    <Button size="small" icon={<HistoryOutlined />} onClick={handleShowVersions}>版本历史</Button>
                    <Button type="primary" size="small" icon={<SaveOutlined />} loading={saving} onClick={handleSave}>保存</Button>
                  </Space>
                )
              }
            >
              {selectedLib ? (
                <Table
                  columns={matrixColumns}
                  dataSource={matrixData}
                  pagination={false}
                  bordered
                  size="small"
                  scroll={{ x: 'max-content' }}
                />
              ) : (
                <Empty description="请选择一个战法库进行编辑" />
              )}
            </Card>
          </Col>
        </Row>
      </Space>

      {/* Create Modal */}
      <Modal
        title="新增战法库"
        open={modalOpen}
        onOk={handleSubmitCreate}
        onCancel={() => setModalOpen(false)}
        width={520}
        okText="创建"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="如：发现环节战法库v1" />
          </Form.Item>
          <Form.Item name="phase" label="所属环节" rules={[{ required: true }]}>
            <Select options={KILL_CHAIN_PHASES.map(p => ({ value: p.key, label: p.label }))} />
          </Form.Item>
          <Form.Item
            name="red_tactics_str"
            label="红方战法（逗号分隔）"
            rules={[{ required: true, message: '请输入红方战法' }]}
          >
            <Input placeholder="雷达扫描, 卫星侦察, T18无人机" />
          </Form.Item>
          <Form.Item
            name="blue_tactics_str"
            label="蓝方战法（逗号分隔）"
            rules={[{ required: true, message: '请输入蓝方战法' }]}
          >
            <Input placeholder="电磁静默, 充气假目标, 烟雾遮蔽" />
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
                  <Button
                    size="small"
                    icon={<UndoOutlined />}
                    onClick={() => handleRestore(v.version)}
                  >
                    恢复此版本
                  </Button>
                </Space>
              ),
            }))}
          />
        )}
      </Drawer>

      {/* Excel Folder Import Modal */}
      <Modal
        title="从 Excel 文件夹导入战法库"
        open={excelModalOpen}
        onCancel={() => setExcelModalOpen(false)}
        footer={null}
        width={480}
      >
        <List
          loading={importingExcel}
          dataSource={excelFolders}
          renderItem={(folder) => (
            <List.Item
              actions={[
                <Button
                  key="import"
                  type="primary"
                  size="small"
                  icon={<FileExcelOutlined />}
                  loading={importingExcel}
                  onClick={() => handleImportExcelFolder(folder.name)}
                >
                  一键导入
                </Button>,
              ]}
            >
              <List.Item.Meta
                title={folder.name}
                description={`${folder.xlsx_count} 个 Excel 文件`}
              />
            </List.Item>
          )}
        />
      </Modal>
    </Spin>
  )
}

export default TacticsPage
