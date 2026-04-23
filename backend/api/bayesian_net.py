"""贝叶斯网络求解端点."""

from __future__ import annotations

import json
import logging
import time
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.core.matrix_utils import iesds
from backend.core.registry import AlgorithmRegistry
from backend.data.database import get_connection

router = APIRouter(prefix="/bayesian", tags=["贝叶斯网络"])

logger = logging.getLogger(__name__)

# 杀伤链阶段顺序
KILL_CHAIN_PHASES = [
    "discover",
    "locate",
    "track",
    "aim",
    "engage_attack",
    "engage_defend",
    "assess",
]

# 笛卡尔积枚举上限, 防止组合爆炸
MAX_KILL_CHAIN_COMBOS = 5_000_000


# ============================================================
# Request / Response 模型
# ============================================================

class BayesianSolveRequest(BaseModel):
    """贝叶斯求解请求."""
    model_config = {"frozen": True}

    scenario_id: str


class BayesianIterateRequest(BaseModel):
    """贝叶斯学习迭代请求."""
    model_config = {"frozen": True}

    scenario_id: str
    iteration: int = 1
    learning_rate: float = 0.1


# ============================================================
# 工具函数
# ============================================================

def _load_scenario(scenario_id: str) -> dict[str, Any]:
    """从数据库加载场景配置."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", (scenario_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"场景未找到: {scenario_id}")
        d = dict(row)
        if isinstance(d.get("phases_config"), str):
            d["phases_config"] = json.loads(d["phases_config"])
        return d
    finally:
        conn.close()


def _load_tactics_library(tactics_id: str) -> dict[str, Any]:
    """加载战法库."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE id = ?", (tactics_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"战法库未找到: {tactics_id}")
        d = dict(row)
        for field in ("red_tactics", "blue_tactics", "matrix"):
            if field in d and isinstance(d[field], str):
                d[field] = json.loads(d[field])
        return d
    finally:
        conn.close()


def _find_tactics_library_by_phase(phase: str) -> dict[str, Any] | None:
    """按环节查找第一个匹配的战法库."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at DESC LIMIT 1",
            (phase,),
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        for field in ("red_tactics", "blue_tactics", "matrix"):
            if field in d and isinstance(d[field], str):
                d[field] = json.loads(d[field])
        return d
    finally:
        conn.close()


def _load_cpt_tables() -> list[dict[str, Any]]:
    """加载所有 CPT 表."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM cpt_tables").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            if isinstance(d.get("associations"), str):
                d["associations"] = json.loads(d["associations"])
            result.append(d)
        return result
    finally:
        conn.close()


def _build_payoff_matrix(
    tactics_lib: dict[str, Any],
    red_tactics: list[str],
    blue_tactics: list[str],
) -> list[list[float]]:
    """从战法库中按红蓝战术名称索引构建收益矩阵.

    矩阵行对应 red_tactics, 列对应 blue_tactics.
    """
    lib_red = tactics_lib["red_tactics"]
    lib_blue = tactics_lib["blue_tactics"]
    full_matrix = tactics_lib["matrix"]

    red_idx = {name: i for i, name in enumerate(lib_red)}
    blue_idx = {name: i for i, name in enumerate(lib_blue)}

    matrix: list[list[float]] = []
    for rt in red_tactics:
        ri = red_idx.get(rt)
        if ri is None:
            raise ValueError(f"红方战术 '{rt}' 不在战法库中")
        row: list[float] = []
        for bt in blue_tactics:
            bi = blue_idx.get(bt)
            if bi is None:
                raise ValueError(f"蓝方战术 '{bt}' 不在战法库中")
            row.append(full_matrix[ri][bi])
        matrix.append(row)
    return matrix


def _compute_blue_payoffs(
    red_matrix: list[list[float]],
    game_type: str,
) -> list[list[float]]:
    """计算蓝方收益矩阵.

    - zero_sum: blue = -red
    - non_zero_sum: blue = 1 - red
    """
    blue_matrix: list[list[float]] = []
    for row in red_matrix:
        if game_type == "zero_sum":
            blue_matrix.append([-v for v in row])
        else:
            blue_matrix.append([1.0 - v for v in row])
    return blue_matrix


