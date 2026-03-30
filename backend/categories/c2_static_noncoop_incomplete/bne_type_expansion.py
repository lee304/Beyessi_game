"""BNE类型展开求解器 - 将贝叶斯博弈转化为策略式博弈后枚举纯策略BNE."""

from __future__ import annotations

from itertools import product
from typing import Any

from backend.core.types import GameCategory, Complexity, PlayerId, TypeId, StrategyId
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.registry import AlgorithmRegistry
from backend.core.models import BayesianGame, TypeSpace


def _build_pure_strategies(
    type_spaces: list[TypeSpace],
    action_spaces: dict[PlayerId, list[StrategyId]],
) -> dict[PlayerId, list[dict[TypeId, StrategyId]]]:
    """为每个玩家构建所有纯策略 (类型到行动的映射).

    Returns:
        {player_id: [strategy_mapping, ...]}
        每个 strategy_mapping = {type_id: action_id}
    """
    result: dict[PlayerId, list[dict[TypeId, StrategyId]]] = {}
    for ts in type_spaces:
        pid = ts.player_id
        types = ts.types
        actions = action_spaces[pid]
        # 纯策略 = 从类型空间到行动空间的所有映射
        mappings = [
            dict(zip(types, combo))
            for combo in product(actions, repeat=len(types))
        ]
        result[pid] = mappings
    return result


def _type_profile_key(types: list[TypeId]) -> str:
    """生成类型组合键."""
    return ",".join(types)


def _action_profile_key(actions: list[StrategyId]) -> str:
    """生成行动组合键."""
    return ",".join(actions)


def _compute_expected_payoff(
    game: BayesianGame,
    player_ids: list[PlayerId],
    type_spaces_map: dict[PlayerId, list[TypeId]],
    strategy_profile: dict[PlayerId, dict[TypeId, StrategyId]],
    player_id: PlayerId,
) -> float:
    """计算给定纯策略组合下某玩家的期望收益.

    对所有类型组合求期望: sum_theta p(theta) * u_i(s_1(theta_1), ..., s_n(theta_n); theta)
    """
    all_type_lists = [type_spaces_map[pid] for pid in player_ids]
    total = 0.0

    for type_combo in product(*all_type_lists):
        tp_key = _type_profile_key(list(type_combo))
        prob = game.prior.probabilities.get(tp_key, 0.0)
        if prob < 1e-15:
            continue

        # 根据策略映射确定每个玩家在此类型下的行动
        actions = [strategy_profile[pid][t] for pid, t in zip(player_ids, type_combo)]
        ap_key = _action_profile_key(actions)

        utility = game.utilities.get(player_id, {}).get(tp_key, {}).get(ap_key, 0.0)
        total += prob * utility

    return total


def _compute_conditional_expected_payoff(
    game: BayesianGame,
    player_ids: list[PlayerId],
    type_spaces_map: dict[PlayerId, list[TypeId]],
    strategy_profile: dict[PlayerId, dict[TypeId, StrategyId]],
    deviator: PlayerId,
    deviator_type: TypeId,
    deviation_action: StrategyId,
) -> float:
    """计算玩家 deviator 在类型 deviator_type 下偏离到 deviation_action 的条件期望收益.

    固定 deviator 的类型, 对其他玩家的类型求条件期望.
    """
    deviator_idx = player_ids.index(deviator)
    other_ids = [pid for pid in player_ids if pid != deviator]
    other_type_lists = [type_spaces_map[pid] for pid in other_ids]

    total = 0.0
    total_prob = 0.0

    if not other_type_lists:
        # 单人博弈
        tp_key = _type_profile_key([deviator_type])
        prob = game.prior.probabilities.get(tp_key, 0.0)
        ap_key = deviation_action
        utility = game.utilities.get(deviator, {}).get(tp_key, {}).get(ap_key, 0.0)
        return utility

    for other_combo in product(*other_type_lists):
        # 构建完整类型组合
        full_types: list[TypeId] = []
        other_iter = iter(other_combo)
        for i, pid in enumerate(player_ids):
            if pid == deviator:
                full_types.append(deviator_type)
            else:
                full_types.append(next(other_iter))

        tp_key = _type_profile_key(full_types)
        prob = game.prior.probabilities.get(tp_key, 0.0)
        if prob < 1e-15:
            continue

        total_prob += prob

        # 构建行动组合: deviator 使用偏离行动, 其他人按策略
        actions: list[StrategyId] = []
        for pid, t in zip(player_ids, full_types):
            if pid == deviator:
                actions.append(deviation_action)
            else:
                actions.append(strategy_profile[pid][t])

        ap_key = _action_profile_key(actions)
        utility = game.utilities.get(deviator, {}).get(tp_key, {}).get(ap_key, 0.0)
        total += prob * utility

    # 返回条件期望 (按条件概率归一化)
    if total_prob < 1e-15:
        return 0.0
    return total / total_prob


