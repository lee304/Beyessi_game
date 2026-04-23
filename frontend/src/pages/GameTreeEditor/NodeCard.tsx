import React from 'react'
import { Button, InputNumber, Tag, Tooltip, Space } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import type { GameTreeNode } from '@/types/core'
import { NODE_W, NODE_H, PLAYERS, RED } from './types'

interface NodeCardProps {
  node: GameTreeNode
  depth: number
  isSelected: boolean
  hasAvailableTactics: boolean
  /** The action/tactic name from parent that leads to this node. Null for root. */
  parentAction: string | null
  onAddQuickBranch: () => void
  onPayoffChange: (player: string, value: number) => void
}

const NodeCard: React.FC<NodeCardProps> = ({
  node, depth, isSelected, hasAvailableTactics, parentAction,
  onAddQuickBranch, onPayoffChange,
}) => {
  const isTerm = node.is_terminal
  const player = depth % 2 === 0 ? RED : '蓝方'
  const isRed = player === RED
  // For root: use parent's player (root itself is Red's turn, so its action is a Red tactic)
  // parentAction tells us which tactic THIS node represents
  const isParentRed = depth > 0 ? (depth - 1) % 2 === 0 : true
  const branchCount = (node.actions ?? []).length

  const bgColor = isTerm ? '#1f1a2e' : isRed ? '#2a1215' : '#0f1a2e'
  const borderColor = isSelected
    ? '#5eb5cc'
    : isTerm ? '#6b5b8a' : isRed ? '#6b2020' : '#1a3a6b'
  const borderWidth = isSelected ? 2.5 : 1.2

  // Truncate long tactic names
  const displayTactic = parentAction
    ? (parentAction.length > 14 ? parentAction.slice(0, 13) + '…' : parentAction)
    : null

  return (
    <div
      style={{
        width: NODE_W,
        height: NODE_H,
        background: bgColor,
        border: `${borderWidth}px solid ${borderColor}`,
        borderRadius: 6,
        cursor: 'grab',
        padding: '5px 8px',
        transition: 'border-color 0.2s',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        userSelect: 'none',
      }}
    >
      {isTerm ? (
        <>
          {/* Terminal node: tactic name + expand button + inline payoffs */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            {displayTactic ? (
              <Tooltip title={parentAction}>
                <Tag color={isParentRed ? 'red' : 'blue'} style={{ margin: 0, fontSize: 10, maxWidth: 110, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {displayTactic}
                </Tag>
              </Tooltip>
            ) : (
              <Tag color="purple" style={{ margin: 0, fontSize: 10 }}>终端</Tag>
            )}
            <Space size={2}>
              <span style={{ color: '#4a5568', fontSize: 8 }}>{node.id}</span>
              <Tooltip title={hasAvailableTactics ? '展开为决策节点' : '无可用战法'}>
                <Button
                  size="small"
                  type="text"
                  icon={<PlusOutlined style={{ fontSize: 11 }} />}
                  disabled={!hasAvailableTactics}
                  onClick={(e) => { e.stopPropagation(); onAddQuickBranch() }}
                  style={{
                    width: 20, height: 20, minWidth: 20, padding: 0,
                    color: hasAvailableTactics ? '#9b59b6' : '#4a5568',
                  }}
                />
              </Tooltip>
            </Space>
          </div>
          <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
            <span style={{ color: '#ff6b6b', fontSize: 10, whiteSpace: 'nowrap' }}>红</span>
            <InputNumber
              size="small"
              style={{ width: 54, fontSize: 11 }}
              value={node.payoffs?.[PLAYERS[0]] ?? 0}
              onChange={v => onPayoffChange(PLAYERS[0], v ?? 0)}
              step={0.1}
              onClick={e => e.stopPropagation()}
            />
            <span style={{ color: '#4dabf7', fontSize: 10, whiteSpace: 'nowrap' }}>蓝</span>
            <InputNumber
              size="small"
              style={{ width: 54, fontSize: 11 }}
              value={node.payoffs?.[PLAYERS[1]] ?? 0}
              onChange={v => onPayoffChange(PLAYERS[1], v ?? 0)}
              step={0.1}
              onClick={e => e.stopPropagation()}
            />
          </div>
        </>
      ) : parentAction ? (
        <>
          {/* Non-root decision node: shows tactic name (this node IS that tactic) + player tag + add */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Tooltip title={parentAction}>
              <span style={{
                color: isParentRed ? '#ff6b6b' : '#4dabf7',
                fontSize: 12, fontWeight: 600,
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                maxWidth: NODE_W - 60,
                display: 'inline-block',
              }}>
                {displayTactic}
              </span>
            </Tooltip>
            <Tooltip title={hasAvailableTactics ? '添加分支' : '所有战法已添加'}>
              <Button
                size="small"
                type="text"
                icon={<PlusOutlined style={{ fontSize: 11 }} />}
                disabled={!hasAvailableTactics}
                onClick={(e) => { e.stopPropagation(); onAddQuickBranch() }}
                style={{
                  width: 20, height: 20, minWidth: 20, padding: 0,
                  color: hasAvailableTactics ? '#5eb5cc' : '#4a5568',
                }}
              />
            </Tooltip>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Tag color={isRed ? 'red' : 'blue'} style={{ margin: 0, fontSize: 10 }}>
              {player}决策
            </Tag>
            <span style={{ color: '#5a6577', fontSize: 9 }}>
              {branchCount > 0 ? `${branchCount}分支` : '无分支'}
            </span>
          </div>
        </>
      ) : (
        <>
          {/* Root node: decision point entry */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Tag color={isRed ? 'red' : 'blue'} style={{ margin: 0, fontSize: 11 }}>
              {player}决策
            </Tag>
            <Space size={4}>
              <span style={{ color: '#4a5568', fontSize: 9 }}>{node.id}</span>
              <Tooltip title={hasAvailableTactics ? '添加分支' : '所有战法已添加'}>
                <Button
                  size="small"
                  type="text"
                  icon={<PlusOutlined style={{ fontSize: 11 }} />}
                  disabled={!hasAvailableTactics}
                  onClick={(e) => { e.stopPropagation(); onAddQuickBranch() }}
                  style={{
                    width: 20, height: 20, minWidth: 20, padding: 0,
                    color: hasAvailableTactics ? '#5eb5cc' : '#4a5568',
                  }}
                />
              </Tooltip>
            </Space>
          </div>
          <div style={{ color: '#8a95a8', fontSize: 11 }}>
            {branchCount > 0 ? `${branchCount} 个分支` : '选择战法添加分支'}
          </div>
        </>
      )}
    </div>
  )
}

export default NodeCard