def _solve_phase(
    phase: str,
    phase_config: dict[str, Any],
    game_type: str,
) -> dict[str, Any]:
    """求解单个杀伤链阶段.

    phase_config 结构:
    {
        "red_tactics": ["雷达扫描", ...],
        "blue_tactics": ["电磁静默", ...],
        "tactics_library_id": "abc12345",  (可为空, 此时自动按环节查找)
        "algorithm_id": "minimax_lp",
        "algorithm_params": {}  (可选附加参数),
        "game_tree": {...}  (动态非合作博弈时提供)
    }
    """
    algorithm_id = phase_config["algorithm_id"]
    extra_params = phase_config.get("algorithm_params", {})
    game_mode = phase_config.get("game_mode", "static")
    cooperation_type = phase_config.get("cooperation_type", "non_cooperative")

    # ── 动态非合作博弈: 使用博弈树输入 ──
    if game_mode == "dynamic" and cooperation_type == "non_cooperative":
        game_tree = phase_config.get("game_tree")
        if not game_tree:
            raise ValueError(f"环节 {phase} 配置为动态非合作博弈但缺少博弈树")

        solve_input: dict[str, Any] = {
            "game_tree": game_tree,
            **extra_params,
        }
        result = AlgorithmRegistry.solve(algorithm_id, solve_input)

        return {
            "phase": phase,
            "algorithm_id": algorithm_id,
            "red_tactics": phase_config.get("red_tactics", []),
            "blue_tactics": phase_config.get("blue_tactics", []),
            "red_matrix": [],
            "blue_matrix": [],
            "game_tree_mode": True,
            "game_tree_summary": {
                "nodes_count": len(game_tree.get("nodes", {})),
                "players": game_tree.get("players", []),
            },
            "solve_result": {
                "success": result.success,
                "data": result.data,
                "error": result.error,
                "computation_time_ms": result.computation_time_ms,
            },
        }

    # ── 静态 / 合作博弈: 使用收益矩阵输入 (原有逻辑) ──
    red_tactics = phase_config["red_tactics"]
    blue_tactics = phase_config["blue_tactics"]
    tactics_lib_id = phase_config.get("tactics_library_id", "")

    if not red_tactics or not blue_tactics:
        raise ValueError(f"环节 {phase} 缺少红方或蓝方战术")

    # 加载战法库: 优先按 ID, 否则按环节自动匹配
    tactics_lib: dict[str, Any] | None = None
    if tactics_lib_id:
        tactics_lib = _load_tactics_library(tactics_lib_id)
    else:
        tactics_lib = _find_tactics_library_by_phase(phase)

    if tactics_lib is None:
        raise ValueError(f"环节 {phase} 未找到对应的战法库")

    red_matrix = _build_payoff_matrix(tactics_lib, red_tactics, blue_tactics)
    blue_matrix = _compute_blue_payoffs(red_matrix, game_type)

    # IESDS 预处理: 迭代删除严格占优策略, 缩减矩阵
    A_full = np.array(red_matrix, dtype=float)
    B_full = np.array(blue_matrix, dtype=float)
    A_red, B_red, surv_rows, surv_cols = iesds(A_full, B_full)

    eliminated_red = [red_tactics[i] for i in range(len(red_tactics)) if i not in surv_rows]
    eliminated_blue = [blue_tactics[j] for j in range(len(blue_tactics)) if j not in surv_cols]

    # 使用缩减后的矩阵和策略名称求解
    red_tactics_reduced = [red_tactics[i] for i in surv_rows]
    blue_tactics_reduced = [blue_tactics[j] for j in surv_cols]
    red_matrix_reduced = A_red.tolist()
    blue_matrix_reduced = B_red.tolist()

    # 如果 IESDS 删除了所有策略 (退化情况), 回退到原始矩阵
    if not red_tactics_reduced or not blue_tactics_reduced:
        red_tactics_reduced = red_tactics
        blue_tactics_reduced = blue_tactics
        red_matrix_reduced = red_matrix
        blue_matrix_reduced = blue_matrix
        eliminated_red = []
        eliminated_blue = []

    # 构建求解输入
    solve_input: dict[str, Any] = {
        "payoff_matrix": red_matrix_reduced,
        "matrix_a": red_matrix_reduced,
        "matrix_b": blue_matrix_reduced,
        "row_strategies": red_tactics_reduced,
        "col_strategies": blue_tactics_reduced,
        **extra_params,
    }

    # 调用算法求解
    result = AlgorithmRegistry.solve(algorithm_id, solve_input)

    return {
        "phase": phase,
        "algorithm_id": algorithm_id,
        "red_tactics": red_tactics,
        "blue_tactics": blue_tactics,
        "red_matrix": red_matrix,
        "blue_matrix": blue_matrix,
        "iesds": {
            "original_shape": [len(red_tactics), len(blue_tactics)],
            "reduced_shape": [len(red_tactics_reduced), len(blue_tactics_reduced)],
            "eliminated_red": eliminated_red,
            "eliminated_blue": eliminated_blue,
        },
        "solve_result": {
            "success": result.success,
            "data": result.data,
            "error": result.error,
            "computation_time_ms": result.computation_time_ms,
        },
    }


