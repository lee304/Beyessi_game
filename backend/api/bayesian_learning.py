"""贝叶斯学习迭代 — 完整工作流.

流程:
  0. 先执行博弈求解 → 得到「先验」贝叶斯网络
  1. 选择数据源 (仿真器数据 / 综合集成研讨厅)
  2. 预览数据变化 (战法库收益矩阵 + CPT关联度)
  3. 应用更新到战法库+CPT表 (自动备份旧版本)
  4. 重新求解 → 得到「后验」贝叶斯网络
  5. 贝叶斯推断 → 对比先验vs后验, 用贝叶斯公式计算推断后参数
  6. 凸显最优杀伤链 + 备份迭代记录
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.data.database import get_connection

router = APIRouter(prefix="/bayesian-learning", tags=["贝叶斯学习迭代"])

# 数据源路径
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DATA_SOURCES: dict[str, tuple[str, Path]] = {
    "simulator": ("仿真器数据", _PROJECT_ROOT / "仿真器数据"),
    "seminar": ("综合集成研讨厅", _PROJECT_ROOT / "综合集成研讨厅"),
}


# ============================================================
# Request 模型
# ============================================================

class ImportPreviewRequest(BaseModel):
    model_config = {"frozen": True}
    source: str
    file_name: str | None = None


class ApplyUpdateRequest(BaseModel):
    model_config = {"frozen": True}
    source: str
    file_name: str | None = None


class IterateRequest(BaseModel):
    model_config = {"frozen": True}
    scenario_id: str
    source: str
    file_name: str | None = None
    learning_rate: float = 0.3
    inference_mode: str = "linear"  # "linear" | "bayesian"
    evidence_strength: float = 0.15  # 贝叶斯模式高斯似然的 sigma


class ComputeInferenceRequest(BaseModel):
    model_config = {"frozen": True}
    scenario_id: str
    source: str
    file_name: str | None = None
    learning_rate: float = 0.3
    inference_mode: str = "linear"
    evidence_strength: float = 0.15


class PersistUpdateRequest(BaseModel):
    model_config = {"frozen": True}
    scenario_id: str
    source: str
    file_name: str | None = None
    learning_rate: float = 0.3
    save_tactics: bool = True
    save_cpt: bool = True
    inference_mode: str = "linear"
    evidence_strength: float = 0.15


class RollbackRequest(BaseModel):
    model_config = {"frozen": True}
    scenario_id: str
    round_number: int


# ============================================================
# 工具函数
# ============================================================

def _list_files(source_key: str) -> list[dict[str, Any]]:
    """列出数据源目录下的 JSON 文件."""
    entry = _DATA_SOURCES.get(source_key)
    if entry is None:
        return []
    _, source_dir = entry
    if not source_dir.exists():
        return []

    files = []
    for fp in sorted(source_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            files.append({
                "file_name": fp.name,
                "description": data.get("description", ""),
                "round": data.get("round", 0),
                "timestamp": data.get("timestamp", ""),
                "source": data.get("source", ""),
            })
        except Exception:
            files.append({"file_name": fp.name, "description": "", "round": 0, "timestamp": "", "source": ""})
    return files


def _load_data_file(source_key: str, file_name: str | None = None) -> tuple[str, dict[str, Any]]:
    """加载数据文件. 返回 (文件名, 数据)."""
    entry = _DATA_SOURCES.get(source_key)
    if entry is None:
        raise HTTPException(status_code=400, detail=f"未知数据源: {source_key}")
    _, source_dir = entry
    if not source_dir.exists():
        raise HTTPException(status_code=404, detail=f"数据源目录不存在: {source_dir}")

    if file_name:
        fp = source_dir / file_name
    else:
        json_files = sorted(source_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not json_files:
            raise HTTPException(status_code=404, detail=f"无 JSON 文件: {source_dir}")
        fp = json_files[0]

    if not fp.exists():
        raise HTTPException(status_code=404, detail=f"文件不存在: {fp}")

    with open(fp, "r", encoding="utf-8") as f:
        return fp.name, json.load(f)


def _preview_changes(data: dict[str, Any]) -> dict[str, Any]:
    """根据导入数据预览战法库和CPT表的变化."""
    conn = get_connection()
    try:
        tactics_changes: list[dict[str, Any]] = []
        cpt_changes: list[dict[str, Any]] = []

        # 战法库变化
        tactics_updates = data.get("tactics_updates", {})
        for phase, phase_data in tactics_updates.items():
            row = conn.execute(
                "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at DESC LIMIT 1",
                (phase,),
            ).fetchone()
            if row is None:
                continue

            lib = dict(row)
            red_tactics = json.loads(lib["red_tactics"]) if isinstance(lib["red_tactics"], str) else lib["red_tactics"]
            matrix = json.loads(lib["matrix"]) if isinstance(lib["matrix"], str) else lib["matrix"]
            adjustments = phase_data.get("matrix_adjustments", {})

            for i, tactic in enumerate(red_tactics):
                adj = adjustments.get(tactic)
                if adj is None:
                    continue
                scale = adj.get("scale", 1.0)
                if i < len(matrix) and matrix[i]:
                    old_avg = sum(matrix[i]) / len(matrix[i])
                    new_avg = min(1.0, max(0.0, old_avg * scale))
                    tactics_changes.append({
                        "phase": phase,
                        "tactic": tactic,
                        "old_payoff": round(old_avg, 4),
                        "new_payoff": round(new_avg, 4),
                        "scale": scale,
                        "change": round(new_avg - old_avg, 4),
                        "note": adj.get("note", ""),
                    })

        # CPT变化
        cpt_updates = data.get("cpt_updates", {})
        for edge_key, edge_data in cpt_updates.items():
            parts = edge_key.split("->")
            if len(parts) != 2:
                continue
            from_phase, to_phase = parts

            row = conn.execute(
                "SELECT * FROM cpt_tables WHERE from_phase = ? AND to_phase = ? ORDER BY created_at DESC LIMIT 1",
                (from_phase, to_phase),
            ).fetchone()
            if row is None:
                continue

            cpt = dict(row)
            old_assoc = json.loads(cpt["associations"]) if isinstance(cpt["associations"], str) else cpt["associations"]
            adjustments = edge_data.get("adjustments", {})

            for assoc_key, adj in adjustments.items():
                old_val = old_assoc.get(assoc_key, 0.0)
                new_val = adj.get("new_value", old_val)
                cpt_changes.append({
                    "edge": edge_key,
                    "association": assoc_key,
                    "old_value": round(old_val, 4),
                    "new_value": round(new_val, 4),
                    "change": round(new_val - old_val, 4),
                })

        return {
            "tactics_changes": tactics_changes,
            "cpt_changes": cpt_changes,
            "tactics_count": len(tactics_changes),
            "cpt_count": len(cpt_changes),
        }
    finally:
        conn.close()


def _simulate_posterior_weights(
    prior_node_weights: dict[str, dict[str, float]],
    prior_edge_weights: dict[str, dict[str, float]],
    data: dict[str, Any],
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """纯内存计算模拟后验权重, 不写数据库."""
    post_nodes: dict[str, dict[str, float]] = {}
    tactics_updates = data.get("tactics_updates", {})
    for phase, tactics in prior_node_weights.items():
        adjustments = tactics_updates.get(phase, {}).get("matrix_adjustments", {})
        post_nodes[phase] = {}
        for tactic, weight in tactics.items():
            scale = adjustments.get(tactic, {}).get("scale", 1.0)
            post_nodes[phase][tactic] = max(0.0, min(1.0, weight * scale))

    post_edges: dict[str, dict[str, float]] = {}
    cpt_updates = data.get("cpt_updates", {})
    for edge_key, associations in prior_edge_weights.items():
        edge_adj = cpt_updates.get(edge_key, {}).get("adjustments", {})
        post_edges[edge_key] = {}
        for assoc_key, weight in associations.items():
            if assoc_key in edge_adj and "new_value" in edge_adj[assoc_key]:
                post_edges[edge_key][assoc_key] = edge_adj[assoc_key]["new_value"]
            else:
                post_edges[edge_key][assoc_key] = weight

    return post_nodes, post_edges


def _load_payoff_averages() -> dict[str, dict[str, float]]:
    """加载每个 (phase, tactic) 的博弈矩阵行均值.

    行均值来自 tactics_libraries 表的原始收益矩阵,
    独立于均衡求解得到的先验权重, 可作为缩放因子的基准值.
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT phase, red_tactics, matrix FROM tactics_libraries"
            " ORDER BY created_at DESC"
        ).fetchall()
        seen_phases: set[str] = set()
        result: dict[str, dict[str, float]] = {}
        for row in rows:
            phase = row["phase"]
            if phase in seen_phases:
                continue
            seen_phases.add(phase)
            red_tactics = json.loads(row["red_tactics"]) if isinstance(row["red_tactics"], str) else row["red_tactics"]
            matrix = json.loads(row["matrix"]) if isinstance(row["matrix"], str) else row["matrix"]
            averages: dict[str, float] = {}
            for i, tactic in enumerate(red_tactics):
                if i < len(matrix) and matrix[i]:
                    averages[tactic] = sum(matrix[i]) / len(matrix[i])
                else:
                    averages[tactic] = 0.5
            result[phase] = averages
        return result
    finally:
        conn.close()


