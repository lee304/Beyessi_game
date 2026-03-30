"""完美贝叶斯均衡(PBE)求解器.

对带信息集的扩展式博弈, 通过序贯理性+贝叶斯一致性条件
搜索完美贝叶斯均衡.

实现方法: 枚举行为策略组合 -> 检验贝叶斯一致性 -> 检验序贯理性.
适用于小规模离散博弈.
"""

from __future__ import annotations

from itertools import product
from typing import Any

from backend.core.models import GameTree, GameTreeNode
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity, NodeId, PlayerId

_EPS = 1e-9


def _get_info_sets_by_player(tree: GameTree) -> dict[PlayerId, dict[str, list[NodeId]]]:
    """提取每个玩家的信息集: {player: {info_set_id: [node_ids]}}."""
    result: dict[PlayerId, dict[str, list[NodeId]]] = {}
    for nid, node in tree.nodes.items():
        if node.is_terminal or node.is_chance or node.player is None:
            continue
        pid = node.player
        is_id = node.information_set or nid
        result.setdefault(pid, {}).setdefault(is_id, []).append(nid)
    return result


def _compute_reach_prob(
    tree: GameTree,
    node_id: NodeId,
    behavioral: dict[str, dict[str, float]],
    root_id: NodeId | None = None,
) -> float:
    """计算从根到节点的到达概率 (给定行为策略)."""
    if root_id is None:
        root_id = tree.root

    # BFS 找父路径
    parent_map: dict[NodeId, tuple[NodeId, str]] = {}
    queue = [root_id]
    visited = {root_id}
    while queue:
        current = queue.pop(0)
        curr_node = tree.nodes[current]
        for action, child_id in curr_node.children.items():
            if child_id not in visited:
                visited.add(child_id)
                parent_map[child_id] = (current, action)
                queue.append(child_id)

    # 逆向追踪路径
    prob = 1.0
    curr = node_id
    while curr != root_id:
        if curr not in parent_map:
            return 0.0
        parent_id, action = parent_map[curr]
        parent_node = tree.nodes[parent_id]

        if parent_node.is_chance:
            probs = parent_node.chance_probs or {}
            prob *= probs.get(action, 0.0)
        elif parent_node.player is not None:
            is_id = parent_node.information_set or parent_id
            strat = behavioral.get(is_id, {})
            prob *= strat.get(action, 0.0)

        curr = parent_id

    return prob


def _expected_payoff(
    tree: GameTree,
    node_id: NodeId,
    behavioral: dict[str, dict[str, float]],
    player: PlayerId,
) -> float:
    """给定行为策略, 计算从某节点开始的期望收益."""
    node = tree.nodes[node_id]

    if node.is_terminal:
        return (node.payoffs or {}).get(player, 0.0)

    if node.is_chance:
        probs = node.chance_probs or {}
        return sum(
            probs.get(a, 0.0) * _expected_payoff(tree, cid, behavioral, player)
            for a, cid in node.children.items()
        )

    is_id = node.information_set or node_id
    strat = behavioral.get(is_id, {})

    return sum(
        strat.get(a, 0.0) * _expected_payoff(tree, cid, behavioral, player)
        for a, cid in node.children.items()
    )


def _check_sequential_rationality(
    tree: GameTree,
    behavioral: dict[str, dict[str, float]],
    info_sets_by_player: dict[PlayerId, dict[str, list[NodeId]]],
    beliefs: dict[str, dict[NodeId, float]],
) -> bool:
    """检验序贯理性: 在每个信息集, 给定信念, 当前策略是最优响应."""
    for player, player_info_sets in info_sets_by_player.items():
        for is_id, nodes in player_info_sets.items():
            is_beliefs = beliefs.get(is_id, {})
            if not is_beliefs:
                continue

            first_node = tree.nodes[nodes[0]]
            actions = list(first_node.actions) if first_node.actions else list(first_node.children.keys())

            # 计算每个行动在信念加权下的期望收益
            action_values: dict[str, float] = {}
            for action in actions:
                val = 0.0
                for nid, bel in is_beliefs.items():
                    if bel <= _EPS:
                        continue
                    n = tree.nodes[nid]
                    child_id = n.children.get(action)
                    if child_id:
                        val += bel * _expected_payoff(tree, child_id, behavioral, player)
                action_values[action] = val

            # 检查当前策略是否仅在(近似)最优行动上给正概率
            best_val = max(action_values.values()) if action_values else 0.0
            strat = behavioral.get(is_id, {})
            for action, prob in strat.items():
                if prob > _EPS and action_values.get(action, 0.0) < best_val - 1e-6:
                    return False

    return True


