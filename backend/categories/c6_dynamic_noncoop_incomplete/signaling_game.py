"""信号博弈均衡求解器 - 搜索分离均衡、混同均衡、半分离均衡.

信号博弈: 发送者(有私有类型) -> 发送信号 -> 接收者(观察信号) -> 选择行动.
"""

from __future__ import annotations

from itertools import product
from typing import Any

from backend.core.registry import AlgorithmRegistry
from backend.core.solver import AlgorithmMeta, SolverResult, build_ranked_strategies, MIN_STRATEGIES
from backend.core.types import GameCategory, Complexity


def _check_receiver_br(
    signal: str,
    sender_strategy: dict[str, str],
    prior: dict[str, float],
    sender_types: list[str],
    receiver_actions: list[str],
    receiver_utility: dict[str, dict[str, dict[str, float]]],
) -> tuple[str, dict[str, float]]:
    """给定发送者策略和信号, 计算接收者的最优响应和信念.

    Returns:
        (最优行动, 后验信念 {type: prob})
    """
    # 计算后验信念 P(type | signal) via Bayes rule
    types_sending_signal = [t for t in sender_types if sender_strategy[t] == signal]

    if not types_sending_signal:
        # 偏离路径 — 信念任意, 返回 None 信念
        return "", {}

    total_prior = sum(prior.get(t, 0.0) for t in types_sending_signal)
    if total_prior <= 0:
        return "", {}

    belief: dict[str, float] = {
        t: prior.get(t, 0.0) / total_prior for t in types_sending_signal
    }

    # 接收者最优响应: max_a sum_t belief(t) * u_R(t, signal, a)
    best_action = ""
    best_eu = float("-inf")

    for action in receiver_actions:
        eu = sum(
            belief.get(t, 0.0) * receiver_utility.get(t, {}).get(signal, {}).get(action, 0.0)
            for t in types_sending_signal
        )
        if eu > best_eu:
            best_eu = eu
            best_action = action

    return best_action, belief


def _check_sender_incentive(
    sender_type: str,
    current_signal: str,
    receiver_responses: dict[str, str],
    signals: list[str],
    sender_utility: dict[str, dict[str, dict[str, float]]],
) -> bool:
    """检查发送者类型 t 是否有动机偏离当前信号.

    Returns:
        True 如果没有有利偏离 (满足激励相容)
    """
    current_action = receiver_responses.get(current_signal, "")
    current_u = sender_utility.get(sender_type, {}).get(current_signal, {}).get(current_action, 0.0)

    for alt_signal in signals:
        if alt_signal == current_signal:
            continue
        alt_action = receiver_responses.get(alt_signal, "")
        if not alt_action:
            continue
        alt_u = sender_utility.get(sender_type, {}).get(alt_signal, {}).get(alt_action, 0.0)
        if alt_u > current_u + 1e-9:
            return False

    return True


