import React, { useMemo, useRef, useCallback } from 'react'
import type { GameTree } from '@/types/core'
import type { LayoutNode } from './types'
import type { DragOffset } from './useGameTree'
import { NODE_W, NODE_H, CANVAS_PAD } from './types'
import NodeCard from './NodeCard'

interface TreeCanvasProps {
  tree: GameTree
  layout: LayoutNode[]
  dragOffsets: Readonly<Record<string, DragOffset>>
  selectedId: string | null
  redTactics: string[]
  blueTactics: string[]
  onSelectNode: (id: string | null) => void
  onAddQuickBranch: (parentId: string) => void
  onPayoffChange: (nodeId: string, player: string, value: number) => void
  onDragOffset: (nodeId: string, dx: number, dy: number) => void
}

interface EdgeInfo {
  key: string
  x1: number
  y1: number
  x2: number
  y2: number
}

/** Minimum px movement before a mousedown is treated as drag instead of click. */
const DRAG_THRESHOLD = 4

const TreeCanvas: React.FC<TreeCanvasProps> = ({
  tree, layout, dragOffsets, selectedId, redTactics, blueTactics,
  onSelectNode, onAddQuickBranch, onPayoffChange, onDragOffset,
}) => {
  // ── Drag state (refs to avoid re-renders during drag) ──
  const dragRef = useRef<{
    nodeId: string
    startX: number
    startY: number
    origDx: number
    origDy: number
    isDragging: boolean
  } | null>(null)

  const containerRef = useRef<HTMLDivElement>(null)

  const posMap = useMemo(
    () => new Map(layout.map(l => [l.id, l])),
    [layout],
  )

  // Build parentAction map: childId → action name from parent
  const parentActionMap = useMemo((): Map<string, string> => {
    const map = new Map<string, string>()
    for (const [, node] of Object.entries(tree.nodes)) {
      for (const action of node.actions ?? []) {
        const childId = node.children[action]
        if (childId) map.set(childId, action)
      }
    }
    return map
  }, [tree])

  /** Get effective position of a node (layout + drag offset). */
  const getPos = useCallback((id: string) => {
    const l = posMap.get(id)
    if (!l) return { x: 0, y: 0 }
    const off = dragOffsets[id]
    return {
      x: l.x + (off?.dx ?? 0),
      y: l.y + (off?.dy ?? 0),
    }
  }, [posMap, dragOffsets])

  // Compute edges using effective positions
  const edges = useMemo((): EdgeInfo[] => {
    const result: EdgeInfo[] = []
    for (const l of layout) {
      const node = tree.nodes[l.id]
      if (!node) continue
      const parentPos = getPos(l.id)
      for (const action of node.actions ?? []) {
        const childId = node.children[action]
        if (!posMap.has(childId)) continue
        const childPos = getPos(childId)
        result.push({
          key: `${l.id}-${action}`,
          x1: parentPos.x + CANVAS_PAD + NODE_W / 2,
          y1: parentPos.y + CANVAS_PAD + NODE_H,
          x2: childPos.x + CANVAS_PAD + NODE_W / 2,
          y2: childPos.y + CANVAS_PAD,
        })
      }
    }
    return result
  }, [layout, tree, posMap, getPos])

  // Canvas bounds — account for drag offsets
  const canvasBounds = useMemo(() => {
    if (layout.length === 0) return { w: 600, h: 400 }
    let maxX = 0, maxY = 0
    for (const l of layout) {
      const pos = getPos(l.id)
      maxX = Math.max(maxX, pos.x + NODE_W)
      maxY = Math.max(maxY, pos.y + NODE_H)
    }
    return { w: maxX + CANVAS_PAD * 2, h: maxY + CANVAS_PAD * 2 }
  }, [layout, getPos])

  // ── Drag handlers ──

  const handleNodeMouseDown = useCallback((nodeId: string, e: React.MouseEvent) => {
    // Only left button
    if (e.button !== 0) return
    const off = dragOffsets[nodeId]
    dragRef.current = {
      nodeId,
      startX: e.clientX,
      startY: e.clientY,
      origDx: off?.dx ?? 0,
      origDy: off?.dy ?? 0,
      isDragging: false,
    }
  }, [dragOffsets])

  const handleMouseMove = useCallback((e: React.MouseEvent) => {
    const drag = dragRef.current
    if (!drag) return
    const deltaX = e.clientX - drag.startX
    const deltaY = e.clientY - drag.startY
    if (!drag.isDragging) {
      if (Math.abs(deltaX) < DRAG_THRESHOLD && Math.abs(deltaY) < DRAG_THRESHOLD) return
      drag.isDragging = true
    }
    onDragOffset(drag.nodeId, drag.origDx + deltaX, drag.origDy + deltaY)
  }, [onDragOffset])

  const handleMouseUp = useCallback((e: React.MouseEvent) => {
    const drag = dragRef.current
    if (!drag) return
    // If we didn't actually drag, this was a click — select the node
    if (!drag.isDragging) {
      e.stopPropagation()
      onSelectNode(drag.nodeId)
    }
    dragRef.current = null
  }, [onSelectNode])

  const handleMouseLeave = useCallback(() => {
    // End drag if cursor leaves the canvas
    dragRef.current = null
  }, [])

  return (
    <div
      ref={containerRef}
      style={{
        position: 'relative',
        width: canvasBounds.w,
        height: canvasBounds.h,
        minWidth: '100%',
        minHeight: 400,
        cursor: dragRef.current?.isDragging ? 'grabbing' : 'default',
      }}
      onClick={() => onSelectNode(null)}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseLeave}
    >
      {/* Layer 1: SVG edges */}
      <svg
        style={{
          position: 'absolute',
          top: 0, left: 0,
          width: canvasBounds.w,
          height: canvasBounds.h,
          pointerEvents: 'none',
        }}
      >
        {edges.map(e => (
          <line
            key={e.key}
            x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2}
            stroke="#4a5568" strokeWidth={1.5}
          />
        ))}
      </svg>

      {/* Layer 2: Node cards */}
      {layout.map(l => {
        const node = tree.nodes[l.id]
        if (!node) return null
        const depth = l.depth
        const tactics = depth % 2 === 0 ? redTactics : blueTactics
        const usedTactics = new Set(node.actions ?? [])
        const hasAvailable = tactics.some(t => !usedTactics.has(t))
        const parentAction = parentActionMap.get(l.id) ?? null
        const pos = getPos(l.id)

        return (
          <div
            key={l.id}
            style={{
              position: 'absolute',
              left: pos.x + CANVAS_PAD,
              top: pos.y + CANVAS_PAD,
              cursor: 'grab',
            }}
            onMouseDown={(e) => handleNodeMouseDown(l.id, e)}
          >
            <NodeCard
              node={node}
              depth={depth}
              isSelected={l.id === selectedId}
              hasAvailableTactics={hasAvailable}
              parentAction={parentAction}
              onAddQuickBranch={() => onAddQuickBranch(l.id)}
              onPayoffChange={(player, value) => onPayoffChange(l.id, player, value)}
            />
          </div>
        )
      })}
    </div>
  )
}

export default TreeCanvas
