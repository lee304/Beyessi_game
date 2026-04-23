import React from 'react'
import { Button, Space, Tag, Popconfirm, Typography, Tooltip } from 'antd'
import {
  PlusOutlined, MinusOutlined, CheckCircleOutlined,
  UndoOutlined,
} from '@ant-design/icons'

const { Text } = Typography

interface StageToolbarProps {
  stageCount: number
  nodeCount: number
  termCount: number
  redTacticsCount: number
  blueTacticsCount: number
  canAddStage: boolean
  canRemoveStage: boolean
  onAddStage: () => void
  onRemoveStage: () => void
  onReset: () => void
  onValidate: () => void
}

const StageToolbar: React.FC<StageToolbarProps> = ({
  stageCount, nodeCount, termCount,
  redTacticsCount, blueTacticsCount,
  canAddStage, canRemoveStage,
  onAddStage, onRemoveStage, onReset, onValidate,
}) => {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        marginBottom: 12,
        padding: '8px 12px',
        background: '#141922',
        borderRadius: 6,
        border: '1px solid #2a3345',
      }}
    >
      {/* Left: stage controls */}
      <Space size="middle">
        <Space size={6}>
          <Text style={{ fontSize: 12, color: '#8a95a8' }}>博弈阶段:</Text>
          <Tag color="cyan" style={{ margin: 0, fontWeight: 600 }}>{stageCount}</Tag>
        </Space>

        <Tooltip title={canRemoveStage ? '移除最后一层决策阶段' : '至少保留1个阶段'}>
          <Button
            size="small"
            icon={<MinusOutlined />}
            disabled={!canRemoveStage}
            onClick={onRemoveStage}
          >
            减少阶段
          </Button>
        </Tooltip>

        <Tooltip title={canAddStage ? '在终端节点下添加新的决策阶段' : '没有可用战法'}>
          <Button
            size="small"
            icon={<PlusOutlined />}
            disabled={!canAddStage}
            onClick={onAddStage}
          >
            增加阶段
          </Button>
        </Tooltip>
      </Space>

      {/* Center: stats */}
      <Space size="middle">
        <Text type="secondary" style={{ fontSize: 12 }}>
          {nodeCount} 个节点 / {termCount} 个终端
        </Text>
        <Tag color="red" style={{ margin: 0 }}>红方战法: {redTacticsCount}</Tag>
        <Tag color="blue" style={{ margin: 0 }}>蓝方战法: {blueTacticsCount}</Tag>
      </Space>

      {/* Right: actions */}
      <Space size={8}>
        <Popconfirm title="重置为默认2阶段博弈树？当前修改将丢失。" onConfirm={onReset}>
          <Button size="small" icon={<UndoOutlined />}>重置默认</Button>
        </Popconfirm>
        <Button size="small" icon={<CheckCircleOutlined />} onClick={onValidate}>验证</Button>
      </Space>
    </div>
  )
}

export default StageToolbar
