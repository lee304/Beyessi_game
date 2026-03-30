"""Minimax + Alpha-Beta 剪枝求解器 - 双人零和动态博弈."""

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


class _SearchState:
    """搜索过程中的可变计数器, 避免在递归中传递多个引用."""

    __slots__ = ("nodes_evaluated", "nodes_pruned")

    def __init__(self) -> None:
        self.nodes_evaluated: int = 0
        self.nodes_pruned: int = 0


def _minimax_ab(
    tree: GameTree,
    node_id: NodeId,
    depth: int | None,
    alpha: float,
    beta: float,
    maximizing_player: PlayerId,
    minimizing_player: PlayerId,
    state: _SearchState,
) -> tuple[float, list[NodeId]]:
    """Minimax + alpha-beta 递归核心.

    Returns:
        (value, principal_variation) 其中 principal_variation 包含从当前节点
        到叶节点的最优路径节点列表.
    """
    node: GameTreeNode = tree.nodes[node_id]
    state.nodes_evaluated += 1

    # 终端节点
    if node.is_terminal:
        if node.payoffs is None:
            raise ValueError(f"终端节点 {node_id} 缺少收益定义")
        # 零和博弈: 以 maximizing_player 的收益作为评估值
        value = node.payoffs.get(maximizing_player, 0.0)
        return value, [node_id]

    # 达到深度限制: 用启发式评估 (对完全信息博弈树, 无法继续展开时返回 0)
    if depth is not None and depth <= 0:
        # 非终端但达到深度限制 — 静态评估
        # 如果节点有收益信息则使用, 否则返回 0 作为中性评估
        if node.payoffs is not None:
            value = node.payoffs.get(maximizing_player, 0.0)
        else:
            value = 0.0
        return value, [node_id]

    if not node.children:
        raise ValueError(f"非终端节点 {node_id} 没有子节点")

    next_depth = (depth - 1) if depth is not None else None

    # 机会节点: 计算期望值
    if node.is_chance:
        if node.chance_probs is None:
            raise ValueError(f"机会节点 {node_id} 缺少概率分布")
        expected_value = 0.0
        best_pv: list[NodeId] = [node_id]
        best_sub_value = float("-inf")
        for action, child_id in node.children.items():
            prob = node.chance_probs.get(action, 0.0)
            if prob <= 0.0:
                continue
            child_value, child_pv = _minimax_ab(
                tree, child_id, next_depth, alpha, beta,
                maximizing_player, minimizing_player, state,
            )
            expected_value += prob * child_value
            # 记录概率最大分支的 PV 用于展示
            if child_value > best_sub_value:
                best_sub_value = child_value
                best_pv = [node_id] + child_pv
        return expected_value, best_pv

    # Max 节点 (maximizing_player)
    if node.player == maximizing_player:
        max_value = float("-inf")
        best_pv = [node_id]
        for action, child_id in node.children.items():
            child_value, child_pv = _minimax_ab(
                tree, child_id, next_depth, alpha, beta,
                maximizing_player, minimizing_player, state,
            )
            if child_value > max_value:
                max_value = child_value
                best_pv = [node_id] + child_pv
            alpha = max(alpha, child_value)
            if alpha >= beta:
                state.nodes_pruned += 1
                break
        return max_value, best_pv

    # Min 节点 (minimizing_player)
    if node.player == minimizing_player:
        min_value = float("inf")
        best_pv = [node_id]
        for action, child_id in node.children.items():
            child_value, child_pv = _minimax_ab(
                tree, child_id, next_depth, alpha, beta,
                maximizing_player, minimizing_player, state,
            )
            if child_value < min_value:
                min_value = child_value
                best_pv = [node_id] + child_pv
            beta = min(beta, child_value)
            if alpha >= beta:
                state.nodes_pruned += 1
                break
        return min_value, best_pv

    # 未知玩家 — 不应到达此处
    raise ValueError(
        f"节点 {node_id} 的玩家 {node.player} 不属于双方玩家 "
        f"({maximizing_player}, {minimizing_player})"
    )


def _find_optimal_action(
    tree: GameTree,
    principal_variation: list[NodeId],
) -> str | None:
    """从主变化线提取根节点的最优行动."""
    if len(principal_variation) < 2:
        return None
    root_node = tree.nodes[principal_variation[0]]
    next_id = principal_variation[1]
    for action, child_id in root_node.children.items():
        if child_id == next_id:
            return action
    return None


