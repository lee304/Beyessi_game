import type { GameTree } from '@/types/core'

/**
 * 前端博弈树验证 — 移植自 backend/core/tree_utils.py validate_game_tree
 */
export function validateGameTree(tree: GameTree): string[] {
  const errors: string[] = []

  if (!tree.root || !tree.nodes[tree.root]) {
    errors.push(`根节点 "${tree.root}" 不在节点集中`)
    return errors
  }

  for (const [nid, node] of Object.entries(tree.nodes)) {
    if (node.is_terminal) {
      if (!node.payoffs || Object.keys(node.payoffs).length === 0) {
        errors.push(`终端节点 ${nid} 缺少收益`)
      }
      if (Object.keys(node.children).length > 0) {
        errors.push(`终端节点 ${nid} 不应有子节点`)
      }
    } else if (!node.is_chance) {
      if (!node.actions || node.actions.length === 0) {
        errors.push(`决策节点 ${nid} 缺少可用行动`)
      }
      if (!node.player) {
        errors.push(`决策节点 ${nid} 缺少决策玩家`)
      }
    }

    if (node.is_chance) {
      if (!node.chance_probs || Object.keys(node.chance_probs).length === 0) {
        errors.push(`机会节点 ${nid} 缺少概率分布`)
      } else {
        const sum = Object.values(node.chance_probs).reduce((s, v) => s + v, 0)
        if (Math.abs(sum - 1.0) > 1e-6) {
          errors.push(`机会节点 ${nid} 概率之和为 ${sum.toFixed(4)}，应为 1`)
        }
      }
    }

    for (const action of (node.actions ?? [])) {
      if (!(action in node.children)) {
        errors.push(`节点 ${nid} 行动 "${action}" 缺少对应子节点`)
      }
    }

    // 检查 children 引用的节点是否存在
    for (const [action, childId] of Object.entries(node.children)) {
      if (!tree.nodes[childId]) {
        errors.push(`节点 ${nid} 行动 "${action}" 指向不存在的子节点 ${childId}`)
      }
    }
  }

  return errors
}