def _compute_likelihood_weights(
    prior_node_weights: dict[str, dict[str, float]],
    prior_edge_weights: dict[str, dict[str, float]],
    data: dict[str, Any],
    evidence_strength: float = 0.15,
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """为贝叶斯模式计算真正的似然值 P(D|θ).

    节点: observed = clamp(matrix_avg × scale), L = gauss(observed, θ, σ)
    边: observed = new_value, L = gauss(observed, θ, σ)
    σ (evidence_strength) 越小, 证据越强, 后验更新幅度越大.
    """
    sigma = max(evidence_strength, 0.01)

    def _gaussian_likelihood(observed: float, theta: float) -> float:
        diff = observed - theta
        raw = math.exp(-0.5 * (diff / sigma) ** 2)
        return max(0.01, min(0.99, raw))

    # ---- 节点似然 ----
    payoff_avgs = _load_payoff_averages()
    tactics_updates = data.get("tactics_updates", {})
    likelihood_nodes: dict[str, dict[str, float]] = {}

    for phase, tactics in prior_node_weights.items():
        phase_avgs = payoff_avgs.get(phase, {})
        adjustments = tactics_updates.get(phase, {}).get("matrix_adjustments", {})
        likelihood_nodes[phase] = {}
        for tactic, prior_w in tactics.items():
            adj = adjustments.get(tactic, {})
            if "scale" in adj:
                baseline = phase_avgs.get(tactic, prior_w)
                observed = max(0.0, min(1.0, baseline * adj["scale"]))
                likelihood_nodes[phase][tactic] = _gaussian_likelihood(observed, prior_w)
            else:
                likelihood_nodes[phase][tactic] = 0.5

    # ---- 边似然 ----
    cpt_updates = data.get("cpt_updates", {})
    likelihood_edges: dict[str, dict[str, float]] = {}

    for edge_key, associations in prior_edge_weights.items():
        edge_adj = cpt_updates.get(edge_key, {}).get("adjustments", {})
        likelihood_edges[edge_key] = {}
        for assoc_key, prior_w in associations.items():
            if assoc_key in edge_adj and "new_value" in edge_adj[assoc_key]:
                observed = edge_adj[assoc_key]["new_value"]
                likelihood_edges[edge_key][assoc_key] = _gaussian_likelihood(observed, prior_w)
            else:
                likelihood_edges[edge_key][assoc_key] = 0.5

    return likelihood_nodes, likelihood_edges


def _apply_updates(data: dict[str, Any]) -> dict[str, Any]:
    """应用更新到战法库+CPT表, 自动备份旧版本."""
    conn = get_connection()
    results: dict[str, Any] = {"tactics_updated": [], "cpt_updated": [], "errors": []}

    try:
        # 1. 更新战法库矩阵
        tactics_updates = data.get("tactics_updates", {})
        for phase, phase_data in tactics_updates.items():
            row = conn.execute(
                "SELECT * FROM tactics_libraries WHERE phase = ? ORDER BY created_at DESC LIMIT 1",
                (phase,),
            ).fetchone()
            if row is None:
                continue

            lib = dict(row)
            lib_id = lib["id"]
            old_version = lib["version"]
            red_tactics = json.loads(lib["red_tactics"]) if isinstance(lib["red_tactics"], str) else lib["red_tactics"]
            blue_tactics = json.loads(lib["blue_tactics"]) if isinstance(lib["blue_tactics"], str) else lib["blue_tactics"]
            matrix = json.loads(lib["matrix"]) if isinstance(lib["matrix"], str) else lib["matrix"]
            adjustments = phase_data.get("matrix_adjustments", {})

            updated_matrix = []
            changed = False
            for i, tactic in enumerate(red_tactics):
                if i >= len(matrix):
                    break
                adj = adjustments.get(tactic)
                if adj is not None:
                    scale = adj.get("scale", 1.0)
                    new_row = [max(0.0, min(1.0, round(v * scale, 4))) for v in matrix[i]]
                    updated_matrix.append(new_row)
                    if scale != 1.0:
                        changed = True
                else:
                    updated_matrix.append(matrix[i])

            if not changed:
                continue

            # 备份旧版本
            old_data = {
                "id": lib_id, "phase": phase, "name": lib["name"],
                "version": old_version,
                "red_tactics": red_tactics, "blue_tactics": blue_tactics,
                "matrix": matrix,
            }
            conn.execute(
                "INSERT INTO tactics_versions (library_id, version, data) VALUES (?, ?, ?)",
                (lib_id, old_version, json.dumps(old_data, ensure_ascii=False)),
            )

            new_version = old_version + 1
            conn.execute(
                "UPDATE tactics_libraries SET matrix = ?, version = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json.dumps(updated_matrix, ensure_ascii=False), new_version, lib_id),
            )

            results["tactics_updated"].append({
                "library_id": lib_id, "phase": phase, "name": lib["name"],
                "old_version": old_version, "new_version": new_version,
            })

        # 2. 更新CPT表
        cpt_updates = data.get("cpt_updates", {})
        for edge_key, edge_data in cpt_updates.items():
            parts = edge_key.split("->")
            if len(parts) != 2:
                continue
            from_phase, to_phase = parts

            row = conn.execute(
                "SELECT * FROM cpt_tables WHERE from_phase = ? AND to_phase = ? ORDER BY created_at DESC LIMIT 1",
                (from_phase, to_phase),
            ).fetchone()
            if row is None:
                continue

            cpt = dict(row)
            cpt_id = cpt["id"]
            old_version = cpt["version"]
            old_assoc = json.loads(cpt["associations"]) if isinstance(cpt["associations"], str) else cpt["associations"]
            adjustments = edge_data.get("adjustments", {})

            new_assoc = {**old_assoc}
            changed = False
            for assoc_key, adj in adjustments.items():
                new_val = adj.get("new_value")
                if new_val is not None and assoc_key in new_assoc:
                    new_assoc[assoc_key] = round(new_val, 4)
                    changed = True

            if not changed:
                continue

            old_data = {
                "id": cpt_id, "from_phase": from_phase, "to_phase": to_phase,
                "name": cpt["name"], "version": old_version,
                "associations": old_assoc,
            }
            conn.execute(
                "INSERT INTO cpt_versions (cpt_id, version, data) VALUES (?, ?, ?)",
                (cpt_id, old_version, json.dumps(old_data, ensure_ascii=False)),
            )

            new_version = old_version + 1
            conn.execute(
                "UPDATE cpt_tables SET associations = ?, version = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json.dumps(new_assoc, ensure_ascii=False), new_version, cpt_id),
            )

            results["cpt_updated"].append({
                "cpt_id": cpt_id, "edge": edge_key, "name": cpt["name"],
                "old_version": old_version, "new_version": new_version,
            })

        conn.commit()
        return results

    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"更新失败: {exc}")
    finally:
        conn.close()


