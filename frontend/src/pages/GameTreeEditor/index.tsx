import React, { useCallback } from 'react'
import {
  Drawer, Button, Space, Row, Col, Alert, message,
} from 'antd'
import { CheckCircleOutlined, WarningOutlined, ThunderboltOutlined } from '@ant-design/icons'
import type { Props } from './types'
import { useGameTree } from './useGameTree'
import { validateGameTree } from '@/utils/gameTreeValidation'
import StageToolbar from './StageToolbar'
import TreeCanvas from './TreeCanvas'
import PropertyPanel from './PropertyPanel'

const GameTreeEditor: React.FC<Props> = ({
  open, phaseLabel, initialTree, showInfoSet,
  redTactics, blueTactics, payoffMatrix, onSave, onClose,
}) => {
  const {
    tree, selectedId, setSelectedId, layout, dragOffsets, stageCount, nodeCount, termCount,
    errors, setErrors,
    addBranch, removeBranch, renameBranch, addQuickBranch,
    updatePayoff, updateInfoSet, deleteNode,
    updateDragOffset,
    addStage, removeStage, resetToDefault,
    validate,
  } = useGameTree(initialTree, redTactics, blueTactics, open)

  const handleSave = useCallback(() => {
    const errs = validateGameTree(tree)
    if (errs.length > 0) {
      setErrors(errs)
      message.error('博弈树存在错误，请修正后保存')
      return
    }
    onSave(tree)
    message.success('博弈树已保存')
  }, [tree, onSave, setErrors])

  // Determine if adding a stage is possible (need tactics for the next player)
  const nextStageDepth = stageCount
  const nextStageTactics = nextStageDepth % 2 === 0 ? redTactics : blueTactics
  const canAddStage = nextStageTactics.length > 0
  const canRemoveStage = stageCount > 1

  const sel = selectedId ? tree.nodes[selectedId] ?? null : null

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={`配置博弈树 — ${phaseLabel}`}
      width="90%"
      destroyOnClose
      extra={
        <Space>
          <Button icon={<CheckCircleOutlined />} onClick={validate}>验证</Button>
          <Button type="primary" onClick={handleSave}>确认保存</Button>
        </Space>
      }
    >
      {/* Stage controls toolbar */}
      <StageToolbar
        stageCount={stageCount}
        nodeCount={nodeCount}
        termCount={termCount}
        redTacticsCount={redTactics.length}
        blueTacticsCount={blueTactics.length}
        canAddStage={canAddStage}
        canRemoveStage={canRemoveStage}
        onAddStage={addStage}
        onRemoveStage={removeStage}
        onReset={() => resetToDefault(2)}
        onValidate={validate}
      />

      {/* Main content area */}
      <Row gutter={16} style={{ height: 'calc(100% - 100px)' }}>
        {/* Canvas area */}
        <Col
          span={sel ? 18 : 24}
          style={{
            height: '100%',
            overflow: 'auto',
            background: '#0d1117',
            borderRadius: 8,
            padding: 8,
            transition: 'all 0.2s',
          }}
        >
          <TreeCanvas
            tree={tree}
            layout={layout}
            dragOffsets={dragOffsets}
            selectedId={selectedId}
            redTactics={redTactics}
            blueTactics={blueTactics}
            onSelectNode={setSelectedId}
            onAddQuickBranch={addQuickBranch}
            onPayoffChange={updatePayoff}
            onDragOffset={updateDragOffset}
          />
        </Col>

        {/* Property panel (only when a node is selected) */}
        {sel && selectedId && (
          <Col span={6} style={{ height: '100%', overflow: 'auto' }}>
            <PropertyPanel
              tree={tree}
              selectedId={selectedId}
              node={sel}
              showInfoSet={showInfoSet}
              redTactics={redTactics}
              blueTactics={blueTactics}
              onAddBranch={addBranch}
              onRemoveBranch={removeBranch}
              onRenameBranch={renameBranch}
              onPayoffChange={updatePayoff}
              onInfoSetChange={updateInfoSet}
              onDeleteNode={deleteNode}
              onSelectNode={setSelectedId}
            />
          </Col>
        )}
      </Row>

      {/* Validation alerts */}
      {errors.length > 0 && (
        <Alert
          type="error"
          icon={<WarningOutlined />}
          showIcon
          style={{ marginTop: 12 }}
          message={`${errors.length} 个验证错误`}
          description={
            <ul style={{ margin: 0, paddingLeft: 20 }}>
              {errors.map((e, i) => <li key={i}>{e}</li>)}
            </ul>
          }
        />
      )}
      {errors.length === 0 && nodeCount > 0 && (
        <Alert
          type="success"
          icon={<CheckCircleOutlined />}
          showIcon
          style={{ marginTop: 12 }}
          message={`博弈树就绪 (${nodeCount} 节点, ${termCount} 终端)`}
        />
      )}
    </Drawer>
  )
}

export default GameTreeEditor
