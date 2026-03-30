"""VCG机制求解器 - Vickrey-Clarke-Groves 激励相容机制.

VCG机制在有私有信息的合作环境中实现高效分配:
- 选择社会福利最大化的分配
- 通过外部性支付保证真实报告为优势策略
"""

from __future__ import annotations

from typing import Any

from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity


def _compute_vcg(
    agents: list[str],
    reported_valuations: dict[str, dict[str, float]],
    feasible_allocations: list[str],
) -> tuple[str, dict[str, float], float]:
    """VCG机制计算.

    Args:
        agents: 智能体列表
        reported_valuations: {agent: {allocation: value}}
        feasible_allocations: 可行分配方案列表

    Returns:
        (最优分配, 支付方案, 社会福利)
    """
    # 1. 选择社会福利最大的分配
    best_alloc = ""
    best_welfare = float("-inf")

    for alloc in feasible_allocations:
        welfare = sum(
            reported_valuations.get(agent, {}).get(alloc, 0.0)
            for agent in agents
        )
        if welfare > best_welfare:
            best_welfare = welfare
            best_alloc = alloc

    # 2. 计算VCG支付 (Clarke支付/枢轴机制)
    # p_i = max_{a} sum_{j≠i} v_j(a) - sum_{j≠i} v_j(a*)
    # 即: 不含i时的最大社会福利 - 最优分配下其他人的福利
    payments: dict[str, float] = {}

    for agent in agents:
        others = [a for a in agents if a != agent]

        # 不含 agent 时的最大社会福利
        best_without_welfare = float("-inf")
        for alloc in feasible_allocations:
            welfare_without = sum(
                reported_valuations.get(other, {}).get(alloc, 0.0)
                for other in others
            )
            if welfare_without > best_without_welfare:
                best_without_welfare = welfare_without

        # 最优分配下其他人的福利
        others_welfare_at_optimal = sum(
            reported_valuations.get(other, {}).get(best_alloc, 0.0)
            for other in others
        )

        # VCG 支付 (agent需要支付的金额)
        payments[agent] = best_without_welfare - others_welfare_at_optimal

    return best_alloc, payments, best_welfare


@AlgorithmRegistry.register
class VcgMechanismSolver:
    """VCG机制求解器.

    Vickrey-Clarke-Groves机制: 通过外部性支付实现激励相容的高效分配.
    每个参与者的支付等于其参与对其他人造成的外部性.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="vcg_mechanism",
            name="VCG机制",
            name_en="Vickrey-Clarke-Groves Mechanism",
            category=GameCategory.C8_DYNAMIC_COOP_INCOMPLETE,
            description=(
                "VCG激励相容机制: 选择社会福利最大化分配, "
                "通过外部性支付保证真实报告为优势策略. "
                "支付 = 不含该参与者时的最大福利 - 最优分配下其他人的福利."
            ),
            complexity=Complexity.PROBLEM_DEP,
            complexity_detail="O(n × |可行分配|), 取决于福利最大化问题的难度",
            input_schema={
                "type": "object",
                "properties": {
                    "agents": {"type": "array", "items": {"type": "string"}},
                    "reported_valuations": {
                        "type": "object",
                        "description": "{agent: {allocation: value}}",
                    },
                    "feasible_allocations": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "可行分配方案列表",
                    },
                },
                "required": ["agents", "reported_valuations", "feasible_allocations"],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "efficient_allocation": {"type": "string"},
                    "payments": {"type": "object"},
                    "social_welfare": {"type": "number"},
                    "agent_utilities": {"type": "object"},
                },
            },
            tags=["VCG", "激励相容", "机制设计", "外部性支付"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "vcg_mechanism"
        try:
            agents = input_data["agents"]
            valuations = input_data["reported_valuations"]
            allocations = input_data["feasible_allocations"]

            if not agents:
                raise ValueError("参与者列表不能为空")
            if not allocations:
                raise ValueError("可行分配列表不能为空")

            best_alloc, payments, welfare = _compute_vcg(agents, valuations, allocations)

            # 计算每个agent的最终效用 = 估值 - 支付
            utilities: dict[str, float] = {}
            for agent in agents:
                val = valuations.get(agent, {}).get(best_alloc, 0.0)
                utilities[agent] = val - payments[agent]

            # 检验预算平衡性 (VCG通常不满足)
            total_payment = sum(payments.values())

            # ------ 构建 ranked_strategies ------
            # 枚举所有可行分配, 按社会福利排序
            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            alloc_welfare_list: list[tuple[str, float, dict[str, float]]] = []
            for alloc in allocations:
                sw = sum(
                    valuations.get(agent, {}).get(alloc, 0.0) for agent in agents
                )
                agent_vals = {
                    agent: valuations.get(agent, {}).get(alloc, 0.0)
                    for agent in agents
                }
                alloc_welfare_list.append((alloc, sw, agent_vals))

            alloc_welfare_list.sort(key=lambda x: x[1], reverse=True)

            for alloc_name, sw, agent_vals in alloc_welfare_list[
                : max(MIN_STRATEGIES, len(alloc_welfare_list))
            ]:
                is_optimal = alloc_name == best_alloc
                strategies.append({
                    "allocation": alloc_name,
                    "is_vcg_optimal": is_optimal,
                    "description": (
                        f"分配 {alloc_name}"
                        + (" (VCG最优)" if is_optimal else "")
                    ),
                })
                payoffs_list.append(agent_vals)

            ranked_output = build_ranked_strategies(strategies, payoffs_list)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "efficient_allocation": best_alloc,
                    "payments": payments,
                    "social_welfare": welfare,
                    "agent_utilities": utilities,
                    "total_payment_collected": total_payment,
                    "budget_balanced": abs(total_payment) < 1e-9,
                    "individual_rational": all(u >= -1e-9 for u in utilities.values()),
                    **ranked_output,
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
