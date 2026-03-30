"""贝叶斯Shapley值求解器 - 不完全信息下的合作博弈价值分配."""

from __future__ import annotations

import math
import random
from itertools import product, permutations
from typing import Any

from backend.core.types import GameCategory, Complexity, PlayerId, TypeId
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.registry import AlgorithmRegistry


def _type_profile_key(types: list[TypeId]) -> str:
    return ",".join(types)


def _coalition_key(members: list[PlayerId]) -> str:
    """生成联盟键 (排序后的玩家id)."""
    return ",".join(sorted(members))


def _shapley_value_from_coalition_values(
    players: list[PlayerId],
    coalition_values: dict[str, float],
) -> dict[PlayerId, float]:
    """标准Shapley值计算.

    phi_i = sum over permutations: [v(S_i ∪ {i}) - v(S_i)] / n!
    其中 S_i 是排列中 i 之前的玩家集合.
    """
    n = len(players)
    factorial_n = math.factorial(n)
    shapley: dict[PlayerId, float] = {pid: 0.0 for pid in players}

    for perm in permutations(players):
        predecessors: list[PlayerId] = []
        for pid in perm:
            key_without = _coalition_key(predecessors)
            key_with = _coalition_key(predecessors + [pid])
            v_without = coalition_values.get(key_without, 0.0)
            v_with = coalition_values.get(key_with, 0.0)
            shapley[pid] += (v_with - v_without) / factorial_n
            predecessors.append(pid)

    return shapley


def _compute_exact_bayesian_shapley(
    players: list[PlayerId],
    type_spaces: dict[PlayerId, list[TypeId]],
    prior: dict[str, float],
    coalition_value_fn: dict[str, dict[str, float]],
    player_order: list[PlayerId],
) -> dict[PlayerId, float]:
    """精确计算贝叶斯Shapley值.

    对所有类型组合求期望:
    E[phi_i] = sum_theta p(theta) * phi_i(v_theta)
    """
    all_type_lists = [type_spaces[pid] for pid in player_order]
    expected_shapley: dict[PlayerId, float] = {pid: 0.0 for pid in players}

    for type_combo in product(*all_type_lists):
        tp_key = _type_profile_key(list(type_combo))
        prob = prior.get(tp_key, 0.0)
        if prob < 1e-15:
            continue

        # 获取该类型组合下的联盟价值函数
        cv = coalition_value_fn.get(tp_key, {})
        if not cv:
            continue

        # 计算该类型组合下的Shapley值
        shapley = _shapley_value_from_coalition_values(players, cv)
        for pid in players:
            expected_shapley[pid] += prob * shapley[pid]

    return expected_shapley


def _compute_monte_carlo_bayesian_shapley(
    players: list[PlayerId],
    type_spaces: dict[PlayerId, list[TypeId]],
    prior: dict[str, float],
    coalition_value_fn: dict[str, dict[str, float]],
    player_order: list[PlayerId],
    num_samples: int,
    seed: int | None = None,
) -> dict[PlayerId, float]:
    """蒙特卡洛近似贝叶斯Shapley值.

    从先验分布中采样类型组合, 对每个样本计算Shapley值, 取平均.
    """
    if seed is not None:
        random.seed(seed)

    # 构建采样用的类型组合列表和概率
    tp_keys = list(prior.keys())
    tp_probs = [prior[k] for k in tp_keys]

    # 归一化 (防御性)
    total_prob = sum(tp_probs)
    if total_prob < 1e-15:
        return {pid: 0.0 for pid in players}
    tp_probs = [p / total_prob for p in tp_probs]

    accumulated: dict[PlayerId, float] = {pid: 0.0 for pid in players}

    for _ in range(num_samples):
        # 按先验分布采样类型组合
        sampled_key = random.choices(tp_keys, weights=tp_probs, k=1)[0]
        cv = coalition_value_fn.get(sampled_key, {})
        if not cv:
            continue

        shapley = _shapley_value_from_coalition_values(players, cv)
        for pid in players:
            accumulated[pid] += shapley[pid]

    return {pid: v / num_samples for pid, v in accumulated.items()}


