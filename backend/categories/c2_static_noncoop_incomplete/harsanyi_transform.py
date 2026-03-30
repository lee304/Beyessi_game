"""Harsanyi变换求解器 - 将不完全信息博弈转化为完全但不完美信息博弈."""

from __future__ import annotations

from itertools import product
from typing import Any

from backend.core.types import GameCategory, Complexity, PlayerId, TypeId, StrategyId
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.registry import AlgorithmRegistry
from backend.core.models import BayesianGame, TypeSpace


def _type_profile_key(types: list[TypeId]) -> str:
    return ",".join(types)


def _action_profile_key(actions: list[StrategyId]) -> str:
    return ",".join(actions)


def _build_expanded_strategies(
    type_spaces: list[TypeSpace],
    action_spaces: dict[PlayerId, list[StrategyId]],
) -> dict[PlayerId, list[dict[str, Any]]]:
    """构建展开后的策略空间.

    每个玩家的纯策略 = 从类型到行动的完整映射.
    返回 {player_id: [{mapping: {type->action}, label: str}, ...]}
    """
    result: dict[PlayerId, list[dict[str, Any]]] = {}
    for ts in type_spaces:
        pid = ts.player_id
        types = ts.types
        actions = action_spaces[pid]
        strategies = []
        for combo in product(actions, repeat=len(types)):
            mapping = dict(zip(types, combo))
            label = "|".join(f"{t}:{a}" for t, a in mapping.items())
            strategies.append({"mapping": mapping, "label": label})
        result[pid] = strategies
    return result


def _compute_expected_payoff_matrix(
    game: BayesianGame,
    player_ids: list[PlayerId],
    type_spaces_map: dict[PlayerId, list[TypeId]],
    expanded_strategies: dict[PlayerId, list[dict[str, Any]]],
) -> dict[str, dict[PlayerId, float]]:
    """计算展开后策略式博弈的期望收益矩阵.

    对每个展开策略组合, 计算各玩家在先验分布下的期望收益.
    返回 {strategy_profile_key: {player_id: expected_payoff}}
    """
    all_type_lists = [type_spaces_map[pid] for pid in player_ids]
    strategy_lists = [expanded_strategies[pid] for pid in player_ids]

    payoff_matrix: dict[str, dict[PlayerId, float]] = {}

    for strategy_combo in product(*strategy_lists):
        # 策略组合键
        profile_key = ",".join(s["label"] for s in strategy_combo)
        strategy_profile = {
            pid: s["mapping"]
            for pid, s in zip(player_ids, strategy_combo)
        }

        # 对所有类型组合求期望
        player_payoffs: dict[PlayerId, float] = {pid: 0.0 for pid in player_ids}

        for type_combo in product(*all_type_lists):
            tp_key = _type_profile_key(list(type_combo))
            prob = game.prior.probabilities.get(tp_key, 0.0)
            if prob < 1e-15:
                continue

            # 根据策略映射确定行动
            actions = [
                strategy_profile[pid][t]
                for pid, t in zip(player_ids, type_combo)
            ]
            ap_key = _action_profile_key(actions)

            for pid in player_ids:
                utility = (
                    game.utilities
                    .get(pid, {})
                    .get(tp_key, {})
                    .get(ap_key, 0.0)
                )
                player_payoffs[pid] += prob * utility

        payoff_matrix[profile_key] = dict(player_payoffs)

    return payoff_matrix


def _build_nature_moves(
    player_ids: list[PlayerId],
    type_spaces_map: dict[PlayerId, list[TypeId]],
    prior: dict[str, float],
) -> dict[str, Any]:
    """构建自然玩家的行动描述.

    自然玩家按先验分布选择类型组合.
    """
    all_type_lists = [type_spaces_map[pid] for pid in player_ids]
    nature_actions = []

    for type_combo in product(*all_type_lists):
        tp_key = _type_profile_key(list(type_combo))
        prob = prior.get(tp_key, 0.0)
        assignment = {pid: t for pid, t in zip(player_ids, type_combo)}
        nature_actions.append({
            "type_profile": assignment,
            "type_profile_key": tp_key,
            "probability": prob,
        })

    return {
        "player": "Nature",
        "description": "自然玩家按先验分布选择类型组合",
        "actions": nature_actions,
    }


