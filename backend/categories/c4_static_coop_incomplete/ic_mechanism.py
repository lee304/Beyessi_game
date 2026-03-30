"""IC机制设计求解器 - 带激励相容与个体理性约束的最优机制."""

from __future__ import annotations

from typing import Any

import numpy as np

from backend.core.types import GameCategory, Complexity, PlayerId, TypeId
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.registry import AlgorithmRegistry
from backend.core.lp_utils import solve_lp


@AlgorithmRegistry.register
class ICMechanismSolver:
    """IC机制设计求解器.

    将机制设计问题建模为线性规划:
    - 决策变量: 对每个类型组合和可行分配, 选择概率 q(k | theta)
    - IC约束: 每个代理人如实报告类型的期望收益 >= 谎报任何其他类型的期望收益
    - IR约束: 每个代理人参与机制的期望收益 >= 0 (个体理性)
    - 目标: 最大化社会福利或收入
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="ic_mechanism",
            name="IC机制设计",
            name_en="IC Mechanism Design",
            category=GameCategory.C4_STATIC_COOP_INCOMPLETE,
            description=(
                "带激励相容 (IC) 与个体理性 (IR) 约束的最优机制设计. "
                "将问题建模为LP, 最大化社会福利或收入."
            ),
            complexity=Complexity.POLYNOMIAL,
            complexity_detail="LP规模: O(|Θ| × |K|) 变量, O(|Θ|^2 × n) IC约束",
            input_schema={
                "agent_types": "dict[agent_id, list[type_id]]",
                "prior": "dict[type_profile_key, probability]",
                "valuations": "dict[agent_id, dict[type_id, dict[allocation_key, value]]]",
                "feasible_allocations": "list[str] (分配键列表)",
                "objective": "'welfare' | 'revenue'",
            },
            output_schema={
                "allocation_rule": "dict[type_profile_key, dict[allocation_key, probability]]",
                "transfer_scheme": "dict[type_profile_key, dict[agent_id, float]]",
                "objective_value": "float",
            },
            tags=["机制设计", "IC", "IR", "激励相容", "LP"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        try:
            agent_types: dict[str, list[str]] = input_data["agent_types"]
            prior: dict[str, float] = input_data["prior"]
            valuations: dict[str, dict[str, dict[str, float]]] = input_data["valuations"]
            feasible_allocations: list[str] = input_data["feasible_allocations"]
            objective: str = input_data.get("objective", "welfare")
        except KeyError as e:
            return SolverResult(
                algorithm_id="ic_mechanism",
                success=False,
                error=f"缺少必要输入字段: {e}",
            )

        try:
            return _solve_mechanism(
                agent_types, prior, valuations, feasible_allocations, objective,
            )
        except Exception as e:
            return SolverResult(
                algorithm_id="ic_mechanism",
                success=False,
                error=f"求解过程出错: {e}",
            )


# ── 内部实现 ──────────────────────────────────────────────


def _type_profile_key(types: list[str]) -> str:
    return ",".join(types)


def _build_mechanism_ranked(
    agents: list[str],
    allocs: list[str],
    type_profiles: list[str],
    prior: dict[str, float],
    profile_types: dict[str, dict[str, str]],
    valuations: dict[str, dict[str, dict[str, float]]],
    allocation_rule: dict[str, dict[str, float]],
    transfer_scheme: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """为每个可行分配构建策略, 以期望社会福利排序."""
    strategies: list[dict[str, Any]] = []
    payoffs_list: list[dict[str, float]] = []

    for alloc_key in allocs:
        # 计算该分配在各类型组合下的期望收益 (加权求和)
        agent_welfare: dict[str, float] = {a: 0.0 for a in agents}
        for tp_key in type_profiles:
            prob = prior.get(tp_key, 0.0)
            if prob < 1e-15:
                continue
            agent_type_map = profile_types[tp_key]
            # 分配概率 (从优化结果中获取)
            alloc_prob = allocation_rule.get(tp_key, {}).get(alloc_key, 0.0)
            if abs(alloc_prob) < 1e-15:
                continue
            for agent in agents:
                a_type = agent_type_map[agent]
                v = valuations.get(agent, {}).get(a_type, {}).get(alloc_key, 0.0)
                t = transfer_scheme.get(tp_key, {}).get(agent, 0.0)
                agent_welfare[agent] += prob * alloc_prob * (v - t)

        strategies.append({
            "name": f"分配方案 {alloc_key}",
            "name_en": f"Allocation {alloc_key}",
            "description": f"可行分配 '{alloc_key}' 的期望净收益",
            "allocation_key": alloc_key,
        })
        payoffs_list.append(agent_welfare)

    if not strategies:
        return {"ranked_strategies": [], "normalization_range": {}}

    return build_ranked_strategies(strategies, payoffs_list)


def _solve_mechanism(
    agent_types: dict[str, list[str]],
    prior: dict[str, float],
    valuations: dict[str, dict[str, dict[str, float]]],
    feasible_allocations: list[str],
    objective: str,
) -> SolverResult:
    """构建并求解机制设计LP."""

    agents = list(agent_types.keys())
    n_agents = len(agents)
    allocs = feasible_allocations
    n_allocs = len(allocs)

    if n_allocs == 0:
        return SolverResult(
            algorithm_id="ic_mechanism",
            success=False,
            error="可行分配集合不能为空",
        )

    if objective not in ("welfare", "revenue"):
        return SolverResult(
            algorithm_id="ic_mechanism",
            success=False,
            error=f"不支持的目标: {objective}, 可选 'welfare' 或 'revenue'",
        )

    # 验证先验分布
    prior_sum = sum(prior.values())
    if abs(prior_sum - 1.0) > 1e-6:
        return SolverResult(
            algorithm_id="ic_mechanism",
            success=False,
            error=f"先验分布概率之和必须为1, 当前为 {prior_sum}",
        )

    # ── 类型组合枚举 ──
    type_profiles = list(prior.keys())
    n_profiles = len(type_profiles)

    # 解析每个类型组合中各代理人的类型
    profile_types: dict[str, dict[str, str]] = {}
    for tp_key in type_profiles:
        types_list = tp_key.split(",")
        if len(types_list) != n_agents:
            return SolverResult(
                algorithm_id="ic_mechanism",
                success=False,
                error=(
                    f"类型组合 '{tp_key}' 的维度 ({len(types_list)}) "
                    f"与代理人数 ({n_agents}) 不匹配"
                ),
            )
        profile_types[tp_key] = {
            agent: t for agent, t in zip(agents, types_list)
        }

    # ── 决策变量布局 ──
    # q 变量: q[tp_idx][alloc_idx] = 在类型组合 tp 下选择分配 k 的概率
    # t 变量: t[tp_idx][agent_idx] = 在类型组合 tp 下代理人 i 的转移支付
    n_q = n_profiles * n_allocs
    n_t = n_profiles * n_agents
    n_vars = n_q + n_t

    def q_idx(tp: int, k: int) -> int:
        return tp * n_allocs + k

    def t_idx(tp: int, i: int) -> int:
        return n_q + tp * n_agents + i

    # ── 目标函数 (linprog 最小化, 我们取负号) ──
    c = np.zeros(n_vars)

    if objective == "welfare":
        # 最大化社会福利: sum_theta p(theta) sum_k q(k|theta) sum_i v_i(theta_i, k)
        for tp_i, tp_key in enumerate(type_profiles):
            prob = prior.get(tp_key, 0.0)
            agent_type_map = profile_types[tp_key]
            for k_i, alloc_key in enumerate(allocs):
                total_val = 0.0
                for agent in agents:
                    a_type = agent_type_map[agent]
                    v = valuations.get(agent, {}).get(a_type, {}).get(alloc_key, 0.0)
                    total_val += v
                c[q_idx(tp_i, k_i)] = -prob * total_val  # 负号: 最小化 → 最大化
    else:
        # 最大化收入: sum_theta p(theta) sum_i t_i(theta)
        for tp_i, tp_key in enumerate(type_profiles):
            prob = prior.get(tp_key, 0.0)
            for i in range(n_agents):
                c[t_idx(tp_i, i)] = -prob  # 负号

    # ── 约束构建 ──
    A_ub_rows: list[np.ndarray] = []
    b_ub_vals: list[float] = []
    A_eq_rows: list[np.ndarray] = []
    b_eq_vals: list[float] = []

    # 1. 概率约束: sum_k q(k|theta) = 1 对每个 theta
    for tp_i in range(n_profiles):
        row = np.zeros(n_vars)
        for k_i in range(n_allocs):
            row[q_idx(tp_i, k_i)] = 1.0
        A_eq_rows.append(row)
        b_eq_vals.append(1.0)

    # 2. IC约束: 对每个代理人 i, 每个真实类型 theta_i, 每个谎报类型 theta_i'
    #    E_{theta_{-i}|theta_i}[sum_k q(k|theta_i, theta_{-i}) v_i(theta_i, k) - t_i(theta_i, theta_{-i})]
    #    >= E_{theta_{-i}|theta_i}[sum_k q(k|theta_i', theta_{-i}) v_i(theta_i, k) - t_i(theta_i', theta_{-i})]
    #
    # 重排为 <= 形式:
    #    E[...谎报...] - E[...真实...] <= 0

    for agent_idx, agent in enumerate(agents):
        true_types = agent_types[agent]
        for true_type in true_types:
            for fake_type in true_types:
                if true_type == fake_type:
                    continue

                row = np.zeros(n_vars)
                rhs = 0.0

                # 遍历所有类型组合, 找到代理人类型匹配的
                for tp_i, tp_key in enumerate(type_profiles):
                    agent_type_in_profile = profile_types[tp_key][agent]

                    # 真实报告的组合: 代理人类型 = true_type
                    if agent_type_in_profile == true_type:
                        prob = prior.get(tp_key, 0.0)
                        if prob < 1e-15:
                            continue

                        # 真实报告的收益 (减去)
                        for k_i, alloc_key in enumerate(allocs):
                            v = valuations.get(agent, {}).get(true_type, {}).get(alloc_key, 0.0)
                            row[q_idx(tp_i, k_i)] += prob * v  # 真实: 被减
                        row[t_idx(tp_i, agent_idx)] -= prob  # 真实转移: 被减 (减去负号=加)

                    # 谎报组合: 需要找到将 agent 的类型替换为 fake_type 后的组合
                    if agent_type_in_profile == true_type:
                        # 构建谎报后的类型组合键
                        fake_types_list = tp_key.split(",")
                        fake_types_list[agent_idx] = fake_type
                        fake_tp_key = ",".join(fake_types_list)

                        # 找到谎报组合的索引
                        if fake_tp_key not in prior:
                            continue
                        try:
                            fake_tp_i = type_profiles.index(fake_tp_key)
                        except ValueError:
                            continue

                        prob = prior.get(tp_key, 0.0)  # 条件于真实类型的概率
                        if prob < 1e-15:
                            continue

                        # 谎报的收益 (加上) — 注意: 估值仍用真实类型
                        for k_i, alloc_key in enumerate(allocs):
                            v = valuations.get(agent, {}).get(true_type, {}).get(alloc_key, 0.0)
                            row[q_idx(fake_tp_i, k_i)] -= prob * v  # 谎报: 被加(取负)
                        row[t_idx(fake_tp_i, agent_idx)] += prob  # 谎报转移

                # IC: 真实收益 >= 谎报收益 → 谎报 - 真实 <= 0
                # row 已经是 (真实 - 谎报), 我们需要 -(真实 - 谎报) <= 0 即 谎报 - 真实 <= 0
                # 实际上 row = 真实q系数 - 谎报q系数 (对于v部分) + 谎报t - 真实t
                # 我们要: 谎报净收益 - 真实净收益 <= 0
                # 即: (谎报v - 谎报t) - (真实v - 真实t) <= 0
                # row 当前: +prob*v (真实q) - prob*v (谎报q) - prob (真实t) + prob (谎报t)
                # = (真实v - 真实t) - (谎报v - 谎报t) ... 这是真实-谎报
                # 取负得到 谎报-真实 <= 0 → -row <= 0
                A_ub_rows.append(-row)
                b_ub_vals.append(0.0)

    # 3. IR约束: 对每个代理人 i, 每个类型 theta_i
    #    E_{theta_{-i}|theta_i}[sum_k q(k|theta) v_i(theta_i, k) - t_i(theta)] >= 0
    #    转为 <= : -E[...] <= 0

    for agent_idx, agent in enumerate(agents):
        for a_type in agent_types[agent]:
            row = np.zeros(n_vars)

            for tp_i, tp_key in enumerate(type_profiles):
                if profile_types[tp_key][agent] != a_type:
                    continue

                prob = prior.get(tp_key, 0.0)
                if prob < 1e-15:
                    continue

                for k_i, alloc_key in enumerate(allocs):
                    v = valuations.get(agent, {}).get(a_type, {}).get(alloc_key, 0.0)
                    row[q_idx(tp_i, k_i)] += prob * v

                row[t_idx(tp_i, agent_idx)] -= prob

            # IR: row >= 0 → -row <= 0
            A_ub_rows.append(-row)
            b_ub_vals.append(0.0)

    # ── 变量边界 ──
    bounds: list[tuple[float | None, float | None]] = []
    # q 变量: [0, 1]
    for _ in range(n_q):
        bounds.append((0.0, 1.0))
    # t 变量: 无限制
    for _ in range(n_t):
        bounds.append((None, None))

    # ── 求解LP ──
    A_ub = np.array(A_ub_rows) if A_ub_rows else None
    b_ub = np.array(b_ub_vals) if b_ub_vals else None
    A_eq = np.array(A_eq_rows) if A_eq_rows else None
    b_eq = np.array(b_eq_vals) if b_eq_vals else None

    result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)

    if not result.success:
        return SolverResult(
            algorithm_id="ic_mechanism",
            success=False,
            error=f"LP求解失败: {result.message}",
        )

    # ── 提取结果 ──
    sol = result.solution

    allocation_rule: dict[str, dict[str, float]] = {}
    for tp_i, tp_key in enumerate(type_profiles):
        alloc_probs: dict[str, float] = {}
        for k_i, alloc_key in enumerate(allocs):
            p = float(sol[q_idx(tp_i, k_i)])
            if abs(p) > 1e-12:
                alloc_probs[alloc_key] = round(p, 10)
        allocation_rule[tp_key] = alloc_probs

    transfer_scheme: dict[str, dict[str, float]] = {}
    for tp_i, tp_key in enumerate(type_profiles):
        transfers: dict[str, float] = {}
        for i, agent in enumerate(agents):
            t_val = float(sol[t_idx(tp_i, i)])
            transfers[agent] = round(t_val, 10)
        transfer_scheme[tp_key] = transfers

    objective_value = -float(result.optimal_value)  # 还原最大化值

    # ── 构建多策略排序 ──
    ranked = _build_mechanism_ranked(
        agents, allocs, type_profiles, prior, profile_types,
        valuations, allocation_rule, transfer_scheme,
    )

    return SolverResult(
        algorithm_id="ic_mechanism",
        success=True,
        data={
            "allocation_rule": allocation_rule,
            "transfer_scheme": transfer_scheme,
            "objective_value": round(objective_value, 10),
            "objective_type": objective,
            **ranked,
        },
        metadata={
            "agents": agents,
            "num_type_profiles": n_profiles,
            "num_allocations": n_allocs,
            "num_variables": n_vars,
            "num_ic_constraints": sum(
                len(agent_types[a]) * (len(agent_types[a]) - 1)
                for a in agents
            ),
            "num_ir_constraints": sum(len(agent_types[a]) for a in agents),
        },
    )