def _build_shapley_ranked(
    players: list[PlayerId],
    shapley_allocation: dict[PlayerId, float],
    total_allocated: float,
    type_spaces: dict[PlayerId, list[TypeId]],
    player_order: list[PlayerId],
    prior: dict[str, float],
    coalition_value_fn: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """构建多策略排序: Bayesian Shapley / 均分 / 按个体期望值比例."""
    strategies: list[dict[str, Any]] = []
    payoffs_list: list[dict[str, float]] = []

    # 策略 1: 贝叶斯 Shapley 值 (最优)
    strategies.append({
        "name": "贝叶斯Shapley值",
        "name_en": "Bayesian Shapley Value",
        "description": "基于边际贡献的期望分配",
    })
    payoffs_list.append(dict(shapley_allocation))

    # 策略 2: 均分期望大联盟价值
    n = len(players)
    if n > 0 and abs(total_allocated) > 1e-15:
        equal_share = total_allocated / n
        equal_alloc = {pid: equal_share for pid in players}
    else:
        equal_alloc = {pid: 0.0 for pid in players}
    strategies.append({
        "name": "均分大联盟期望值",
        "name_en": "Equal Split of Grand Coalition",
        "description": "将期望大联盟价值在所有玩家间均分",
    })
    payoffs_list.append(equal_alloc)

    # 策略 3: 按个体期望值比例分配
    # 个体期望值 = E[v({i})]
    all_type_lists = [type_spaces[pid] for pid in player_order]
    individual_ev: dict[PlayerId, float] = {pid: 0.0 for pid in players}
    for type_combo in product(*all_type_lists):
        tp_key = _type_profile_key(list(type_combo))
        prob = prior.get(tp_key, 0.0)
        if prob < 1e-15:
            continue
        cv = coalition_value_fn.get(tp_key, {})
        for pid in players:
            ck = _coalition_key([pid])
            individual_ev[pid] += prob * cv.get(ck, 0.0)

    total_individual = sum(individual_ev.values())
    if abs(total_individual) > 1e-15 and abs(total_allocated) > 1e-15:
        proportional_alloc = {
            pid: (individual_ev[pid] / total_individual) * total_allocated
            for pid in players
        }
    else:
        proportional_alloc = {pid: 0.0 for pid in players}
    strategies.append({
        "name": "按个体期望值比例",
        "name_en": "Proportional to Individual Expected Values",
        "description": "按各玩家单独期望价值的比例分配大联盟价值",
    })
    payoffs_list.append(proportional_alloc)

    return build_ranked_strategies(strategies, payoffs_list)


@AlgorithmRegistry.register
class BayesianShapleySolver:
    """贝叶斯Shapley值求解器.

    对每个类型组合计算联盟价值, 应用Shapley公式, 取先验期望.
    支持精确计算和蒙特卡洛近似两种模式.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="bayesian_shapley",
            name="贝叶斯Shapley值",
            name_en="Bayesian Shapley Value",
            category=GameCategory.C4_STATIC_COOP_INCOMPLETE,
            description=(
                "不完全信息下的合作博弈价值分配. 对每个类型组合计算联盟价值, "
                "应用Shapley公式后取先验期望. 支持精确和蒙特卡洛两种模式."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="精确: O(|Θ| × n! × 2^n), 蒙特卡洛: O(K × n! × 2^n)",
            input_schema={
                "players": "list[str]",
                "type_spaces": "list[{player_id, types}]",
                "prior": "dict[type_profile_key, probability]",
                "coalition_value_fn": "dict[type_profile_key, dict[coalition_key, value]]",
                "method": "'exact' | 'monte_carlo'",
                "num_samples": "int (蒙特卡洛采样数, 默认1000)",
                "seed": "int | None (随机种子)",
            },
            output_schema={
                "expected_allocation": "dict[player_id, float]",
                "method_used": "str",
            },
            tags=["Shapley", "贝叶斯", "合作博弈", "价值分配"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        try:
            players: list[str] = input_data["players"]
            raw_type_spaces = input_data["type_spaces"]
            prior: dict[str, float] = input_data["prior"]
            coalition_value_fn: dict[str, dict[str, float]] = input_data["coalition_value_fn"]
            method: str = input_data.get("method", "exact")
            num_samples: int = input_data.get("num_samples", 1000)
            seed: int | None = input_data.get("seed", None)
        except KeyError as e:
            return SolverResult(
                algorithm_id="bayesian_shapley",
                success=False,
                error=f"缺少必要输入字段: {e}",
            )

        try:
            # 解析类型空间
            type_spaces: dict[PlayerId, list[TypeId]] = {}
            player_order: list[PlayerId] = []
            for ts in raw_type_spaces:
                pid = ts["player_id"]
                type_spaces[pid] = ts["types"]
                player_order.append(pid)

            # 验证
            for pid in players:
                if pid not in type_spaces:
                    return SolverResult(
                        algorithm_id="bayesian_shapley",
                        success=False,
                        error=f"玩家 {pid} 缺少类型空间定义",
                    )

            # 验证先验分布
            prior_sum = sum(prior.values())
            if abs(prior_sum - 1.0) > 1e-6:
                return SolverResult(
                    algorithm_id="bayesian_shapley",
                    success=False,
                    error=f"先验分布概率之和必须为1, 当前为 {prior_sum}",
                )

            if method == "exact":
                allocation = _compute_exact_bayesian_shapley(
                    players, type_spaces, prior, coalition_value_fn, player_order,
                )
            elif method == "monte_carlo":
                if num_samples <= 0:
                    return SolverResult(
                        algorithm_id="bayesian_shapley",
                        success=False,
                        error=f"采样数必须为正整数, 当前为 {num_samples}",
                    )
                allocation = _compute_monte_carlo_bayesian_shapley(
                    players, type_spaces, prior, coalition_value_fn,
                    player_order, num_samples, seed,
                )
            else:
                return SolverResult(
                    algorithm_id="bayesian_shapley",
                    success=False,
                    error=f"不支持的计算方法: {method}, 可选 'exact' 或 'monte_carlo'",
                )

            # 计算总分配值 (用于验证效率性)
            total_allocated = sum(allocation.values())

            # ── 构建多策略排序 ──
            ranked = _build_shapley_ranked(
                players, allocation, total_allocated,
                type_spaces, player_order, prior, coalition_value_fn,
            )

            return SolverResult(
                algorithm_id="bayesian_shapley",
                success=True,
                data={
                    "expected_allocation": allocation,
                    "total_allocated": total_allocated,
                    "method_used": method,
                    **ranked,
                },
                metadata={
                    "players": players,
                    "num_type_profiles": len(prior),
                    "num_samples": num_samples if method == "monte_carlo" else None,
                },
            )

        except Exception as e:
            return SolverResult(
                algorithm_id="bayesian_shapley",
                success=False,
                error=f"求解过程出错: {e}",
            )