def _extract_tactic_weights(
    phase_result: dict[str, Any],
) -> tuple[dict[str, float], str]:
    """从阶段求解结果中提取每个红方战法的均衡期望收益.

    使用对手最优策略计算各战法期望收益, 而非简单行均值,
    确保显示值与博弈求解的均衡结果一致.

    返回 (weights, method):
      - weights: {tactic_name: score}, score ∈ [0, 1]
      - method: 所用提取方法, 用于调试
    """
    # ── 博弈树模式: 从均衡结果提取单一权重 ──
    if phase_result.get("game_tree_mode"):
        solve_result: dict[str, Any] = phase_result.get("solve_result", {})
        data: dict[str, Any] | None = (
            solve_result.get("data") if solve_result.get("success") else None
        )
        players = phase_result.get("game_tree_summary", {}).get("players", [])
        p1 = players[0] if players else "红方"

        if data and "equilibrium_payoffs" in data:
            score = max(0.0, min(1.0, data["equilibrium_payoffs"].get(p1, 0.5)))
            return {f"博弈树均衡({p1})": score}, "game_tree_backward_induction"

        if data and "game_value" in data:
            score = max(0.0, min(1.0, data["game_value"]))
            return {"博弈树极小极大值": score}, "game_tree_minimax"

        if data and "average_strategy" in data:
            # CFR 结果
            avg = data["average_strategy"]
            if isinstance(avg, dict) and p1 in avg:
                strat = avg[p1]
                if isinstance(strat, dict) and strat:
                    return {k: max(0.0, min(1.0, v)) for k, v in strat.items()}, "game_tree_cfr"

        return {"博弈树结果": 0.5}, "game_tree_fallback"

    # ── 收益矩阵模式 (原有逻辑) ──
    red_tactics: list[str] = phase_result.get("red_tactics", [])
    red_matrix: list[list[float]] = phase_result.get("red_matrix", [])
    blue_tactics: list[str] = phase_result.get("blue_tactics", [])
    solve_result: dict[str, Any] = phase_result.get("solve_result", {})
    data: dict[str, Any] | None = (
        solve_result.get("data") if solve_result.get("success") else None
    )

    if not red_tactics or not red_matrix:
        return (
            {t: 1.0 / max(len(red_tactics), 1) for t in red_tactics},
            "fallback",
        )

    def _clamp(v: float) -> float:
        return max(0.0, min(1.0, v))

    def _ep_against(q: list[float]) -> dict[str, float]:
        """计算各红方战法对蓝方策略分布 q 的期望收益."""
        weights: dict[str, float] = {}
        for i, tactic in enumerate(red_tactics):
            if i < len(red_matrix) and red_matrix[i]:
                row = red_matrix[i]
                ep = sum(
                    row[j] * q[j]
                    for j in range(min(len(row), len(q)))
                )
                weights[tactic] = _clamp(ep)
            else:
                weights[tactic] = 0.0
        return weights

    # ---- 策略 1: col_strategy (minimax_lp, lemke_howson) ----
    if data and "col_strategy" in data:
        col_strat: dict[str, float] = data["col_strategy"]
        q = [col_strat.get(bt, 0.0) for bt in blue_tactics]
        return _ep_against(q), "equilibrium"

    # ---- 策略 2: distribution (correlated_equilibrium) ----
    if data and "distribution" in data:
        dist: list[dict[str, Any]] = data["distribution"]
        col_marginals: dict[str, float] = {bt: 0.0 for bt in blue_tactics}
        for entry in dist:
            ca = entry.get("col_action", "")
            if ca in col_marginals:
                col_marginals[ca] += entry.get("probability", 0.0)
        total_q = sum(col_marginals.values())
        if total_q > 1e-10:
            q = [col_marginals.get(bt, 0.0) / total_q for bt in blue_tactics]
            return _ep_against(q), "distribution_marginal"

    # ---- 策略 3: game_value + row_strategy ----
    if data and "game_value" in data and "row_strategy" in data:
        gv: float = data["game_value"]
        row_strat: dict[str, float] = data["row_strategy"]
        weights: dict[str, float] = {}
        for i, tactic in enumerate(red_tactics):
            if tactic in row_strat and row_strat[tactic] > 0:
                # 支撑集内: 期望收益 = game_value (纳什均衡性质)
                weights[tactic] = _clamp(gv)
            elif i < len(red_matrix) and red_matrix[i]:
                # 非支撑集: 收益 ≤ game_value, 用行均值但限制上界
                avg = sum(red_matrix[i]) / len(red_matrix[i])
                weights[tactic] = _clamp(min(avg, gv))
            else:
                weights[tactic] = 0.0
        return weights, "game_value_support"

    # ---- 策略 4 (兜底): 行均值 ----
    weights = {}
    for i, tactic in enumerate(red_tactics):
        if i < len(red_matrix) and red_matrix[i]:
            avg = sum(red_matrix[i]) / len(red_matrix[i])
            weights[tactic] = _clamp(avg)
        else:
            weights[tactic] = 1.0 / max(len(red_tactics), 1)
    return weights, "row_average"


