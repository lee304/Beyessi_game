import React from 'react'
import {
  Space, Typography, Tag, Divider, Select, Row, Col,
  InputNumber, Button, Popconfirm, Tooltip,
} from 'antd'
import { DeleteOutlined } from '@ant-design/icons'
import type { GameTree, GameTreeNode } from '@/types/core'
import { PLAYERS, RED } from './types'
import { getDepth, playerAtDepth, findParent } from './treeLayout'

const { Text } = Typography

interface PropertyPanelProps {
  tree: GameTree
  selectedId: string
  node: GameTreeNode
  showInfoSet: boolean
  redTactics: string[]
  blueTactics: string[]
  onAddBranch: (parentId: string, tacticName: string) => void
  onRemoveBranch: (parentId: string, tacticName: string) => void
  onRenameBranch: (parentId: string, oldTactic: string, newTactic: string) => void
  onPayoffChange: (nodeId: string, player: string, value: number) => void
  onInfoSetChange: (nodeId: string, value: string | null) => void
  onDeleteNode: (nodeId: string) => void
  onSelectNode: (id: string | null) => void
}

const PropertyPanel: React.FC<PropertyPanelProps> = ({
  tree, selectedId, node, showInfoSet,
  redTactics, blueTactics,
  onAddBranch, onRemoveBranch, onRenameBranch, onPayoffChange,
  onInfoSetChange, onDeleteNode, onSelectNode,
}) => {
  const depth = getDepth(tree, selectedId)
  const player = playerAtDepth(depth)
  const isRed = player === RED
  const isTerm = node.is_terminal
  const tactics = isRed ? redTactics : blueTactics
  const usedTactics = new Set(node.actions ?? [])
  const availableTactics = tactics.filter(t => !usedTactics.has(t))

  // Find this node's parent and the action key leading to this node
  const parentId = findParent(tree, selectedId)
  const parentNode = parentId ? tree.nodes[parentId] : null
  let currentTactic: string | null = null
  if (parentNode) {
    for (const [act, cid] of Object.entries(parentNode.children)) {
      if (cid === selectedId) { currentTactic = act; break }
    }
  }
  // Tactics available for renaming: same player as parent's depth
  const parentDepth = parentId ? getDepth(tree, parentId) : -1
  const parentPlayerTactics = parentDepth >= 0
    ? (parentDepth % 2 === 0 ? redTactics : blueTactics)
    : []
  const parentUsedTactics = new Set(parentNode?.actions ?? [])
  // Options: current tactic + any unused tactics from the parent's perspective
  const renameOptions = parentPlayerTactics.filter(
    t => t === currentTactic || !parentUsedTactics.has(t),
  )

  return (
    <div
      style={{
        background: '#141922',
        borderRadius: 8,
        padding: 16,
        height: '100%',
        overflow: 'auto',
      }}
    >
      <Space direction="vertical" style={{ width: '100%' }} size="small">
        {/* Node identity */}
        <Row justify="space-between" align="middle">
          <Col><Tag>{selectedId}</Tag></Col>
          <Col>
            <Tag color={isTerm ? 'purple' : isRed ? 'red' : 'blue'}>
              {isTerm ? '终端节点' : `${player}决策`}
            </Tag>
          </Col>
        </Row>

        {/* Edit this node's tactic (non-root nodes) */}
        {parentId && currentTactic && renameOptions.length > 1 && (
          <>
            <Divider style={{ margin: '8px 0' }} />
            <Text strong style={{ color: '#8a95a8', fontSize: 12 }}>当前战法</Text>
            <Select
              size="small"
              style={{ width: '100%', marginTop: 4 }}
              value={currentTactic}
              onChange={(v: string) => onRenameBranch(parentId, currentTactic!, v)}
              options={renameOptions.map(t => ({ value: t, label: t }))}
              showSearch
              optionFilterProp="label"
            />
          </>
        )}

        <Divider style={{ margin: '8px 0' }} />

        {/* Decision node: branches */}
        {!isTerm && (
          <>
            <Text strong style={{ color: isRed ? '#ff6b6b' : '#4dabf7', fontSize: 12 }}>
              {player}战法分支
            </Text>

            {(node.actions ?? []).map(tactic => {
              // Options for renaming this branch: current + unused tactics
              const branchRenameOptions = tactics.filter(
                t => t === tactic || !usedTactics.has(t),
              )
              return (
                <Row key={tactic} align="middle" gutter={4} style={{ marginBottom: 4 }}>
                  <Col flex="auto">
                    {branchRenameOptions.length > 1 ? (
                      <Select
                        size="small"
                        style={{ width: '100%' }}
                        value={tactic}
                        onChange={(v: string) => onRenameBranch(selectedId, tactic, v)}
                        options={branchRenameOptions.map(t => ({ value: t, label: t }))}
                        showSearch
                        optionFilterProp="label"
                      />
                    ) : (
                      <Tag color={isRed ? 'red' : 'blue'} style={{ margin: 0 }}>{tactic}</Tag>
                    )}
                  </Col>
                <Col>
                  {node.children[tactic] && (
                    <Tooltip title={`跳转到 ${node.children[tactic]}`}>
                      <Tag
                        color="green"
                        style={{ cursor: 'pointer', margin: 0 }}
                        onClick={() => onSelectNode(node.children[tactic])}
                      >
                        → {node.children[tactic]}
                      </Tag>
                    </Tooltip>
                  )}
                </Col>
                <Col>
                  <Popconfirm
                    title={`删除分支 "${tactic}" 及其子树？`}
                    onConfirm={() => onRemoveBranch(selectedId, tactic)}
                  >
                    <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                  </Popconfirm>
                </Col>
              </Row>
              )
            })}

            {/* Add specific branch by selection */}
            {availableTactics.length > 0 && (
              <Select
                size="small"
                style={{ width: '100%', marginTop: 4 }}
                placeholder={`选择${player}战法添加分支`}
                value={undefined}
                onChange={(v: string) => onAddBranch(selectedId, v)}
                options={availableTactics.map(t => ({ value: t, label: t }))}
                showSearch
                optionFilterProp="label"
              />
            )}

            {/* Info set */}
            {showInfoSet && (
              <>
                <Divider style={{ margin: '8px 0' }} />
                <Text strong style={{ color: '#8a95a8', fontSize: 12 }}>信息集</Text>
                <Select
                  size="small"
                  style={{ width: '100%' }}
                  mode="tags"
                  maxCount={1}
                  value={node.information_set ? [node.information_set] : []}
                  onChange={v => onInfoSetChange(selectedId, v[0] ?? null)}
                  placeholder="如: h1（同一信息集填相同值）"
                />
              </>
            )}
          </>
        )}

        {/* Terminal node: payoffs (backup editor for precision) */}
        {isTerm && (
          <>
            <Text strong style={{ color: '#8a95a8', fontSize: 12 }}>收益值</Text>
            {PLAYERS.map(p => (
              <Row key={p} align="middle" gutter={8} style={{ marginBottom: 4 }}>
                <Col span={6}>
                  <Text style={{ fontSize: 12, color: p === RED ? '#ff6b6b' : '#4dabf7' }}>{p}</Text>
                </Col>
                <Col span={18}>
                  <InputNumber
                    size="small"
                    style={{ width: '100%' }}
                    value={node.payoffs?.[p] ?? 0}
                    onChange={v => onPayoffChange(selectedId, p, v ?? 0)}
                    step={0.1}
                  />
                </Col>
              </Row>
            ))}

            {availableTactics.length > 0 && (
              <>
                <Divider style={{ margin: '8px 0' }} />
                <Text strong style={{ color: '#9b59b6', fontSize: 12 }}>展开为决策节点</Text>
                <Select
                  size="small"
                  style={{ width: '100%', marginTop: 4 }}
                  placeholder={`选择${player}战法展开`}
                  value={undefined}
                  onChange={(v: string) => onAddBranch(selectedId, v)}
                  options={availableTactics.map(t => ({ value: t, label: t }))}
                  showSearch
                  optionFilterProp="label"
                />
              </>
            )}
          </>
        )}

        <Divider style={{ margin: '8px 0' }} />
        <Popconfirm title="确定删除此节点及其所有子节点？" onConfirm={() => onDeleteNode(selectedId)}>
          <Button danger size="small" icon={<DeleteOutlined />} block>删除此节点</Button>
        </Popconfirm>
      </Space>
    </div>
  )
}

export default PropertyPanel