@AlgorithmRegistry.register
class PerfectBayesianSolver:
    """完美贝叶斯均衡(PBE)求解器.

    对小规模扩展式博弈, 枚举纯行为策略, 检验贝叶斯一致性和序贯理性,
    找出所有纯策略完美贝叶斯均衡.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="perfect_bayesian_eq",
            name="完美贝叶斯均衡",
            name_en="Perfect Bayesian Equilibrium",
            category=GameCategory.C6_DYNAMIC_NONCOOP_INCOMPLETE,
            description=(
                "搜索扩展式博弈中的完美贝叶斯均衡. "
                "要求序贯理性(每个信息集最优响应)和贝叶斯一致性(信念由策略推出)."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(∏ |A_is|^|信息集|), 枚举所有纯策略组合",
            input_schema={
                "type": "object",
                "properties": {
                    "game_tree": {
                        "type": "object",
                        "description": "带信息集的博弈树",
                    },
                },
                "required": ["game_tree"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "equilibria": {
                        "type": "array",
                        "description": "所有PBE (策略+信念)",
                    },
                    "total_found": {"type": "integer"},
                },
            },
            tags=["不完全信息", "PBE", "序贯理性", "贝叶斯一致"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "perfect_bayesian_eq"
        try:
            gt_raw = input_data.get("game_tree")
            if gt_raw is None:
                raise ValueError("缺少 'game_tree' 字段")
            tree = GameTree(**gt_raw) if isinstance(gt_raw, dict) else gt_raw

            info_sets_by_player = _get_info_sets_by_player(tree)

            # 收集所有信息集及其可用行动
            all_info_sets: list[tuple[str, list[str]]] = []
            for player, p_info_sets in info_sets_by_player.items():
                for is_id, nodes in p_info_sets.items():
                    first_node = tree.nodes[nodes[0]]
                    actions = list(first_node.actions) if first_node.actions else list(first_node.children.keys())
                    all_info_sets.append((is_id, actions))

            if not all_info_sets:
                return SolverResult(
                    algorithm_id=algorithm_id,
                    success=True,
                    data={"equilibria": [], "total_found": 0},
                )

            # 枚举所有纯策略组合
            equilibria: list[dict] = []
            action_lists = [acts for _, acts in all_info_sets]
            is_ids = [is_id for is_id, _ in all_info_sets]

            for combo in product(*action_lists):
                # 构建行为策略 (纯策略 = 概率 1)
                behavioral: dict[str, dict[str, float]] = {}
                for is_id, actions, chosen in zip(is_ids, action_lists, combo):
                    behavioral[is_id] = {a: (1.0 if a == chosen else 0.0) for a in actions}

                # 计算贝叶斯一致信念
                beliefs: dict[str, dict[NodeId, float]] = {}
                valid_beliefs = True
                for player, p_info_sets in info_sets_by_player.items():
                    for is_id, nodes in p_info_sets.items():
                        reach_probs = {}
                        total_reach = 0.0
                        for nid in nodes:
                            rp = _compute_reach_prob(tree, nid, behavioral)
                            reach_probs[nid] = rp
                            total_reach += rp

                        if total_reach > _EPS:
                            beliefs[is_id] = {
                                nid: rp / total_reach for nid, rp in reach_probs.items()
                            }
                        else:
                            # 偏离路径 — 任意信念 (均匀)
                            n = len(nodes)
                            beliefs[is_id] = {nid: 1.0 / n for nid in nodes}

                # 检验序贯理性
                if _check_sequential_rationality(tree, behavioral, info_sets_by_player, beliefs):
                    eq_data = {
                        "strategy": {is_id: chosen for is_id, chosen in zip(is_ids, combo)},
                        "beliefs": {
                            is_id: {nid: round(p, 6) for nid, p in bel.items()}
                            for is_id, bel in beliefs.items()
                        },
                    }
                    equilibria.append(eq_data)

            # ------ 构建 ranked_strategies ------
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            for idx, eq in enumerate(equilibria):
                # 用该均衡的行为策略计算各玩家从根节点开始的期望收益
                behavioral_eq: dict[str, dict[str, float]] = {}
                for is_id, chosen in eq["strategy"].items():
                    actions_for_is = []
                    for _pid, p_is in info_sets_by_player.items():
                        if is_id in p_is:
                            nodes = p_is[is_id]
                            first_node = tree.nodes[nodes[0]]
                            actions_for_is = (
                                list(first_node.actions) if first_node.actions
                                else list(first_node.children.keys())
                            )
                            break
                    behavioral_eq[is_id] = {
                        a: (1.0 if a == chosen else 0.0) for a in actions_for_is
                    } if actions_for_is else {chosen: 1.0}

                eq_payoffs: dict[str, float] = {}
                for pid in tree.players:
                    eq_payoffs[pid] = round(
                        _expected_payoff(tree, tree.root, behavioral_eq, pid), 6,
                    )

                strategies.append({
                    "equilibrium_index": idx,
                    "strategy": eq["strategy"],
                    "description": f"PBE #{idx + 1}",
                })
                payoffs_list.append(eq_payoffs)

            # 如果均衡数量不足 MIN_STRATEGIES, 补充非均衡策略组合
            if len(strategies) < MIN_STRATEGIES:
                seen_strategies = {
                    tuple(sorted(eq["strategy"].items())) for eq in equilibria
                }
                for combo in product(*action_lists):
                    if len(strategies) >= MIN_STRATEGIES:
                        break
                    strat_dict = dict(zip(is_ids, combo))
                    strat_key = tuple(sorted(strat_dict.items()))
                    if strat_key in seen_strategies:
                        continue
                    seen_strategies.add(strat_key)

                    behavioral_alt: dict[str, dict[str, float]] = {}
                    for is_id, actions_for, chosen in zip(is_ids, action_lists, combo):
                        behavioral_alt[is_id] = {
                            a: (1.0 if a == chosen else 0.0) for a in actions_for
                        }
                    alt_payoffs: dict[str, float] = {}
                    for pid in tree.players:
                        alt_payoffs[pid] = round(
                            _expected_payoff(tree, tree.root, behavioral_alt, pid), 6,
                        )
                    strategies.append({
                        "equilibrium_index": -1,
                        "strategy": strat_dict,
                        "description": f"非均衡策略组合",
                    })
                    payoffs_list.append(alt_payoffs)

            ranked_output = build_ranked_strategies(strategies, payoffs_list)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "equilibria": equilibria,
                    "total_found": len(equilibria),
                    **ranked_output,
                },
                metadata={
                    "info_sets_count": len(all_info_sets),
                    "strategies_checked": sum(1 for _ in product(*action_lists)),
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
