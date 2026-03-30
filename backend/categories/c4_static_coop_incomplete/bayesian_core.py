"""贝叶斯核求解器 - 不完全信息下的合作博弈核稳定性检验."""

from __future__ import annotations

from itertools import combinations, product
from typing import Any

import numpy as np

from backend.core.types import GameCategory, Complexity, PlayerId, TypeId
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.registry import AlgorithmRegistry
from backend.core.lp_utils import solve_lp


def _type_profile_key(types: list[TypeId]) -> str:
    return ",".join(types)


def _coalition_key(members: list[PlayerId]) -> str:
    return ",".join(sorted(members))


def _compute_expected_coalition_values(
    players: list[PlayerId],
    type_spaces: dict[PlayerId, list[TypeId]],
    player_order: list[PlayerId],
    prior: dict[str, float],
    coalition_value_fn: dict[str, dict[str, float]],
) -> dict[str, float]:
    """计算所有联盟的事前期望价值 E[v(S)].

    E[v(S)] = sum_theta p(theta) * v_theta(S)
    """
    all_type_lists = [type_spaces[pid] for pid in player_order]
    n = len(players)

    # 枚举所有非空子集
    expected_values: dict[str, float] = {"": 0.0}

    for size in range(1, n + 1):
        for subset in combinations(players, size):
            ck = _coalition_key(list(subset))
            ev = 0.0

            for type_combo in product(*all_type_lists):
                tp_key = _type_profile_key(list(type_combo))
                prob = prior.get(tp_key, 0.0)
                if prob < 1e-15:
                    continue

                cv = coalition_value_fn.get(tp_key, {})
                v_s = cv.get(ck, 0.0)
                ev += prob * v_s

            expected_values[ck] = ev

    return expected_values


def _solve_core_lp(
    players: list[PlayerId],
    expected_coalition_values: dict[str, float],
) -> tuple[bool, dict[PlayerId, float] | None]:
    """求解核的LP.

    核的定义: 分配 x 满足
      1) 效率性: sum_i x_i = v(N)
      2) 联盟理性: sum_{i in S} x_i >= v(S) 对所有 S ⊆ N

    转化为LP:
      max 0 (可行性检验) 或 min sum x_i (寻找核中的分配)
      s.t. sum_{i in S} x_i >= v(S) 对所有非空 S ⊊ N
           sum_i x_i = v(N)

    使用 linprog (最小化), 将 >= 约束转为 <= :
      -sum_{i in S} x_i <= -v(S)
    """
    n = len(players)
    player_idx = {pid: i for i, pid in enumerate(players)}

    grand_key = _coalition_key(players)
    v_grand = expected_coalition_values.get(grand_key, 0.0)

    # 收集所有非空真子集的约束
    A_ub_rows: list[list[float]] = []
    b_ub_vals: list[float] = []

    for size in range(1, n):
        for subset in combinations(players, size):
            ck = _coalition_key(list(subset))
            v_s = expected_coalition_values.get(ck, 0.0)

            row = [0.0] * n
            for pid in subset:
                row[player_idx[pid]] = -1.0
            A_ub_rows.append(row)
            b_ub_vals.append(-v_s)

    # 等式约束: sum x_i = v(N)
    A_eq = np.array([[1.0] * n])
    b_eq = np.array([v_grand])

    # 不等式约束
    A_ub = np.array(A_ub_rows) if A_ub_rows else None
    b_ub = np.array(b_ub_vals) if b_ub_vals else None

    # 目标: 最小化 0 (可行性检验) — 使用微小正系数以获得"中心"分配
    c = np.zeros(n)
    # 无下界限制 (允许负分配)
    bounds = [(None, None)] * n

    result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)

    if result.success:
        allocation = {pid: float(result.solution[i]) for i, pid in enumerate(players)}
        return False, allocation  # is_core_empty=False
    else:
        return True, None  # is_core_empty=True


def _solve_core_lp_maximize_player(
    players: list[PlayerId],
    expected_coalition_values: dict[str, float],
    target_player: PlayerId,
) -> dict[PlayerId, float] | None:
    """在核约束内最大化某个玩家的分配."""
    n = len(players)
    player_idx = {pid: i for i, pid in enumerate(players)}

    grand_key = _coalition_key(players)
    v_grand = expected_coalition_values.get(grand_key, 0.0)

    A_ub_rows: list[list[float]] = []
    b_ub_vals: list[float] = []

    for size in range(1, n):
        for subset in combinations(players, size):
            ck = _coalition_key(list(subset))
            v_s = expected_coalition_values.get(ck, 0.0)
            row = [0.0] * n
            for pid in subset:
                row[player_idx[pid]] = -1.0
            A_ub_rows.append(row)
            b_ub_vals.append(-v_s)

    A_eq = np.array([[1.0] * n])
    b_eq = np.array([v_grand])

    A_ub = np.array(A_ub_rows) if A_ub_rows else None
    b_ub = np.array(b_ub_vals) if b_ub_vals else None

    # 最大化 target_player 的分配 → linprog 最小化 -x_target
    c = np.zeros(n)
    c[player_idx[target_player]] = -1.0
    bounds = [(None, None)] * n

    result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)
    if result.success:
        return {pid: float(result.solution[i]) for i, pid in enumerate(players)}
    return None