def _solve_and_extract_network(scenario_id: str) -> dict[str, Any]:
    """求解场景并提取网络参数 (节点权重、边关联度、杀伤链)."""
    from backend.api.bayesian_net import (
        _load_scenario, _solve_phase, _load_cpt_tables,
        _build_bayesian_network, _compute_kill_chains,
        KILL_CHAIN_PHASES,
    )

    scenario = _load_scenario(scenario_id)
    game_type = scenario["game_type"]
    phases_config = scenario["phases_config"]
    phases_in_scenario = [p for p in KILL_CHAIN_PHASES if p in phases_config]

    phase_results: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for phase in phases_in_scenario:
        try:
            result = _solve_phase(phase, phases_config[phase], game_type)
            phase_results[phase] = result
        except Exception as exc:
            errors.append(f"{phase}: {exc}")

    cpt_tables = _load_cpt_tables()
    network = _build_bayesian_network(phase_results, cpt_tables)
    chains, best_chain = _compute_kill_chains(network, phase_results, phases_in_scenario)

    # 提取节点权重 {phase: {tactic: weight}}
    node_weights: dict[str, dict[str, float]] = {}
    for phase, node in network["nodes"].items():
        node_weights[phase] = node.get("tactic_weights", {})

    # 提取边关联度 {edge: {assoc_key: weight}}
    edge_weights: dict[str, dict[str, float]] = {}
    for edge in network["edges"]:
        ek = f"{edge['from']}->{edge['to']}"
        edge_weights[ek] = edge.get("associations", {})

    return {
        "node_weights": node_weights,
        "edge_weights": edge_weights,
        "chains": chains[:20],
        "best_chain": best_chain,
        "errors": errors,
        "phase_results": phase_results,
        "phases_in_scenario": phases_in_scenario,
        "network": {"nodes": network["nodes"], "edges": network["edges"]},
    }