def _normalize_cpt_associations(
    associations: dict[str, float],
) -> dict[str, float]:
    """对 CPT 关联表按源战法分组归一化.

    确保同一源战法到所有目标战法的权重和为 1.0,
    使 CPT 值满足条件概率公理 P(target|source) 的和为 1.
    """
    # 按源战法分组
    groups: dict[str, list[tuple[str, float]]] = {}
    for key, val in associations.items():
        parts = key.split("→")
        if len(parts) == 2:
            source = parts[0]
            groups.setdefault(source, []).append((key, val))

    normalized: dict[str, float] = {}
    for source, entries in groups.items():
        total = sum(v for _, v in entries)
        if total > 0:
            for key, val in entries:
                normalized[key] = val / total
        else:
            for key, _ in entries:
                normalized[key] = 1.0 / len(entries)

    return normalized


def _build_bayesian_network(
    phase_results: dict[str, dict[str, Any]],
    cpt_tables: list[dict[str, Any]],
) -> dict[str, Any]:
    """构建贝叶斯网络.

    节点 = 各阶段, 包含每个战法的收益评分 (tactic_weights).
    边 = CPT 定义的阶段间关联, 值已归一化为条件概率.
    """
    nodes: dict[str, dict[str, Any]] = {}
    for phase, result in phase_results.items():
        tactic_weights, weight_method = _extract_tactic_weights(result)
        # phase-level score = 最佳战法的收益 (代表该环节能力上限)
        best_score = max(tactic_weights.values()) if tactic_weights else 0.5
        nodes[phase] = {
            "phase": phase,
            "tactic_weights": tactic_weights,
            "tactic_weight_method": weight_method,
            "phase_score": round(best_score, 6),
            "algorithm_id": result.get("algorithm_id", ""),
            # 保留旧字段名以兼容前端
            "prior_probability": round(best_score, 6),
        }

    # 边: 来自 CPT 表, 归一化
    edges: list[dict[str, Any]] = []
    cpt_lookup: dict[str, dict[str, float]] = {}
    for cpt in cpt_tables:
        from_p = cpt["from_phase"]
        to_p = cpt["to_phase"]
        if from_p in nodes and to_p in nodes:
            raw_assoc = cpt["associations"]
            normalized_assoc = _normalize_cpt_associations(raw_assoc)
            edges.append({
                "from": from_p,
                "to": to_p,
                "cpt_id": cpt["id"],
                "associations": normalized_assoc,
            })
            key = f"{from_p}->{to_p}"
            cpt_lookup[key] = normalized_assoc

    return {
        "nodes": nodes,
        "edges": edges,
        "cpt_lookup": cpt_lookup,
    }


