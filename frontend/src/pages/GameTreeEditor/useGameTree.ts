import React, { useState, useCallback, useMemo, useEffect } from 'react'
import { message } from 'antd'
import type { GameTree, GameTreeNode } from '@/types/core'
import { PLAYERS, RED } from './types'
import {
  getDepth, playerAtDepth, collectDescendants, findParent,
  nextId, clone, computeLayout,
} from './treeLayout'
import {
  emptyTree, generateDefaultTree, addStage as addStageOp,
  removeStage as removeStageOp, getStageCount,
} from './treeDefaults'
import { validateGameTree } from '@/utils/gameTreeValidation'

export interface DragOffset {
  readonly dx: number
  readonly dy: number
}

interface UseGameTreeReturn {
  tree: GameTree
  selectedId: string | null
  setSelectedId: (id: string | null) => void
  layout: ReturnType<typeof computeLayout>
  dragOffsets: Readonly<Record<string, DragOffset>>
  stageCount: number
  nodeCount: number
  termCount: number
  errors: string[]
  setErrors: (e: string[]) => void
  // Mutations
  addBranch: (parentId: string, tacticName: string) => void
  removeBranch: (parentId: string, tacticName: string) => void
  renameBranch: (parentId: string, oldTactic: string, newTactic: string) => void
  addQuickBranch: (parentId: string) => void
  updatePayoff: (nodeId: string, player: string, value: number) => void
  updateInfoSet: (nodeId: string, value: string | null) => void
  deleteNode: (nodeId: string) => void
  updateDragOffset: (nodeId: string, dx: number, dy: number) => void
  resetDragOffsets: () => void
  // Stage operations
  addStage: () => void
  removeStage: () => void
  resetToDefault: (stages?: number) => void
  // Validation
  validate: () => string[]
}

