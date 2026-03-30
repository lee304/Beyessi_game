"""团队动态规划求解器 - 完全合作多智能体序贯决策.

当所有玩家共享同一目标函数时, 问题退化为联合最优控制.
通过贝尔曼递推求解联合最优策略.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.models import StochasticGameDef
from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity


def _joint_action_key(actions: dict[str, str]) -> str:
    """生成联合行动键 (按玩家id排序)."""
    return ",".join(actions[p] for p in sorted(actions.keys()))


def _enumerate_joint_actions(
    action_spaces: dict[str, list[str]],
) -> list[dict[str, str]]:
    """枚举所有联合行动组合."""
    from itertools import product as iterproduct

    players = sorted(action_spaces.keys())
    action_lists = [action_spaces[p] for p in players]
    result = []
    for combo in iterproduct(*action_lists):
        result.append(dict(zip(players, combo)))
    return result


def _team_value_iteration(
    game: StochasticGameDef,
    max_iterations: int = 1000,
    epsilon: float = 1e-6,
) -> tuple[dict[str, float], dict[str, dict[str, str]], int]:
    """值迭代求解团队最优策略.

    Returns:
        (value_function, policy, iterations_used)
    """
    states = game.states
    players = game.players
    joint_actions = _enumerate_joint_actions(game.action_spaces)
    gamma = game.discount_factor

    # 初始化值函数
    V: dict[str, float] = {s: 0.0 for s in states}

    # 有限时域
    if game.horizon is not None and game.horizon > 0:
        horizon = game.horizon
    else:
        horizon = max_iterations

    policy: dict[str, dict[str, str]] = {}

    for iteration in range(horizon):
        V_new: dict[str, float] = {}
        policy_new: dict[str, dict[str, str]] = {}

        for state in states:
            best_value = float("-inf")
            best_action: dict[str, str] = {}

            state_actions = game.rewards.get(state, {})
            state_trans = game.transition.get(state, {})

            for joint_action in joint_actions:
                ja_key = _joint_action_key(joint_action)

                # 即时团队奖励: 所有玩家收益之和
                rewards_for_action = state_actions.get(ja_key, {})
                team_reward = sum(rewards_for_action.get(p, 0.0) for p in players)

                # 期望未来价值
                trans = state_trans.get(ja_key, {})
                future_value = sum(
                    prob * V.get(next_s, 0.0)
                    for next_s, prob in trans.items()
                )

                total_value = team_reward + gamma * future_value

                if total_value > best_value:
                    best_value = total_value
                    best_action = joint_action

            V_new[state] = best_value
            policy_new[state] = best_action

        # 收敛检查 (仅无限时域)
        if game.horizon is None:
            max_diff = max(abs(V_new[s] - V[s]) for s in states)
            V = V_new
            policy = policy_new
            if max_diff < epsilon:
                return V, policy, iteration + 1
        else:
            V = V_new
            policy = policy_new

    return V, policy, horizon


@AlgorithmRegistry.register
class TeamDPSolver:
    """团队动态规划求解器.

    当所有智能体完全合作 (共享目标), 通过值迭代求解联合最优策略.
    等价于集中式MDP最优控制.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="team_dp",
            name="团队动态规划",
            name_en="Team Dynamic Programming",
            category=GameCategory.C7_DYNAMIC_COOP_COMPLETE,
            description="完全合作多智能体序贯决策, 通过值迭代求解联合最优策略",
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="O(T × |S| × ∏|A_i|), T为迭代次数/时域",
            input_schema={
                "type": "object",
                "properties": {
                    "states": {"type": "array", "items": {"type": "string"}},
                    "players": {"type": "array", "items": {"type": "string"}},
                    "action_spaces": {
                        "type": "object",
                        "description": "{player_id: [actions]}",
                    },
                    "transition": {
                        "type": "object",
                        "description": "{state: {joint_action: {next_state: prob}}}",
                    },
                    "rewards": {
                        "type": "object",
                        "description": "{state: {joint_action: {player: reward}}}",
                    },
                    "discount_factor": {"type": "number", "default": 0.9},
                    "horizon": {"type": "integer", "nullable": True},
                },
                "required": ["states", "players", "action_spaces", "transition", "rewards"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "value_function": {"type": "object"},
                    "optimal_policy": {"type": "object"},
                    "iterations": {"type": "integer"},
                },
            },
            tags=["合作博弈", "动态规划", "团队决策", "MDP"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "team_dp"
        try:
            game = StochasticGameDef(
                states=input_data["states"],
                players=input_data["players"],
                action_spaces=input_data["action_spaces"],
                transition=input_data["transition"],
                rewards=input_data["rewards"],
                discount_factor=input_data.get("discount_factor", 0.9),
                horizon=input_data.get("horizon"),
            )

            if not game.states:
                raise ValueError("状态集合不能为空")
            if not game.players:
                raise ValueError("玩家集合不能为空")

            V, policy, iters = _team_value_iteration(game)

            # ------ 构建 ranked_strategies ------
            # 枚举所有联合行动组合, 按各状态加权的团队总奖励排序
            joint_actions = _enumerate_joint_actions(game.action_spaces)
            players = game.players
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            for ja in joint_actions:
                ja_key = _joint_action_key(ja)
                # 计算各状态下该联合行动的即时团队奖励 + 折扣未来值
                total_team_reward = 0.0
                per_player_reward: dict[str, float] = {p: 0.0 for p in players}
                for state in game.states:
                    rewards_for_action = game.rewards.get(state, {}).get(ja_key, {})
                    for p in players:
                        r = rewards_for_action.get(p, 0.0)
                        per_player_reward[p] += r
                        total_team_reward += r

                strategies.append({
                    "joint_action": ja,
                    "description": f"联合行动 {ja_key}",
                })
                payoffs_list.append({
                    p: round(per_player_reward[p], 6) for p in players
                })

            ranked_output = build_ranked_strategies(strategies, payoffs_list)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "value_function": V,
                    "optimal_policy": policy,
                    "iterations": iters,
                    "num_states": len(game.states),
                    "num_players": len(game.players),
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
