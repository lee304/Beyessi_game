"""Counterfactual Regret Minimization (CFR) 求解器.

用于不完全信息扩展式博弈的近似纳什均衡求解.
支持 vanilla CFR 和 CFR+ 两种变体.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.models import GameTree, GameTreeNode
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity, NodeId, PlayerId


def _build_info_sets(
    tree: GameTree,
) -> dict[str, list[NodeId]]:
    """从博弈树中提取信息集映射: info_set_id -> [node_ids]."""
    info_sets: dict[str, list[NodeId]] = {}
    for nid, node in tree.nodes.items():
        if node.is_terminal or node.is_chance:
            continue
        is_key = node.information_set or nid
        info_sets.setdefault(is_key, []).append(nid)
    return info_sets


def _get_actions_for_info_set(
    tree: GameTree,
    info_set_nodes: list[NodeId],
) -> list[str]:
    """获取信息集中可用的行动列表 (取第一个节点的行动)."""
    first_node = tree.nodes[info_set_nodes[0]]
    return list(first_node.actions) if first_node.actions else list(first_node.children.keys())


def _regret_matching(cumulative_regrets: dict[str, float]) -> dict[str, float]:
    """通过正遗憾匹配计算当前策略."""
    positive = {a: max(0.0, r) for a, r in cumulative_regrets.items()}
    total = sum(positive.values())
    if total > 0:
        return {a: v / total for a, v in positive.items()}
    # 均匀分布
    n = len(cumulative_regrets)
    return {a: 1.0 / n for a in cumulative_regrets}


def _cfr_traverse(
    tree: GameTree,
    node_id: NodeId,
    reach_probs: dict[PlayerId, float],
    cfr_state: dict,
    traverser: PlayerId,
    use_cfr_plus: bool,
) -> dict[PlayerId, float]:
    """CFR 递归遍历.

    Args:
        tree: 博弈树
        node_id: 当前节点
        reach_probs: 各玩家的到达概率
        cfr_state: 共享状态 (regrets, strategy_sums, info_set_actions)
        traverser: 当前遍历者
        use_cfr_plus: 是否使用 CFR+ (正遗憾截断)

    Returns:
        各玩家的期望收益
    """
    node = tree.nodes[node_id]

    # 终端节点
    if node.is_terminal:
        return dict(node.payoffs) if node.payoffs else {}

    # 机会节点
    if node.is_chance:
        expected: dict[PlayerId, float] = {p: 0.0 for p in tree.players}
        probs = node.chance_probs or {}
        for action, child_id in node.children.items():
            prob = probs.get(action, 0.0)
            if prob <= 0:
                continue
            child_values = _cfr_traverse(
                tree, child_id, reach_probs, cfr_state, traverser, use_cfr_plus,
            )
            for p in tree.players:
                expected[p] += prob * child_values.get(p, 0.0)
        return expected

    # 决策节点
    player = node.player
    if player is None:
        return {}

    info_set = node.information_set or node_id
    actions = cfr_state["info_set_actions"].get(info_set)
    if actions is None:
        actions = list(node.actions) if node.actions else list(node.children.keys())
        cfr_state["info_set_actions"][info_set] = actions

    # 初始化遗憾和策略累加器
    if info_set not in cfr_state["regrets"]:
        cfr_state["regrets"][info_set] = {a: 0.0 for a in actions}
        cfr_state["strategy_sums"][info_set] = {a: 0.0 for a in actions}

    # 通过遗憾匹配获取当前策略
    strategy = _regret_matching(cfr_state["regrets"][info_set])

    # 计算各行动的期望值
    action_values: dict[str, dict[PlayerId, float]] = {}
    node_values: dict[PlayerId, float] = {p: 0.0 for p in tree.players}

    for action in actions:
        child_id = node.children.get(action)
        if child_id is None:
            continue
        new_reach = dict(reach_probs)
        new_reach[player] = reach_probs.get(player, 1.0) * strategy.get(action, 0.0)
        child_values = _cfr_traverse(
            tree, child_id, new_reach, cfr_state, traverser, use_cfr_plus,
        )
        action_values[action] = child_values
        for p in tree.players:
            node_values[p] += strategy.get(action, 0.0) * child_values.get(p, 0.0)

    # 更新遍历者的遗憾和策略累加
    if player == traverser:
        # 反事实到达概率: 除当前玩家外所有玩家的到达概率之积
        cf_reach = 1.0
        for p, r in reach_probs.items():
            if p != player:
                cf_reach *= r

        for action in actions:
            if action not in action_values:
                continue
            action_val = action_values[action].get(player, 0.0)
            node_val = node_values.get(player, 0.0)
            regret = cf_reach * (action_val - node_val)
            cfr_state["regrets"][info_set][action] += regret

            if use_cfr_plus:
                # CFR+: 将负遗憾截断为 0
                cfr_state["regrets"][info_set][action] = max(
                    0.0, cfr_state["regrets"][info_set][action]
                )

        # 累加策略 (加权于当前玩家的到达概率)
        player_reach = reach_probs.get(player, 1.0)
        for action in actions:
            cfr_state["strategy_sums"][info_set][action] += (
                player_reach * strategy.get(action, 0.0)
            )

    return node_values


def _get_average_strategy(strategy_sums: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """从策略累加器计算平均策略."""
    avg_strategy: dict[str, dict[str, float]] = {}
    for info_set, action_sums in strategy_sums.items():
        total = sum(action_sums.values())
        if total > 0:
            avg_strategy[info_set] = {a: v / total for a, v in action_sums.items()}
        else:
            n = len(action_sums)
            avg_strategy[info_set] = {a: 1.0 / n for a in action_sums}
    return avg_strategy


@AlgorithmRegistry.register
class CfrSolver:
    """Counterfactual Regret Minimization (CFR) 求解器.

    通过迭代最小化反事实遗憾来逼近不完全信息博弈的纳什均衡.
    平均策略收敛到纳什均衡 (双人零和博弈中).
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="cfr",
            name="反事实遗憾最小化(CFR)",
            name_en="Counterfactual Regret Minimization",
            category=GameCategory.C6_DYNAMIC_NONCOOP_INCOMPLETE,
            description=(
                "通过迭代最小化反事实遗憾来求解不完全信息扩展式博弈. "
                "平均策略在双人零和博弈中收敛到纳什均衡."
            ),
            complexity=Complexity.PROBLEM_DEP,
            complexity_detail="每轮 O(|节点|), 总复杂度取决于收敛速度与迭代次数",
            input_schema={
                "type": "object",
                "properties": {
                    "game_tree": {
                        "type": "object",
                        "description": "带信息集(information_set)的博弈树",
                    },
                    "iterations": {
                        "type": "integer",
                        "description": "CFR迭代次数, 默认1000",
                    },
                    "variant": {
                        "type": "string",
                        "enum": ["vanilla", "cfr_plus"],
                        "description": "CFR变体, 默认vanilla",
                    },
                },
                "required": ["game_tree"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "average_strategy": {
                        "type": "object",
                        "description": "各信息集的平均策略 {info_set: {action: prob}}",
                    },
                    "iterations_run": {"type": "integer"},
                },
            },
            tags=["不完全信息", "纳什均衡", "CFR", "扑克"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "cfr"
        try:
            gt_raw = input_data.get("game_tree")
            if gt_raw is None:
                raise ValueError("缺少 'game_tree' 字段")
            tree = GameTree(**gt_raw) if isinstance(gt_raw, dict) else gt_raw

            iterations = int(input_data.get("iterations", 1000))
            variant = input_data.get("variant", "vanilla")
            use_cfr_plus = variant == "cfr_plus"

            if iterations <= 0:
                raise ValueError("iterations 必须为正整数")
            if len(tree.players) < 2:
                raise ValueError("CFR至少需要2个玩家")

            # 构建信息集
            info_sets = _build_info_sets(tree)

            # CFR 共享状态
            cfr_state: dict[str, Any] = {
                "regrets": {},
                "strategy_sums": {},
                "info_set_actions": {},
            }
            # 预填充信息集行动
            for is_id, nodes in info_sets.items():
                cfr_state["info_set_actions"][is_id] = _get_actions_for_info_set(tree, nodes)

            # 主循环: 交替遍历每个玩家
            for t in range(iterations):
                for player in tree.players:
                    reach_probs = {p: 1.0 for p in tree.players}
                    _cfr_traverse(
                        tree, tree.root, reach_probs, cfr_state, player, use_cfr_plus,
                    )

            # 提取平均策略
            avg_strategy = _get_average_strategy(cfr_state["strategy_sums"])

            # ------ 构建 ranked_strategies ------
            # 为每个信息集按概率排序行动, 组合出完整策略剖面
            # 策略1: 每个信息集取概率最高的行动
            # 策略2+: 依次在某个信息集替换为次优行动
            info_set_ids = list(avg_strategy.keys())
            if info_set_ids:
                # 每个信息集的行动按概率降序排列
                ranked_actions: dict[str, list[tuple[str, float]]] = {}
                for is_id, action_probs in avg_strategy.items():
                    ranked_actions[is_id] = sorted(
                        action_probs.items(), key=lambda x: x[1], reverse=True,
                    )

                # 策略1: 每个信息集取最佳行动
                best_profile = {is_id: ranked_actions[is_id][0][0] for is_id in info_set_ids}
                best_prob = sum(
                    ranked_actions[is_id][0][1] for is_id in info_set_ids
                ) / max(len(info_set_ids), 1)

                strategies: list[dict[str, Any]] = [
                    {"profile": dict(best_profile), "description": "最优行动组合"},
                ]
                payoffs_list: list[dict[str, float]] = [
                    {"expected_probability": round(best_prob, 6)},
                ]

                # 生成替代策略: 在每个信息集替换为次优行动
                generated = 1
                for is_id in info_set_ids:
                    if generated >= max(MIN_STRATEGIES, len(info_set_ids)):
                        break
                    if len(ranked_actions[is_id]) < 2:
                        continue
                    alt_action, alt_prob = ranked_actions[is_id][1]
                    alt_profile = dict(best_profile)
                    alt_profile[is_id] = alt_action
                    avg_prob = (
                        best_prob * len(info_set_ids)
                        - ranked_actions[is_id][0][1]
                        + alt_prob
                    ) / max(len(info_set_ids), 1)
                    strategies.append({
                        "profile": alt_profile,
                        "description": f"信息集 {is_id} 替换为 {alt_action}",
                    })
                    payoffs_list.append({"expected_probability": round(avg_prob, 6)})
                    generated += 1

                # 如果策略不足 MIN_STRATEGIES, 尝试第三优行动替换
                for is_id in info_set_ids:
                    if generated >= MIN_STRATEGIES:
                        break
                    if len(ranked_actions[is_id]) < 3:
                        continue
                    alt_action, alt_prob = ranked_actions[is_id][2]
                    alt_profile = dict(best_profile)
                    alt_profile[is_id] = alt_action
                    avg_prob = (
                        best_prob * len(info_set_ids)
                        - ranked_actions[is_id][0][1]
                        + alt_prob
                    ) / max(len(info_set_ids), 1)
                    strategies.append({
                        "profile": alt_profile,
                        "description": f"信息集 {is_id} 替换为 {alt_action}",
                    })
                    payoffs_list.append({"expected_probability": round(avg_prob, 6)})
                    generated += 1

                ranked_output = build_ranked_strategies(
                    strategies, payoffs_list, sort_key="expected_probability",
                )
            else:
                ranked_output = build_ranked_strategies([], [])

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "average_strategy": avg_strategy,
                    "iterations_run": iterations,
                    "variant": variant,
                    "num_info_sets": len(avg_strategy),
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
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
