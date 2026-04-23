import type { GameTree, GameTreeNode } from '@/types/core'

export interface LayoutNode {
  readonly id: string
  readonly x: number
  readonly y: number
  readonly depth: number
}

export interface Props {
  open: boolean
  phaseLabel: string
  initialTree: GameTree | null
  showInfoSet: boolean
  redTactics: string[]
  blueTactics: string[]
  /** Payoff matrix from tactics library: matrix[redIdx][blueIdx] = red payoff value */
  payoffMatrix?: readonly (readonly number[])[] | null
  onSave: (tree: GameTree) => void
  onClose: () => void
}

export const PLAYERS = ['红方', '蓝方'] as const
export const RED = PLAYERS[0]
export const BLUE = PLAYERS[1]

// Layout constants
export const NODE_W = 160
export const NODE_H = 64
export const LEVEL_H = 100
export const H_GAP = 24
export const CANVAS_PAD = 40
