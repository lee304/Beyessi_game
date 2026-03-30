"""博弈树工具 - 遍历、验证、子树提取."""

from __future__ import annotations

from backend.core.models import GameTree, GameTreeNode
from backend.core.types import NodeId, PlayerId


def get_children(tree: GameTree, node_id: NodeId) -> list[tuple[str, GameTreeNode]]:
    """获取节点的所有子节点: [(action, child_node), ...]."""
    node = tree.nodes[node_id]
    return [(action, tree.nodes[child_id]) for action, child_id in node.children.items()]


def get_terminal_nodes(tree: GameTree) -> list[GameTreeNode]:
    """获取所有终端节点."""
    return [n for n in tree.nodes.values() if n.is_terminal]


def get_path_to_node(tree: GameTree, target_id: NodeId) -> list[NodeId]:
    """从根到目标节点的路径 (BFS)."""
    parent_map: dict[NodeId, NodeId] = {}
    queue = [tree.root]
    visited = {tree.root}
    while queue:
        current = queue.pop(0)
        if current == target_id:
            break
        node = tree.nodes[current]
        for action, child_id in node.children.items():
            if child_id not in visited:
                visited.add(child_id)
                parent_map[child_id] = current
                queue.append(child_id)
    path = [target_id]
    while path[-1] != tree.root:
        path.append(parent_map[path[-1]])
    path.reverse()
    return path


def validate_game_tree(tree: GameTree) -> list[str]:
    """验证博弈树结构, 返回错误列表 (空=有效)."""
    errors = []
    if tree.root not in tree.nodes:
        errors.append(f"根节点 {tree.root} 不在节点集中")
        return errors
    for nid, node in tree.nodes.items():
        if node.is_terminal:
            if node.payoffs is None:
                errors.append(f"终端节点 {nid} 缺少收益")
            if node.children:
                errors.append(f"终端节点 {nid} 不应有子节点")
        elif not node.is_chance:
            if not node.actions:
                errors.append(f"决策节点 {nid} 缺少可用行动")
            if node.player is None:
                errors.append(f"决策节点 {nid} 缺少决策玩家")
        if node.is_chance:
            if node.chance_probs is None:
                errors.append(f"机会节点 {nid} 缺少概率分布")
            elif abs(sum(node.chance_probs.values()) - 1.0) > 1e-9:
                errors.append(f"机会节点 {nid} 概率之和不为1")
        for action in node.actions:
            if action not in node.children:
                errors.append(f"节点 {nid} 行动 {action} 缺少对应子节点")
    return errors