def _infer_single(p_val: float, d_val: float, learning_rate: float, mode: str) -> tuple[float, str]:
    """单个参数的推断计算, 返回 (推断值, 公式字符串).

    p_val: 先验 P(θ) — 当前均衡权重
    d_val: bayesian模式=似然 P(D|θ), linear模式=目标值(缩放后权重)
    """
    if mode == "bayesian":
        # 贝叶斯推断: P(θ|D) = P(D|θ)·P(θ) / Z, d_val 为高斯似然值
        raw = d_val * p_val
        normalizer = raw + (1.0 - d_val) * (1.0 - p_val)
        inf_val = raw / normalizer if normalizer > 1e-12 else p_val
        inf_val = max(0.0, min(1.0, inf_val))
        formula = (
            f"P(θ|D) = P(D|θ)·P(θ) / Z = "
            f"{d_val:.4f}×{p_val:.4f} / "
            f"({d_val:.4f}×{p_val:.4f} + {1-d_val:.4f}×{1-p_val:.4f}) = {inf_val:.4f}"
        )
    else:
        # 线性插值: P(θ|D) = P(θ)×(1-α) + P(D|θ)×α
        inf_val = p_val * (1.0 - learning_rate) + d_val * learning_rate
        inf_val = max(0.0, min(1.0, inf_val))
        formula = (
            f"P(θ|D) = {p_val:.4f}×{1-learning_rate:.2f} + "
            f"{d_val:.4f}×{learning_rate:.2f} = {inf_val:.4f}"
        )
    return round(inf_val, 6), formula


def _bayesian_inference(
    prior: dict[str, Any],
    posterior: dict[str, Any],
    learning_rate: float,
    mode: str = "linear",
) -> dict[str, Any]:
    """贝叶斯推断: 对比先验vs后验/似然, 计算推断值.

    mode="linear":   P(θ|D) = P(θ)×(1-α) + P(D|θ)×α        (加权平滑, d_val=缩放后目标值)
    mode="bayesian":  P(θ|D) = P(D|θ)·P(θ) / Z               (贝叶斯乘法+归一化, d_val=高斯似然)
    """
    mode_label = "贝叶斯推断" if mode == "bayesian" else "线性插值"

    node_steps: list[dict[str, Any]] = []
    inferred_node_weights: dict[str, dict[str, float]] = {}

    prior_nodes = prior["node_weights"]
    post_nodes = posterior["node_weights"]

    for phase in prior_nodes:
        prior_w = prior_nodes[phase]
        post_w = post_nodes.get(phase, {})
        inferred: dict[str, float] = {}
        steps: list[dict[str, Any]] = []

        for tactic, p_val in prior_w.items():
            d_val = post_w.get(tactic, p_val)
            inf_val, formula = _infer_single(p_val, d_val, learning_rate, mode)
            inferred[tactic] = inf_val
            steps.append({
                "tactic": tactic,
                "prior": round(p_val, 6),
                "posterior": round(d_val, 6),
                "inferred": inf_val,
                "change": round(inf_val - p_val, 6),
                "formula": formula,
            })

        inferred_node_weights[phase] = inferred
        node_steps.append({"phase": phase, "steps": steps})

    edge_steps: list[dict[str, Any]] = []
    inferred_edge_weights: dict[str, dict[str, float]] = {}

    prior_edges = prior["edge_weights"]
    post_edges = posterior["edge_weights"]

    for edge_key in prior_edges:
        prior_a = prior_edges[edge_key]
        post_a = post_edges.get(edge_key, {})
        inferred_a: dict[str, float] = {}
        steps = []

        for assoc_key, p_val in prior_a.items():
            d_val = post_a.get(assoc_key, p_val)
            inf_val, formula = _infer_single(p_val, d_val, learning_rate, mode)
            inferred_a[assoc_key] = inf_val

            if abs(d_val - p_val) > 0.001:
                steps.append({
                    "association": assoc_key,
                    "prior": round(p_val, 6),
                    "posterior": round(d_val, 6),
                    "inferred": inf_val,
                    "change": round(inf_val - p_val, 6),
                    "formula": formula,
                })

        inferred_edge_weights[edge_key] = inferred_a
        if steps:
            edge_steps.append({"edge": edge_key, "steps": steps})

    return {
        "node_steps": node_steps,
        "edge_steps": edge_steps,
        "inferred_node_weights": inferred_node_weights,
        "inferred_edge_weights": inferred_edge_weights,
        "mode": mode,
        "mode_label": mode_label,
    }


