import type { GameTree, GameTreeNode } from '@/types/core'
import { PLAYERS, RED } from './types'
import { nextId, clone, getDepth, getMaxDepth, playerAtDepth, collectDescendants } from './treeLayout'

/** Mutable version of GameTree for internal manipulation after clone(). */
interface MutableGameTree {
  root: string
  nodes: Record<string, GameTreeNode>
  players: string[]
}

/** Create an empty tree. */
export function emptyTree(): GameTree {
  return { root: '', nodes: {}, players: [...PLAYERS] }
}

/**
 * Generate a default N-stage game tree.
 *
 * stages=2 produces:
 *   depth 0: root (红方) with branchFactor red branches
 *   depth 1: 蓝方 nodes with branchFactor blue branches each
 *   depth 2: terminal nodes with payoffs (0, 0)
 */
export function generateDefaultTree(
  stages: number,
  redTactics: string[],
  blueTactics: string[],
  branchFactor?: number,
): GameTree {
  const nodes: Record<string, GameTreeNode> = {}
  let counter = 0
  const genId = () => { const id = `n_${counter}`; counter++; return id }

  function buildSubtree(depth: number, maxStages: number): string {
    const id = genId()
    const isTerminal = depth >= maxStages

    if (isTerminal) {
      const payoffs: Record<string, number> = {}
      for (const p of PLAYERS) payoffs[p] = 0
      nodes[id] = {
        id, player: null, is_terminal: true, is_chance: false,
        actions: [], children: {}, payoffs, chance_probs: null, information_set: null,
      }
      return id
    }

    const player = playerAtDepth(depth)
    const tactics = depth % 2 === 0 ? redTactics : blueTactics
    const bf = branchFactor ?? Math.min(2, tactics.length)
    const selectedTactics = tactics.slice(0, bf)

    const actions: string[] = []
    const children: Record<string, string> = {}

    for (const tactic of selectedTactics) {
      const childId = buildSubtree(depth + 1, maxStages)
      actions.push(tactic)
      children[tactic] = childId
    }

    nodes[id] = {
      id, player, is_terminal: false, is_chance: false,
      actions, children, payoffs: null, chance_probs: null, information_set: null,
    }
    return id
  }

  // Handle edge case: no tactics at all
  if (redTactics.length === 0 && blueTactics.length === 0) {
    const rootId = genId()
    nodes[rootId] = {
      id: rootId, player: RED, is_terminal: false, is_chance: false,
      actions: [], children: {}, payoffs: null, chance_probs: null, information_set: null,
    }
    return { root: rootId, nodes, players: [...PLAYERS] }
  }

  const rootId = buildSubtree(0, stages)
  return { root: rootId, nodes, players: [...PLAYERS] }
}

/**
 * Add a stage: convert all terminal nodes to decision nodes,
 * add children using tactics for the appropriate player at that depth.
 */
export function addStage(
  tree: GameTree,
  redTactics: string[],
  blueTactics: string[],
  branchFactor?: number,
): GameTree {
  const t = clone(tree) as MutableGameTree

  // Find all terminal nodes and their depths
  const terminals: Array<{ id: string; depth: number }> = []
  for (const [id, node] of Object.entries(t.nodes)) {
    if (node.is_terminal) {
      terminals.push({ id, depth: getDepth(t as GameTree, id) })
    }
  }

  if (terminals.length === 0) return t as GameTree

  for (const { id, depth } of terminals) {
    const player = playerAtDepth(depth)
    const tactics = depth % 2 === 0 ? redTactics : blueTactics
    const bf = branchFactor ?? Math.min(2, tactics.length)
    const selectedTactics = tactics.slice(0, bf)

    const actions: string[] = []
    const children: Record<string, string> = {}

    for (const tactic of selectedTactics) {
      const childId = nextId(t.nodes)
      const childPayoffs: Record<string, number> = {}
      for (const p of PLAYERS) childPayoffs[p] = 0
      t.nodes[childId] = {
        id: childId, player: null, is_terminal: true, is_chance: false,
        actions: [], children: {}, payoffs: childPayoffs, chance_probs: null, information_set: null,
      }
      actions.push(tactic)
      children[tactic] = childId
    }

    t.nodes[id] = {
      ...t.nodes[id],
      player,
      is_terminal: false,
      actions,
      children,
      payoffs: null,
    }
  }

  return t as GameTree
}

/**
 * Remove the deepest stage: find all nodes at maxDepth-1,
 * remove their children, convert them to terminal nodes.
 */
export function removeStage(tree: GameTree): GameTree {
  const maxD = getMaxDepth(tree)
  if (maxD <= 1) return tree // Can't remove below 1 stage

  const t = clone(tree) as MutableGameTree

  // Find nodes at maxDepth - 1 that have children
  for (const [id, node] of Object.entries(t.nodes)) {
    const depth = getDepth(t as GameTree, id)
    if (depth === maxD - 1 && !node.is_terminal) {
      // Remove all descendants
      const desc = collectDescendants(t.nodes, id)
      for (const d of desc) delete t.nodes[d]

      // Convert to terminal
      const payoffs: Record<string, number> = {}
      for (const p of PLAYERS) payoffs[p] = 0
      t.nodes[id] = {
        ...node,
        is_terminal: true,
        player: null,
        actions: [],
        children: {},
        payoffs,
      }
    }
  }

  return t as GameTree
}

/**
 * Get the number of decision stages (max depth of non-terminal nodes + 1).
 * A tree with decision nodes at depths 0 and 1 has stageCount=2.
 */
export function getStageCount(tree: GameTree): number {
  if (!tree.root || !tree.nodes[tree.root]) return 0
  let maxDecisionDepth = -1
  const stack: Array<{ id: string; depth: number }> = [{ id: tree.root, depth: 0 }]
  while (stack.length > 0) {
    const { id, depth } = stack.pop()!
    const node = tree.nodes[id]
    if (!node) continue
    if (!node.is_terminal) {
      if (depth > maxDecisionDepth) maxDecisionDepth = depth
    }
    for (const childId of Object.values(node.children)) {
      stack.push({ id: childId, depth: depth + 1 })
    }
  }
  return maxDecisionDepth + 1
}
