"""逆向归纳法求解器 - 完全信息动态博弈的子博弈完美均衡."""

from __future__ import annotations

from typing import Any

from backend.core.models import GameTree, GameTreeNode
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.tree_utils import validate_game_tree
from backend.core.types import GameCategory, Complexity, NodeId, PlayerId


def _parse_game_tree(input_data: dict[str, Any]) -> GameTree:
    """从输入字典解析博弈树, 支持直接传入 GameTree 或原始 dict."""
    game_tree = input_data.get("game_tree")
    if game_tree is None:
        raise ValueError("输入数据缺少 'game_tree' 字段")
    if isinstance(game_tree, GameTree):
        return game_tree
    return GameTree(**game_tree)


def _backward_induction(
    tree: GameTree,
    node_id: NodeId,
    optimal_actions: dict[NodeId, str],
) -> dict[PlayerId, float]:
    """递归逆向归纳, 返回该节点的各玩家收益, 同时填充 optimal_actions."""
    node: GameTreeNode = tree.nodes[node_id]

    # 终端节点: 直接返回收益
    if node.is_terminal:
        if node.payoffs is None:
            raise ValueError(f"终端节点 {node_id} 缺少收益定义")
        return dict(node.payoffs)

    # 机会节点: 计算期望收益
    if node.is_chance:
        if node.chance_probs is None:
            raise ValueError(f"机会节点 {node_id} 缺少概率分布")
        expected: dict[PlayerId, float] = {p: 0.0 for p in tree.players}
        for action, child_id in node.children.items():
            prob = node.chance_probs.get(action, 0.0)
            if prob <= 0.0:
                continue
            child_payoffs = _backward_induction(tree, child_id, optimal_actions)
            for p in tree.players:
                expected[p] += prob * child_payoffs.get(p, 0.0)
        return expected

    # 决策节点: 当前玩家选择使自身收益最大的行动
    if node.player is None:
        raise ValueError(f"决策节点 {node_id} 缺少决策玩家")
    if not node.children:
        raise ValueError(f"决策节点 {node_id} 没有子节点")

    best_action: str | None = None
    best_payoffs: dict[PlayerId, float] | None = None
    best_value = float("-inf")

    for action, child_id in node.children.items():
        child_payoffs = _backward_induction(tree, child_id, optimal_actions)
        player_value = child_payoffs.get(node.player, 0.0)
        if player_value > best_value:
            best_value = player_value
            best_action = action
            best_payoffs = child_payoffs

    if best_action is None or best_payoffs is None:
        raise ValueError(f"决策节点 {node_id} 无法确定最优行动")

    optimal_actions[node_id] = best_action
    return best_payoffs


def _trace_equilibrium_path(
    tree: GameTree,
    optimal_actions: dict[NodeId, str],
) -> list[NodeId]:
    """从根节点沿最优行动追踪均衡路径."""
    path: list[NodeId] = [tree.root]
    current_id = tree.root

    while True:
        node = tree.nodes[current_id]
        if node.is_terminal:
            break

        if node.is_chance:
            # 机会节点: 选概率最大的分支用于展示路径
            if not node.chance_probs or not node.children:
                break
            best_chance_action = max(node.chance_probs, key=node.chance_probs.get)  # type: ignore[arg-type]
            next_id = node.children.get(best_chance_action)
        else:
            action = optimal_actions.get(current_id)
            if action is None:
                break
            next_id = node.children.get(action)

        if next_id is None:
            break
        path.append(next_id)
        current_id = next_id

    return path


def _enumerate_paths(
    tree: GameTree,
    node_id: NodeId,
    current_path: list[NodeId],
    current_actions: dict[NodeId, str],
    max_paths: int,
) -> list[tuple[list[NodeId], dict[NodeId, str], dict[PlayerId, float]]]:
    """枚举从 node_id 出发的所有可能路径 (DFS), 返回 (path, actions, payoffs).

    对于机会节点, 取概率最大的分支. 每条路径由各决策节点的选择组成.
    限制最大路径数以避免组合爆炸.
    """
    node: GameTreeNode = tree.nodes[node_id]

    if node.is_terminal:
        if node.payoffs is None:
            return []
        return [(list(current_path), dict(current_actions), dict(node.payoffs))]

    if not node.children:
        return []

    # 机会节点: 仅沿概率最大的分支继续
    if node.is_chance:
        if not node.chance_probs:
            return []
        best_action = max(node.chance_probs, key=node.chance_probs.get)  # type: ignore[arg-type]
        child_id = node.children.get(best_action)
        if child_id is None:
            return []
        return _enumerate_paths(
            tree, child_id, current_path + [child_id],
            current_actions, max_paths,
        )

    # 决策节点: 尝试所有行动
    results: list[tuple[list[NodeId], dict[NodeId, str], dict[PlayerId, float]]] = []
    for action, child_id in node.children.items():
        if len(results) >= max_paths:
            break
        new_actions = dict(current_actions)
        new_actions[node_id] = action
        sub_paths = _enumerate_paths(
            tree, child_id, current_path + [child_id],
            new_actions, max_paths - len(results),
        )
        results.extend(sub_paths)
        if len(results) >= max_paths:
            break

    return results