def _compute_best_chain_from_weights(
    node_weights: dict[str, dict[str, float]],
    edge_weights: dict[str, dict[str, float]],
    phases_in_scenario: list[str],
) -> dict[str, Any] | None:
    """用推断后的节点/边权重跑 Viterbi DP, 返回最优杀伤链."""
    if not phases_in_scenario:
        return None

    # 构建 tactic-level CPT 查找表
    tactic_cpt: dict[str, float] = {}
    for edge_key, associations in edge_weights.items():
        parts = edge_key.split("->")
        if len(parts) != 2:
            continue
        from_phase, to_phase = parts
        for assoc_key, weight in associations.items():
            assoc_parts = assoc_key.split("→")
            if len(assoc_parts) == 2:
                from_tactic, to_tactic = assoc_parts
                tactic_cpt[f"{from_phase}:{from_tactic}:{to_phase}:{to_tactic}"] = weight

    first_phase = phases_in_scenario[0]
    first_weights = node_weights.get(first_phase, {})
    if not first_weights:
        return None

    current_dp: dict[str, tuple[float, str | None]] = {t: (w, None) for t, w in first_weights.items()}
    backpointers: list[dict[str, str | None]] = [{t: None for t in first_weights}]

    for i in range(1, len(phases_in_scenario)):
        prev_phase = phases_in_scenario[i - 1]
        curr_phase = phases_in_scenario[i]
        curr_weights = node_weights.get(curr_phase, {})
        next_dp: dict[str, tuple[float, str | None]] = {}
        bp: dict[str, str | None] = {}
        for curr_tactic, curr_w in curr_weights.items():
            best_score = -1.0
            best_prev: str | None = None
            for prev_tactic, (prev_score, _) in current_dp.items():
                cpt_w = tactic_cpt.get(f"{prev_phase}:{prev_tactic}:{curr_phase}:{curr_tactic}", 0.1)
                score = prev_score * cpt_w * curr_w
                if score > best_score:
                    best_score = score
                    best_prev = prev_tactic
            next_dp[curr_tactic] = (best_score, best_prev)
            bp[curr_tactic] = best_prev
        backpointers.append(bp)
        current_dp = next_dp

    if not current_dp:
        return None

    final_tactic = max(current_dp, key=lambda t: current_dp[t][0])
    final_score = current_dp[final_tactic][0]

    current = final_tactic
    path_dict: dict[str, str] = {}
    for idx in range(len(phases_in_scenario) - 1, -1, -1):
        path_dict[phases_in_scenario[idx]] = current
        if idx > 0:
            current = backpointers[idx].get(current, "") or ""

    return {"path": path_dict, "probability": round(final_score, 10)}


# ============================================================
# 端点
# ============================================================

@router.get("/sources")
def list_sources() -> dict[str, Any]:
    """列出可用数据源及其文件."""
    sources = []
    for key, (label, path) in _DATA_SOURCES.items():
        files = _list_files(key)
        sources.append({
            "key": key,
            "label": label,
            "path": str(path),
            "exists": path.exists(),
            "file_count": len(files),
            "files": files,
        })
    return {"sources": sources}


@router.post("/import-preview")
def import_preview(body: ImportPreviewRequest) -> dict[str, Any]:
    """预览导入数据对战法库和CPT表的影响."""
    file_name, data = _load_data_file(body.source, body.file_name)
    label = _DATA_SOURCES[body.source][0] if body.source in _DATA_SOURCES else body.source

    preview = _preview_changes(data)

    return {
        "source": body.source,
        "source_label": label,
        "file_name": file_name,
        "description": data.get("description", ""),
        "round": data.get("round", 0),
        **preview,
    }


@router.post("/apply-update")
def apply_update(body: ApplyUpdateRequest) -> dict[str, Any]:
    """应用更新到战法库+CPT表 (备份旧版本)."""
    file_name, data = _load_data_file(body.source, body.file_name)
    results = _apply_updates(data)
    label = _DATA_SOURCES[body.source][0] if body.source in _DATA_SOURCES else body.source

    return {
        "source": body.source,
        "source_label": label,
        "file_name": file_name,
        "success": True,
        **results,
    }


