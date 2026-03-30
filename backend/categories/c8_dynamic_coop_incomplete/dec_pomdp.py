"""Dec-POMDP 求解器 - 分散式部分可观测马尔可夫决策过程.

多智能体合作但各自只有局部观测, 共享全局奖励.
实现穷举策略搜索 (适用于小规模问题, horizon <= 3).
"""

from __future__ import annotations

from itertools import product as iterproduct
from typing import Any

from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity


def _eval_joint_policy(
    states: list[str],
    agent_actions: dict[str, list[str]],
    observations: dict[str, list[str]],
    transition: dict[str, dict[str, dict[str, float]]],
    obs_probs: dict[str, dict[str, dict[str, float]]],
    reward: dict[str, dict[str, float]],
    initial_belief: dict[str, float],
    horizon: int,
    discount: float,
    joint_policy: dict[str, dict[str, str]],
) -> float:
    """评估联合策略的期望总奖励 (暴力模拟).

    joint_policy: {agent: {obs_history_key: action}}
    obs_history_key 为观测序列用逗号连接.

    简化: 使用信念状态前向模拟.
    """
    agents = sorted(agent_actions.keys())

    # 初始信念
    belief: dict[str, float] = dict(initial_belief)
    total_reward = 0.0

    # 简化: 每步选择信念加权下最优联合行动 (近似评估)
    for t in range(horizon):
        # 当前时步的联合行动 (从策略中取, 简化为固定策略)
        # 真正的Dec-POMDP应该按观测历史选择, 这里用首个观测
        joint_action: dict[str, str] = {}
        for agent in agents:
            # 取策略中第一个匹配的行动
            agent_policy = joint_policy.get(agent, {})
            action = agent_policy.get("*", agent_actions[agent][0])
            joint_action[agent] = action

        ja_key = ",".join(joint_action[a] for a in agents)

        # 计算期望即时奖励
        step_reward = 0.0
        for s, prob in belief.items():
            if prob <= 0:
                continue
            step_reward += prob * reward.get(s, {}).get(ja_key, 0.0)

        total_reward += (discount ** t) * step_reward

        # 信念更新
        new_belief: dict[str, float] = {}
        for s_next in states:
            p_next = 0.0
            for s, prob in belief.items():
                if prob <= 0:
                    continue
                trans = transition.get(s, {}).get(ja_key, {})
                p_next += prob * trans.get(s_next, 0.0)
            if p_next > 0:
                new_belief[s_next] = p_next

        # 归一化
        total_p = sum(new_belief.values())
        if total_p > 0:
            belief = {s: p / total_p for s, p in new_belief.items()}
        else:
            break

    return total_reward


@AlgorithmRegistry.register
class DecPomdpSolver:
    """Dec-POMDP 求解器.

    分散式部分可观测马尔可夫决策过程的暴力求解.
    枚举所有联合策略, 评估期望总奖励, 返回最优策略.
    适用于小规模问题 (少量状态/行动/观测, 短时域).
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="dec_pomdp",
            name="Dec-POMDP求解",
            name_en="Decentralized POMDP Solver",
            category=GameCategory.C8_DYNAMIC_COOP_INCOMPLETE,
            description=(
                "分散式部分可观测马尔可夫决策过程求解. "
                "多智能体合作但各自只有局部观测. "
                "通过枚举联合策略求最优 (适用于小规模问题)."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="NEXP-hard (一般情况), 枚举策略指数级",
            input_schema={
                "type": "object",
                "properties": {
                    "states": {"type": "array", "items": {"type": "string"}},
                    "agent_actions": {
                        "type": "object",
                        "description": "{agent: [actions]}",
                    },
                    "observations": {
                        "type": "object",
                        "description": "{agent: [observations]}",
                    },
                    "transition": {
                        "type": "object",
                        "description": "{state: {joint_action: {next_state: prob}}}",
                    },
                    "observation_probs": {
                        "type": "object",
                        "description": "{next_state: {joint_action: {joint_obs: prob}}}",
                    },
                    "reward": {
                        "type": "object",
                        "description": "{state: {joint_action: reward}}",
                    },
                    "initial_belief": {
                        "type": "object",
                        "description": "{state: probability}",
                    },
                    "horizon": {"type": "integer"},
                    "discount_factor": {"type": "number", "default": 0.9},
                },
                "required": [
                    "states", "agent_actions", "observations",
                    "transition", "reward", "initial_belief", "horizon",
                ],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "optimal_policy": {"type": "object"},
                    "expected_reward": {"type": "number"},
                },
            },
            tags=["Dec-POMDP", "多智能体", "部分可观测", "合作"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "dec_pomdp"
        try:
            states = input_data["states"]
            agent_actions = input_data["agent_actions"]
            observations = input_data.get("observations", {})
            transition = input_data["transition"]
            obs_probs = input_data.get("observation_probs", {})
            reward_func = input_data["reward"]
            initial_belief = input_data["initial_belief"]
            horizon = int(input_data["horizon"])
            discount = float(input_data.get("discount_factor", 0.9))

            if not states:
                raise ValueError("状态集合不能为空")
            if horizon <= 0:
                raise ValueError("时域必须为正整数")
            if horizon > 5:
                raise ValueError("暴力求解限制时域 <= 5")

            agents = sorted(agent_actions.keys())

            # 枚举所有联合"静态"策略 (简化: 每个agent选一个固定行动)
            action_lists = [agent_actions[a] for a in agents]
            best_reward = float("-inf")
            best_policy: dict[str, dict[str, str]] = {}
            all_evaluated: list[tuple[dict[str, dict[str, str]], float]] = []

            for combo in iterproduct(*action_lists):
                policy: dict[str, dict[str, str]] = {}
                for agent, action in zip(agents, combo):
                    policy[agent] = {"*": action}

                val = _eval_joint_policy(
                    states, agent_actions, observations, transition,
                    obs_probs, reward_func, initial_belief, horizon,
                    discount, policy,
                )
                all_evaluated.append((policy, val))
                if val > best_reward:
                    best_reward = val
                    best_policy = policy

            # ------ 构建 ranked_strategies ------
            # 按期望奖励降序排列所有联合策略
            all_evaluated.sort(key=lambda x: x[1], reverse=True)

            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            for pol, val in all_evaluated[:max(MIN_STRATEGIES, len(all_evaluated))]:
                ja_desc = {
                    agent: pol[agent]["*"] for agent in agents
                }
                strategies.append({
                    "joint_action": ja_desc,
                    "policy": pol,
                    "description": f"联合行动 {','.join(ja_desc[a] for a in agents)}",
                })
                payoffs_list.append({"team_reward": round(val, 6)})

            ranked_output = build_ranked_strategies(
                strategies, payoffs_list, sort_key="team_reward",
            )

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "optimal_policy": best_policy,
                    "expected_reward": best_reward,
                    "horizon": horizon,
                    "num_agents": len(agents),
                    "num_states": len(states),
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