@AlgorithmRegistry.register
class HarsanyiTransformSolver:
    """Harsanyi变换求解器.

    引入自然玩家 (Nature) 按先验分布选择类型组合,
    将不完全信息博弈转化为完全但不完美信息的扩展式博弈.
    输出转化后的博弈结构: 展开策略空间与期望收益矩阵.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="harsanyi_transform",
            name="Harsanyi变换",
            name_en="Harsanyi Transformation",
            category=GameCategory.C2_STATIC_NONCOOP_INCOMPLETE,
            description=(
                "引入自然玩家按先验分布选择类型, 将不完全信息博弈转化为"
                "完全但不完美信息的扩展式博弈, 输出展开策略空间与期望收益矩阵."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(∏_i |A_i|^|Θ_i| × ∏_i |Θ_i|) 展开策略与类型组合",
            input_schema={
                "type": "BayesianGame",
                "fields": [
                    "players", "type_spaces", "action_spaces",
                    "prior", "utilities",
                ],
            },
            output_schema={
                "nature_moves": "dict (自然玩家行动描述)",
                "expanded_strategies": "dict[player_id, list[strategy_label]]",
                "expected_payoff_matrix": "dict[profile_key, dict[player_id, float]]",
            },
            tags=["Harsanyi", "贝叶斯博弈", "不完全信息", "自然玩家"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        try:
            game = BayesianGame(**input_data)
        except Exception as e:
            return SolverResult(
                algorithm_id="harsanyi_transform",
                success=False,
                error=f"输入数据解析失败: {e}",
            )

        try:
            player_ids = [p.id for p in game.players]
            type_spaces_map: dict[PlayerId, list[TypeId]] = {
                ts.player_id: ts.types for ts in game.type_spaces
            }

            for pid in player_ids:
                if pid not in type_spaces_map:
                    return SolverResult(
                        algorithm_id="harsanyi_transform",
                        success=False,
                        error=f"玩家 {pid} 缺少类型空间定义",
                    )
                if pid not in game.action_spaces:
                    return SolverResult(
                        algorithm_id="harsanyi_transform",
                        success=False,
                        error=f"玩家 {pid} 缺少行动空间定义",
                    )

            # 1. 构建自然玩家行动
            nature_moves = _build_nature_moves(
                player_ids, type_spaces_map, game.prior.probabilities,
            )

            # 2. 构建展开策略空间
            expanded = _build_expanded_strategies(game.type_spaces, game.action_spaces)
            expanded_labels: dict[str, list[str]] = {
                pid: [s["label"] for s in strats]
                for pid, strats in expanded.items()
            }

            # 3. 计算期望收益矩阵
            payoff_matrix = _compute_expected_payoff_matrix(
                game, player_ids, type_spaces_map, expanded,
            )

            # 4. 统计信息
            total_profiles = 1
            for strats in expanded.values():
                total_profiles *= len(strats)

            # 5. 构建 ranked_strategies
            strategies_desc: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []
            for profile_key, player_payoffs in payoff_matrix.items():
                strategies_desc.append({"profile_key": profile_key})
                payoffs_list.append(player_payoffs)

            ranked = build_ranked_strategies(strategies_desc, payoffs_list)

            return SolverResult(
                algorithm_id="harsanyi_transform",
                success=True,
                data={
                    "nature_moves": nature_moves,
                    "expanded_strategies": expanded_labels,
                    "expected_payoff_matrix": payoff_matrix,
                    "num_expanded_profiles": total_profiles,
                    **ranked,
                },
                metadata={
                    "players": player_ids,
                    "type_spaces": {pid: ts for pid, ts in type_spaces_map.items()},
                    "action_spaces": dict(game.action_spaces),
                    "num_type_profiles": len(game.prior.probabilities),
                },
            )

        except Exception as e:
            return SolverResult(
                algorithm_id="harsanyi_transform",
                success=False,
                error=f"求解过程出错: {e}",
            )
