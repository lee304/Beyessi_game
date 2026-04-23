import type { GameTree, GameTreeNode } from '@/types/core'
import type { LayoutNode } from './types'
import { NODE_W, NODE_H, LEVEL_H, H_GAP, RED } from './types'

/** Get depth of a node by BFS from root. */
export function getDepth(tree: GameTree, targetId: string): number {
  if (!tree.root || targetId === tree.root) return 0
  const queue: Array<{ id: string; depth: number }> = [{ id: tree.root, depth: 0 }]
  const visited = new Set<string>([tree.root])
  while (queue.length > 0) {
    const { id, depth } = queue.shift()!
    const node = tree.nodes[id]
    if (!node) continue
    for (const childId of Object.values(node.children)) {
      if (childId === targetId) return depth + 1
      if (!visited.has(childId)) {
        visited.add(childId)
        queue.push({ id: childId, depth: depth + 1 })
      }
    }
  }
  return 0
}

/** Red at even depth, blue at odd depth. */
export function playerAtDepth(depth: number): string {
  return depth % 2 === 0 ? RED : '蓝方'
}

/** Get max depth across all nodes. */
export function getMaxDepth(tree: GameTree): number {
  if (!tree.root || !tree.nodes[tree.root]) return 0
  let maxD = 0
  const stack: Array<{ id: string; depth: number }> = [{ id: tree.root, depth: 0 }]
  while (stack.length > 0) {
    const { id, depth } = stack.pop()!
    if (depth > maxD) maxD = depth
    const node = tree.nodes[id]
    if (!node) continue
    for (const childId of Object.values(node.children)) {
      stack.push({ id: childId, depth: depth + 1 })
    }
  }
  return maxD
}

/** Collect all descendant node IDs (not including the node itself). */
export function collectDescendants(nodes: Record<string, GameTreeNode>, nodeId: string): string[] {
  const result: string[] = []
  const stack = [nodeId]
  while (stack.length > 0) {
    const cur = stack.pop()!
    const node = nodes[cur]
    if (!node) continue
    for (const childId of Object.values(node.children)) {
      result.push(childId)
      stack.push(childId)
    }
  }
  return result
}

/** Find parent of a node. Returns null if root or not found. */
export function findParent(tree: GameTree, targetId: string): string | null {
  for (const [id, node] of Object.entries(tree.nodes)) {
    for (const childId of Object.values(node.children)) {
      if (childId === targetId) return id
    }
  }
  return null
}

/** Generate next sequential node ID. */
export function nextId(nodes: Record<string, GameTreeNode>): string {
  let max = -1
  for (const id of Object.keys(nodes)) {
    const m = id.match(/^n_(\d+)$/)
    if (m) max = Math.max(max, parseInt(m[1], 10))
  }
  return `n_${max + 1}`
}

/** Deep clone a GameTree. */
export function clone(t: GameTree): GameTree {
  return JSON.parse(JSON.stringify(t))
}

/** Compute tree layout positions. */
export function computeLayout(tree: GameTree): LayoutNode[] {
  if (!tree.root || !tree.nodes[tree.root]) return []
  const positions: Record<string, { x: number; y: number; depth: number }> = {}
  let leafIdx = 0

  function lay(id: string, depth: number): { min: number; max: number } {
    const node = tree.nodes[id]
    if (!node) return { min: 0, max: 0 }
    const childIds = Object.values(node.children)
    if (childIds.length === 0) {
      const x = leafIdx * (NODE_W + H_GAP)
      positions[id] = { x, y: depth * LEVEL_H, depth }
      leafIdx++
      return { min: x, max: x }
    }
    let mn = Infinity, mx = -Infinity
    for (const cid of childIds) {
      const b = lay(cid, depth + 1)
      mn = Math.min(mn, b.min)
      mx = Math.max(mx, b.max)
    }
    const x = (mn + mx) / 2
    positions[id] = { x, y: depth * LEVEL_H, depth }
    return { min: mn, max: mx }
  }

  lay(tree.root, 0)
  return Object.entries(positions).map(([id, p]) => ({ id, ...p }))
}