def _compute_kill_chains(
    network: dict[str, Any],
    phase_results: dict[str, dict[str, Any]],
    phases_in_scenario: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """计算最优杀伤链路径 (战法级 DP).

    模型: 有向图, 每个阶段的每个战法是一个节点.
    - 节点权重 = 该战法的平均收益 (red_matrix 行均值)
    - 边权重 = CPT 条件概率 P(target_tactic | source_tactic), 已归一化
    - 链得分 = ∏(节点权重 × 入边权重), 第一个阶段无入边

    使用 Viterbi 式 DP 从第一个阶段到最后一个阶段搜索最优路径.
    同时生成 Top-K 路径和环节级概率汇总.
    """
    nodes = network["nodes"]
    cpt_lookup = network.get("cpt_lookup", {})

    if not phases_in_scenario:
        return [], None

    # ---- 构建 CPT 精确查找表: "fromPhase:fromTactic→toPhase:toTactic" → weight ----
    tactic_cpt: dict[str, float] = {}
    for cpt_key, associations in cpt_lookup.items():
        parts = cpt_key.split("->")
        if len(parts) == 2:
            from_phase, to_phase = parts
            for assoc_key, weight in associations.items():
                assoc_parts = assoc_key.split("→")
                if len(assoc_parts) == 2:
                    from_tactic, to_tactic = assoc_parts
                    lookup_key = f"{from_phase}:{from_tactic}:{to_phase}:{to_tactic}"
                    tactic_cpt[lookup_key] = weight

    # ---- Viterbi DP ----
    # dp[tactic] = (best_score, prev_tactic)
    first_phase = phases_in_scenario[0]
    first_weights = nodes.get(first_phase, {}).get("tactic_weights", {})

    current_dp: dict[str, tuple[float, str | None]] = {}
    for tactic, w in first_weights.items():
        current_dp[tactic] = (w, None)

    # backpointers: list of dicts per phase
    backpointers: list[dict[str, str | None]] = [
        {t: None for t in first_weights},
    ]

    for i in range(1, len(phases_in_scenario)):
        prev_phase = phases_in_scenario[i - 1]
        curr_phase = phases_in_scenario[i]
        curr_weights = nodes.get(curr_phase, {}).get("tactic_weights", {})

        next_dp: dict[str, tuple[float, str | None]] = {}
        bp: dict[str, str | None] = {}

        for curr_tactic, curr_w in curr_weights.items():
            best_score = -1.0
            best_prev: str | None = None

            for prev_tactic, (prev_score, _) in current_dp.items():
                cpt_key = f"{prev_phase}:{prev_tactic}:{curr_phase}:{curr_tactic}"
                # 默认 CPT 权重: 无关联时用 0.1 (弱连接, 非0但不压制)
                cpt_w = tactic_cpt.get(cpt_key, 0.1)
                score = prev_score * cpt_w * curr_w
                if score > best_score:
                    best_score = score
                    best_prev = prev_tactic

            next_dp[curr_tactic] = (best_score, best_prev)
            bp[curr_tactic] = best_prev

        backpointers.append(bp)
        current_dp = next_dp

    # ---- 收集 Top-K 链 ----
    # 按最终得分排序
    final_entries = sorted(current_dp.items(), key=lambda x: x[1][0], reverse=True)

    chains: list[dict[str, Any]] = []
    best_chain = None

    for final_tactic, (final_score, _) in final_entries:
        # 回溯路径
        path: list[dict[str, str]] = []
        current = final_tactic
        for idx in range(len(phases_in_scenario) - 1, -1, -1):
            path.insert(0, {
                "phase": phases_in_scenario[idx],
                "tactic": current,
            })
            if idx > 0:
                current = backpointers[idx].get(current, "") or ""

        # 构建兼容前端的 path dict (phase → tactic 名称)
        path_dict = {step["phase"]: step["tactic"] for step in path}

        chain = {
            "path": path_dict,
            "tactic_path": path,
            "probability": round(final_score, 10),
            "all_success": True,
        }
        chains.append(chain)
        if best_chain is None:
            best_chain = chain

    return chains, best_chain


# ============================================================
# 端点
# ============================================================

@router.post("/solve")
def bayesian_solve(body: BayesianSolveRequest) -> dict[str, Any]:
    """求解所有阶段并构建贝叶斯网络.

    流程:
    1. 加载场景配置
    2. 对每个阶段: 取战术 -> 构建矩阵 -> 调用算法求解
    3. 加载 CPT 表, 构建贝叶斯网络
    4. 计算杀伤链路径及概率
    5. 返回网络 + 最佳链
    """
    scenario = _load_scenario(body.scenario_id)
    game_type = scenario["game_type"]
    phases_config = scenario["phases_config"]

    # 按杀伤链阶段顺序求解
    phase_results: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []

    phases_in_scenario = [p for p in KILL_CHAIN_PHASES if p in phases_config]

    for phase in phases_in_scenario:
        pc = phases_config[phase]
        try:
            result = _solve_phase(phase, pc, game_type)
            phase_results[phase] = result
        except KeyError as exc:
            errors.append({"phase": phase, "error": f"算法未注册: {exc}"})
        except ValueError as exc:
            errors.append({"phase": phase, "error": f"数据错误: {exc}"})
        except Exception as exc:
            errors.append({"phase": phase, "error": str(exc)})

    # 构建贝叶斯网络
    cpt_tables = _load_cpt_tables()
    network = _build_bayesian_network(phase_results, cpt_tables)

    # 计算杀伤链 (战法级 DP)
    chains, best_chain = _compute_kill_chains(
        network, phase_results, phases_in_scenario,
    )

    return {
        "scenario_id": body.scenario_id,
        "game_type": game_type,
        "phase_results": phase_results,
        "network": {
            "nodes": network["nodes"],
            "edges": network["edges"],
        },
        "kill_chains": chains[:50],
        "best_chain": best_chain,
        "errors": errors,
    }


class KillChainExportRequest(BaseModel):
    """杀伤链导出请求."""
    scenario_id: str
    top_n: int = 0          # 0 = all
    filename: str | None = None


# 导出目录 (项目根目录/导出杀伤链)
_EXPORT_DIR = Path(__file__).resolve().parent.parent.parent / "导出杀伤链"

# 阶段中文标签
_PHASE_LABELS: dict[str, str] = {
    "discover": "发现", "locate": "定位", "track": "跟踪", "aim": "瞄准",
    "engage_attack": "交战(攻)", "engage_defend": "交战(防)", "assess": "评估",
}


def _phase_label(key: str) -> str:
    return _PHASE_LABELS.get(key, key)


@router.post("/export-kill-chains")
def export_kill_chains(body: KillChainExportRequest) -> dict[str, Any]:
    """在服务端枚举所有杀伤链并导出至本地目录.

    得分 = ∏(节点权重 × 入边权重)，第一个阶段无入边只算节点权重。
    """
    # 1. 求解 (复用已有逻辑)
    scenario = _load_scenario(body.scenario_id)
    game_type = scenario["game_type"]
    phases_config = scenario["phases_config"]
    phases_in_scenario = [p for p in KILL_CHAIN_PHASES if p in phases_config]

    if not phases_in_scenario:
        raise HTTPException(status_code=400, detail="场景中无有效阶段")

    phase_results: dict[str, dict[str, Any]] = {}
    for phase in phases_in_scenario:
        pc = phases_config[phase]
        try:
            phase_results[phase] = _solve_phase(phase, pc, game_type)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"求解 {phase} 失败: {exc}")

    cpt_tables = _load_cpt_tables()
    network = _build_bayesian_network(phase_results, cpt_tables)

    # 2. 构建 CPT 查找表
    cpt_lookup: dict[str, float] = {}
    for cpt_key, associations in network.get("cpt_lookup", {}).items():
        parts = cpt_key.split("->")
        if len(parts) == 2:
            from_phase, to_phase = parts
            for assoc_key, weight in associations.items():
                assoc_parts = assoc_key.split("→")
                if len(assoc_parts) == 2:
                    cpt_lookup[f"{from_phase}:{assoc_parts[0]}:{to_phase}:{assoc_parts[1]}"] = weight

    # 3. 收集每个阶段的战法及权重
    phase_tactics: list[tuple[str, list[tuple[str, float]]]] = []
    for phase in phases_in_scenario:
        node_info = network["nodes"].get(phase, {})
        tw = node_info.get("tactic_weights", {})
        if not tw:
            continue
        phase_tactics.append((phase, list(tw.items())))

    if not phase_tactics:
        raise HTTPException(status_code=400, detail="无可用战法数据")

    # 4. 笛卡尔积枚举 + 计算得分 (使用 itertools.product, 高效)
    tactic_lists = [tactics for _, tactics in phase_tactics]
    phase_keys = [phase for phase, _ in phase_tactics]

    # 预计算总数
    total_combos = 1
    for tactics in tactic_lists:
        total_combos *= len(tactics)

    # 防止组合爆炸
    if total_combos > MAX_KILL_CHAIN_COMBOS:
        raise HTTPException(
            status_code=400,
            detail=f"组合总数 {total_combos:,} 超过上限 {MAX_KILL_CHAIN_COMBOS:,}，请减少各环节战法数量或使用 top_n 参数限制导出数量",
        )

    chains: list[tuple[float, list[tuple[str, str, float]]]] = []

    for combo in product(*tactic_lists):
        # combo is tuple of (tactic_name, weight) per phase
        score = combo[0][1]  # first phase: node weight only
        steps: list[tuple[str, str, float]] = [(phase_keys[0], combo[0][0], combo[0][1])]

        for i in range(1, len(combo)):
            tactic, node_w = combo[i]
            prev_tactic = combo[i - 1][0]
            prev_phase = phase_keys[i - 1]
            curr_phase = phase_keys[i]
            edge_w = cpt_lookup.get(f"{prev_phase}:{prev_tactic}:{curr_phase}:{tactic}", 0.1)
            score *= edge_w * node_w
            steps.append((curr_phase, tactic, node_w))

        chains.append((score, steps))

    # 5. 排序 + 截取
    chains.sort(key=lambda x: x[0], reverse=True)
    limit = body.top_n if body.top_n > 0 else len(chains)
    chains = chains[:limit]

    # 6. 格式化输出
    export_chains = []
    for rank, (score, steps) in enumerate(chains, 1):
        path = {phase: tactic for phase, tactic, _ in steps}
        node_weights = {
            f"{_phase_label(phase)}({tactic})": round(w, 6)
            for phase, tactic, w in steps
        }
        edge_weights = {}
        for i in range(1, len(steps)):
            prev_phase, prev_tactic, _ = steps[i - 1]
            curr_phase, curr_tactic, _ = steps[i]
            ew = cpt_lookup.get(f"{prev_phase}:{prev_tactic}:{curr_phase}:{curr_tactic}", 0.1)
            edge_weights[f"{_phase_label(prev_phase)}({prev_tactic})→{_phase_label(curr_phase)}({curr_tactic})"] = round(ew, 6)

        export_chains.append({
            "rank": rank,
            "path": path,
            "node_weights": node_weights,
            "edge_weights": edge_weights,
            "score": round(score, 10),
        })

    export_data = {
        "export_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "scenario_id": body.scenario_id,
        "game_type": game_type,
        "phase_order": [f"{_phase_label(p)}({p})" for p in phase_keys],
        "total_possible": total_combos,
        "total_chains": len(export_chains),
        "best_chain": export_chains[0] if export_chains else None,
        "kill_chains": export_chains,
    }

    # 7. 写文件
    _EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    filename = body.filename or f"kill_chains_{body.scenario_id}_{int(time.time() * 1000)}"
    if not filename.endswith(".json"):
        filename += ".json"

    filepath = _EXPORT_DIR / filename
    filepath.write_text(
        json.dumps(export_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "success": True,
        "filepath": str(filepath),
        "filename": filename,
        "total_possible": total_combos,
        "total_exported": len(export_chains),
    }


@router.post("/iterate")
def bayesian_iterate(body: BayesianIterateRequest) -> dict[str, Any]:
    """增量学习迭代.

    在已有求解结果基础上, 使用 CPT 关联信息更新战法权重:
    - 对每个阶段的每个战法: 根据前一阶段最优战法的 CPT 关联强度调整权重
    - 更新公式: w' = w * (1 - lr) + lr * (prev_best_weight × cpt_transition)
    - 保存迭代记录
    """
    scenario = _load_scenario(body.scenario_id)
    game_type = scenario["game_type"]
    phases_config = scenario["phases_config"]

    phases_in_scenario = [p for p in KILL_CHAIN_PHASES if p in phases_config]

    # 求解各阶段
    phase_results: dict[str, dict[str, Any]] = {}
    for phase in phases_in_scenario:
        pc = phases_config[phase]
        try:
            result = _solve_phase(phase, pc, game_type)
            phase_results[phase] = result
        except Exception as exc:
            logger.warning("迭代求解 %s 失败: %s", phase, exc)

    # 构建网络 (CPT 已归一化)
    cpt_tables = _load_cpt_tables()
    network = _build_bayesian_network(phase_results, cpt_tables)

    # 增量更新: 使用学习率混合当前权重与 CPT 传播的信号
    learning_rate = body.learning_rate
    nodes = network["nodes"]
    cpt_lookup = network.get("cpt_lookup", {})

    for i, phase in enumerate(phases_in_scenario):
        if i == 0:
            continue
        prev_phase = phases_in_scenario[i - 1]
        cpt_key = f"{prev_phase}->{phase}"
        if cpt_key not in cpt_lookup:
            continue

        associations = cpt_lookup[cpt_key]
        prev_weights = nodes.get(prev_phase, {}).get("tactic_weights", {})
        curr_weights = nodes.get(phase, {}).get("tactic_weights", {})

        if not prev_weights or not curr_weights:
            continue

        # 找前一阶段最优战法
        prev_best_tactic = max(prev_weights, key=prev_weights.get)
        prev_best_w = prev_weights[prev_best_tactic]

        # 对当前阶段每个战法, 用 CPT 关联度更新权重
        updated_weights: dict[str, float] = {}
        for curr_tactic, curr_w in curr_weights.items():
            assoc_key = f"{prev_best_tactic}→{curr_tactic}"
            cpt_w = associations.get(assoc_key, 0.1)
            # 信号 = 前阶段最优权重 × CPT 转移概率
            signal = prev_best_w * cpt_w
            # 加权混合
            updated = curr_w * (1.0 - learning_rate) + learning_rate * signal
            updated_weights[curr_tactic] = max(0.0, min(1.0, updated))

        nodes[phase]["tactic_weights"] = updated_weights
        best_score = max(updated_weights.values()) if updated_weights else 0.5
        nodes[phase]["phase_score"] = round(best_score, 6)
        nodes[phase]["prior_probability"] = round(best_score, 6)

    # 重新计算杀伤链
    chains, best_chain = _compute_kill_chains(
        network, phase_results, phases_in_scenario,
    )

    # 保存迭代记录
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO bayesian_iterations
               (scenario_id, iteration, network_params, kill_chains, best_chain)
               VALUES (?, ?, ?, ?, ?)""",
            (
                body.scenario_id,
                body.iteration,
                json.dumps({"nodes": network["nodes"], "edges": network["edges"]}, ensure_ascii=False),
                json.dumps(chains[:50], ensure_ascii=False),
                json.dumps(best_chain, ensure_ascii=False) if best_chain else None,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "scenario_id": body.scenario_id,
        "iteration": body.iteration,
        "learning_rate": learning_rate,
        "network": {
            "nodes": network["nodes"],
            "edges": network["edges"],
        },
        "kill_chains": chains[:50],
        "best_chain": best_chain,
    }


@router.get("/iterations/{scenario_id}")
def get_iterations(scenario_id: str) -> dict[str, Any]:
    """获取场景的迭代历史."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT * FROM bayesian_iterations
               WHERE scenario_id = ?
               ORDER BY iteration ASC""",
            (scenario_id,),
        ).fetchall()

        iterations = []
        for r in rows:
            d = dict(r)
            for field in ("network_params", "kill_chains", "best_chain"):
                if field in d and isinstance(d[field], str):
                    d[field] = json.loads(d[field])
            iterations.append(d)

        return {
            "scenario_id": scenario_id,
            "iterations": iterations,
            "total": len(iterations),
        }
    finally:
        conn.close()