def _build_minimax_ranked(
    tree: GameTree,
    search_depth: int | None,
    maximizing_player: PlayerId,
    minimizing_player: PlayerId,
    optimal_action: str | None,
) -> dict[str, Any]:
    """枚举根节点所有行动及其 minimax 值, 构建多策略排序."""
    root_node = tree.nodes[tree.root]
    if not root_node.children:
        return {"ranked_strategies": [], "normalization_range": {}}

    strategies: list[dict[str, Any]] = []
    payoffs_list: list[dict[str, float]] = []

    for action, child_id in root_node.children.items():
        state = _SearchState()
        child_depth = (search_depth - 1) if search_depth is not None else None
        value, pv = _minimax_ab(
            tree, child_id, child_depth,
            float("-inf"), float("inf"),
            maximizing_player, minimizing_player, state,
        )

        is_optimal = (action == optimal_action)
        strategies.append({
            "name": f"行动 {action}" + (" (最优)" if is_optimal else ""),
            "name_en": f"Action {action}" + (" (Optimal)" if is_optimal else ""),
            "description": f"根节点选择行动 '{action}', minimax值 = {value:.4f}",
            "action": action,
            "is_optimal": is_optimal,
            "principal_variation": [tree.root] + pv,
        })
        # 零和博弈: maximizer 收益 = value, minimizer 收益 = -value
        payoffs_list.append({
            maximizing_player: value,
            minimizing_player: -value,
        })

    if not strategies:
        return {"ranked_strategies": [], "normalization_range": {}}

    return build_ranked_strategies(strategies, payoffs_list, sort_key=maximizing_player)


@AlgorithmRegistry.register
class MinimaxAlphaBetaSolver:
    """Minimax + Alpha-Beta 剪枝.

    适用于双人零和序贯博弈. 在 Max 节点 (玩家 0) 最大化收益,
    在 Min 节点 (玩家 1) 最小化收益, 在机会节点计算期望值.
    Alpha-Beta 剪枝安全地裁剪不影响最终结果的子树, 支持可选深度限制.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="minimax_alpha_beta",
            name="Minimax + Alpha-Beta 剪枝",
            name_en="Minimax with Alpha-Beta Pruning",
            category=GameCategory.C5_DYNAMIC_NONCOOP_COMPLETE,
            description=(
                "双人零和序贯博弈的经典求解算法. "
                "Max 节点最大化、Min 节点最小化, 机会节点取期望值. "
                "Alpha-Beta 剪枝可大幅减少搜索节点数, 支持可选深度限制."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="最坏 O(b^d), 最优排序下 O(b^(d/2)), b=分支因子, d=深度",
            input_schema={
                "type": "object",
                "properties": {
                    "game_tree": {
                        "type": "object",
                        "description": "博弈树定义 (root, nodes, players)",
                    },
                    "search_depth": {
                        "type": ["integer", "null"],
                        "description": "搜索深度限制, null 表示搜索到终端节点",
                    },
                },
                "required": ["game_tree"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "game_value": {
                        "type": "number",
                        "description": "博弈值 (对 Max 玩家)",
                    },
                    "optimal_action": {
                        "type": ["string", "null"],
                        "description": "根节点最优行动",
                    },
                    "principal_variation": {
                        "type": "array",
                        "description": "主变化线 (最优路径节点列表)",
                    },
                    "nodes_evaluated": {
                        "type": "integer",
                        "description": "评估的节点总数",
                    },
                    "nodes_pruned": {
                        "type": "integer",
                        "description": "剪枝次数",
                    },
                },
            },
            tags=["零和博弈", "Minimax", "Alpha-Beta", "动态博弈", "完全信息"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "minimax_alpha_beta"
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

            # 验证双人博弈
            if len(tree.players) < 2:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"Minimax 需要至少两个玩家, 当前有 {len(tree.players)} 个",
                )

            maximizing_player = tree.players[0]
            minimizing_player = tree.players[1]

            search_depth: int | None = input_data.get("search_depth")
            if search_depth is not None and search_depth < 0:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=False,
                    error=f"搜索深度不能为负: {search_depth}",
                )

            # 执行 minimax + alpha-beta
            state = _SearchState()
            game_value, principal_variation = _minimax_ab(
                tree,
                tree.root,
                search_depth,
                float("-inf"),
                float("inf"),
                maximizing_player,
                minimizing_player,
                state,
            )

            optimal_action = _find_optimal_action(tree, principal_variation)

            # ── 构建多策略排序 ──
            ranked = _build_minimax_ranked(
                tree, search_depth, maximizing_player, minimizing_player,
                optimal_action,
            )

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "game_value": game_value,
                    "optimal_action": optimal_action,
                    "principal_variation": principal_variation,
                    "nodes_evaluated": state.nodes_evaluated,
                    "nodes_pruned": state.nodes_pruned,
                    **ranked,
                },
                metadata={
                    "nodes_total": len(tree.nodes),
                    "search_depth": search_depth,
                    "maximizing_player": maximizing_player,
                    "minimizing_player": minimizing_player,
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
                error="博弈树过深, 递归超出限制. 请设置 search_depth 参数限制搜索深度.",
            )