export function useGameTree(
  initialTree: GameTree | null,
  redTactics: string[],
  blueTactics: string[],
  open: boolean,
): UseGameTreeReturn {
  const [tree, setTree] = useState<GameTree>(emptyTree)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [dragOffsets, setDragOffsets] = useState<Record<string, DragOffset>>({})

  // Initialize tree when drawer opens
  // Use refs to always access latest tactics without re-triggering effect
  const redRef = React.useRef(redTactics)
  const blueRef = React.useRef(blueTactics)
  const initialRef = React.useRef(initialTree)
  redRef.current = redTactics
  blueRef.current = blueTactics
  initialRef.current = initialTree

  useEffect(() => {
    if (open) {
      const init = initialRef.current
      if (init && Object.keys(init.nodes).length > 0) {
        setTree(clone(init))
      } else {
        setTree(generateDefaultTree(2, redRef.current, blueRef.current))
      }
      setSelectedId(null)
      setErrors([])
      setDragOffsets({})
    }
  }, [open])

  const layout = useMemo(() => computeLayout(tree), [tree])
  const stageCount = useMemo(() => getStageCount(tree), [tree])
  const nodeCount = Object.keys(tree.nodes).length
  const termCount = useMemo(
    () => Object.values(tree.nodes).filter(n => n.is_terminal).length,
    [tree],
  )

  const update = useCallback((fn: (t: GameTree) => GameTree) => {
    setTree(prev => fn(clone(prev)))
  }, [])

  // ── Branch operations ──

  const addBranch = useCallback((parentId: string, tacticName: string) => {
    update(t => {
      const parent = t.nodes[parentId]
      if (!parent) return t
      if (parent.actions.includes(tacticName)) {
        message.warning(`战法 "${tacticName}" 已添加`)
        return t
      }
      const childId = nextId(t.nodes)
      const parentDepth = getDepth(t, parentId)
      const childPlayer = playerAtDepth(parentDepth + 1)
      // Determine if child should be terminal (no further tactics available)
      const childTactics = (parentDepth + 1) % 2 === 0 ? redTactics : blueTactics
      const isChildTerminal = childTactics.length === 0

      const child: GameTreeNode = isChildTerminal
        ? {
            id: childId, player: null, is_terminal: true, is_chance: false,
            actions: [], children: {},
            payoffs: { [PLAYERS[0]]: 0, [PLAYERS[1]]: 0 },
            chance_probs: null, information_set: null,
          }
        : {
            id: childId, player: childPlayer, is_terminal: false, is_chance: false,
            actions: [], children: {}, payoffs: null,
            chance_probs: null, information_set: null,
          }

      const updatedParent: GameTreeNode = {
        ...parent,
        is_terminal: false,
        player: parent.player ?? playerAtDepth(parentDepth),
        payoffs: parent.is_terminal ? null : parent.payoffs,
        actions: [...parent.actions, tacticName],
        children: { ...parent.children, [tacticName]: childId },
      }
      return { ...t, nodes: { ...t.nodes, [parentId]: updatedParent, [childId]: child } }
    })
  }, [update, redTactics, blueTactics])

  const removeBranch = useCallback((parentId: string, tacticName: string) => {
    update(t => {
      const parent = t.nodes[parentId]
      if (!parent) return t
      const childId = parent.children[tacticName]
      const newChildren = { ...parent.children }
      delete newChildren[tacticName]
      const newNodes = { ...t.nodes }
      if (childId) {
        const desc = [childId, ...collectDescendants(t.nodes, childId)]
        for (const d of desc) delete newNodes[d]
      }
      const newActions = parent.actions.filter(a => a !== tacticName)
      const isNowTerminal = newActions.length === 0
      newNodes[parentId] = {
        ...parent,
        actions: newActions,
        children: newChildren,
        is_terminal: isNowTerminal,
        player: isNowTerminal ? null : parent.player,
        payoffs: isNowTerminal ? { [PLAYERS[0]]: 0, [PLAYERS[1]]: 0 } : parent.payoffs,
      }
      return { ...t, nodes: newNodes }
    })
  }, [update])

  const renameBranch = useCallback((parentId: string, oldTactic: string, newTactic: string) => {
    if (oldTactic === newTactic) return
    update(t => {
      const parent = t.nodes[parentId]
      if (!parent) return t
      if (!parent.actions.includes(oldTactic)) return t
      if (parent.actions.includes(newTactic)) {
        message.warning(`战法 "${newTactic}" 已存在`)
        return t
      }
      const childId = parent.children[oldTactic]
      const newActions = parent.actions.map(a => a === oldTactic ? newTactic : a)
      const newChildren = { ...parent.children }
      delete newChildren[oldTactic]
      newChildren[newTactic] = childId
      return {
        ...t,
        nodes: {
          ...t.nodes,
          [parentId]: { ...parent, actions: newActions, children: newChildren },
        },
      }
    })
  }, [update])

  const addQuickBranch = useCallback((parentId: string) => {
    const node = tree.nodes[parentId]
    if (!node) return
    const depth = getDepth(tree, parentId)
    const tactics = depth % 2 === 0 ? redTactics : blueTactics
    const used = new Set(node.actions)
    const next = tactics.find(t => !used.has(t))
    if (next) {
      addBranch(parentId, next)
    } else {
      message.warning('所有战法已添加')
    }
  }, [tree, redTactics, blueTactics, addBranch])

  // ── Payoff & info set ──

  const updatePayoff = useCallback((nodeId: string, player: string, value: number) => {
    update(t => {
      const node = t.nodes[nodeId]
      if (!node) return t
      const payoffs = { ...(node.payoffs ?? {}), [player]: value }
      return { ...t, nodes: { ...t.nodes, [nodeId]: { ...node, payoffs } } }
    })
  }, [update])

  const updateInfoSet = useCallback((nodeId: string, value: string | null) => {
    update(t => {
      const node = t.nodes[nodeId]
      if (!node) return t
      return { ...t, nodes: { ...t.nodes, [nodeId]: { ...node, information_set: value } } }
    })
  }, [update])

  // ── Delete ──

  const deleteNode = useCallback((nodeId: string) => {
    update(t => {
      if (nodeId === t.root) return emptyTree()
      const parentId = findParent(t, nodeId)
      if (!parentId) return t
      const parent = t.nodes[parentId]
      if (!parent) return t
      let actionKey: string | null = null
      for (const [act, cid] of Object.entries(parent.children)) {
        if (cid === nodeId) { actionKey = act; break }
      }
      if (!actionKey) return t
      const desc = [nodeId, ...collectDescendants(t.nodes, nodeId)]
      const newNodes = { ...t.nodes }
      for (const d of desc) delete newNodes[d]
      const newChildren = { ...parent.children }
      delete newChildren[actionKey]
      newNodes[parentId] = {
        ...parent,
        actions: parent.actions.filter(a => a !== actionKey),
        children: newChildren,
      }
      return { ...t, nodes: newNodes }
    })
    if (selectedId === nodeId) setSelectedId(null)
  }, [update, selectedId])

  // ── Stage operations ──

  const addStage = useCallback(() => {
    setTree(prev => addStageOp(prev, redTactics, blueTactics))
  }, [redTactics, blueTactics])

  const removeStage = useCallback(() => {
    setTree(prev => removeStageOp(prev))
  }, [])

  const resetToDefault = useCallback((stages: number = 2) => {
    setTree(generateDefaultTree(stages, redTactics, blueTactics))
    setSelectedId(null)
    setErrors([])
    setDragOffsets({})
  }, [redTactics, blueTactics])

  // ── Drag offsets ──

  const updateDragOffset = useCallback((nodeId: string, dx: number, dy: number) => {
    setDragOffsets(prev => ({ ...prev, [nodeId]: { dx, dy } }))
  }, [])

  const resetDragOffsets = useCallback(() => {
    setDragOffsets({})
  }, [])

  // ── Validation ──

  const validate = useCallback((): string[] => {
    const errs = validateGameTree(tree)
    setErrors(errs)
    if (errs.length === 0) message.success('博弈树验证通过')
    return errs
  }, [tree])

  return {
    tree, selectedId, setSelectedId, layout, dragOffsets, stageCount, nodeCount, termCount,
    errors, setErrors,
    addBranch, removeBranch, renameBranch, addQuickBranch,
    updatePayoff, updateInfoSet, deleteNode,
    updateDragOffset, resetDragOffsets,
    addStage, removeStage, resetToDefault,
    validate,
  }
}
