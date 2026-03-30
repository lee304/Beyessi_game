"""基于点的值迭代(PBVI)求解器 - POMDP近似求解.

Point-Based Value Iteration: 在采样的信念点上进行值迭代,
用alpha向量集合逼近值函数. 适用于中等规模POMDP.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity


def _pbvi_solve(
    states: list[str],
    actions: list[str],
    observations: list[str],
    transition: dict[str, dict[str, dict[str, float]]],
    obs_probs: dict[str, dict[str, dict[str, float]]],
    reward: dict[str, dict[str, float]],
    initial_belief: dict[str, float],
    discount: float,
    horizon: int,
    num_belief_points: int = 100,
) -> tuple[list[dict[str, float]], float, list[np.ndarray]]:
    """PBVI 求解.

    Returns:
        (belief_point_policies, expected_value, alpha_vectors)
    """
    n_states = len(states)
    state_idx = {s: i for i, s in enumerate(states)}

    # 构建数值化的转移矩阵和奖励
    # T[a][s][s'] = P(s'|s,a)
    T: dict[str, np.ndarray] = {}
    for a in actions:
        mat = np.zeros((n_states, n_states))
        for s in states:
            trans = transition.get(s, {}).get(a, {})
            for s_next, p in trans.items():
                if s_next in state_idx:
                    mat[state_idx[s], state_idx[s_next]] = p
        T[a] = mat

    # R[a][s] = r(s,a)
    R: dict[str, np.ndarray] = {}
    for a in actions:
        vec = np.zeros(n_states)
        for s in states:
            vec[state_idx[s]] = reward.get(s, {}).get(a, 0.0)
        R[a] = vec

    # O[a][s'][o] = P(o|s',a)
    O: dict[str, np.ndarray] = {}
    n_obs = len(observations)
    obs_idx = {o: i for i, o in enumerate(observations)}
    for a in actions:
        mat = np.zeros((n_states, n_obs))
        for s_next in states:
            obs_dist = obs_probs.get(s_next, {}).get(a, {})
            for o, p in obs_dist.items():
                if o in obs_idx:
                    mat[state_idx[s_next], obs_idx[o]] = p
        O[a] = mat

    # 采样信念点 (初始信念 + 随机扰动)
    b0 = np.zeros(n_states)
    for s, p in initial_belief.items():
        if s in state_idx:
            b0[state_idx[s]] = p
    b0 /= b0.sum() if b0.sum() > 0 else 1.0

    belief_points: list[np.ndarray] = [b0]
    rng = np.random.RandomState(42)
    for _ in range(num_belief_points - 1):
        b = rng.dirichlet(np.ones(n_states))
        belief_points.append(b)

    # 初始化 alpha 向量集合 (每个信念点一个)
    alphas: list[np.ndarray] = [np.zeros(n_states) for _ in belief_points]

    # PBVI 主循环
    for t in range(horizon):
        new_alphas: list[np.ndarray] = []

        for b_idx, b in enumerate(belief_points):
            best_alpha = None
            best_value = float("-inf")

            for a in actions:
                # 计算 alpha_a^b
                alpha_a = R[a].copy()

                for o_idx_val, o in enumerate(observations):
                    # 计算信念更新后的值
                    # b'(s') = O[a][s'][o] * sum_s T[a][s][s'] * b(s) / normalizer
                    b_next_unnorm = O[a][:, o_idx_val] * (T[a].T @ b)
                    norm = b_next_unnorm.sum()

                    if norm > 1e-10:
                        b_next = b_next_unnorm / norm

                        # 找最佳匹配的旧 alpha 向量
                        best_old_val = float("-inf")
                        best_old_alpha = alphas[0]
                        for old_alpha in alphas:
                            val = b_next @ old_alpha
                            if val > best_old_val:
                                best_old_val = val
                                best_old_alpha = old_alpha

                        # 贡献到当前 alpha
                        for s_i in range(n_states):
                            contrib = 0.0
                            for s_next_i in range(n_states):
                                contrib += (
                                    T[a][s_i, s_next_i]
                                    * O[a][s_next_i, o_idx_val]
                                    * best_old_alpha[s_next_i]
                                )
                            alpha_a[s_i] += discount * contrib

                value = b @ alpha_a
                if value > best_value:
                    best_value = value
                    best_alpha = alpha_a

            new_alphas.append(best_alpha if best_alpha is not None else np.zeros(n_states))

        alphas = new_alphas

    # 提取策略和期望值
    expected_value = float(b0 @ alphas[0]) if alphas else 0.0

    # 对每个信念点找最佳行动
    policies: list[dict[str, Any]] = []
    for b_idx, b in enumerate(belief_points[:min(10, len(belief_points))]):
        best_a = actions[0]
        best_v = float("-inf")
        for a in actions:
            alpha_a = R[a] + discount * (T[a].T @ alphas[b_idx]) if b_idx < len(alphas) else R[a]
            v = float(b @ alpha_a)
            if v > best_v:
                best_v = v
                best_a = a
        policies.append({
            "belief_summary": {states[i]: round(float(b[i]), 4) for i in range(n_states) if b[i] > 0.01},
            "action": best_a,
            "value": round(best_v, 4),
        })

    return policies, expected_value, alphas


@AlgorithmRegistry.register
class PbviSolver:
    """基于点的值迭代(PBVI)求解器.

    在采样信念点上进行值迭代, 用alpha向量逼近POMDP值函数.
    相比精确POMDP求解, 计算量大幅降低.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="pbvi",
            name="基于点的值迭代(PBVI)",
            name_en="Point-Based Value Iteration",
            category=GameCategory.C8_DYNAMIC_COOP_INCOMPLETE,
            description=(
                "在采样信念点上进行值迭代的POMDP近似求解算法. "
                "用alpha向量集合表示值函数, 适用于中等规模问题."
            ),
            complexity=Complexity.PROBLEM_DEP,
            complexity_detail="O(T × |B| × |A| × |O| × |S|^2), T=时域, |B|=信念点数",
            input_schema={
                "type": "object",
                "properties": {
                    "states": {"type": "array", "items": {"type": "string"}},
                    "actions": {"type": "array", "items": {"type": "string"}},
                    "observations": {"type": "array", "items": {"type": "string"}},
                    "transition": {
                        "type": "object",
                        "description": "{state: {action: {next_state: prob}}}",
                    },
                    "observation_probs": {
                        "type": "object",
                        "description": "{next_state: {action: {observation: prob}}}",
                    },
                    "reward": {
                        "type": "object",
                        "description": "{state: {action: reward}}",
                    },
                    "initial_belief": {"type": "object"},
                    "discount_factor": {"type": "number", "default": 0.95},
                    "horizon": {"type": "integer", "default": 10},
                    "num_belief_points": {"type": "integer", "default": 100},
                },
                "required": ["states", "actions", "observations", "transition", "reward", "initial_belief"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "policies": {"type": "array"},
                    "expected_value": {"type": "number"},
                },
            },
            tags=["POMDP", "PBVI", "部分可观测", "信念空间"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "pbvi"
        try:
            states = input_data["states"]
            actions_list = input_data["actions"]
            obs_list = input_data["observations"]
            transition = input_data["transition"]
            obs_probs = input_data.get("observation_probs", {})
            reward_func = input_data["reward"]
            initial_belief = input_data["initial_belief"]
            discount = float(input_data.get("discount_factor", 0.95))
            horizon = int(input_data.get("horizon", 10))
            num_bp = int(input_data.get("num_belief_points", 100))

            if not states or not actions_list:
                raise ValueError("状态和行动集合不能为空")
            if horizon <= 0:
                raise ValueError("时域必须为正整数")

            policies, expected_val, _ = _pbvi_solve(
                states, actions_list, obs_list, transition,
                obs_probs, reward_func, initial_belief,
                discount, horizon, num_bp,
            )

            # ------ 构建 ranked_strategies ------
            # 按 value 降序排列 policies 中的条目
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            # 去重: 按 action 分组, 保留每个 action 的最高 value
            action_best: dict[str, tuple[dict[str, Any], float]] = {}
            for pol_entry in policies:
                action = pol_entry.get("action", "")
                val = pol_entry.get("value", 0.0)
                if action not in action_best or val > action_best[action][1]:
                    action_best[action] = (pol_entry, val)

            sorted_actions = sorted(
                action_best.values(), key=lambda x: x[1], reverse=True,
            )

            for pol_entry, val in sorted_actions:
                strategies.append({
                    "action": pol_entry.get("action", ""),
                    "belief_summary": pol_entry.get("belief_summary", {}),
                    "description": f"行动 {pol_entry.get('action', '')} (值={val})",
                })
                payoffs_list.append({"value": round(val, 4)})

            # 如果策略不足 MIN_STRATEGIES, 补充其余行动
            if len(strategies) < MIN_STRATEGIES:
                used_actions = {s["action"] for s in strategies}
                for action in actions_list:
                    if len(strategies) >= MIN_STRATEGIES:
                        break
                    if action in used_actions:
                        continue
                    strategies.append({
                        "action": action,
                        "belief_summary": {},
                        "description": f"行动 {action} (未被选中)",
                    })
                    payoffs_list.append({"value": 0.0})

            ranked_output = build_ranked_strategies(
                strategies, payoffs_list, sort_key="value",
            )

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "policies": policies,
                    "expected_value": expected_val,
                    "horizon": horizon,
                    "num_belief_points": num_bp,
                    "num_states": len(states),
                    "num_actions": len(actions_list),
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