@router.post("/iterate")
def iterate(body: IterateRequest) -> dict[str, Any]:
    """执行一轮完整贝叶斯学习迭代.

    步骤:
    1. 记录当前网络为先验
    2. 应用数据更新到战法库+CPT
    3. 重新求解得到后验网络
    4. 贝叶斯推断 (先验 × 后验 → 推断值)
    5. 备份迭代记录
    """
    file_name, data = _load_data_file(body.source, body.file_name)
    label = _DATA_SOURCES[body.source][0] if body.source in _DATA_SOURCES else body.source

    # 1. 记录先验网络
    prior = _solve_and_extract_network(body.scenario_id)

    # 2. 应用更新
    update_results = _apply_updates(data)

    # 3. 重新求解得到后验网络
    posterior = _solve_and_extract_network(body.scenario_id)

    # 4. 贝叶斯推断
    inference = _bayesian_inference(prior, posterior, body.learning_rate, body.inference_mode)

    # 5. 计算推断最优链
    phases_in_scenario = prior.get("phases_in_scenario", list(prior["node_weights"].keys()))
    inferred_best_chain = _compute_best_chain_from_weights(
        inference["inferred_node_weights"],
        inference["inferred_edge_weights"],
        phases_in_scenario,
    )

    # 6. 确定轮次号 & 保存记录
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT MAX(round_number) as max_round FROM bayesian_learning_rounds WHERE scenario_id = ?",
            (body.scenario_id,),
        ).fetchone()
        round_number = (row["max_round"] or 0) + 1

        conn.execute(
            """INSERT INTO bayesian_learning_rounds
               (scenario_id, round_number, data_source, data_file, learning_rate,
                prior_network, posterior_network, inference_result,
                prior_best_chain, posterior_best_chain, inferred_best_chain,
                tactics_versions, cpt_versions)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                body.scenario_id,
                round_number,
                body.source,
                file_name,
                body.learning_rate,
                json.dumps({
                    "node_weights": prior["node_weights"],
                    "edge_weights": prior["edge_weights"],
                    "chains": prior["chains"][:10],
                }, ensure_ascii=False),
                json.dumps({
                    "node_weights": posterior["node_weights"],
                    "edge_weights": posterior["edge_weights"],
                    "chains": posterior["chains"][:10],
                }, ensure_ascii=False),
                json.dumps({
                    "node_steps": inference["node_steps"],
                    "edge_steps": inference["edge_steps"],
                }, ensure_ascii=False),
                json.dumps(prior["best_chain"], ensure_ascii=False) if prior["best_chain"] else None,
                json.dumps(posterior["best_chain"], ensure_ascii=False) if posterior["best_chain"] else None,
                json.dumps(inferred_best_chain, ensure_ascii=False) if inferred_best_chain else None,
                json.dumps(update_results.get("tactics_updated", []), ensure_ascii=False),
                json.dumps(update_results.get("cpt_updated", []), ensure_ascii=False),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "scenario_id": body.scenario_id,
        "round_number": round_number,
        "source": body.source,
        "source_label": label,
        "file_name": file_name,
        "learning_rate": body.learning_rate,

        "bayesian_formula": "P(θ|D) = P(D|θ)·P(θ) / Z" if body.inference_mode == "bayesian" else "P(θ|D) = P(θ)×(1-α) + P(D|θ)×α",

        "prior_best_chain": prior["best_chain"],
        "posterior_best_chain": posterior["best_chain"],
        "inferred_best_chain": inferred_best_chain,

        "update_results": update_results,
        "inference": inference,

        "prior_chains_top5": prior["chains"][:5],
        "posterior_chains_top5": posterior["chains"][:5],
    }


@router.get("/history/{scenario_id}")
def get_history(scenario_id: str) -> dict[str, Any]:
    """获取迭代历史."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT * FROM bayesian_learning_rounds
               WHERE scenario_id = ? ORDER BY round_number ASC""",
            (scenario_id,),
        ).fetchall()

        rounds = []
        for r in rows:
            d = dict(r)
            for field in (
                "prior_network", "posterior_network", "inference_result",
                "prior_best_chain", "posterior_best_chain", "inferred_best_chain",
                "tactics_versions", "cpt_versions",
            ):
                if field in d and isinstance(d[field], str):
                    d[field] = json.loads(d[field])
            rounds.append(d)

        return {"scenario_id": scenario_id, "rounds": rounds, "total": len(rounds)}
    finally:
        conn.close()


@router.post("/compute-inference")
def compute_inference(body: ComputeInferenceRequest) -> dict[str, Any]:
    """只读计算贝叶斯推断, 不写数据库.

    1. 求解当前网络 → 先验
    2. 模拟后验权重 (纯内存)
    3. 贝叶斯推断
    """
    file_name, data = _load_data_file(body.source, body.file_name)
    label = _DATA_SOURCES[body.source][0] if body.source in _DATA_SOURCES else body.source

    # 1. 先验网络
    prior = _solve_and_extract_network(body.scenario_id)

    # 2. 模拟后验权重 / 计算似然值 (不写DB)
    if body.inference_mode == "bayesian":
        post_nodes, post_edges = _compute_likelihood_weights(
            prior["node_weights"], prior["edge_weights"], data,
            evidence_strength=body.evidence_strength,
        )
    else:
        post_nodes, post_edges = _simulate_posterior_weights(
            prior["node_weights"], prior["edge_weights"], data,
        )
    simulated_posterior = {
        "node_weights": post_nodes,
        "edge_weights": post_edges,
    }

    # 3. 贝叶斯推断
    inference = _bayesian_inference(prior, simulated_posterior, body.learning_rate, body.inference_mode)

    # 4. 推断后最优杀伤链
    inferred_best_chain = _compute_best_chain_from_weights(
        inference["inferred_node_weights"],
        inference["inferred_edge_weights"],
        prior["phases_in_scenario"],
    )

    # 5. 预览变化
    preview = _preview_changes(data)

    return {
        "scenario_id": body.scenario_id,
        "source": body.source,
        "source_label": label,
        "file_name": file_name,
        "learning_rate": body.learning_rate,
        "bayesian_formula": "P(θ|D) = P(D|θ)·P(θ) / Z" if body.inference_mode == "bayesian" else "P(θ|D) = P(θ)×(1-α) + P(D|θ)×α",
        "prior_best_chain": prior["best_chain"],
        "inferred_best_chain": inferred_best_chain,
        "inference": {
            "node_steps": inference["node_steps"],
            "edge_steps": inference["edge_steps"],
        },
        "preview": preview,
    }


@router.post("/persist-update")
def persist_update(body: PersistUpdateRequest) -> dict[str, Any]:
    """持久化更新到战法库/CPT表 (可选), 并保存迭代记录."""
    file_name, data = _load_data_file(body.source, body.file_name)
    label = _DATA_SOURCES[body.source][0] if body.source in _DATA_SOURCES else body.source

    # 1. 先验网络
    prior = _solve_and_extract_network(body.scenario_id)

    # 2. 选择性应用更新
    filtered_data: dict[str, Any] = {}
    if body.save_tactics:
        filtered_data["tactics_updates"] = data.get("tactics_updates", {})
    if body.save_cpt:
        filtered_data["cpt_updates"] = data.get("cpt_updates", {})

    update_results = _apply_updates(filtered_data) if filtered_data else {
        "tactics_updated": [], "cpt_updated": [],
    }

    # 3. 后验网络
    posterior = _solve_and_extract_network(body.scenario_id)

    # 4. 贝叶斯推断
    inference = _bayesian_inference(prior, posterior, body.learning_rate, body.inference_mode)

    # 5. 计算推断最优链
    phases_in_scenario = prior.get("phases_in_scenario", list(prior["node_weights"].keys()))
    inferred_best_chain = _compute_best_chain_from_weights(
        inference["inferred_node_weights"],
        inference["inferred_edge_weights"],
        phases_in_scenario,
    )

    # 6. 保存迭代记录
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT MAX(round_number) as max_round FROM bayesian_learning_rounds WHERE scenario_id = ?",
            (body.scenario_id,),
        ).fetchone()
        round_number = (row["max_round"] or 0) + 1

        conn.execute(
            """INSERT INTO bayesian_learning_rounds
               (scenario_id, round_number, data_source, data_file, learning_rate,
                prior_network, posterior_network, inference_result,
                prior_best_chain, posterior_best_chain, inferred_best_chain,
                tactics_versions, cpt_versions)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                body.scenario_id,
                round_number,
                body.source,
                file_name,
                body.learning_rate,
                json.dumps({
                    "node_weights": prior["node_weights"],
                    "edge_weights": prior["edge_weights"],
                    "chains": prior["chains"][:10],
                }, ensure_ascii=False),
                json.dumps({
                    "node_weights": posterior["node_weights"],
                    "edge_weights": posterior["edge_weights"],
                    "chains": posterior["chains"][:10],
                }, ensure_ascii=False),
                json.dumps({
                    "node_steps": inference["node_steps"],
                    "edge_steps": inference["edge_steps"],
                }, ensure_ascii=False),
                json.dumps(prior["best_chain"], ensure_ascii=False) if prior["best_chain"] else None,
                json.dumps(posterior["best_chain"], ensure_ascii=False) if posterior["best_chain"] else None,
                json.dumps(inferred_best_chain, ensure_ascii=False) if inferred_best_chain else None,
                json.dumps(update_results.get("tactics_updated", []), ensure_ascii=False),
                json.dumps(update_results.get("cpt_updated", []), ensure_ascii=False),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "scenario_id": body.scenario_id,
        "round_number": round_number,
        "source": body.source,
        "source_label": label,
        "file_name": file_name,
        "learning_rate": body.learning_rate,
        "save_tactics": body.save_tactics,
        "save_cpt": body.save_cpt,
        "update_results": update_results,
        "posterior_best_chain": posterior["best_chain"],
        "inferred_best_chain": inferred_best_chain,
    }