def _is_bne(
    game: BayesianGame,
    player_ids: list[PlayerId],
    type_spaces_map: dict[PlayerId, list[TypeId]],
    strategy_profile: dict[PlayerId, dict[TypeId, StrategyId]],
    tolerance: float = 1e-9,
) -> bool:
    """检查策略组合是否为贝叶斯纳什均衡.

    BNE条件: 对每个玩家 i 的每个类型 theta_i,
    当前策略 s_i(theta_i) 是给定其他人策略下的最优响应.
    """
    for pid in player_ids:
        for t in type_spaces_map[pid]:
            current_action = strategy_profile[pid][t]
            current_payoff = _compute_conditional_expected_payoff(
                game, player_ids, type_spaces_map,
                strategy_profile, pid, t, current_action,
            )
            # 检查是否存在有利偏离
            for alt_action in game.action_spaces[pid]:
                if alt_action == current_action:
                    continue
                alt_payoff = _compute_conditional_expected_payoff(
                    game, player_ids, type_spaces_map,
                    strategy_profile, pid, t, alt_action,
                )
                if alt_payoff > current_payoff + tolerance:
                    return False
    return True


@AlgorithmRegistry.register
class BNETypeExpansionSolver:
    """BNE类型展开求解器.

    将贝叶斯博弈转化为策略式博弈:
    - 纯策略 = 从类型空间到行动空间的映射
    - 枚举所有纯策略组合, 检查BNE条件
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="bne_type_expansion",
            name="BNE类型展开法",
            name_en="BNE Type Expansion",
            category=GameCategory.C2_STATIC_NONCOOP_INCOMPLETE,
            description=(
                "将贝叶斯博弈转化为策略式博弈, 纯策略为类型到行动的映射, "
                "枚举所有纯策略组合并检查贝叶斯纳什均衡条件."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(∏_i |A_i|^|Θ_i|) 枚举所有纯策略组合",
            input_schema={
                "type": "BayesianGame",
                "fields": [
                    "players", "type_spaces", "action_spaces",
                    "prior", "utilities",
                ],
            },
            output_schema={
                "bne_profiles": "list[dict[player_id, dict[type, action]]]",
                "num_pure_strategy_profiles": "int",
            },
            tags=["BNE", "贝叶斯博弈", "类型展开", "纯策略均衡"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        try:
            game = BayesianGame(**input_data)
        except Exception as e:
            return SolverResult(
                algorithm_id="bne_type_expansion",
                success=False,
                error=f"输入数据解析失败: {e}",
            )

        try:
            player_ids = [p.id for p in game.players]
            type_spaces_map: dict[PlayerId, list[TypeId]] = {
                ts.player_id: ts.types for ts in game.type_spaces
            }

            # 验证所有玩家都有类型空间和行动空间
            for pid in player_ids:
                if pid not in type_spaces_map:
                    return SolverResult(
                        algorithm_id="bne_type_expansion",
                        success=False,
                        error=f"玩家 {pid} 缺少类型空间定义",
                    )
                if pid not in game.action_spaces:
                    return SolverResult(
                        algorithm_id="bne_type_expansion",
                        success=False,
                        error=f"玩家 {pid} 缺少行动空间定义",
                    )

            # 构建所有纯策略
            pure_strategies = _build_pure_strategies(game.type_spaces, game.action_spaces)

            # 枚举所有纯策略组合
            strategy_lists = [pure_strategies[pid] for pid in player_ids]
            num_profiles = 1
            for sl in strategy_lists:
                num_profiles *= len(sl)

            bne_profiles: list[dict[str, dict[str, str]]] = []

            # 收集所有策略组合及其期望收益, 用于 ranked_strategies
            all_strategies: list[dict[str, Any]] = []
            all_payoffs: list[dict[str, float]] = []

            for combo in product(*strategy_lists):
                profile = dict(zip(player_ids, combo))
                serializable = {pid: dict(mapping) for pid, mapping in profile.items()}
                is_bne_flag = _is_bne(game, player_ids, type_spaces_map, profile)

                if is_bne_flag:
                    bne_profiles.append(serializable)

                # 计算每个玩家的期望收益
                payoffs: dict[str, float] = {}
                for pid in player_ids:
                    payoffs[pid] = _compute_expected_payoff(
                        game, player_ids, type_spaces_map, profile, pid,
                    )

                all_strategies.append({
                    "profile": serializable,
                    "is_bne": is_bne_flag,
                })
                all_payoffs.append(payoffs)

            # 构建排序后的策略列表
            ranked = build_ranked_strategies(all_strategies, all_payoffs)

            # 确保至少输出 MIN_STRATEGIES 条 (或全部, 若不足)
            ranked_list = ranked["ranked_strategies"]
            if len(ranked_list) > max(MIN_STRATEGIES, len(bne_profiles)):
                # 保留: 所有 BNE 标记的 + 排名靠前的补足到 MIN_STRATEGIES
                keep_count = max(MIN_STRATEGIES, len(bne_profiles))
                ranked_list = ranked_list[:keep_count]
                ranked = {**ranked, "ranked_strategies": ranked_list}

            return SolverResult(
                algorithm_id="bne_type_expansion",
                success=True,
                data={
                    "bne_profiles": bne_profiles,
                    "num_bne_found": len(bne_profiles),
                    "num_pure_strategy_profiles": num_profiles,
                    **ranked,
                },
                metadata={
                    "players": player_ids,
                    "type_spaces": {pid: types for pid, types in type_spaces_map.items()},
                    "action_spaces": dict(game.action_spaces),
                },
            )

        except Exception as e:
            return SolverResult(
                algorithm_id="bne_type_expansion",
                success=False,
                error=f"求解过程出错: {e}",
            )