def _solve_relaxed_core(
    players: list[PlayerId],
    expected_coalition_values: dict[str, float],
) -> list[tuple[str, dict[PlayerId, float]]]:
    """核为空时, 用松弛方法寻找最接近核的分配 (最小化最大违反量 epsilon)."""
    n = len(players)
    player_idx = {pid: i for i, pid in enumerate(players)}

    grand_key = _coalition_key(players)
    v_grand = expected_coalition_values.get(grand_key, 0.0)

    # 变量: x_1..x_n, epsilon
    n_vars = n + 1
    eps_idx = n

    # 目标: 最小化 epsilon
    c = np.zeros(n_vars)
    c[eps_idx] = 1.0

    A_ub_rows: list[list[float]] = []
    b_ub_vals: list[float] = []

    for size in range(1, n):
        for subset in combinations(players, size):
            ck = _coalition_key(list(subset))
            v_s = expected_coalition_values.get(ck, 0.0)
            row = [0.0] * n_vars
            for pid in subset:
                row[player_idx[pid]] = -1.0
            row[eps_idx] = -1.0  # -sum(x_i) - epsilon <= -v(S)
            A_ub_rows.append(row)
            b_ub_vals.append(-v_s)

    A_eq = np.array([[1.0] * n + [0.0]])
    b_eq = np.array([v_grand])

    A_ub = np.array(A_ub_rows) if A_ub_rows else None
    b_ub = np.array(b_ub_vals) if b_ub_vals else None
    bounds = [(None, None)] * n + [(0.0, None)]

    result = solve_lp(c=c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)
    if not result.success:
        return []

    base_alloc = {pid: float(result.solution[i]) for i, pid in enumerate(players)}
    alternatives: list[tuple[str, dict[PlayerId, float]]] = [
        ("最小偏离分配", base_alloc),
    ]

    # 在 epsilon-核约束内, 尝试最大化各玩家分配
    epsilon = float(result.solution[eps_idx])
    for target in players:
        c2 = np.zeros(n_vars)
        c2[player_idx[target]] = -1.0  # maximize target
        c2[eps_idx] = 0.0

        # 固定 epsilon = 求解到的最优值
        A_eq2 = np.array([
            [1.0] * n + [0.0],
            [0.0] * n + [1.0],
        ])
        b_eq2 = np.array([v_grand, epsilon])

        r2 = solve_lp(c=c2, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq2, b_eq=b_eq2, bounds=bounds)
        if r2.success:
            alloc = {pid: float(r2.solution[i]) for i, pid in enumerate(players)}
            alternatives.append((f"最大化 {target}", alloc))

    return alternatives


def _build_core_ranked(
    players: list[PlayerId],
    is_empty: bool,
    allocation: dict[PlayerId, float] | None,
    expected_cv: dict[str, float],
) -> dict[str, Any]:
    """构建核的多策略排序."""
    strategies: list[dict[str, Any]] = []
    payoffs_list: list[dict[str, float]] = []

    if not is_empty and allocation is not None:
        # 策略 1: 基础核分配 (可行性LP的解)
        strategies.append({
            "name": "核心分配",
            "name_en": "Core Allocation (Feasibility)",
            "description": "核LP可行性求解得到的稳定分配",
        })
        payoffs_list.append(dict(allocation))

        # 策略 2..n+1: 最大化各玩家分配 (在核内)
        for target in players:
            alt = _solve_core_lp_maximize_player(players, expected_cv, target)
            if alt is not None:
                strategies.append({
                    "name": f"最大化 {target}",
                    "name_en": f"Maximize {target}",
                    "description": f"在核约束内最大化玩家 {target} 的分配",
                })
                payoffs_list.append(alt)

        # 补充均分策略 (如果不足 MIN_STRATEGIES)
        if len(strategies) < MIN_STRATEGIES:
            grand_key = _coalition_key(players)
            v_grand = expected_cv.get(grand_key, 0.0)
            n = len(players)
            equal_alloc = {pid: v_grand / n for pid in players} if n > 0 else {}
            strategies.append({
                "name": "均分大联盟值",
                "name_en": "Equal Split",
                "description": "将大联盟期望价值均分",
            })
            payoffs_list.append(equal_alloc)
    else:
        # 核为空: 使用松弛核分配
        alternatives = _solve_relaxed_core(players, expected_cv)
        for label, alloc in alternatives:
            strategies.append({
                "name": label,
                "name_en": label,
                "description": f"核为空时的近似分配: {label}",
            })
            payoffs_list.append(alloc)

        # 补充均分 (如果不足 MIN_STRATEGIES)
        if len(strategies) < MIN_STRATEGIES:
            grand_key = _coalition_key(players)
            v_grand = expected_cv.get(grand_key, 0.0)
            n = len(players)
            equal_alloc = {pid: v_grand / n for pid in players} if n > 0 else {}
            strategies.append({
                "name": "均分大联盟值",
                "name_en": "Equal Split",
                "description": "将大联盟期望价值均分",
            })
            payoffs_list.append(equal_alloc)

    if not strategies:
        return {"ranked_strategies": [], "normalization_range": {}}

    return build_ranked_strategies(strategies, payoffs_list)