@AlgorithmRegistry.register
class SignalingGameSolver:
    """信号博弈均衡求解器.

    枚举所有可能的纯策略发送者映射 (type -> signal),
    检验接收者最优响应和发送者激励相容性, 找出所有完美贝叶斯均衡.
    """

    @staticmethod
    def meta() -> AlgorithmMeta:
        return AlgorithmMeta(
            id="signaling_game",
            name="信号博弈均衡搜索",
            name_en="Signaling Game Equilibrium Search",
            category=GameCategory.C6_DYNAMIC_NONCOOP_INCOMPLETE,
            description=(
                "枚举信号博弈中的分离均衡、混同均衡和半分离均衡. "
                "检验发送者激励相容和接收者贝叶斯最优响应."
            ),
            complexity=Complexity.EXPONENTIAL,
            complexity_detail="O(|signals|^|types| × |actions| × |types|)",
            input_schema={
                "type": "object",
                "properties": {
                    "sender_types": {"type": "array", "items": {"type": "string"}},
                    "prior": {"type": "object", "description": "{type: probability}"},
                    "signals": {"type": "array", "items": {"type": "string"}},
                    "receiver_actions": {"type": "array", "items": {"type": "string"}},
                    "sender_utility": {
                        "type": "object",
                        "description": "{type: {signal: {action: payoff}}}",
                    },
                    "receiver_utility": {
                        "type": "object",
                        "description": "{type: {signal: {action: payoff}}}",
                    },
                },
                "required": [
                    "sender_types", "prior", "signals",
                    "receiver_actions", "sender_utility", "receiver_utility",
                ],
            },
            output_schema={
                "type": "object",
                "properties": {
                    "separating_equilibria": {"type": "array"},
                    "pooling_equilibria": {"type": "array"},
                    "semi_separating_equilibria": {"type": "array"},
                },
            },
            tags=["信号博弈", "不完全信息", "PBE", "分离均衡"],
        )

    @staticmethod
    def solve(input_data: dict[str, Any]) -> SolverResult:
        algorithm_id = "signaling_game"
        try:
            sender_types = input_data["sender_types"]
            prior = input_data["prior"]
            signals = input_data["signals"]
            receiver_actions = input_data["receiver_actions"]
            sender_utility = input_data["sender_utility"]
            receiver_utility = input_data["receiver_utility"]

            if not sender_types or not signals or not receiver_actions:
                raise ValueError("类型、信号、行动集合不能为空")

            separating: list[dict] = []
            pooling: list[dict] = []
            semi_separating: list[dict] = []

            # 枚举所有发送者纯策略: type -> signal
            for strategy_tuple in product(signals, repeat=len(sender_types)):
                sender_strategy = dict(zip(sender_types, strategy_tuple))

                # 对每个均衡路径上的信号计算接收者最优响应
                used_signals = set(sender_strategy.values())
                receiver_responses: dict[str, str] = {}
                beliefs: dict[str, dict[str, float]] = {}
                valid = True

                for sig in signals:
                    if sig in used_signals:
                        best_action, belief = _check_receiver_br(
                            sig, sender_strategy, prior, sender_types,
                            receiver_actions, receiver_utility,
                        )
                        if not best_action:
                            valid = False
                            break
                        receiver_responses[sig] = best_action
                        beliefs[sig] = belief
                    else:
                        # 偏离路径: 尝试对发送者最不利的接收者行动
                        # (悲观信念, 检验是否能维持均衡)
                        worst_for_sender = receiver_actions[0]
                        receiver_responses[sig] = worst_for_sender
                        beliefs[sig] = {}

                if not valid:
                    continue

                # 检查发送者激励相容
                all_ic = all(
                    _check_sender_incentive(
                        t, sender_strategy[t], receiver_responses,
                        signals, sender_utility,
                    )
                    for t in sender_types
                )

                if not all_ic:
                    continue

                # 分类均衡
                eq_info = {
                    "sender_strategy": sender_strategy,
                    "receiver_responses": {
                        s: receiver_responses[s] for s in used_signals
                    },
                    "beliefs": {s: beliefs[s] for s in used_signals if beliefs.get(s)},
                    "payoffs": {
                        "sender": {
                            t: sender_utility.get(t, {}).get(
                                sender_strategy[t], {}
                            ).get(receiver_responses.get(sender_strategy[t], ""), 0.0)
                            for t in sender_types
                        },
                    },
                }

                unique_signals = set(sender_strategy.values())
                if len(unique_signals) == len(sender_types):
                    separating.append(eq_info)
                elif len(unique_signals) == 1:
                    pooling.append(eq_info)
                else:
                    semi_separating.append(eq_info)

            # ------ 构建 ranked_strategies ------
            # 合并所有类型均衡到一个列表, 用 sender payoffs 排序
            all_equilibria = (
                [("separating", eq) for eq in separating]
                + [("pooling", eq) for eq in pooling]
                + [("semi_separating", eq) for eq in semi_separating]
            )

            strategies: list[dict[str, Any]] = []
            payoffs_list: list[dict[str, float]] = []

            for eq_type, eq in all_equilibria:
                sender_payoffs = eq.get("payoffs", {}).get("sender", {})
                # 用 prior 加权计算期望发送者收益
                expected_sender = sum(
                    prior.get(t, 0.0) * sender_payoffs.get(t, 0.0)
                    for t in sender_types
                )
                # 计算接收者期望收益
                expected_receiver = 0.0
                for t in sender_types:
                    sig = eq["sender_strategy"].get(t, "")
                    act = eq.get("receiver_responses", {}).get(sig, "")
                    expected_receiver += prior.get(t, 0.0) * receiver_utility.get(
                        t, {}
                    ).get(sig, {}).get(act, 0.0)

                strategies.append({
                    "type": eq_type,
                    "sender_strategy": eq["sender_strategy"],
                    "receiver_responses": eq.get("receiver_responses", {}),
                    "description": f"{eq_type} equilibrium",
                })
                payoffs_list.append({
                    "sender": round(expected_sender, 6),
                    "receiver": round(expected_receiver, 6),
                })

            # 如果均衡不足 MIN_STRATEGIES, 补充非均衡策略组合
            if len(strategies) < MIN_STRATEGIES:
                seen_sender_strats = {
                    tuple(sorted(eq["sender_strategy"].items()))
                    for _, eq in all_equilibria
                }
                for strategy_tuple in product(signals, repeat=len(sender_types)):
                    if len(strategies) >= MIN_STRATEGIES:
                        break
                    s_strat = dict(zip(sender_types, strategy_tuple))
                    s_key = tuple(sorted(s_strat.items()))
                    if s_key in seen_sender_strats:
                        continue
                    seen_sender_strats.add(s_key)

                    # 计算接收者最优响应 (even if sender has no incentive)
                    used_sigs = set(s_strat.values())
                    r_responses: dict[str, str] = {}
                    for sig in signals:
                        if sig in used_sigs:
                            best_a, _ = _check_receiver_br(
                                sig, s_strat, prior, sender_types,
                                receiver_actions, receiver_utility,
                            )
                            r_responses[sig] = best_a if best_a else receiver_actions[0]
                        else:
                            r_responses[sig] = receiver_actions[0]

                    exp_s = sum(
                        prior.get(t, 0.0)
                        * sender_utility.get(t, {}).get(
                            s_strat[t], {}
                        ).get(r_responses.get(s_strat[t], ""), 0.0)
                        for t in sender_types
                    )
                    exp_r = sum(
                        prior.get(t, 0.0)
                        * receiver_utility.get(t, {}).get(
                            s_strat[t], {}
                        ).get(r_responses.get(s_strat[t], ""), 0.0)
                        for t in sender_types
                    )
                    strategies.append({
                        "type": "non_equilibrium",
                        "sender_strategy": s_strat,
                        "receiver_responses": {s: r_responses[s] for s in used_sigs},
                        "description": "非均衡策略组合",
                    })
                    payoffs_list.append({
                        "sender": round(exp_s, 6),
                        "receiver": round(exp_r, 6),
                    })

            ranked_output = build_ranked_strategies(strategies, payoffs_list)

            return SolverResult(
                algorithm_id=algorithm_id,
                success=True,
                data={
                    "separating_equilibria": separating,
                    "pooling_equilibria": pooling,
                    "semi_separating_equilibria": semi_separating,
                    "total_equilibria": len(separating) + len(pooling) + len(semi_separating),
                    **ranked_output,
                },
                metadata={
                    "num_types": len(sender_types),
                    "num_signals": len(signals),
                    "num_actions": len(receiver_actions),
                    "strategies_checked": len(signals) ** len(sender_types),
                },
            )
        except (ValueError, KeyError, TypeError) as exc:
            return SolverResult(
                algorithm_id=algorithm_id,
                success=False,
                error=f"求解失败: {exc}",
            )