@router.post("/rollback")
def rollback_to_round(body: RollbackRequest) -> dict[str, Any]:
    """回滚到指定轮次之前的参数版本.

    恢复该轮次更新前的战法库和CPT表版本。
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM bayesian_learning_rounds WHERE scenario_id = ? AND round_number = ?",
            (body.scenario_id, body.round_number),
        ).fetchone()
        if row is None:
            raise HTTPException(
                status_code=404,
                detail=f"未找到第 {body.round_number} 轮迭代记录",
            )

        record = dict(row)
        tactics_versions = json.loads(record["tactics_versions"]) if isinstance(record["tactics_versions"], str) else record["tactics_versions"]
        cpt_versions = json.loads(record["cpt_versions"]) if isinstance(record["cpt_versions"], str) else record["cpt_versions"]

        restored_tactics: list[dict[str, Any]] = []
        restored_cpt: list[dict[str, Any]] = []

        # 恢复战法库版本
        for tv in tactics_versions:
            lib_id = tv.get("library_id")
            old_ver = tv.get("old_version")
            if not lib_id or old_ver is None:
                continue

            existing = conn.execute(
                "SELECT * FROM tactics_libraries WHERE id = ?", (lib_id,)
            ).fetchone()
            if existing is None:
                continue

            version_row = conn.execute(
                "SELECT * FROM tactics_versions WHERE library_id = ? AND version = ?",
                (lib_id, old_ver),
            ).fetchone()
            if version_row is None:
                continue

            # 备份当前版本
            current = dict(existing)
            current_ver = current["version"]
            red_tactics = json.loads(current["red_tactics"]) if isinstance(current["red_tactics"], str) else current["red_tactics"]
            blue_tactics = json.loads(current["blue_tactics"]) if isinstance(current["blue_tactics"], str) else current["blue_tactics"]
            matrix = json.loads(current["matrix"]) if isinstance(current["matrix"], str) else current["matrix"]
            backup_data = {
                "id": lib_id, "phase": current["phase"], "name": current["name"],
                "version": current_ver,
                "red_tactics": red_tactics, "blue_tactics": blue_tactics,
                "matrix": matrix,
            }
            conn.execute(
                "INSERT INTO tactics_versions (library_id, version, data) VALUES (?, ?, ?)",
                (lib_id, current_ver, json.dumps(backup_data, ensure_ascii=False)),
            )

            # 恢复目标版本
            restored = json.loads(version_row["data"]) if isinstance(version_row["data"], str) else version_row["data"]
            new_version = current_ver + 1
            conn.execute(
                """UPDATE tactics_libraries
                   SET phase = ?, name = ?, red_tactics = ?, blue_tactics = ?,
                       matrix = ?, version = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                (
                    restored["phase"],
                    restored["name"],
                    json.dumps(restored["red_tactics"], ensure_ascii=False) if isinstance(restored["red_tactics"], list) else restored["red_tactics"],
                    json.dumps(restored["blue_tactics"], ensure_ascii=False) if isinstance(restored["blue_tactics"], list) else restored["blue_tactics"],
                    json.dumps(restored["matrix"], ensure_ascii=False) if isinstance(restored["matrix"], list) else restored["matrix"],
                    new_version,
                    lib_id,
                ),
            )
            restored_tactics.append({
                "library_id": lib_id, "phase": tv.get("phase", ""),
                "name": tv.get("name", ""), "restored_to_version": old_ver,
                "new_version": new_version,
            })

        # 恢复CPT表版本
        for cv in cpt_versions:
            cpt_id = cv.get("cpt_id")
            old_ver = cv.get("old_version")
            if not cpt_id or old_ver is None:
                continue

            existing = conn.execute(
                "SELECT * FROM cpt_tables WHERE id = ?", (cpt_id,)
            ).fetchone()
            if existing is None:
                continue

            version_row = conn.execute(
                "SELECT * FROM cpt_versions WHERE cpt_id = ? AND version = ?",
                (cpt_id, old_ver),
            ).fetchone()
            if version_row is None:
                continue

            # 备份当前版本
            current = dict(existing)
            current_ver = current["version"]
            current_assoc = json.loads(current["associations"]) if isinstance(current["associations"], str) else current["associations"]
            backup_data = {
                "id": cpt_id, "from_phase": current["from_phase"],
                "to_phase": current["to_phase"], "name": current["name"],
                "version": current_ver, "associations": current_assoc,
            }
            conn.execute(
                "INSERT INTO cpt_versions (cpt_id, version, data) VALUES (?, ?, ?)",
                (cpt_id, current_ver, json.dumps(backup_data, ensure_ascii=False)),
            )

            # 恢复目标版本
            restored = json.loads(version_row["data"]) if isinstance(version_row["data"], str) else version_row["data"]
            new_version = current_ver + 1
            conn.execute(
                """UPDATE cpt_tables
                   SET from_phase = ?, to_phase = ?, name = ?,
                       associations = ?, version = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                (
                    restored["from_phase"],
                    restored["to_phase"],
                    restored["name"],
                    json.dumps(restored["associations"], ensure_ascii=False) if isinstance(restored["associations"], dict) else restored["associations"],
                    new_version,
                    cpt_id,
                ),
            )
            restored_cpt.append({
                "cpt_id": cpt_id, "edge": cv.get("edge", ""),
                "name": cv.get("name", ""), "restored_to_version": old_ver,
                "new_version": new_version,
            })

        conn.commit()
        return {
            "scenario_id": body.scenario_id,
            "round_number": body.round_number,
            "restored_tactics": restored_tactics,
            "restored_cpt": restored_cpt,
            "total_restored": len(restored_tactics) + len(restored_cpt),
        }

    except HTTPException:
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"回滚失败: {exc}")
    finally:
        conn.close()