def _build_backward_induction_ranked(
    tree: GameTree,
    optimal_actions: dict[NodeId, str],
    equilibrium_path: list[NodeId],
    equilibrium_payoffs: dict[PlayerId, float],
) -> dict[str, Any]:
    """构建逆向归纳法的多策略排序: 枚举博弈路径, 以P1收益排序."""
    max_paths = 20  # 限制枚举路径数

    all_paths = _enumerate_paths(
        tree, tree.root, [tree.root], {}, max_paths,
    )

    if not all_paths:
        # 至少包含均衡路径本身
        all_paths = [(equilibrium_path, optimal_actions, equilibrium_payoffs)]

    # 去重 (相同终端节点的路径只保留一条)
    seen_terminals: set[str] = set()
    unique_paths: list[tuple[list[NodeId], dict[NodeId, str], dict[PlayerId, float]]] = []
    for path, actions, payoffs in all_paths:
        terminal = path[-1] if path else ""
        if terminal not in seen_terminals:
            seen_terminals.add(terminal)
            unique_paths.append((path, actions, payoffs))

    # 确保均衡路径在列表中
    eq_terminal = equilibrium_path[-1] if equilibrium_path else ""
    has_eq = any(p[-1] == eq_terminal for p, _, _ in unique_paths)
    if not has_eq:
        unique_paths.insert(0, (equilibrium_path, optimal_actions, equilibrium_payoffs))

    strategies: list[dict[str, Any]] = []
    payoffs_list: list[dict[str, float]] = []

    for path, actions, payoffs in unique_paths:
        terminal_id = path[-1] if path else "?"
        is_spe = (path == equilibrium_path)

        # 描述路径中各决策节点的行动
        action_desc = " -> ".join(
            f"{nid}:{actions[nid]}" for nid in path
            if nid in actions
        )

        strategies.append({
            "name": f"路径至 {terminal_id}" + (" (SPE)" if is_spe else ""),
            "name_en": f"Path to {terminal_id}" + (" (SPE)" if is_spe else ""),
            "description": action_desc or "直达终端",
            "path": path,
            "is_spe": is_spe,
        })
        payoffs_list.append(payoffs)

    if not strategies:
        return {"ranked_strategies": [], "normalization_range": {}}

    # 以第一个玩家 (P1) 收益排序
    sort_key = tree.players[0] if tree.players else None
    return build_ranked_strategies(strategies, payoffs_list, sort_key=sort_key)


@AlgorithmRegistry.register
class BackwardInductionSolver:
    """逆向归纳法 (Backward Induction).

    通过自底向上递归遍历博弈树, 在每个决策节点选择使当前玩家收益最大化的行动,
    在机会节点计算期望收益, 从而求解子博弈完美纳什均衡.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="backward_induction",
            name="逆向归纳法",
            name_en="Backward Induction",
            category=GameCategory.C5_DYNAMIC_NONCOOP_COMPLETE,
            description=(
                "通过自底向上递归遍历博弈树求解子博弈完美均衡. "
                "在每个决策节点选择使当前玩家收益最大化的行动, "
                "在机会节点计算期望收益."
            ),
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="O(|V|), 其中 |V| 为博弈树节点数",
            input_schema={
                "type": "object",
                "properties": {
                    "game_tree": {
                        "type": "object",
                        "description": "博弈树定义 (root, nodes, players)",
                    },
                },
                "required": ["game_tree"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "optimal_actions": {
                        "type": "object",
                        "description": "各决策节点的最优行动 {node_id: action}",
                    },
                    "equilibrium_path": {
                        "type": "array",
                        "description": "从根到终端的均衡路径 [node_id, ...]",
                    },
                    "equilibrium_payoffs": {
                        "type": "object",
                        "description": "均衡收益 {player_id: payoff}",
                    },
                },
            },
            tags=["子博弈完美均衡", "动态博弈", "完全信息", "SPE"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "backward_induction"
        try:
            tree = _parse_game_tree(input_data)

            # 验证博弈树结构
            errors = validate_game_tree(tree)
            if errors:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"博弈树验证失败: {'; '.join(errors)}",
                )

            # 执行逆向归纳
            optimal_actions: dict[NodeId, str] = {}
            equilibrium_payoffs = _backward_induction(
                tree, tree.root, optimal_actions,
            )

            # 追踪均衡路径
            equilibrium_path = _trace_equilibrium_path(tree, optimal_actions)

            # ── 构建多策略排序 ──
            ranked = _build_backward_induction_ranked(
                tree, optimal_actions, equilibrium_path, equilibrium_payoffs,
            )

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "optimal_actions": optimal_actions,
                    "equilibrium_path": equilibrium_path,
                    "equilibrium_payoffs": equilibrium_payoffs,
                    **ranked,
                },
                metadata={
                    "nodes_total": len(tree.nodes),
                    "decision_nodes": len(optimal_actions),
                    "path_length": len(equilibrium_path),
                },
            )
        except (ValueError, KeyError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
        except RecursionError:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error="博弈树过深, 递归超出限制",
            )