@AlgorithmRegistry.register
class BayesianCoreSolver:
    """贝叶斯核求解器.

    检验事前核 (ex-ante core) 的稳定性:
    1. 计算所有联盟的期望价值 E[v(S)]
    2. 在期望价值上求解标准核LP
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="bayesian_core",
            name="贝叶斯核",
            name_en="Bayesian Core",
            category=GameCategory.C4_STATIC_COOP_INCOMPLETE,
            description=(
                "检验不完全信息合作博弈的事前核稳定性. "
                "计算联盟期望价值 E[v(S)], 然后求解标准核LP判断核是否非空."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(|Θ| × 2^n) 计算期望联盟价值 + LP求解",
            input_schema={
                "players": "list[str]",
                "type_spaces": "list[{player_id, types}]",
                "prior": "dict[type_profile_key, probability]",
                "coalition_value_fn": "dict[type_profile_key, dict[coalition_key, value]]",
                "core_type": "'ex_ante' (当前仅支持事前核)",
            },
            output_schema={
                "is_core_empty": "bool",
                "stable_allocation": "dict[player_id, float] | None",
                "expected_coalition_values": "dict[coalition_key, float]",
            },
            tags=["核", "贝叶斯", "合作博弈", "稳定性", "LP"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        try:
            players: list[str] = input_data["players"]
            raw_type_spaces = input_data["type_spaces"]
            prior: dict[str, float] = input_data["prior"]
            coalition_value_fn: dict[str, dict[str, float]] = input_data["coalition_value_fn"]
            core_type: str = input_data.get("core_type", "ex_ante")
        except KeyError as e:
            return SolverResult(
                algorithm_id="bayesian_core",
                success=False,
                error=f"缺少必要输入字段: {e}",
            )

        try:
            if core_type != "ex_ante":
                return SolverResult(
                    algorithm_id="bayesian_core",
                    success=False,
                    error=f"当前仅支持 'ex_ante' 核类型, 收到: {core_type}",
                )

            # 解析类型空间
            type_spaces: dict[PlayerId, list[TypeId]] = {}
            player_order: list[PlayerId] = []
            for ts in raw_type_spaces:
                pid = ts["player_id"]
                type_spaces[pid] = ts["types"]
                player_order.append(pid)

            for pid in players:
                if pid not in type_spaces:
                    return SolverResult(
                        algorithm_id="bayesian_core",
                        success=False,
                        error=f"玩家 {pid} 缺少类型空间定义",
                    )

            # 验证先验分布
            prior_sum = sum(prior.values())
            if abs(prior_sum - 1.0) > 1e-6:
                return SolverResult(
                    algorithm_id="bayesian_core",
                    success=False,
                    error=f"先验分布概率之和必须为1, 当前为 {prior_sum}",
                )

            if len(players) < 1:
                return SolverResult(
                    algorithm_id="bayesian_core",
                    success=False,
                    error="至少需要1个玩家",
                )

            # 1. 计算期望联盟价值
            expected_cv = _compute_expected_coalition_values(
                players, type_spaces, player_order, prior, coalition_value_fn,
            )

            # 2. 求解核LP
            is_empty, allocation = _solve_core_lp(players, expected_cv)

            # ── 构建多策略排序 ──
            ranked = _build_core_ranked(players, is_empty, allocation, expected_cv)

            return SolverResult(
                algorithm_id="bayesian_core",
                success=True,
                data={
                    "is_core_empty": is_empty,
                    "stable_allocation": allocation,
                    "expected_coalition_values": expected_cv,
                    "core_type": core_type,
                    **ranked,
                },
                metadata={
                    "players": players,
                    "num_coalitions": len(expected_cv),
                    "num_type_profiles": len(prior),
                },
            )

        except Exception as e:
            return SolverResult(
                algorithm_id="bayesian_core",
                success=False,
                error=f"求解过程出错: {e}",
            )
